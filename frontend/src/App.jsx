import React from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './hooks/useAuth'
import ProtectedRoute from './components/ProtectedRoute'
import DashboardLayout from './layouts/DashboardLayout'
import AuthPage from './pages/AuthPage'
import DashboardPage from './pages/DashboardPage'
import DocumentsPage from './pages/DocumentsPage'
import PrivacyAnalysisPage from './pages/PrivacyAnalysisPage'
import ChatPage from './pages/ChatPage'
import PrivacySettingsPage from './pages/PrivacySettingsPage'
import SecurityCenterPage from './pages/SecurityCenterPage'
import EvaluationPage from './pages/EvaluationPage'

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<AuthPage mode="login" />} />
          <Route path="/register" element={<AuthPage mode="register" />} />

          <Route
            path="/"
            element={
              <ProtectedRoute>
                <DashboardLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="documents" element={<DocumentsPage />} />
            <Route path="privacy-analysis" element={<PrivacyAnalysisPage />} />
            <Route path="chat" element={<ChatPage />} />
            <Route path="privacy-settings" element={<PrivacySettingsPage />} />
            <Route path="security" element={<SecurityCenterPage />} />
            <Route path="evaluation" element={<EvaluationPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
