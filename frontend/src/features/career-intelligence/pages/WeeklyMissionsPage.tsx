import { useCallback, useEffect, useMemo, useState } from 'react';
import { BookOpen, Compass, Layers, Route, ShieldCheck } from 'lucide-react';
import LoadingState from '../../../components/common/LoadingState';
import { useAuth } from '../../../context/AuthContext';
import CareerEmptyState from '../components/CareerEmptyState';
import CareerShellLayout from '../components/CareerShellLayout';
import DailyMissionTimeline from '../components/weekly-missions/DailyMissionTimeline';
import LearningPreferenceForm from '../components/weekly-missions/LearningPreferenceForm';
import LearningProgressOverview from '../components/weekly-missions/LearningProgressOverview';
import LearningTrackExplorer from '../components/weekly-missions/LearningTrackExplorer';
import MissionCatalogue from '../components/weekly-missions/MissionCatalogue';
import SkillEvidencePanel from '../components/weekly-missions/SkillEvidencePanel';
import SkillGapPathwaysPanel from '../components/weekly-missions/SkillGapPathwaysPanel';
import TodayMissionCard from '../components/weekly-missions/TodayMissionCard';
import WeeklyPlanHeader from '../components/weekly-missions/WeeklyPlanHeader';
import WeeklyProjectCard from '../components/weekly-missions/WeeklyProjectCard';
import { useCareerFetch } from '../hooks/useCareerFetch';
import { weeklyMissionsApi } from '../services/weeklyMissionsApi';
import type {
  DifficultyPreference,
  LearningMode,
  MissionAssignmentItem,
} from '../types/weeklyMissions';

type MissionsTab = 'overview' | 'pathways' | 'tracks' | 'catalogue' | 'evidence';

function pickTodayMission(assignments: MissionAssignmentItem[]): MissionAssignmentItem | null {
  if (assignments.length === 0) return null;
  const todayIso = new Date().toISOString().slice(0, 10);
  const todaysActive = assignments.find(
    (a) =>
      a.scheduled_date === todayIso &&
      a.status !== 'verified' &&
      a.status !== 'self_completed' &&
      a.status !== 'skipped'
  );
  if (todaysActive) return todaysActive;

  const nextActive = assignments.find(
    (a) =>
      a.status === 'assigned' ||
      a.status === 'in_progress' ||
      a.status === 'submitted'
  );
  return nextActive ?? assignments[0];
}

