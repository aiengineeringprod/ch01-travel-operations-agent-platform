import { Navigate, Route, Routes } from 'react-router';
import { Layout } from './components/Layout';
import { RequireAuth } from './components/RequireAuth';
import { LoginPage } from './pages/LoginPage';
import { DashboardPage } from './pages/DashboardPage';
import { RequestsPage } from './pages/RequestsPage';
import { TripDetailPage } from './pages/TripDetailPage';
import { ApprovalsPage } from './pages/ApprovalsPage';
import { OperationsPage } from './pages/OperationsPage';
import { DisruptionsPage } from './pages/DisruptionsPage';
import { AuditPage } from './pages/AuditPage';
import { IngestionPage } from './pages/IngestionPage';
import { GlossaryPage } from './pages/kb/GlossaryPage';
import { AboutPage } from './pages/kb/AboutPage';
import { ToolsPage } from './pages/kb/ToolsPage';
import { CodePage } from './pages/kb/CodePage';
import { ApiReferencePage } from './pages/kb/ApiReferencePage';
import { QuizPage } from './pages/kb/QuizPage';

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<Layout />}>
        <Route
          index
          element={
            <RequireAuth>
              <DashboardPage />
            </RequireAuth>
          }
        />
        <Route path="requests" element={<RequireAuth><RequestsPage /></RequireAuth>} />
        <Route path="trips/:id" element={<RequireAuth><TripDetailPage /></RequireAuth>} />
        <Route path="approvals" element={<RequireAuth><ApprovalsPage /></RequireAuth>} />
        <Route path="operations" element={<RequireAuth><OperationsPage /></RequireAuth>} />
        <Route path="disruptions" element={<RequireAuth><DisruptionsPage /></RequireAuth>} />
        <Route path="audit" element={<RequireAuth><AuditPage /></RequireAuth>} />
        <Route path="ingestion" element={<RequireAuth><IngestionPage /></RequireAuth>} />
        <Route path="kb">
          <Route index element={<Navigate to="/kb/glossary" replace />} />
          <Route path="glossary" element={<GlossaryPage />} />
          <Route path="about" element={<AboutPage />} />
          <Route path="tools" element={<ToolsPage />} />
          <Route path="code" element={<CodePage />} />
          <Route path="api" element={<ApiReferencePage />} />
          <Route path="quiz" element={<QuizPage />} />
        </Route>
        <Route path="*" element={<p className="banner">Page not found.</p>} />
      </Route>
    </Routes>
  );
}
