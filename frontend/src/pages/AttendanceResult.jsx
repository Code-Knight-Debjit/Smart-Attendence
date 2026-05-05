import { useParams, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import { getSession, exportCSV } from '../utils/api'
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer } from 'recharts'

function ConfBar({ value }) {
  const pct = Math.round(value * 100)
  const color = value >= 0.75 ? '#22c55e' : value >= 0.5 ? '#eab308' : '#ef4444'
  return (
    <div className="flex items-center gap-2">
      <div className="conf-bar flex-1">
        <div className="conf-bar-fill" style={{ width: `${pct}%`, background: color }} />
      </div>
      <span className="text-xs font-mono w-10 text-right text-[var(--text-secondary)]">
        {pct > 0 ? `${pct}%` : '—'}
      </span>
    </div>
  )
}

const COLORS = { present: '#22c55e', absent: '#ef4444', review: '#eab308' }

export default function AttendanceResult() {
  const { sessionId } = useParams()
  const navigate = useNavigate()

  const { data: session, isLoading } = useQuery({
    queryKey: ['session', sessionId],
    queryFn: () => getSession(sessionId).then(r => r.data),
    refetchInterval: (data) => {
      if (!data) return 2000
      if (data.status === 'completed' || data.status === 'failed') return false
      return 2000
    },
  })

  if (isLoading) {
    return (
      <div className="p-6 flex items-center justify-center h-64">
        <div className="w-8 h-8 border-2 border-[var(--accent)] border-t-transparent rounded-full animate-spin" />
      </div>
    )
  }

  if (!session) {
    return <div className="p-6 text-[var(--text-secondary)]">Session not found</div>
  }

  const records = session.records ?? []
  const present = records.filter(r => r.status === 'present')
  const absent = records.filter(r => r.status === 'absent')

  const pieData = [
    { name: 'Present', value: session.present_count || 0 },
    { name: 'Absent', value: session.absent_count || 0 },
    { name: 'Review', value: session.review_count || 0 },
  ].filter(d => d.value > 0)

  const isProcessing = session.status === 'processing' || session.status === 'pending'

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <button onClick={() => navigate('/sessions')}
            className="text-xs text-[var(--text-secondary)] hover:text-[var(--accent)] mb-2 flex items-center gap-1">
            ← Back to Sessions
          </button>
          <h1 className="text-xl font-bold">{session.class_name || 'Attendance Session'}</h1>
          <p className="text-sm text-[var(--text-secondary)] mt-0.5">
            {new Date(session.date).toLocaleString()} · {session.media_type}
          </p>
        </div>
        {session.status === 'completed' && (
          <div className="flex gap-2">
            <a href={exportCSV(sessionId)} download className="btn-ghost">
              ↓ Export CSV
            </a>
            <button onClick={() => navigate(`/review?session=${sessionId}`)} className="btn-ghost">
              Review Queue ({session.review_count})
            </button>
          </div>
        )}
      </div>

      {/* Processing state */}
      {isProcessing && (
        <div className="card space-y-3">
          <div className="flex items-center gap-3">
            <div className="w-5 h-5 border-2 border-[var(--accent)] border-t-transparent rounded-full animate-spin shrink-0" />
            <p className="font-medium text-sm">Processing {session.media_type}…</p>
          </div>
          <div className="h-2 rounded-full bg-[var(--bg-3)] overflow-hidden">
            <motion.div
              className="h-full rounded-full bg-[var(--accent)]"
              style={{ width: `${session.processing_progress}%` }}
              transition={{ duration: 0.5 }}
            />
          </div>
          <p className="text-xs text-[var(--text-secondary)]">
            {Math.round(session.processing_progress)}% complete
          </p>
        </div>
      )}

      {/* Failed */}
      {session.status === 'failed' && (
        <div className="card border-red-500/30 bg-red-500/5">
          <p className="text-sm text-red-400 font-medium">Processing failed</p>
          <p className="text-xs text-[var(--text-secondary)] mt-1">{session.error_message}</p>
        </div>
      )}

      {/* Stats + chart */}
      {session.status === 'completed' && (
        <>
          <div className="grid grid-cols-3 gap-4">
            <div className="card border-green-500/20">
              <p className="label">Present</p>
              <p className="stat-number text-green-400">{session.present_count}</p>
              <p className="text-xs text-[var(--text-secondary)]">
                of {session.total_students} students
              </p>
            </div>
            <div className="card border-red-500/20">
              <p className="label">Absent</p>
              <p className="stat-number text-red-400">{session.absent_count}</p>
            </div>
            <div className="card border-yellow-500/20">
              <p className="label">In Review</p>
              <p className="stat-number text-yellow-400">{session.review_count}</p>
            </div>
          </div>

          {/* Chart + present list */}
          <div className="grid lg:grid-cols-2 gap-6">
            {/* Pie */}
            <div className="card">
              <h2 className="font-semibold mb-3 text-sm">Attendance Overview</h2>
              <ResponsiveContainer width="100%" height={200}>
                <PieChart>
                  <Pie data={pieData} cx="50%" cy="50%" innerRadius={55} outerRadius={80}
                    dataKey="value" paddingAngle={3}>
                    {pieData.map((entry) => (
                      <Cell key={entry.name} fill={COLORS[entry.name.toLowerCase()]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ background: '#191d38', border: '1px solid #252a4a', borderRadius: 8 }}
                    labelStyle={{ color: '#e8ecff' }}
                  />
                </PieChart>
              </ResponsiveContainer>
              <div className="flex gap-4 justify-center mt-2">
                {pieData.map(d => (
                  <div key={d.name} className="flex items-center gap-1.5 text-xs">
                    <span className="w-2.5 h-2.5 rounded-full"
                      style={{ background: COLORS[d.name.toLowerCase()] }} />
                    <span className="text-[var(--text-secondary)]">{d.name}: {d.value}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Present students */}
            <div className="card">
              <h2 className="font-semibold mb-3 text-sm text-green-400">
                ✓ Present ({present.length})
              </h2>
              <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                {present.sort((a, b) => b.confidence - a.confidence).map(r => (
                  <div key={r.student_id} className="space-y-1">
                    <div className="flex justify-between items-center">
                      <div>
                        <span className="text-sm font-medium">{r.student_name}</span>
                        <span className="text-xs text-[var(--text-secondary)] ml-2">
                          {r.roll_number}
                        </span>
                      </div>
                    </div>
                    <ConfBar value={r.confidence} />
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Absent list */}
          {absent.length > 0 && (
            <div className="card">
              <h2 className="font-semibold mb-3 text-sm text-red-400">
                ✗ Absent ({absent.length})
              </h2>
              <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2">
                {absent.map(r => (
                  <div key={r.student_id}
                    className="flex items-center gap-2 rounded-lg bg-[var(--bg-2)] px-3 py-2">
                    <span className="w-1.5 h-1.5 rounded-full bg-red-400 shrink-0" />
                    <span className="text-sm text-[var(--text-secondary)]">{r.student_name}</span>
                    <span className="text-xs text-[var(--text-secondary)] font-mono ml-auto">
                      {r.roll_number}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
