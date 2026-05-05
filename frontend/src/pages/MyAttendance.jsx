import { useQuery } from '@tanstack/react-query'
import { useAuth } from '../hooks/useAuth'
import { myAttendance } from '../utils/api'

export default function MyAttendance() {
  const { user, logout } = useAuth()

  const { data, isLoading } = useQuery({
    queryKey: ['my-attendance'],
    queryFn: () => myAttendance().then(r => r.data),
  })

  const sessions = data?.sessions ?? []

  return (
    <div className="min-h-screen bg-[var(--bg-0)]">
      {/* Header */}
      <header className="border-b border-[var(--border)] bg-[var(--bg-1)] px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-[var(--accent)] flex items-center justify-center text-white font-bold text-sm">
            SAS
          </div>
          <div>
            <p className="text-sm font-semibold text-[var(--text-primary)]">My Attendance</p>
            <p className="text-xs text-[var(--text-secondary)]">{user?.username}</p>
          </div>
        </div>
        <button onClick={logout} className="btn-ghost text-xs py-1.5">Sign Out</button>
      </header>

      <div className="p-6 max-w-2xl mx-auto space-y-5">
        {/* Summary cards */}
        {data && (
          <div className="grid grid-cols-3 gap-4">
            <div className="card text-center">
              <p className="label">Total</p>
              <p className="stat-number">{data.total_sessions}</p>
            </div>
            <div className="card text-center border-green-500/20">
              <p className="label">Present</p>
              <p className="stat-number text-green-400">{data.present}</p>
            </div>
            <div className="card text-center border-[var(--accent)]/20">
              <p className="label">Attendance %</p>
              <p className="stat-number text-[var(--accent)]">{data.attendance_percentage}%</p>
            </div>
          </div>
        )}

        {/* Sessions list */}
        <div className="card p-0 overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border)]">
            <h2 className="font-semibold text-sm">Session History</h2>
          </div>
          {isLoading ? (
            <div className="p-8 text-center text-[var(--text-secondary)]">
              <div className="w-6 h-6 border-2 border-[var(--accent)] border-t-transparent rounded-full animate-spin mx-auto mb-2" />
              Loading…
            </div>
          ) : sessions.length === 0 ? (
            <p className="p-8 text-center text-[var(--text-secondary)]">No sessions recorded yet</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)]">
                  {['Session', 'Date', 'Status'].map(h => (
                    <th key={h} className="text-left px-4 py-3 text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wide">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {sessions.map(s => (
                  <tr key={s.session_id} className="border-b border-[var(--border)]">
                    <td className="px-4 py-3 font-medium">{s.class_name}</td>
                    <td className="px-4 py-3 text-[var(--text-secondary)] text-xs">
                      {new Date(s.date).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-3">
                      {s.status === 'present'
                        ? <span className="badge-present">✓ Present</span>
                        : <span className="badge-absent">✗ Absent</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  )
}