export default function WeeklyMissionsPage() {
  const { accessToken } = useAuth();
  const [activeTab, setActiveTab] = useState<MissionsTab>('overview');
  const [generatingPlan, setGeneratingPlan] = useState(false);
  const [skippingId, setSkippingId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Editable preferences state
  const [learningMode, setLearningMode] = useState<LearningMode>('blended');
  const [dailyMinutes, setDailyMinutes] = useState<15 | 30 | 45 | 60>(30);
  const [difficultyPref, setDifficultyPref] = useState<DifficultyPreference>('adaptive');
  const [selectedTechIds, setSelectedTechIds] = useState<string[]>([]);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [prefSaveError, setPrefSaveError] = useState<string | null>(null);
  const [prefSaveSuccess, setPrefSaveSuccess] = useState<string | null>(null);

  const dashboardFetcher = useCallback(
    async (signal: AbortSignal) => {
      const token = accessToken || '';
      const [plan, summary, preferences, taxonomy, evidence, pathways] = await Promise.all([
        weeklyMissionsApi.getPlan(token, undefined, signal),
        weeklyMissionsApi.getSummary(token, undefined, signal),
        weeklyMissionsApi.getPreferences(token, signal),
        weeklyMissionsApi.getTaxonomy(token, undefined, signal),
        weeklyMissionsApi.getSkillEvidence(token, undefined, signal),
        weeklyMissionsApi.getPathways(token, 8, signal).catch(() => null),
      ]);
      return { plan, summary, preferences, taxonomy, evidence, pathways };
    },
    [accessToken]
  );

  const { data, setData, loading, error, reload } = useCareerFetch(
    dashboardFetcher,
    [accessToken],
    Boolean(accessToken)
  );

  useEffect(() => {
    if (!data?.preferences) return;
    setLearningMode(data.preferences.learning_mode);
    setDailyMinutes(data.preferences.daily_minutes);
    setDifficultyPref(data.preferences.difficulty_preference);
    setSelectedTechIds(
      data.preferences.selected_technologies.map((t) => t.technology_id)
    );
  }, [data?.preferences]);

  const hasUnsavedPrefs = useMemo(() => {
    if (!data?.preferences) return false;
    const savedIds = data.preferences.selected_technologies.map((t) => t.technology_id);
    const sameIds =
      savedIds.length === selectedTechIds.length &&
      savedIds.every((id) => selectedTechIds.includes(id));
    return (
      learningMode !== data.preferences.learning_mode ||
      dailyMinutes !== data.preferences.daily_minutes ||
      difficultyPref !== data.preferences.difficulty_preference ||
      !sameIds
    );
  }, [data?.preferences, learningMode, dailyMinutes, difficultyPref, selectedTechIds]);

  const handleRegeneratePlan = async () => {
    if (!accessToken) return;
    setGeneratingPlan(true);
    setActionError(null);
    try {
      const [plan, summary] = await Promise.all([
        weeklyMissionsApi.generatePlan(accessToken),
        weeklyMissionsApi.getSummary(accessToken),
      ]);
      setData((prev) => (prev ? { ...prev, plan, summary } : prev));
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Unable to sync weekly plan.');
    } finally {
      setGeneratingPlan(false);
    }
  };

  const handleSkipAssignment = async (assignmentId: string) => {
    if (!accessToken) return;
    setSkippingId(assignmentId);
    setActionError(null);
    try {
      await weeklyMissionsApi.skipAssignment(accessToken, assignmentId);
      const summary = await weeklyMissionsApi.getSummary(accessToken);
      setData((prev) =>
        prev
          ? {
              ...prev,
              summary,
              plan: {
                ...prev.plan,
                assignments: prev.plan.assignments.map((a) =>
                  a.assignment_id === assignmentId ? { ...a, status: 'skipped' } : a
                ),
              },
            }
          : prev
      );
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Unable to skip mission.');
    } finally {
      setSkippingId(null);
    }
  };

  const handleToggleTechnology = (technologyId: string) => {
    setPrefSaveSuccess(null);
    setSelectedTechIds((prev) =>
      prev.includes(technologyId)
        ? prev.filter((id) => id !== technologyId)
        : [...prev, technologyId]
    );
  };

  const handleSavePreferences = async () => {
    if (!accessToken) return;
    setSavingPrefs(true);
    setPrefSaveError(null);
    setPrefSaveSuccess(null);
    try {
      const updated = await weeklyMissionsApi.updatePreferences(accessToken, {
        learning_mode: learningMode,
        daily_minutes: dailyMinutes,
        difficulty_preference: difficultyPref,
        selected_technologies: selectedTechIds.map((technology_id, idx) => ({
          technology_id,
          priority: Math.max(1, 5 - idx),
        })),
      });
      setData((prev) => (prev ? { ...prev, preferences: updated } : prev));
      setPrefSaveSuccess('Learning preferences saved. New weekly plans will reflect these settings.');
    } catch (err) {
      setPrefSaveError(
        err instanceof Error ? err.message : 'Unable to save learning preferences.'
      );
    } finally {
      setSavingPrefs(false);
    }
  };

  const todayMission = useMemo(
    () => (data?.plan ? pickTodayMission(data.plan.assignments) : null),
    [data?.plan]
  );

  const weeklyProject = useMemo(
    () => data?.plan?.assignments.find((a) => a.is_weekly_project) ?? null,
    [data?.plan]
  );

  return (
    <CareerShellLayout
      title="Weekly Missions"
      subtitle="Personalized technical learning journeys combining career skill gaps, curated challenges, and verified skill evidence."
    >
      {loading && <LoadingState message="Loading Weekly Missions workspace..." />}

      {!loading && error && (
        <CareerEmptyState
          variant="error"
          title="Unable to load Weekly Missions"
          description={error}
          onRetry={reload}
        />
      )}

      {actionError && (
        <CareerEmptyState
          variant="error"
          title="Mission action failed"
          description={actionError}
        />
      )}

      {!loading && !error && data && (
        <div className="space-y-6">
          <div
            role="tablist"
            aria-label="Weekly Missions sections"
            className="flex flex-wrap items-center gap-2"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'overview'}
              onClick={() => setActiveTab('overview')}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border transition-colors ${
                activeTab === 'overview'
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white text-slate-700 border-slate-200 hover:border-blue-300'
              }`}
            >
              <Compass size={14} />
              <span>Weekly Plan &amp; Progress</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'pathways'}
              onClick={() => setActiveTab('pathways')}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border transition-colors ${
                activeTab === 'pathways'
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white text-slate-700 border-slate-200 hover:border-blue-300'
              }`}
            >
              <Route size={14} />
              <span>Skill-Gap Pathways</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'tracks'}
              onClick={() => setActiveTab('tracks')}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border transition-colors ${
                activeTab === 'tracks'
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white text-slate-700 border-slate-200 hover:border-blue-300'
              }`}
            >
              <Layers size={14} />
              <span>Tracks &amp; Preferences</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'catalogue'}
              onClick={() => setActiveTab('catalogue')}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border transition-colors ${
                activeTab === 'catalogue'
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white text-slate-700 border-slate-200 hover:border-blue-300'
              }`}
            >
              <BookOpen size={14} />
              <span>Mission Catalogue</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'evidence'}
              onClick={() => setActiveTab('evidence')}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border transition-colors ${
                activeTab === 'evidence'
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white text-slate-700 border-slate-200 hover:border-blue-300'
              }`}
            >
              <ShieldCheck size={14} />
              <span>Skill Evidence</span>
            </button>
          </div>

          {activeTab === 'overview' && (
            <div className="space-y-6">
              <WeeklyPlanHeader
                plan={data.plan}
                summary={data.summary}
                generating={generatingPlan}
                onRegenerate={handleRegeneratePlan}
              />

              <TodayMissionCard assignment={todayMission} />

              <WeeklyProjectCard project={weeklyProject} />

              {data.plan.assignments.length === 0 ? (
                <CareerEmptyState
                  title="No missions in this week's plan"
                  description="Select learning technologies in Tracks & Preferences or click Sync Plan to generate missions."
                />
              ) : (
                <DailyMissionTimeline
                  assignments={data.plan.assignments}
                  skippingId={skippingId}
                  onSkip={handleSkipAssignment}
                />
              )}

              <LearningProgressOverview
                summary={data.summary}
                assignments={data.plan.assignments}
                evidence={data.evidence}
              />
            </div>
          )}

          {activeTab === 'pathways' && (
            <SkillGapPathwaysPanel pathwaysData={data.pathways} />
          )}

          {activeTab === 'tracks' && (
            <div className="space-y-6">
              <LearningTrackExplorer
                categories={data.taxonomy.categories}
                technologies={data.taxonomy.technologies}
                selectedIds={selectedTechIds}
                onToggleTechnology={handleToggleTechnology}
              />

              <LearningPreferenceForm
                learningMode={learningMode}
                dailyMinutes={dailyMinutes}
                difficultyPreference={difficultyPref}
                selectedTechnologyIds={selectedTechIds}
                allTechnologies={data.taxonomy.technologies}
                hasUnsavedChanges={hasUnsavedPrefs}
                saving={savingPrefs}
                saveError={prefSaveError}
                saveSuccess={prefSaveSuccess}
                onChangeMode={(mode) => {
                  setPrefSaveSuccess(null);
                  setLearningMode(mode);
                }}
                onChangeMinutes={(mins) => {
                  setPrefSaveSuccess(null);
                  setDailyMinutes(mins);
                }}
                onChangeDifficulty={(diff) => {
                  setPrefSaveSuccess(null);
                  setDifficultyPref(diff);
                }}
                onRemoveTechnology={handleToggleTechnology}
                onSave={handleSavePreferences}
              />
            </div>
          )}

          {activeTab === 'catalogue' && (
            <MissionCatalogue
              accessToken={accessToken || ''}
              categories={data.taxonomy.categories}
              technologies={data.taxonomy.technologies}
            />
          )}

          {activeTab === 'evidence' && (
            <SkillEvidencePanel evidence={data.evidence} />
          )}
        </div>
      )}
    </CareerShellLayout>
  );
}
