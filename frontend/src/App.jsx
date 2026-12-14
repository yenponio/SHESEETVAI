import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";

import Settings from "./pages/Settings";
import Students from "./pages/Students";
import StudentProfile from "./pages/StudentProfile";
import StudentPage from "./pages/StudentPage";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Records from "./pages/Records";
import ConfirmationPage from "./pages/ConfirmationPage";
import ProtectedRoute from "./components/ProtectedRoute";
import GuardRoute from "./components/GuardRoute";
import SchoolRecords from "./pages/SchoolRecords";
import LostIds from "./pages/LostIds";
import AcademicPeriods from "./pages/AcademicPeriods";
import Reports from "./pages/Reports";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/settings" element={<ProtectedRoute><Settings /></ProtectedRoute>} />
        <Route path="/email-notifications" element={<Navigate to="/records" replace />} />
        <Route path="/lost-ids" element={<ProtectedRoute><LostIds /></ProtectedRoute>} />
        <Route path="/academic-periods" element={<ProtectedRoute><AcademicPeriods /></ProtectedRoute>} />
        <Route path="/reports" element={<ProtectedRoute><Reports /></ProtectedRoute>} />
        <Route path="/students" element={<ProtectedRoute><Students /></ProtectedRoute>} />
        <Route path="/students/:studentNumber" element={<ProtectedRoute><StudentProfile /></ProtectedRoute>} />

        {/* Student Scanner */}
        <Route
          path="/"
          element={<StudentPage />}
        />

        {/* Guard: gate review page only */}
        <Route path="/guard" element={<GuardRoute><ConfirmationPage /></GuardRoute>} />

        {/* OSA Login */}
        <Route
          path="/osa"
          element={<Login />}
        />

        {/* OSA Dashboard */}
        <Route
          path="/dashboard"
          element={
            <ProtectedRoute>
              <Dashboard />
            </ProtectedRoute>
          }
        />

        {/* School Records */}
        <Route
          path="/records/:school"
          element={
            <ProtectedRoute>
              <SchoolRecords />
            </ProtectedRoute>
          }
        />

        {/* Records */}
        <Route
          path="/records"
          element={
            <ProtectedRoute>
              <Records />
            </ProtectedRoute>
          }
        />

        {/* Scan History */}
        <Route path="/scan-history" element={<Navigate to="/dashboard" replace />} />

        {/* Confirmation Page */}
        <Route path="/chatbot" element={<Navigate to="/dashboard" replace />} />

      </Routes>
    </BrowserRouter>
  );
}

export default App;