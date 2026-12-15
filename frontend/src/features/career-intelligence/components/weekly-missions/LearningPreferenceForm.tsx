import { AlertCircle, CheckCircle2, Save, X } from 'lucide-react';
import type {
  DifficultyPreference,
  LearningMode,
  LearningTechnologyItem,
} from '../../types/weeklyMissions';

interface LearningPreferenceFormProps {
  learningMode: LearningMode;
  dailyMinutes: 15 | 30 | 45 | 60;
  difficultyPreference: DifficultyPreference;
  selectedTechnologyIds: string[];
  allTechnologies: LearningTechnologyItem[];
  hasUnsavedChanges: boolean;
  saving: boolean;
  saveError: string | null;
  saveSuccess: string | null;
  onChangeMode: (mode: LearningMode) => void;
  onChangeMinutes: (minutes: 15 | 30 | 45 | 60) => void;
  onChangeDifficulty: (difficulty: DifficultyPreference) => void;
  onRemoveTechnology: (technologyId: string) => void;
  onSave: () => void;
}

const MODE_OPTIONS: Array<{ value: LearningMode; label: string; description: string }> = [
  {
    value: 'blended',
    label: 'Blended (Recommended)',
    description:
      'Combines career skill-gap recommendations (60%) with your personally selected learning tracks (40%).',
  },
  {
    value: 'recommended',
    label: 'Recommended',
    description:
      'Prioritises your target role, confirmed skill gaps, and verified job-market demand.',
  },
  {
    value: 'custom',
    label: 'Custom Tracks',
    description:
      'Focuses strictly on the technologies you select below, independent of your current job role.',
  },
];

const MINUTE_OPTIONS: Array<15 | 30 | 45 | 60> = [15, 30, 45, 60];
const DIFFICULTY_OPTIONS: Array<{ value: DifficultyPreference; label: string }> = [
  { value: 'adaptive', label: 'Adaptive (Based on verified performance)' },
  { value: 'beginner', label: 'Beginner' },
  { value: 'intermediate', label: 'Intermediate' },
  { value: 'advanced', label: 'Advanced' },
];

export default function LearningPreferenceForm({
  learningMode,
  dailyMinutes,
  difficultyPreference,
  selectedTechnologyIds,
  allTechnologies,
  hasUnsavedChanges,
  saving,
  saveError,
  saveSuccess,
  onChangeMode,
  onChangeMinutes,
  onChangeDifficulty,
  onRemoveTechnology,
  onSave,
}: LearningPreferenceFormProps) {
  const techMap = new Map(allTechnologies.map((t) => [t.technology_id, t]));

  return (
    <section
      aria-label="Learning preferences"
      className="ci-card-3d p-5 sm:p-6 space-y-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-bold text-slate-900">Learning Preferences</h3>
          <p className="text-xs text-slate-600">
            Configure how your weekly mission plan balances career goals and personal interests.
          </p>
        </div>
        {hasUnsavedChanges ? (
          <span className="text-xs font-semibold text-amber-700 bg-amber-50 border border-amber-200 px-2.5 py-1 rounded-full">
            Unsaved changes
          </span>
        ) : null}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {MODE_OPTIONS.map((opt) => (
          <button
            key={opt.value}
            type="button"
            onClick={() => onChangeMode(opt.value)}
            aria-pressed={learningMode === opt.value}
            className={`text-left p-3.5 rounded-xl border transition-colors ${
              learningMode === opt.value
                ? 'bg-blue-50 border-blue-500 ring-1 ring-blue-500'
                : 'bg-white border-slate-200 hover:border-blue-300'
            }`}
          >
            <p className="text-sm font-bold text-slate-900">{opt.label}</p>
            <p className="text-xs text-slate-600 mt-1">{opt.description}</p>
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="space-y-1.5">
          <label className="block text-xs font-semibold text-slate-700">
            Daily Learning Availability
          </label>
          <div className="flex flex-wrap gap-2">
            {MINUTE_OPTIONS.map((mins) => (
              <button
                key={mins}
                type="button"
                onClick={() => onChangeMinutes(mins)}
                aria-pressed={dailyMinutes === mins}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                  dailyMinutes === mins
                    ? 'bg-slate-900 text-white border-slate-900'
                    : 'bg-white text-slate-700 border-slate-200 hover:border-blue-300'
                }`}
              >
                {mins} min
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-1.5">
          <label
            htmlFor="wm-difficulty-select"
            className="block text-xs font-semibold text-slate-700"
          >
            Preferred Difficulty
          </label>
          <select
            id="wm-difficulty-select"
            value={difficultyPreference}
            onChange={(e) => onChangeDifficulty(e.target.value as DifficultyPreference)}
            className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {DIFFICULTY_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="space-y-2">
        <p className="text-xs font-semibold text-slate-700">
          Selected Technologies ({selectedTechnologyIds.length})
        </p>
        {selectedTechnologyIds.length === 0 ? (
          <p className="text-xs text-slate-500">
            No custom technologies selected. Choose technologies from the Track Explorer above.
          </p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {selectedTechnologyIds.map((tid) => {
              const tech = techMap.get(tid);
              if (!tech) return null;
              return (
                <span
                  key={tid}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold bg-blue-50 text-blue-800 border border-blue-200 px-2.5 py-1 rounded-full"
                >
                  <span>{tech.name}</span>
                  <button
                    type="button"
                    onClick={() => onRemoveTechnology(tid)}
                    aria-label={`Remove ${tech.name}`}
                    className="hover:text-blue-950"
                  >
                    <X size={12} />
                  </button>
                </span>
              );
            })}
          </div>
        )}
      </div>

      {saveError ? (
        <div
          role="alert"
          className="flex items-center gap-2 text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl px-3.5 py-2.5"
        >
          <AlertCircle size={14} />
          <span>{saveError}</span>
        </div>
      ) : null}

      {saveSuccess ? (
        <div
          role="status"
          className="flex items-center gap-2 text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl px-3.5 py-2.5"
        >
          <CheckCircle2 size={14} />
          <span>{saveSuccess}</span>
        </div>
      ) : null}

      <div className="flex justify-end">
        <button
          type="button"
          onClick={onSave}
          disabled={saving || !hasUnsavedChanges}
          className="inline-flex items-center gap-1.5 text-xs font-semibold px-4 py-2.5 rounded-xl bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 transition-colors"
        >
          <Save size={14} />
          <span>{saving ? 'Saving Preferences...' : 'Save Preferences'}</span>
        </button>
      </div>
    </section>
  );
}
