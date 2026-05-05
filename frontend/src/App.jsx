import { Routes, Route, NavLink, useLocation, Navigate } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { useAuth } from './hooks/useAuth'
import Login from './pages/Login'
import ChangePassword from './pages/ChangePassword'
import Dashboard from './pages/Dashboard'
import RegisterStudent from './pages/RegisterStudent'
import Students from './pages/Students'
import AttendanceResult from './pages/AttendanceResult'
import ReviewQueue from './pages/ReviewQueue'
import Sessions from './pages/Sessions'
import MyAttendance from './pages/MyAttendance'

const ADMIN_NAV = [
  { to: '/',           label: 'Dashboard',    icon: '⬡' },
  { to: '/students',   label: 'Students',     icon: '◈' },
  { to: '/register',   label: 'Register',     icon: '⊕' },
  { to: '/sessions',   label: 'Sessions',     icon: '◷' },
  { to: '/review',     label: 'Review Queue', icon: '⚑' },
]

function AdminLayout({ children }) {
  const location = useLocation()
  const { user, logout } = useAuth()
  return (
    <div className="flex h-full min-h-screen">
      <aside className="w-56 shrink-0 flex flex-col border-r border-[var(--border)] bg-[var(--bg-1)]">
        <div className="px-5 py-5 border-b border-[var(--border)]">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[var(--accent)] flex items-center justify-center text-white font-bold text-sm">SAS</div>
            <div>
              <p className="text-xs font-bold text-[var(--text-primary)]">Smart Attendance</p>
              <p className="text-xs text-[var(--text-secondary)]">Admin</p>
            </div>
          </div>
        </div>
        <nav className="flex-1 p-3 space-y-0.5">
          {ADMIN_NAV.map(n => (
            <NavLink key={n.to} to={n.to} end={n.to === '/'}
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              <span className="text-base w-5 text-center opacity-70">{n.icon}</span>
              {n.label}
            </NavLink>
          ))}
        </nav>
        <div className="p-4 border-t border-[var(--border)]">
          <p className="text-[10px] text-[var(--text-secondary)] font-mono mb-2">{user?.username}</p>
          <button onClick={logout} className="btn-ghost text-xs py-1.5 w-full justify-center">Sign Out</button>
        </div>
      </aside>
      <main className="flex-1 overflow-y-auto">
        <AnimatePresence mode="wait">
          <motion.div key={location.pathname}
            initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.2 }} className="h-full">
            {children}
          </motion.div>
        </AnimatePresence>
      </main>
    </div>
  )
}

function ProtectedRoute({ children, requireRole }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="min-h-screen flex items-center justify-center"><div className="w-8 h-8 border-2 border-[var(--accent)] border-t-transparent rounded-full animate-spin" /></div>
  if (!user) return <Navigate to="/login" replace />
  if (user.must_change_password && window.location.pathname !== '/change-password') return <Navigate to="/change-password" replace />
  if (requireRole && user.role !== requireRole) return <Navigate to={user.role === 'admin' ? '/' : '/my-attendance'} replace />
  return children
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/change-password" element={<ProtectedRoute><ChangePassword /></ProtectedRoute>} />

      {/* Student routes */}
      <Route path="/my-attendance" element={
        <ProtectedRoute requireRole="student"><MyAttendance /></ProtectedRoute>
      } />

      {/* Admin routes */}
      <Route path="/" element={
        <ProtectedRoute requireRole="admin"><AdminLayout><Dashboard /></AdminLayout></ProtectedRoute>
      } />
      <Route path="/students" element={
        <ProtectedRoute requireRole="admin"><AdminLayout><Students /></AdminLayout></ProtectedRoute>
      } />
      <Route path="/register" element={
        <ProtectedRoute requireRole="admin"><AdminLayout><RegisterStudent /></AdminLayout></ProtectedRoute>
      } />
      <Route path="/sessions" element={
        <ProtectedRoute requireRole="admin"><AdminLayout><Sessions /></AdminLayout></ProtectedRoute>
      } />
      <Route path="/sessions/:sessionId" element={
        <ProtectedRoute requireRole="admin"><AdminLayout><AttendanceResult /></AdminLayout></ProtectedRoute>
      } />
      <Route path="/review" element={
        <ProtectedRoute requireRole="admin"><AdminLayout><ReviewQueue /></AdminLayout></ProtectedRoute>
      } />

      {/* Fallback */}
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  )
}
