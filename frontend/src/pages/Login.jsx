import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { login } from '../utils/api'
import { useAuth } from '../hooks/useAuth'

export default function Login() {
  const navigate = useNavigate()
  const { loginUser } = useAuth()
  const [form, setForm] = useState({ username: '', password: '' })
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!form.username || !form.password) return toast.error('Enter username and password')
    setLoading(true)
    try {
      const res = await login(form)
      const data = res.data
      loginUser(data.access_token, data)

      if (data.must_change_password) {
        toast('Please set a new password', { icon: '🔑' })
        navigate('/change-password')
      } else if (data.role === 'admin') {
        navigate('/')
      } else {
        navigate('/my-attendance')
      }
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Login failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--bg-0)] px-4">
      <div className="w-full max-w-sm space-y-6">
        {/* Logo */}
        <div className="text-center">
          <div className="w-14 h-14 rounded-2xl bg-[var(--accent)] flex items-center justify-center text-white font-bold text-xl mx-auto mb-4">
            SAS
          </div>
          <h1 className="text-2xl font-bold text-[var(--text-primary)]">Smart Attendance</h1>
          <p className="text-sm text-[var(--text-secondary)] mt-1">Sign in to your account</p>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="card space-y-4">
          <div>
            <label className="label">Username / Roll Number</label>
            <input
              className="input"
              placeholder="admin or CS20234"
              value={form.username}
              onChange={e => setForm(p => ({ ...p, username: e.target.value }))}
              autoComplete="username"
            />
          </div>
          <div>
            <label className="label">Password</label>
            <input
              className="input"
              type="password"
              placeholder="••••••••"
              value={form.password}
              onChange={e => setForm(p => ({ ...p, password: e.target.value }))}
              autoComplete="current-password"
            />
          </div>
          <button type="submit" disabled={loading} className="btn-primary w-full justify-center py-2.5">
            {loading
              ? <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
              : 'Sign In'}
          </button>
        </form>

        <p className="text-xs text-center text-[var(--text-secondary)]">
          Students: username = Roll Number · first password = first 3 letters of name + last 5 of roll
        </p>
      </div>
    </div>
  )
}
