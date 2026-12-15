import { useMemo, useState } from 'react';
import { Check, Search, Sparkles } from 'lucide-react';
import type {
  LearningCategoryItem,
  LearningTechnologyItem,
} from '../../types/weeklyMissions';

interface LearningTrackExplorerProps {
  categories: LearningCategoryItem[];
  technologies: LearningTechnologyItem[];
  selectedIds: string[];
  onToggleTechnology: (technologyId: string) => void;
}

export default function LearningTrackExplorer({
  categories,
  technologies,
  selectedIds,
  onToggleTechnology,
}: LearningTrackExplorerProps) {
  const [activeCategory, setActiveCategory] = useState<string>('all');
  const [search, setSearch] = useState('');

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);

  const techCountByCategory = useMemo(() => {
    const map = new Map<string, number>();
    for (const t of technologies) {
      map.set(t.category_slug, (map.get(t.category_slug) ?? 0) + 1);
    }
    return map;
  }, [technologies]);

  const filteredTechs = useMemo(() => {
    const q = search.trim().toLowerCase();
    return technologies.filter((t) => {
      if (activeCategory !== 'all' && t.category_slug !== activeCategory) {
        return false;
      }
      if (q) {
        return (
          t.name.toLowerCase().includes(q) ||
          t.category_name.toLowerCase().includes(q) ||
          (t.description || '').toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [technologies, activeCategory, search]);

  return (
    <section aria-label="Learning track explorer" className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h3 className="text-base font-bold text-slate-900">Learning Track Explorer</h3>
          <p className="text-xs text-slate-600">
            Browse all {categories.length} engineering categories and select technologies for your custom or blended weekly plan.
          </p>
        </div>

        <div className="relative w-full sm:w-64">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search technologies..."
            aria-label="Search learning technologies"
            className="w-full pl-8 pr-3 py-2 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Technology categories">
        <button
          type="button"
          onClick={() => setActiveCategory('all')}
          className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
            activeCategory === 'all'
              ? 'bg-slate-900 text-white border-slate-900'
              : 'bg-white text-slate-700 border-slate-200 hover:border-blue-300'
          }`}
        >
          All Categories ({categories.length})
        </button>
        {categories.map((cat) => {
          const count = techCountByCategory.get(cat.slug) ?? 0;
          const isUpcoming = count === 0;
          return (
            <button
              key={cat.category_id}
              type="button"
              onClick={() => setActiveCategory(cat.slug)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors inline-flex items-center gap-1.5 ${
                activeCategory === cat.slug
                  ? 'bg-slate-900 text-white border-slate-900'
                  : 'bg-white text-slate-700 border-slate-200 hover:border-blue-300'
              }`}
            >
              <span>{cat.name}</span>
              {isUpcoming ? (
                <span className="text-[10px] px-1.5 py-0.2 rounded bg-slate-100 text-slate-500">
                  Upcoming
                </span>
              ) : (
                <span className="text-[10px] opacity-75">({count})</span>
              )}
            </button>
          );
        })}
      </div>

      {filteredTechs.length === 0 ? (
        <div className="ci-card-3d p-6 text-center space-y-1">
          <Sparkles size={18} className="mx-auto text-slate-400" />
          <p className="text-sm font-semibold text-slate-800">
            {activeCategory !== 'all' && (techCountByCategory.get(activeCategory) ?? 0) === 0
              ? 'Upcoming Learning Track'
              : 'No matching technologies'}
          </p>
          <p className="text-xs text-slate-600">
            {activeCategory !== 'all' && (techCountByCategory.get(activeCategory) ?? 0) === 0
              ? 'Curated missions for this category are planned for a future content release.'
              : 'Try clearing your search filter or choosing another category.'}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {filteredTechs.map((tech) => {
            const isSelected = selectedSet.has(tech.technology_id);
            return (
              <button
                key={tech.technology_id}
                type="button"
                onClick={() => onToggleTechnology(tech.technology_id)}
                aria-pressed={isSelected}
                className={`text-left p-4 rounded-xl border transition-all flex items-start justify-between gap-3 ${
                  isSelected
                    ? 'bg-blue-50/90 border-blue-400 shadow-sm'
                    : 'bg-white/90 border-slate-200 hover:border-blue-300'
                }`}
              >
                <div className="space-y-1">
                  <span className="text-[11px] font-medium text-slate-500">
                    {tech.category_name}
                  </span>
                  <h4 className="text-sm font-bold text-slate-900">{tech.name}</h4>
                  {tech.description ? (
                    <p className="text-xs text-slate-600 line-clamp-2">{tech.description}</p>
                  ) : null}
                </div>
                <span
                  className={`w-6 h-6 rounded-full flex items-center justify-center shrink-0 border ${
                    isSelected
                      ? 'bg-blue-600 border-blue-600 text-white'
                      : 'bg-white border-slate-300 text-transparent'
                  }`}
                >
                  <Check size={13} />
                </span>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
