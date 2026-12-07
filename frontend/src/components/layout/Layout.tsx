import { Outlet } from 'react-router-dom';
import Sidebar from './Sidebar';
import TopNav from './TopNav';
import BackendStatusScreen from '../common/BackendStatusScreen';
import { useBackendStatus } from '../../context/BackendStatusContext';

export default function Layout() {
  const { status, message, retryAttempt, maxRetries, retryConnection } = useBackendStatus();

  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar />
      <div className="flex flex-col flex-1 min-w-0">
        <TopNav />
        <main className="flex-1 overflow-y-auto bg-gray-50 p-6 lg:p-8">
          {status === 'connected' ? (
            <Outlet />
          ) : (
            <BackendStatusScreen
              status={status}
              message={message}
              retryAttempt={retryAttempt}
              maxRetries={maxRetries}
              onRetry={retryConnection}
            />
          )}
        </main>
      </div>
    </div>
  );
}
