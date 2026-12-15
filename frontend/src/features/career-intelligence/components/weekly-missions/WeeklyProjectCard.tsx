import { ArrowRight, Clock, FolderGit2 } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { MissionAssignmentItem } from '../../types/weeklyMissions';
import { getStatusBadge } from './missionUiUtils';

interface WeeklyProjectCardProps {
  project: MissionAssignmentItem | null;
}

export default function WeeklyProjectCard({ project }: WeeklyProjectCardProps) {
  if (!project) return null;

  const statusBadge = getStatusBadge(project.status);

  return (
    <section
      aria-label="Weekly mini project"
      className="wm-project-surface p-5 sm:p-6 space-y-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-cyan-800 bg-cyan-100/80 px-2.5 py-1 rounded-full">
          <FolderGit2 size={13} />
          Weekly Mini-Project
        </span>
        <span className={`text-xs font-semibold px-2.5 py-0.5 rounded-full border ${statusBadge.className}`}>
          {statusBadge.label}
        </span>
      </div>

      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div className="space-y-1.5">
          <h3 className="text-lg font-bold text-slate-900">{project.title}</h3>
          <p className="text-sm text-slate-700">{project.description}</p>
          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 pt-1">
            <span>
              Technology: <strong className="text-slate-900">{project.technology_name}</strong>
            </span>
            <span className="inline-flex items-center gap-1">
              <Clock size={12} />
              Estimated effort: <strong className="text-slate-900">{project.estimated_minutes} min</strong>
            </span>
            <span>
              Scheduled: <strong className="text-slate-900">{project.scheduled_date}</strong>
            </span>
          </div>
        </div>

        <Link
          to={`/career-intelligence/missions/${project.assignment_id}`}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold bg-cyan-700 text-white hover:bg-cyan-800 transition-colors shrink-0"
        >
          <span>Open Project Workspace</span>
          <ArrowRight size={15} />
        </Link>
      </div>
    </section>
  );
}
