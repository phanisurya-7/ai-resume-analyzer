import { Navigate, Route, Routes } from 'react-router-dom'
import { MainLayout } from './components/layout/MainLayout'
import { AnalyzePage } from './pages/AnalyzePage'
import { DashboardPage } from './pages/DashboardPage'
import { HistoryPage } from './pages/HistoryPage'
import { LandingPage } from './pages/LandingPage'
import { ResumesPage } from './pages/ResumesPage'
import { ResumeVersionsPage } from './pages/ResumeVersionsPage'
import { SettingsPage } from './pages/SettingsPage'
import { TailoredResumePreviewPage } from './pages/TailoredResumePreviewPage'

export function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />

      <Route element={<MainLayout />}>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/analyze" element={<AnalyzePage />} />
        <Route path="/resumes" element={<ResumesPage />} />
        <Route
          path="/resumes/:resumeId/preview"
          element={<TailoredResumePreviewPage />}
        />
        <Route
          path="/resumes/:resumeId/versions"
          element={<ResumeVersionsPage />}
        />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default App
