import { Route, Routes } from 'react-router-dom';
import OverviewPage from './pages/OverviewPage.jsx';
import StudentsPage from './pages/StudentsPage.jsx';
import StudentDetailPage from './pages/StudentDetailPage.jsx';
import CompaniesPage from './pages/CompaniesPage.jsx';
import AdminPage from './pages/AdminPage.jsx';
import NotFound from './pages/NotFound.jsx';

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<OverviewPage />} />
      <Route path="/students" element={<StudentsPage />} />
      <Route path="/student/:key" element={<StudentDetailPage />} />
      <Route path="/companies" element={<CompaniesPage />} />
      <Route path="/admin" element={<AdminPage />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
