import { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Bell, CheckCircle2, Loader2, LogOut, Settings, AlertCircle } from 'lucide-react';
import { useOptionalAuth } from '../../context/AuthContext';
import { useBackendStatus } from '../../context/BackendStatusContext';
import { getUnreadNotificationCount } from '../../services/jobAlertsApi';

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
  '/login': 'Sign In',
  '/register': 'Create Account',
  '/dashboard': 'My Dashboard',
  '/profile': 'My Profile',
  '/profile/skills': 'Manage Skills',
  '/profile/resume': 'Resume & Skill Review',
  '/saved-jobs': 'Saved Jobs',
  '/applications': 'Application Tracker',
  '/skill-match': 'Skill Match & Gap Intelligence',
  '/job-alerts': 'Job Alerts',
  '/notifications': 'Notifications',
  '/recommendations': 'Recommended Jobs',
  '/career-intelligence': 'Career Intelligence',
  '/career-intelligence/readiness': 'Career Readiness',
  '/career-intelligence/missions': 'Weekly Missions',
  '/career-intelligence/skill-demand': 'Skill Demand Radar',
  '/career-intelligence/progress': 'Career Progress',
  '/career-intelligence/reports': 'Weekly Career Reports',
};

export default function TopNav() {
  const location = useLocation();
  const title = location.pathname.startsWith('/jobs/')
    ? 'Job Details'
    : pageTitles[location.pathname] || 'Dashboard';
  const { status } = useBackendStatus();
  const auth = useOptionalAuth();
  const user = auth?.user ?? null;
  const isAuthenticated = auth?.isAuthenticated ?? false;
  const accessToken = auth?.accessToken ?? null;
  const logout = auth?.logout;
  const [unreadCount, setUnreadCount] = useState(0);

  useEffect(() => {
    if (!isAuthenticated || !accessToken) {
      setUnreadCount(0);
      return;
    }
    let active = true;
    getUnreadNotificationCount(accessToken)
      .then((res) => {
        if (active) setUnreadCount(res.unread_count);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [isAuthenticated, accessToken, location.pathname]);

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
        <Link
          to={isAuthenticated ? '/notifications' : '/login'}
          className="relative p-2 text-gray-500 hover:text-gray-700 rounded-lg hover:bg-gray-100 transition-colors"
          aria-label="Notifications"
        >
          <Bell size={18} />
          {isAuthenticated && unreadCount > 0 && (
            <span
              data-testid="unread-notification-badge"
              className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-red-600 text-white text-[10px] font-bold flex items-center justify-center"
            >
              {unreadCount > 99 ? '99+' : unreadCount}
            </span>
          )}
        </Link>
        <button className="p-2 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100 transition-colors" aria-label="Settings">
          <Settings size={18} />
        </button>
        {isAuthenticated && user ? (
          <div className="flex items-center gap-2 ml-1">
            <Link
              to="/dashboard"
              className="hidden md:inline text-xs font-medium text-gray-700 hover:text-blue-600 max-w-[160px] truncate"
            >
              {user.full_name || user.email}
            </Link>
            <button
              type="button"
              onClick={() => void logout?.()}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-gray-200 text-gray-700 hover:bg-gray-100 transition-colors"
              aria-label="Sign out"
            >
              <LogOut size={14} />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        ) : (
          <Link
            to="/login"
            className="ml-1 px-3 py-1.5 rounded-lg text-xs font-medium bg-blue-600 text-white hover:bg-blue-700 transition-colors whitespace-nowrap"
          >
            Sign in
          </Link>
        )}
      </div>
    </header>
  );
}
