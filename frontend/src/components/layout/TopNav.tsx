import { useLocation } from 'react-router-dom';
import { Bell, CheckCircle2, Loader2, Settings, AlertCircle } from 'lucide-react';
import { useBackendStatus } from '../../context/BackendStatusContext';

const pageTitles: Record<string, string> = {
  '/market-overview': 'Market Overview',
  '/jobs': 'Job Explorer',
  '/skill-explorer': 'Skill Intelligence',
  '/remote-intelligence': 'Location Intelligence',
  '/company-intelligence': 'Company Intelligence',
  '/data-quality': 'Data Quality Dashboard',
  '/salary-intelligence': 'Salary Intelligence',
  '/ai-career-assistant': 'AI Career Assistant',
  '/skill-gap-analyzer': 'Skill Gap Analyzer',
};

export default function TopNav() {
  const location = useLocation();
  const title = location.pathname.startsWith('/jobs/')
    ? 'Job Details'
    : pageTitles[location.pathname] || 'Dashboard';
  const { status } = useBackendStatus();

  return (
    <header className="h-16 bg-white border-b border-gray-200 flex items-center justify-between px-6 lg:px-8 flex-shrink-0">
      <div className="flex items-center gap-4">
        <div className="lg:hidden w-10" /> {/* spacer for mobile menu button */}
        <h2 className="text-lg font-semibold text-gray-900">{title}</h2>
      </div>
      <div className="flex items-center gap-3">
        <span
          className={`hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border ${
            status === 'connected'
              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
              : status === 'error'
                ? 'bg-red-50 text-red-700 border-red-200'
                : 'bg-blue-50 text-blue-700 border-blue-200'
          }`}
        >
          {status === 'connected' ? (
            <>
              <CheckCircle2 size={13} />
              <span>Analytics engine connected.</span>
            </>
          ) : status === 'error' ? (
            <>
              <AlertCircle size={13} />
              <span>Service unavailable</span>
            </>
          ) : (
            <>
              <Loader2 size={13} className="animate-spin" />
              <span>{status === 'waking' ? 'Starting engine...' : 'Connecting...'}</span>
            </>
          )}
        </span>
        <button className="p-2 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100 transition-colors" aria-label="Notifications">
          <Bell size={18} />
        </button>
        <button className="p-2 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100 transition-colors" aria-label="Settings">
          <Settings size={18} />
        </button>
        <div className="w-8 h-8 rounded-full bg-blue-500 flex items-center justify-center text-white text-xs font-medium ml-1">
          JD
        </div>
      </div>
    </header>
  );
}
