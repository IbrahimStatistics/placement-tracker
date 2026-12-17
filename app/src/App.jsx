import { Route, Routes } from 'react-router-dom';
import PlaceholderHomePage from './pages/PlaceholderHomePage.jsx';
import AdminPage from './pages/AdminPage.jsx';

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<PlaceholderHomePage />} />
      <Route path="/admin" element={<AdminPage />} />
    </Routes>
  );
}
