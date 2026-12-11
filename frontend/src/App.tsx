import { Routes, Route, Navigate } from 'react-router-dom';
import Layout from './components/layout/Layout';
import MarketOverview from './pages/MarketOverview';
import JobExplorer from './pages/JobExplorer';
import JobDetails from './pages/JobDetails';
import SkillExplorer from './pages/SkillExplorer';
import SalaryIntelligence from './pages/SalaryIntelligence';
import RemoteIntelligence from './pages/RemoteIntelligence';
import CompanyIntelligence from './pages/CompanyIntelligence';
import DataQuality from './pages/DataQuality';
import AICareerAssistant from './pages/AICareerAssistant';
import SkillGapAnalyzer from './pages/SkillGapAnalyzer';
import LoginPage from './pages/LoginPage';
import RegisterPage from './pages/RegisterPage';
import DashboardPage from './pages/DashboardPage';
import ProfilePage from './pages/ProfilePage';
import ProfileSkillsPage from './pages/ProfileSkillsPage';
import ResumeManagementPage from './pages/ResumeManagementPage';
import SavedJobsPage from './pages/SavedJobsPage';
import ApplicationsPage from './pages/ApplicationsPage';
import SkillMatchPage from './pages/SkillMatchPage';
import SkillMatchJobDetailPage from './pages/SkillMatchJobDetailPage';
import JobAlertsPage from './pages/JobAlertsPage';
import NotificationsPage from './pages/NotificationsPage';
import RecommendationsPage from './pages/RecommendationsPage';
import RecommendationDetailPage from './pages/RecommendationDetailPage';
import ProtectedRoute from './components/auth/ProtectedRoute';
import { AuthProvider } from './context/AuthContext';
import { FiltersProvider } from './context/FiltersContext';
import { BackendStatusProvider } from './context/BackendStatusContext';

export default function App() {
  return (
    <BackendStatusProvider>
      <AuthProvider>
        <FiltersProvider>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/" element={<Navigate to="/market-overview" replace />} />
              <Route path="/market-overview" element={<MarketOverview />} />
              <Route path="/jobs" element={<JobExplorer />} />
              <Route path="/jobs/:jobId" element={<JobDetails />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route element={<ProtectedRoute />}>
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/profile" element={<ProfilePage />} />
                <Route path="/profile/skills" element={<ProfileSkillsPage />} />
                <Route path="/profile/resume" element={<ResumeManagementPage />} />
                <Route path="/saved-jobs" element={<SavedJobsPage />} />
                <Route path="/applications" element={<ApplicationsPage />} />
                <Route path="/skill-match" element={<SkillMatchPage />} />
                <Route path="/skill-match/jobs/:jobId" element={<SkillMatchJobDetailPage />} />
                <Route path="/job-alerts" element={<JobAlertsPage />} />
                <Route path="/notifications" element={<NotificationsPage />} />
                <Route path="/recommendations" element={<RecommendationsPage />} />
                <Route path="/recommendations/jobs/:jobId" element={<RecommendationDetailPage />} />
              </Route>
              <Route path="/skill-explorer" element={<SkillExplorer />} />
              <Route path="/remote-intelligence" element={<RemoteIntelligence />} />
              <Route path="/company-intelligence" element={<CompanyIntelligence />} />
              <Route path="/data-quality" element={<DataQuality />} />
              <Route path="/salary-intelligence" element={<SalaryIntelligence />} />
              <Route path="/ai-career-assistant" element={<AICareerAssistant />} />
              <Route path="/skill-gap-analyzer" element={<SkillGapAnalyzer />} />
            </Route>
          </Routes>
        </FiltersProvider>
      </AuthProvider>
    </BackendStatusProvider>
  );
}
