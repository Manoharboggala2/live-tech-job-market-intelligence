import { useState, type FormEvent } from 'react';
import { AlertCircle, CheckCircle2, Clock, RefreshCw, Send, ShieldAlert } from 'lucide-react';
import type {
  AssignmentDetailResponse,
  CreateSubmissionRequest,
  ExecutionCapabilitiesResponse,
  SubmissionCreateResponse,
} from '../../types/weeklyMissions';

interface MissionSubmissionPanelProps {
  assignment: AssignmentDetailResponse;
  capabilities?: ExecutionCapabilitiesResponse | null;
  submitting: boolean;
  polling?: boolean;
  submitError: string | null;
  latestResult: SubmissionCreateResponse | null;
  onSubmit: (request: CreateSubmissionRequest) => Promise<void>;
}

export default function MissionSubmissionPanel({
  assignment,
  capabilities = null,
  submitting,
  polling = false,
  submitError,
  latestResult,
  onSubmit,
}: MissionSubmissionPanelProps) {
  // Deterministic quiz state
  const [quizAnswers, setQuizAnswers] = useState<Record<string, string>>({});

  // Structured rubric state
  const initialRubric: Record<string, string> = {};
  assignment.acceptance_criteria.forEach((criterion, idx) => {
    initialRubric[`criterion_${idx + 1}`] = '';
    void criterion;
  });
  const [rubricResponses, setRubricResponses] = useState<Record<string, string>>(initialRubric);
  const [rubricNotes, setRubricNotes] = useState('');

  // Self-report evidence state
  const [repoUrl, setRepoUrl] = useState('');
  const [evidenceSummary, setEvidenceSummary] = useState('');

  // Deferred sandbox state
  const availableLanguages =
    assignment.supported_languages && assignment.supported_languages.length > 0
      ? assignment.supported_languages
      : [assignment.technology_slug === 'javascript' ? 'javascript' : assignment.technology_slug === 'java' ? 'java' : 'python'];
  const [selectedLanguage, setSelectedLanguage] = useState<string>(availableLanguages[0]);
  const [codeInput, setCodeInput] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);

  const isSqlMission =
    assignment.mission_type === 'sql' || Boolean(assignment.sql_dialect);
  const isExecutionAvailable = Boolean(
    capabilities &&
      capabilities.provider_configured &&
      (isSqlMission
        ? capabilities.supported_sql_dialects.length > 0
        : capabilities.supported_languages.length > 0)
  );
  const unavailableReason = !capabilities
    ? 'Sandbox Execution Provider Status Unavailable: unable to verify an isolated execution worker right now. Submissions cannot be executed or marked as passed.'
    : (isSqlMission
        ? capabilities.sql_unavailable_reason
        : capabilities.code_unavailable_reason) ||
      'Sandbox Execution Provider Unavailable: no isolated execution worker is configured in this environment. Submissions cannot be executed or marked as passed.';

  const isLocked =
    assignment.status === 'verified' ||
    assignment.status === 'self_completed' ||
    assignment.status === 'skipped';

  const quizQuestions = [...(assignment.quiz_questions ?? [])].sort(
    (a, b) => a.order - b.order
  );

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setValidationError(null);

    if (assignment.evaluation_mode === 'deterministic_quiz') {
      if (quizQuestions.length === 0) {
        setValidationError('Quiz questions are unavailable for this mission.');
        return;
      }
      const missing = quizQuestions
        .filter((q) => !quizAnswers[q.id])
        .map((q) => `Question ${q.order}`);
      if (missing.length > 0) {
        setValidationError(`Please select an answer for: ${missing.join(', ')}`);
        return;
      }
      await onSubmit({
        submission_type: 'quiz',
        payload: { answers: quizAnswers },
      });
      return;
    }

    if (assignment.evaluation_mode === 'structured_rubric') {
      const entries = Object.entries(rubricResponses);
      const invalid = entries.find(([, val]) => val.trim().length < 12);
      if (invalid) {
        setValidationError(
          'Please provide a substantive explanation (at least 12 characters) for each rubric item.'
        );
        return;
      }
      await onSubmit({
        submission_type: 'design_doc',
        payload: {
          checklist_responses: rubricResponses,
          notes: rubricNotes.trim(),
        },
      });
      return;
    }

    if (assignment.evaluation_mode === 'self_report_evidence') {
      const trimmedUrl = repoUrl.trim();
      if (!/^https?:\/\/\S+/i.test(trimmedUrl)) {
        setValidationError('Please enter a valid http:// or https:// repository or artifact URL.');
        return;
      }
      if (evidenceSummary.trim().length < 15) {
        setValidationError('Please provide an implementation summary of at least 15 characters.');
        return;
      }
      await onSubmit({
        submission_type: 'self_report',
        payload: {
          repo_url: trimmedUrl,
          summary: evidenceSummary.trim(),
        },
      });
      return;
    }

    // deferred_sandbox
    if (!codeInput.trim()) {
      setValidationError('Please enter your code or SQL solution before submitting.');
      return;
    }
    const isSql = assignment.mission_type === 'sql' || Boolean(assignment.sql_dialect);
    await onSubmit({
      submission_type: isSql ? 'sql' : 'code',
      payload: isSql
        ? { sql: codeInput }
        : { code: codeInput, language: selectedLanguage },
    });
  };

  return (
    <section
      aria-label="Mission submission"
      className="ci-card-3d p-5 sm:p-6 space-y-4 bg-white/95"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-bold text-slate-900">Submit Your Work</h3>
        <span className="text-xs text-slate-500">
          Attempts so far: <strong className="text-slate-800">{assignment.attempts_count}</strong>
        </span>
      </div>

      {latestResult ? (
        <div
          role="status"
          className={`p-3.5 rounded-xl border text-xs space-y-1 ${
            latestResult.submission.evaluation_status === 'passed'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : latestResult.submission.evaluation_status === 'pending'
              ? 'bg-amber-50 border-amber-200 text-amber-800'
              : latestResult.submission.evaluation_status === 'needs_review'
              ? 'bg-teal-50 border-teal-200 text-teal-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          <p className="font-bold">
            Attempt #{latestResult.submission.attempt_number}:{' '}
            {latestResult.submission.evaluation_status.toUpperCase()}
            {latestResult.submission.score !== null
              ? ` (${latestResult.submission.score}%)`
              : ''}
          </p>
          {typeof latestResult.submission.feedback.summary === 'string' ? (
            <p>{latestResult.submission.feedback.summary}</p>
          ) : null}
          {typeof latestResult.submission.feedback.error_message === 'string' ? (
            <pre className="mt-1 p-2 rounded-lg bg-white/80 border border-rose-200 font-mono text-[11px] whitespace-pre-wrap">
              {latestResult.submission.feedback.error_message}
            </pre>
          ) : null}
          {typeof latestResult.submission.feedback.total_cases === 'number' ? (
            <p className="font-medium">
              Test cases passed: {String(latestResult.submission.feedback.passed_cases ?? 0)} /{' '}
              {String(latestResult.submission.feedback.total_cases)}
            </p>
          ) : null}
        </div>
      ) : null}

      {isLocked ? (
        <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 flex items-center gap-2">
          <CheckCircle2 size={16} className="text-emerald-600 shrink-0" />
          <span>
            This mission is currently marked <strong>{assignment.status.replace('_', ' ')}</strong> and no longer accepts new attempts.
          </span>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          {assignment.evaluation_mode === 'deterministic_quiz' && (
            <div className="space-y-3">
              <p className="text-xs text-slate-600">
                Answer all {quizQuestions.length} questions below. Grading runs server-side; answer keys are never exposed.
              </p>
              {quizQuestions.length === 0 ? (
                <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-xl p-3">
                  Quiz questions are not yet available for this mission.
                </p>
              ) : (
                <div className="space-y-3">
                  {quizQuestions.map((q) => (
                    <fieldset
                      key={q.id}
                      className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-2.5"
                    >
                      <legend className="text-xs font-bold text-slate-900 px-1">
                        Question {q.order}
                      </legend>
                      <p className="text-sm font-medium text-slate-900">{q.prompt}</p>
                      {q.context ? (
                        <p className="text-xs text-slate-600 italic">{q.context}</p>
                      ) : null}
                      <div className="grid grid-cols-1 gap-2">
                        {q.choices.map((choice) => (
                          <label
                            key={choice.id}
                            className={`flex items-start gap-2.5 p-2.5 rounded-lg text-xs border cursor-pointer transition-colors ${
                              quizAnswers[q.id] === choice.id
                                ? 'bg-blue-50 text-blue-950 border-blue-500 ring-1 ring-blue-500'
                                : 'bg-white text-slate-700 border-slate-200 hover:border-blue-300'
                            }`}
                          >
                            <input
                              type="radio"
                              name={`quiz-${q.id}`}
                              value={choice.id}
                              checked={quizAnswers[q.id] === choice.id}
                              onChange={() =>
                                setQuizAnswers((prev) => ({ ...prev, [q.id]: choice.id }))
                              }
                              className="mt-0.5"
                            />
                            <span>
                              <strong className="uppercase mr-1.5">{choice.id}.</strong>
                              {choice.text}
                            </span>
                          </label>
                        ))}
                      </div>
                    </fieldset>
                  ))}
                </div>
              )}
            </div>
          )}

          {assignment.evaluation_mode === 'structured_rubric' && (
            <div className="space-y-3">
              <p className="text-xs text-slate-600">
                Address each acceptance criterion below with concrete technical reasoning (min 12 characters per item).
              </p>
              {Object.keys(rubricResponses).map((key, idx) => (
                <div key={key} className="space-y-1">
                  <label
                    htmlFor={`rubric-${key}`}
                    className="block text-xs font-semibold text-slate-800"
                  >
                    {assignment.acceptance_criteria[idx] || `Criterion ${idx + 1}`}
                  </label>
                  <textarea
                    id={`rubric-${key}`}
                    rows={2}
                    value={rubricResponses[key]}
                    onChange={(e) =>
                      setRubricResponses((prev) => ({ ...prev, [key]: e.target.value }))
                    }
                    placeholder="Explain your implementation or design decision..."
                    className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                </div>
              ))}
              <div className="space-y-1">
                <label
                  htmlFor="rubric-notes"
                  className="block text-xs font-semibold text-slate-700"
                >
                  Additional Notes (Optional)
                </label>
                <textarea
                  id="rubric-notes"
                  rows={2}
                  value={rubricNotes}
                  onChange={(e) => setRubricNotes(e.target.value)}
                  placeholder="Any trade-offs or edge cases you considered..."
                  className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl"
                />
              </div>
            </div>
          )}

          {assignment.evaluation_mode === 'self_report_evidence' && (
            <div className="space-y-3">
              <div className="flex items-start gap-2 text-xs text-teal-800 bg-teal-50 border border-teal-200 rounded-xl p-3">
                <ShieldAlert size={15} className="shrink-0 mt-0.5" />
                <span>
                  Self-reported evidence records your deliverable and marks the mission as{' '}
                  <strong>self-completed</strong>, which is tracked separately from automated-verified mastery.
                </span>
              </div>
              <div className="space-y-1">
                <label htmlFor="wm-repo-url" className="block text-xs font-semibold text-slate-800">
                  Repository or Artifact URL
                </label>
                <input
                  id="wm-repo-url"
                  type="url"
                  value={repoUrl}
                  onChange={(e) => setRepoUrl(e.target.value)}
                  placeholder="https://github.com/username/project-repo"
                  className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="wm-evidence-summary" className="block text-xs font-semibold text-slate-800">
                  Implementation Summary
                </label>
                <textarea
                  id="wm-evidence-summary"
                  rows={3}
                  value={evidenceSummary}
                  onChange={(e) => setEvidenceSummary(e.target.value)}
                  placeholder="Describe what you built, tests written, and key trade-offs..."
                  className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>
          )}

          {assignment.evaluation_mode === 'deferred_sandbox' && (
            <div className="space-y-3">
              {!isExecutionAvailable ? (
                <div className="flex items-start gap-2 text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3">
                  <Clock size={15} className="shrink-0 mt-0.5" />
                  <span>{unavailableReason}</span>
                </div>
              ) : (
                <div className="flex items-start justify-between gap-2 text-xs text-blue-800 bg-blue-50 border border-blue-200 rounded-xl p-3">
                  <span>
                    Runs in an isolated, network-disabled sandbox ({capabilities?.provider_name ?? 'configured'}).
                  </span>
                  {polling ? (
                    <span className="inline-flex items-center gap-1 font-semibold">
                      <RefreshCw size={12} className="animate-spin" />
                      Running...
                    </span>
                  ) : null}
                </div>
              )}

              {assignment.mission_type !== 'sql' && !assignment.sql_dialect ? (
                <div className="space-y-1">
                  <label
                    htmlFor="wm-language-select"
                    className="block text-xs font-semibold text-slate-800"
                  >
                    Language
                  </label>
                  <select
                    id="wm-language-select"
                    value={selectedLanguage}
                    onChange={(e) => setSelectedLanguage(e.target.value)}
                    className="px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl"
                  >
                    {availableLanguages.map((lang) => (
                      <option key={lang} value={lang}>
                        {lang}
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <div className="text-xs text-slate-600">
                  SQL Dialect:{' '}
                  <strong className="uppercase text-slate-900">
                    {assignment.sql_dialect || 'postgresql'}
                  </strong>
                </div>
              )}

              <div className="space-y-1">
                <label htmlFor="wm-code-editor" className="block text-xs font-semibold text-slate-800">
                  {assignment.mission_type === 'sql' || assignment.sql_dialect ? 'SQL Query' : 'Solution Code'}
                </label>
                <textarea
                  id="wm-code-editor"
                  rows={7}
                  value={codeInput}
                  onChange={(e) => setCodeInput(e.target.value)}
                  placeholder={
                    assignment.mission_type === 'sql' || assignment.sql_dialect
                      ? 'SELECT ... FROM ...'
                      : 'Write your solution here...'
                  }
                  className="w-full px-3 py-2 font-mono text-xs bg-slate-950 text-slate-100 border border-slate-700 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>
          )}

          {(validationError || submitError) && (
            <div
              role="alert"
              className="flex items-center gap-2 text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl px-3.5 py-2.5"
            >
              <AlertCircle size={14} />
              <span>{validationError || submitError}</span>
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={
                submitting ||
                polling ||
                (assignment.evaluation_mode === 'deferred_sandbox' && !isExecutionAvailable)
              }
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-semibold bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 transition-colors"
            >
              <Send size={13} />
              <span>
                {submitting
                  ? 'Submitting...'
                  : polling
                  ? 'Running in Sandbox...'
                  : 'Submit Attempt'}
              </span>
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
