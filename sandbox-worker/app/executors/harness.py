"""Trusted language test-harness generators for Python, JavaScript, and Java."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.models.jobs import CaseOutcome

_PYTHON_RUNNER = '''import io, json, sys
with open("/work/tests.json", "r", encoding="utf-8") as f:
    cases = json.load(f)
_real_stdout = sys.stdout
sys.stdout = io.StringIO()
sys.path.insert(0, "/work")
try:
    import solution
except SyntaxError as exc:
    sys.stdout = _real_stdout
    print(json.dumps({"compile_error": f"SyntaxError: {exc.msg} (line {exc.lineno})"}))
    sys.exit(2)
except Exception as exc:
    sys.stdout = _real_stdout
    print(json.dumps({"runtime_error": f"{type(exc).__name__}: {exc}"}))
    sys.exit(3)

fn = None
for name in dir(solution):
    if not name.startswith("_") and callable(getattr(solution, name)):
        fn = getattr(solution, name)
        break
if fn is None:
    sys.stdout = _real_stdout
    print(json.dumps({"runtime_error": "No callable solution function found."}))
    sys.exit(3)

outcomes = []
for idx, tc in enumerate(cases, start=1):
    try:
        inp = tc.get("input", {})
        expected = tc.get("expected")
        actual = fn(**inp) if isinstance(inp, dict) else fn(inp)
        passed = (list(actual) if isinstance(actual, tuple) else actual) == expected
        outcomes.append({"case_index": idx, "passed": bool(passed), "category": "passed" if passed else "wrong_answer"})
    except Exception as exc:
        outcomes.append({"case_index": idx, "passed": False, "category": "runtime_error", "error_message": type(exc).__name__})
sys.stdout = _real_stdout
print(json.dumps({"cases": outcomes}))
'''

_JS_RUNNER = '''const fs = require("fs");
const cases = JSON.parse(fs.readFileSync("/work/tests.json", "utf8"));
const realWrite = process.stdout.write.bind(process.stdout);
process.stdout.write = () => true;
let mod;
try {
  mod = require("/work/solution.js");
} catch (err) {
  process.stdout.write = realWrite;
  console.log(JSON.stringify({ compile_error: err.name + ": " + err.message }));
  process.exit(2);
}
const fn = typeof mod === "function" ? mod : Object.values(mod).find((v) => typeof v === "function");
if (!fn) {
  process.stdout.write = realWrite;
  console.log(JSON.stringify({ runtime_error: "No exported solution function found." }));
  process.exit(3);
}
const outcomes = [];
cases.forEach((tc, i) => {
  try {
    const inp = tc.input;
    const args = inp && typeof inp === "object" && !Array.isArray(inp) ? Object.values(inp) : [inp];
    const actual = fn(...args);
    const passed = JSON.stringify(actual) === JSON.stringify(tc.expected);
    outcomes.push({ case_index: i + 1, passed, category: passed ? "passed" : "wrong_answer" });
  } catch (err) {
    outcomes.push({ case_index: i + 1, passed: false, category: "runtime_error", error_message: err.name });
  }
});
process.stdout.write = realWrite;
console.log(JSON.stringify({ cases: outcomes }));
'''


def prepare_code_workspace(
    *,
    language: str,
    source_code: str,
    test_cases: list[dict[str, Any]],
    workspace_dir: Path,
) -> list[str]:
    """Write learner source + trusted harness into isolated workspace and return container command."""
    workspace_dir.mkdir(parents=True, exist_ok=True)
    (workspace_dir / "tests.json").write_text(json.dumps(test_cases), encoding="utf-8")

    if language == "python":
        (workspace_dir / "solution.py").write_text(source_code, encoding="utf-8")
        (workspace_dir / "_runner.py").write_text(_PYTHON_RUNNER, encoding="utf-8")
        return ["python3", "-I", "/work/_runner.py"]

    if language == "javascript":
        (workspace_dir / "solution.js").write_text(source_code, encoding="utf-8")
        (workspace_dir / "_runner.js").write_text(_JS_RUNNER, encoding="utf-8")
        return ["node", "/work/_runner.js"]

    if language == "java":
        (workspace_dir / "Solution.java").write_text(source_code, encoding="utf-8")
        return [
            "sh",
            "-c",
            "javac -d /tmp /work/Solution.java 2>/tmp/compile.err || { echo '{\"compile_error\":true}'; cat /tmp/compile.err >&2; exit 2; }; java -cp /tmp Solution",
        ]

    raise ValueError(f"Unsupported language: {language}")


def parse_harness_output(stdout: str, stderr: str) -> tuple[str | None, str | None, list[CaseOutcome]]:
    """Parse structured JSON output from trusted test harness without leaking hidden data."""
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    for line in reversed(lines):
        if line.startswith("{"):
            try:
                data = json.loads(line)
                if data.get("compile_error"):
                    err_msg = (stderr.strip() or "Compilation failed.") if data["compile_error"] is True else str(data["compile_error"])
                    return err_msg, None, []
                if data.get("runtime_error"):
                    return None, str(data["runtime_error"]), []
                if isinstance(data.get("cases"), list):
                    return (
                        None,
                        None,
                        [
                            CaseOutcome(
                                case_index=int(c["case_index"]),
                                passed=bool(c["passed"]),
                                category=str(c.get("category", "unknown")),
                                error_message=c.get("error_message"),
                            )
                            for c in data["cases"]
                        ],
                    )
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                continue
    if stderr.strip():
        return None, stderr.strip(), []
    return None, None, []
