import { useState, useMemo } from 'react';
import { Target, CheckCircle2, AlertTriangle, Info, ChevronRight } from 'lucide-react';
import PageHeader from '../components/common/PageHeader';
import SkillBadge from '../components/common/SkillBadge';
import {
  targetRoles, roleSkillRequirements, allSkills, learningTimeMap,
} from '../data/mockData';
import type { SkillGapResult, SkillGapItem } from '../types';

const priorityColors: Record<string, 'danger' | 'warning' | 'default'> = {
  Critical: 'danger',
  Important: 'warning',
  'Nice to have': 'default',
};

export default function SkillGapAnalyzer() {
  const [userSkills, setUserSkills] = useState<string[]>([]);
  const [targetRole, setTargetRole] = useState('');
  const [skillInput, setSkillInput] = useState('');
  const [result, setResult] = useState<SkillGapResult | null>(null);
  const [showSuggestions, setShowSuggestions] = useState(false);

  const suggestions = useMemo(() => {
    if (!skillInput.trim()) return [];
    return allSkills
      .filter((s) => s.toLowerCase().includes(skillInput.toLowerCase()) && !userSkills.includes(s))
      .slice(0, 8);
  }, [skillInput, userSkills]);

  const addSkill = (skill: string) => {
    if (!userSkills.includes(skill)) {
      setUserSkills((prev) => [...prev, skill]);
    }
    setSkillInput('');
    setShowSuggestions(false);
  };

  const removeSkill = (skill: string) => {
    setUserSkills((prev) => prev.filter((s) => s !== skill));
    setResult(null);
  };

  const handleAnalyze = () => {
    if (!targetRole || userSkills.length === 0) return;
    const requirements = roleSkillRequirements[targetRole] || [];
    const requiredSkillNames = requirements.map((r) => r.skill);
    const matched = userSkills.filter((s) => requiredSkillNames.includes(s));
    const missing: SkillGapItem[] = requirements
      .filter((r) => !userSkills.includes(r.skill))
      .map((r) => ({
        skill: r.skill,
        priority: r.importance,
        demand_percent: r.demand_percent,
        learning_time: learningTimeMap[r.importance],
        resources: [],
      }))
      .sort((a, b) => {
        const order: Record<string, number> = { Critical: 0, Important: 1, 'Nice to have': 2 };
        return order[a.priority] - order[b.priority];
      });
    const matchPct = Math.round((matched.length / requirements.length) * 100);
    setResult({
      target_role: targetRole,
      user_skills: userSkills,
      matched_skills: matched,
      missing_skills: missing,
      match_percentage: matchPct,
    });
  };

  return (
    <div>
      <PageHeader title="Skill Gap Analyzer" description="Identify skill gaps for your target role and get a prioritized learning path" />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Input Panel */}
        <div className="lg:col-span-1">
          <div className="bg-white border border-gray-200 rounded-lg p-5 space-y-5">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1.5">Target Role</label>
              <select
                value={targetRole}
                onChange={(e) => { setTargetRole(e.target.value); setResult(null); }}
                className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-700 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
              >
                <option value="">Select a role...</option>
                {targetRoles.map((role) => (
                  <option key={role} value={role}>{role}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1.5">Your Current Skills</label>
              <div className="relative">
                <input
                  type="text"
                  value={skillInput}
                  onChange={(e) => { setSkillInput(e.target.value); setShowSuggestions(true); }}
                  onFocus={() => setShowSuggestions(true)}
                  onBlur={() => setTimeout(() => setShowSuggestions(false), 200)}
                  placeholder="Type to search skills..."
                  className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                />
                {showSuggestions && suggestions.length > 0 && (
                  <div className="absolute z-10 w-full mt-1 bg-white border border-gray-200 rounded-lg shadow-lg max-h-48 overflow-y-auto">
                    {suggestions.map((s) => (
                      <button key={s} onMouseDown={() => addSkill(s)} className="w-full text-left px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 border-b border-gray-100 last:border-0">
                        {s}
                      </button>
                    ))}
                  </div>
                )}
              </div>
              {userSkills.length > 0 && (
                <div className="flex flex-wrap gap-1.5 mt-3">
                  {userSkills.map((skill) => (
                    <SkillBadge key={skill} skill={skill} variant="success" onRemove={() => removeSkill(skill)} />
                  ))}
                </div>
              )}
            </div>

            <button
              onClick={handleAnalyze}
              disabled={!targetRole || userSkills.length === 0}
              className="w-full px-4 py-2.5 bg-blue-500 text-white text-sm font-medium rounded-lg hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center justify-center gap-2"
            >
              <Target size={16} />
              Analyze Skill Gap
            </button>
          </div>

          {targetRole && (
            <div className="bg-white border border-gray-200 rounded-lg p-5 mt-4">
              <p className="text-xs font-medium text-gray-500 mb-2">Quick add skills for {targetRole}</p>
              <div className="flex flex-wrap gap-1.5">
                {(roleSkillRequirements[targetRole] || [])
                  .filter((r) => !userSkills.includes(r.skill))
                  .slice(0, 6)
                  .map((r) => (
                    <button key={r.skill} onClick={() => addSkill(r.skill)} className="px-2 py-0.5 text-xs bg-gray-100 text-gray-600 rounded-md hover:bg-gray-200 transition-colors">
                      + {r.skill}
                    </button>
                  ))}
              </div>
            </div>
          )}
        </div>

        {/* Results Panel */}
        <div className="lg:col-span-2">
          {!result ? (
            <div className="bg-white border border-gray-200 rounded-lg flex items-center justify-center h-80">
              <div className="text-center text-gray-400">
                <Target size={40} className="mx-auto mb-3 text-gray-300" />
                <p className="text-sm font-medium text-gray-500">No analysis yet</p>
                <p className="text-xs text-gray-400 mt-1">Select a target role, add your skills, and click Analyze</p>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="bg-white border border-gray-200 rounded-lg p-5">
                <div className="flex items-center justify-between mb-4">
                  <div>
                    <h3 className="font-semibold text-gray-900">Skill Match: {result.target_role}</h3>
                    <p className="text-sm text-gray-500 mt-0.5">{result.matched_skills.length} of {result.matched_skills.length + result.missing_skills.length} required skills matched</p>
                  </div>
                  <div className="text-right">
                    <span className={`text-3xl font-bold ${result.match_percentage >= 70 ? 'text-emerald-600' : result.match_percentage >= 40 ? 'text-amber-600' : 'text-red-600'}`}>
                      {result.match_percentage}%
                    </span>
                    <p className="text-xs text-gray-400">match</p>
                  </div>
                </div>
                <div className="w-full bg-gray-100 rounded-full h-2.5 mb-4">
                  <div className={`h-2.5 rounded-full transition-all ${result.match_percentage >= 70 ? 'bg-emerald-500' : result.match_percentage >= 40 ? 'bg-amber-500' : 'bg-red-500'}`} style={{ width: `${result.match_percentage}%` }} />
                </div>
                {result.matched_skills.length > 0 && (
                  <div>
                    <div className="flex items-center gap-1.5 mb-2">
                      <CheckCircle2 size={14} className="text-emerald-500" />
                      <span className="text-xs font-medium text-gray-600">Matched Skills</span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {result.matched_skills.map((s) => (
                        <SkillBadge key={s} skill={s} variant="success" />
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {result.missing_skills.length > 0 && (
                <div className="bg-white border border-gray-200 rounded-lg">
                  <div className="px-5 py-4 border-b border-gray-100 flex items-center gap-2">
                    <AlertTriangle size={16} className="text-amber-500" />
                    <h3 className="text-sm font-semibold text-gray-900">Skills to Develop ({result.missing_skills.length})</h3>
                  </div>
                  <div className="divide-y divide-gray-100">
                    {result.missing_skills.map((item) => (
                      <div key={item.skill} className="px-5 py-3.5 flex items-center justify-between">
                        <div className="flex items-center gap-3">
                          <SkillBadge skill={item.skill} variant={priorityColors[item.priority]} size="md" />
                          <span className={`text-xs font-medium px-1.5 py-0.5 rounded ${item.priority === 'Critical' ? 'bg-red-50 text-red-600' : item.priority === 'Important' ? 'bg-amber-50 text-amber-600' : 'bg-gray-100 text-gray-500'}`}>
                            {item.priority}
                          </span>
                        </div>
                        <div className="flex items-center gap-6 text-sm">
                          <div className="text-right">
                            <p className="text-xs text-gray-500">Demand</p>
                            <p className="font-medium text-gray-700">{item.demand_percent}%</p>
                          </div>
                          <div className="text-right">
                            <p className="text-xs text-gray-500">Est. Time</p>
                            <p className="font-medium text-gray-700">{item.learning_time}</p>
                          </div>
                          <ChevronRight size={14} className="text-gray-300" />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 flex gap-3">
                <Info size={16} className="text-blue-500 flex-shrink-0 mt-0.5" />
                <div className="text-sm text-blue-800">
                  <p className="font-medium">Recommendation</p>
                  <p className="mt-1 text-blue-700">
                    {result.match_percentage >= 70
                      ? 'You have a strong foundation for this role. Focus on the remaining skills to become a top candidate.'
                      : result.match_percentage >= 40
                        ? 'You have a moderate match. Prioritize critical skills first, then work through important skills systematically.'
                        : 'This role requires significant upskilling. Start with the critical skills and consider bootcamps or structured learning paths.'}
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
