import React from 'react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import Landing from './pages/Landing'
import Dashboard from './pages/Dashboard'
import AnalyzeFruit from './pages/AnalyzeFruit'
import History from './pages/History'
import About from './pages/About'
import ModulePage from './pages/ModulePage'
import OperationsPage from './pages/OperationsPage'
import Auth from './pages/Auth'
import Contact from './pages/Contact'
import { AuthProvider } from './context/AuthContext'
import { useAuth } from './context/AuthContext'

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false }
  }
  static getDerivedStateFromError() {
    return { hasError: true }
  }
  render() {
    if (this.state.hasError) {
      return <div className="empty-state" style={{ minHeight: '100vh', padding: '2rem' }}>
        <h2>Something went wrong</h2>
        <p>Please reload the page or return to the dashboard.</p>
        <a className="primary-button" href="/dashboard">Return to dashboard</a>
      </div>
    }
    return this.props.children
  }
}

function NotFoundPage() {
  return <div className="empty-state" style={{ minHeight: '100vh', padding: '2rem' }}>
    <h2>Page not found</h2>
    <p>The address you opened does not exist in EcoVision AI.</p>
    <Link className="primary-button" to="/">Back to home</Link>
  </div>
}

function WorkspaceRoute({ children }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <div className="empty-state">Loading account...</div>
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />
  return children
}

export default function App() {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <div className="min-h-screen bg-gray-50">
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/analyze" element={<AnalyzeFruit />} />
            <Route path="/quality" element={<WorkspaceRoute><OperationsPage type="quality" /></WorkspaceRoute>} />
            <Route path="/shelf-life" element={<WorkspaceRoute><OperationsPage type="shelf" /></WorkspaceRoute>} />
            <Route path="/waste-management" element={<WorkspaceRoute><OperationsPage type="waste" /></WorkspaceRoute>} />
            <Route path="/inventory" element={<WorkspaceRoute><OperationsPage type="inventory" /></WorkspaceRoute>} />
            <Route path="/analytics" element={<WorkspaceRoute><OperationsPage type="analytics" /></WorkspaceRoute>} />
            <Route path="/reports" element={<WorkspaceRoute><OperationsPage type="reports" /></WorkspaceRoute>} />
            <Route path="/profile" element={<WorkspaceRoute><ModulePage title="Profile" eyebrow="Workspace settings" type="profile" /></WorkspaceRoute>} />
            <Route path="/history" element={<History />} />
            <Route path="/about" element={<About />} />
            <Route path="/login" element={<Auth />} />
            <Route path="/register" element={<Auth mode="register" />} />
            <Route path="/forgot-password" element={<Auth mode="forgot" />} />
            <Route path="/contact" element={<Contact />} />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </div>
      </AuthProvider>
    </ErrorBoundary>
  )
}
