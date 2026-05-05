import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { changePassword } from '../utils/api'
import { useAuth } from '../hooks/useAuth'

export default function ChangePassword() {
  const navigate = useNavigate()
  const { user, setUser } = useAuth()
  const [form, setForm] = useState({ current_password: '', new_password: '', confirm: '' })
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (form.new_password !== form.confirm) return toast.error('Passwords do not match')
    if (form.new_password.length < 6) return toast.error('Minimum 6 characters')

    setLoading(true)
    try {
      const res = await changePassword({
        current_password: form.current_password,
        new_password: form.new_password,
      })
      // Update token
      localStorage.setItem('token', res.data.access_token)
      setUser(u => ({ ...u, must_change_password: false }))
      toast.success('Password changed successfully!')
      navigate(user?.role === 'admin' ? '/' : '/my-attendance')
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to change password')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--bg-0)] px-4">
      <div className="w-full max-w-sm space-y-5">
        <div className="text-center">
          <div className="text-3xl mb-3">🔑</div>
          <h1 className="text-xl font-bold text-[var(--text-primary)]">Set New Password</h1>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            You must change your password before continuing
          </p>
        </div>

        <form onSubmit={handleSubmit} className="card space-y-4">
          <div>
            <label className="label">Current Password</label>
            <input className="input" type="password" placeholder="Your first-login password"
              value={form.current_password}
              onChange={e => setForm(p => ({ ...p, current_password: e.target.value }))} />
          </div>
          <div>
            <label className="label">New Password</label>
            <input className="input" type="password" placeholder="Min 6 characters"
              value={form.new_password}
              onChange={e => setForm(p => ({ ...p, new_password: e.target.value }))} />
          </div>
          <div>
            <label className="label">Confirm New Password</label>
            <input className="input" type="password" placeholder="Repeat new password"
              value={form.confirm}
              onChange={e => setForm(p => ({ ...p, confirm: e.target.value }))} />
          </div>
          <button type="submit" disabled={loading} className="btn-primary w-full justify-center py-2.5">
            {loading
              ? <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
              : 'Change Password'}
          </button>
        </form>
      </div>
    </div>
  )
}
