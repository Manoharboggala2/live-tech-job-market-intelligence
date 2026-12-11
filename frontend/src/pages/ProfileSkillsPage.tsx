import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, CheckCircle2, Plus, Search, Trash2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { getMySkills, updateMySkills } from '../services/usersApi';
import type { CanonicalSkillItem, SkillStatus, UserSkillItem } from '../types/users';

export default function ProfileSkillsPage() {
  const { accessToken } = useAuth();
  const [userSkills, setUserSkills] = useState<UserSkillItem[]>([]);
  const [canonicalSkills, setCanonicalSkills] = useState<CanonicalSkillItem[]>([]);
  const [selectedMap, setSelectedMap] = useState<Map<number, SkillStatus>>(new Map());
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const loadSkills = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const data = await getMySkills(accessToken);
      setUserSkills(data.skills);
      setCanonicalSkills(data.canonical_skills);
      const next = new Map<number, SkillStatus>();
      for (const s of data.skills) {
        if (s.source === 'user_added') {
          next.set(s.skill_id, s.status);
        }
      }
      setSelectedMap(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load skills.');
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    void loadSkills();
  }, [loadSkills]);

  const resumeSkills = useMemo(
    () => userSkills.filter((s) => s.source === 'resume_extracted'),
    [userSkills]
  );

  const canonicalById = useMemo(() => {
    const m = new Map<number, CanonicalSkillItem>();
    for (const c of canonicalSkills) {
      m.set(c.skill_id, c);
    }
    return m;
  }, [canonicalSkills]);

  const filteredCatalog = useMemo(() => {
    const q = query.trim().toLowerCase();
    return canonicalSkills.filter((c) => {
      if (!q) return true;
      return (
        c.name.toLowerCase().includes(q) ||
        (c.category && c.category.toLowerCase().includes(q))
      );
    });
  }, [canonicalSkills, query]);

  const addSkill = (skillId: number) => {
    setSuccessMsg(null);
    setSelectedMap((prev) => {
      if (prev.has(skillId)) return prev;
      const next = new Map(prev);
      next.set(skillId, 'confirmed');
      return next;
    });
  };

  const removeSkill = (skillId: number) => {
    setSuccessMsg(null);
    setSelectedMap((prev) => {
      const next = new Map(prev);
      next.delete(skillId);
      return next;
    });
  };

  const handleSave = async () => {
    if (!accessToken) return;
    setSaving(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const payload = Array.from(selectedMap.entries()).map(([skill_id, status]) => ({
        skill_id,
        status,
      }));
      const updated = await updateMySkills(accessToken, payload);
      setUserSkills(updated.skills);
      setCanonicalSkills(updated.canonical_skills);
      setSuccessMsg('Skills updated successfully.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save skills.');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <div className="h-80 bg-white rounded-xl border border-gray-200 animate-pulse" />;
  }

  const selectedEntries = Array.from(selectedMap.entries());

  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Manage Skills</h1>
          <p className="text-sm text-gray-600 mt-1">
            Select canonical skills from the platform catalog.
          </p>
        </div>
        <Link to="/dashboard" className="text-sm font-medium text-blue-600 hover:underline">
          ← Back to Dashboard
        </Link>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {successMsg && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700"
        >
          <CheckCircle2 size={16} />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Selected User Skills */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-gray-900">
            Selected Skills ({selectedEntries.length})
          </h2>
          <button
            type="button"
            onClick={() => void handleSave()}
            disabled={saving}
            className="px-4 py-2 rounded-lg bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 disabled:opacity-60"
          >
            {saving ? 'Saving...' : 'Save Skills'}
          </button>
        </div>

        {selectedEntries.length === 0 ? (
          <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center text-sm text-gray-600">
            No skills selected yet. Search the canonical skills catalog below to add skills.
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {selectedEntries.map(([skillId, status]) => {
              const info = canonicalById.get(skillId);
              return (
                <div
                  key={skillId}
                  className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-blue-200 bg-blue-50 text-xs"
                >
                  <span className="font-medium text-blue-900">
                    {info?.name || `Skill #${skillId}`}
                  </span>
                  <span className="text-[11px] text-blue-700 capitalize">
                    ({status.replace('_', ' ')})
                  </span>
                  <button
                    type="button"
                    onClick={() => removeSkill(skillId)}
                    aria-label={`Remove ${info?.name || skillId}`}
                    className="text-blue-700 hover:text-red-600"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Resume-extracted skills kept separate */}
      {resumeSkills.length > 0 && (
        <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-3">
          <h2 className="text-base font-semibold text-gray-900">
            Resume-Extracted Skills ({resumeSkills.length})
          </h2>
          <p className="text-xs text-gray-500">
            Automatically extracted from uploaded resumes (managed in Phase 30.2.3).
          </p>
          <div className="flex flex-wrap gap-2">
            {resumeSkills.map((s) => (
              <span
                key={s.user_skill_id}
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg border border-gray-200 bg-gray-50 text-xs text-gray-700"
              >
                {s.name} · {s.status.replace('_', ' ')}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Searchable Canonical Skills Catalog */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
        <div className="relative">
          <Search size={16} className="absolute left-3 top-2.5 text-gray-400" />
          <input
            type="search"
            aria-label="Search canonical skills"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search canonical skills (e.g. Python, React, PostgreSQL)..."
            className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm"
          />
        </div>

        {filteredCatalog.length === 0 ? (
          <p className="text-sm text-gray-500 py-4 text-center">
            No canonical skills match &ldquo;{query}&rdquo;.
          </p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2 max-h-96 overflow-y-auto pr-1">
            {filteredCatalog.map((skill) => {
              const isSelected = selectedMap.has(skill.skill_id);
              return (
                <button
                  key={skill.skill_id}
                  type="button"
                  disabled={isSelected}
                  onClick={() => addSkill(skill.skill_id)}
                  className={`flex items-center justify-between px-3 py-2 rounded-lg border text-left text-xs transition-colors ${
                    isSelected
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-800 cursor-default'
                      : 'border-gray-200 bg-white text-gray-800 hover:bg-gray-50'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="font-medium truncate">{skill.name}</div>
                    {skill.category && (
                      <div className="text-[11px] text-gray-500 truncate">{skill.category}</div>
                    )}
                  </div>
                  {isSelected ? (
                    <CheckCircle2 size={14} className="text-emerald-600 flex-shrink-0 ml-2" />
                  ) : (
                    <Plus size={14} className="text-gray-400 flex-shrink-0 ml-2" />
                  )}
                </button>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
