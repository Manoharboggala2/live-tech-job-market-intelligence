import { useCallback, useState } from 'react';
import { BookOpen, ChevronLeft, ChevronRight, Clock, Search, X } from 'lucide-react';
import LoadingState from '../../../../components/common/LoadingState';
import { useCareerFetch } from '../../hooks/useCareerFetch';
import { weeklyMissionsApi } from '../../services/weeklyMissionsApi';
import type {
  LearningCategoryItem,
  LearningTechnologyItem,
  MissionCatalogueItem,
  MissionDetailResponse,
  MissionDifficulty,
  MissionType,
} from '../../types/weeklyMissions';
import CareerEmptyState from '../CareerEmptyState';
import { getDifficultyBadge, getEvaluationModeLabel } from './missionUiUtils';

interface MissionCatalogueProps {
  accessToken: string;
  categories: LearningCategoryItem[];
  technologies: LearningTechnologyItem[];
}

export default function MissionCatalogue({
  accessToken,
  categories,
  technologies,
}: MissionCatalogueProps) {
  const [categorySlug, setCategorySlug] = useState('');
  const [technologySlug, setTechnologySlug] = useState('');
  const [difficulty, setDifficulty] = useState<MissionDifficulty | ''>('');
  const [missionType, setMissionType] = useState<MissionType | ''>('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);

  const [detail, setDetail] = useState<MissionDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const fetcher = useCallback(
    (signal: AbortSignal) =>
      weeklyMissionsApi.listCatalogue(
        accessToken,
        {
          category_slug: categorySlug || undefined,
          technology_slug: technologySlug || undefined,
          difficulty: difficulty || undefined,
          mission_type: missionType || undefined,
          search: search || undefined,
          page,
          page_size: 9,
        },
        signal
      ),
    [accessToken, categorySlug, technologySlug, difficulty, missionType, search, page]
  );

  const { data, loading, error, reload } = useCareerFetch(
    fetcher,
    [accessToken, categorySlug, technologySlug, difficulty, missionType, search, page],
    Boolean(accessToken)
  );

  const openDetail = async (item: MissionCatalogueItem) => {
    setDetailLoading(true);
    setDetailError(null);
    setDetail(null);
    try {
      const res = await weeklyMissionsApi.getCatalogueDetail(accessToken, item.slug);
      setDetail(res);
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : 'Unable to load mission preview.');
    } finally {
      setDetailLoading(false);
    }
  };

  return (
    <section aria-label="Mission catalogue" className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h3 className="text-base font-bold text-slate-900">Mission Catalogue</h3>
          <p className="text-xs text-slate-600">
            Explore all published learning missions independently from your assigned weekly schedule.
          </p>
        </div>
        {data ? (
          <span className="text-xs font-medium text-slate-500">
            {data.total} published missions
          </span>
        ) : null}
      </div>

      <div className="ci-card-3d p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="relative">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search catalogue..."
            aria-label="Search mission catalogue"
            className="w-full pl-8 pr-3 py-2 text-xs bg-white border border-slate-200 rounded-xl"
          />
        </div>

        <select
          aria-label="Filter by category"
          value={categorySlug}
          onChange={(e) => {
            setCategorySlug(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl"
        >
          <option value="">All Categories</option>
          {categories.map((c) => (
            <option key={c.category_id} value={c.slug}>
              {c.name}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by technology"
          value={technologySlug}
          onChange={(e) => {
            setTechnologySlug(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl"
        >
          <option value="">All Technologies</option>
          {technologies.map((t) => (
            <option key={t.technology_id} value={t.slug}>
              {t.name}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by difficulty"
          value={difficulty}
          onChange={(e) => {
            setDifficulty(e.target.value as MissionDifficulty | '');
            setPage(1);
          }}
          className="px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl"
        >
          <option value="">All Difficulties</option>
          <option value="beginner">Beginner</option>
          <option value="intermediate">Intermediate</option>
          <option value="advanced">Advanced</option>
        </select>

        <select
          aria-label="Filter by mission type"
          value={missionType}
          onChange={(e) => {
            setMissionType(e.target.value as MissionType | '');
            setPage(1);
          }}
          className="px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl"
        >
          <option value="">All Mission Types</option>
          <option value="dsa">DSA</option>
          <option value="backend">Backend</option>
          <option value="sql">SQL</option>
          <option value="quiz">Quiz</option>
          <option value="debugging">Debugging</option>
          <option value="ai_ml">AI / ML</option>
          <option value="rag">RAG</option>
          <option value="github_project">Mini-Project</option>
        </select>
      </div>

      {loading && <LoadingState message="Loading mission catalogue..." />}

      {!loading && error && (
        <CareerEmptyState
          variant="error"
          title="Unable to load mission catalogue"
          description={error}
          onRetry={reload}
        />
      )}

      {!loading && !error && data && data.items.length === 0 && (
        <CareerEmptyState
          title="No missions match your filters"
          description="Try clearing one or more filters to browse available learning missions."
        />
      )}

      {!loading && !error && data && data.items.length > 0 && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {data.items.map((item) => (
              <article
                key={item.template_id}
                className="ci-card-3d p-4 flex flex-col justify-between gap-3 bg-white/90"
              >
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <span className="text-[11px] font-semibold text-blue-700 bg-blue-50 px-2 py-0.5 rounded-full">
                      {item.technology_name}
                    </span>
                    <span
                      className={`text-[11px] font-semibold px-2 py-0.5 rounded-full border capitalize ${getDifficultyBadge(
                        item.difficulty
                      )}`}
                    >
                      {item.difficulty}
                    </span>
                  </div>

                  <h4 className="text-sm font-bold text-slate-900">{item.title}</h4>
                  <p className="text-xs text-slate-600 line-clamp-2">{item.description}</p>
                </div>

                <div className="space-y-2.5 pt-2 border-t border-slate-100">
                  <div className="flex items-center justify-between text-[11px] text-slate-500">
                    <span className="inline-flex items-center gap-1">
                      <Clock size={12} />
                      {item.estimated_minutes} min
                    </span>
                    <span>{getEvaluationModeLabel(item.evaluation_mode)}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => openDetail(item)}
                    className="w-full inline-flex items-center justify-center gap-1.5 text-xs font-semibold px-3 py-2 rounded-xl border border-slate-200 text-slate-800 hover:bg-slate-50 transition-colors"
                  >
                    <BookOpen size={13} />
                    <span>Preview Mission</span>
                  </button>
                </div>
              </article>
            ))}
          </div>

          {data.total_pages > 1 ? (
            <div className="flex items-center justify-between pt-2">
              <span className="text-xs text-slate-600">
                Page {data.page} of {data.total_pages}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 text-xs font-semibold px-3 py-1.5 rounded-lg border border-slate-200 bg-white disabled:opacity-50"
                >
                  <ChevronLeft size={14} />
                  <span>Previous</span>
                </button>
                <button
                  type="button"
                  disabled={page >= data.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                  className="inline-flex items-center gap-1 text-xs font-semibold px-3 py-1.5 rounded-lg border border-slate-200 bg-white disabled:opacity-50"
                >
                  <span>Next</span>
                  <ChevronRight size={14} />
                </button>
              </div>
            </div>
          ) : null}
        </>
      )}

      {(detailLoading || detail || detailError) && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Mission preview"
          className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-2xl border border-slate-200 max-w-xl w-full p-5 sm:p-6 space-y-4 max-h-[85vh] overflow-y-auto shadow-xl">
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="text-xs font-semibold text-blue-700">Catalogue Preview</span>
                <h4 className="text-lg font-bold text-slate-900 mt-0.5">
                  {detail?.title ?? 'Mission Details'}
                </h4>
              </div>
              <button
                type="button"
                aria-label="Close preview"
                onClick={() => {
                  setDetail(null);
                  setDetailError(null);
                }}
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
              >
                <X size={16} />
              </button>
            </div>

            {detailLoading && <LoadingState message="Loading mission details..." />}
            {detailError && <p className="text-xs text-rose-700">{detailError}</p>}

            {detail && (
              <div className="space-y-3 text-xs text-slate-700">
                <p className="text-sm text-slate-700">{detail.description}</p>
                <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                  <p className="font-semibold text-slate-900 mb-1">Instructions</p>
                  <p className="whitespace-pre-wrap">{detail.instructions_md}</p>
                </div>
                {detail.learning_objectives.length > 0 && (
                  <div>
                    <p className="font-semibold text-slate-900 mb-1">Objectives</p>
                    <ul className="list-disc pl-4 space-y-0.5">
                      {detail.learning_objectives.map((o, i) => (
                        <li key={i}>{o}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {detail.acceptance_criteria.length > 0 && (
                  <div>
                    <p className="font-semibold text-slate-900 mb-1">Acceptance Criteria</p>
                    <ul className="list-disc pl-4 space-y-0.5">
                      {detail.acceptance_criteria.map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {detail.quiz_questions && detail.quiz_questions.length > 0 && (
                  <div>
                    <p className="font-semibold text-slate-900 mb-1">
                      Quiz Questions ({detail.quiz_questions.length})
                    </p>
                    <ol className="list-decimal pl-4 space-y-1">
                      {detail.quiz_questions.map((q) => (
                        <li key={q.id}>{q.prompt}</li>
                      ))}
                    </ol>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
