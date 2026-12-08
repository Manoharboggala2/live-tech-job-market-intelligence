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
import { FiltersProvider } from './context/FiltersContext';
import { BackendStatusProvider } from './context/BackendStatusContext';

export default function App() {
  return (
    <BackendStatusProvider>
      <FiltersProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<Navigate to="/market-overview" replace />} />
            <Route path="/market-overview" element={<MarketOverview />} />
            <Route path="/jobs" element={<JobExplorer />} />
            <Route path="/jobs/:jobId" element={<JobDetails />} />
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
    </BackendStatusProvider>
  );
}
