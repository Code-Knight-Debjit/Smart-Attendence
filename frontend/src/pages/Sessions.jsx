import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { listSessions, renameSession } from '../utils/api'

export default function Sessions() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [renamingId, setRenamingId] = useState(null)
  const [renameVal, setRenameVal] = useState('')

  const { data, isLoading } = useQuery({
    queryKey: ['sessions'],
    queryFn: () => listSessions(0, 50).then(r => r.data),
    refetchInterval: 5000,
  })

  const sessions = data?.sessions ?? []

  const startRename = (s) => {
    setRenamingId(s.session_id)
    setRenameVal(s.class_name || '')
  }

  const submitRename = async (id) => {
    if (!renameVal.trim()) return
    try {
      await renameSession(id, renameVal.trim())
      toast.success('Session renamed')
      qc.invalidateQueries(['sessions'])
    } catch {
      toast.error('Rename failed')
    } finally {
      setRenamingId(null)
    }
  }

  const statusColor = { completed: 'text-green-400', processing: 'text-yellow-400', pending: 'text-blue-400', failed: 'text-red-400' }

  return (
    <div className="p-6 space-y-5">
      <div>
        <h1 className="text-xl font-bold">Attendance Sessions</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-0.5">{data?.total ?? 0} total</p>
      </div>

      <div className="card p-0 overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)]">
              {['Date', 'Class Name', 'Type', 'Status', 'Present', 'Absent', 'Review', ''].map(h => (
                <th key={h} className="text-left px-4 py-3 text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wide">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {isLoading ? (
              [...Array(4)].map((_, i) => (
                <tr key={i} className="border-b border-[var(--border)]">
                  {[...Array(8)].map((_, j) => <td key={j} className="px-4 py-3"><div className="h-4 rounded shimmer" /></td>)}
                </tr>
              ))
            ) : sessions.length === 0 ? (
              <tr><td colSpan={8} className="px-4 py-12 text-center text-[var(--text-secondary)]">No sessions yet</td></tr>
            ) : sessions.map(s => (
              <tr key={s.session_id} className="border-b border-[var(--border)] hover:bg-[var(--bg-2)]">
                <td className="px-4 py-3 text-xs text-[var(--text-secondary)]">{new Date(s.date).toLocaleString()}</td>
                <td className="px-4 py-3">
                  {renamingId === s.session_id ? (
                    <div className="flex gap-2">
                      <input className="input py-1 text-xs" value={renameVal}
                        onChange={e => setRenameVal(e.target.value)}
                        onKeyDown={e => e.key === 'Enter' && submitRename(s.session_id)} />
                      <button onClick={() => submitRename(s.session_id)} className="btn-primary py-1 text-xs">Save</button>
                      <button onClick={() => setRenamingId(null)} className="btn-ghost py-1 text-xs">✕</button>
                    </div>
                  ) : (
                    <div className="flex items-center gap-2">
                      <span className="font-medium">{s.class_name || '—'}</span>
                      <button onClick={() => startRename(s)} className="text-xs text-[var(--text-secondary)] hover:text-[var(--accent)]">✎</button>
                    </div>
                  )}
                </td>
                <td className="px-4 py-3"><span className="text-xs font-mono bg-[var(--bg-2)] px-2 py-0.5 rounded">{s.media_type}</span></td>
                <td className={`px-4 py-3 text-xs font-semibold ${statusColor[s.status] || ''}`}>
                  {s.status === 'processing' && <span className="inline-block w-1.5 h-1.5 rounded-full bg-yellow-400 animate-pulse mr-1.5" />}
                  {s.status}
                </td>
                <td className="px-4 py-3 text-green-400 font-medium">{s.present_count ?? '—'}</td>
                <td className="px-4 py-3 text-red-400 font-medium">{s.absent_count ?? '—'}</td>
                <td className="px-4 py-3 text-yellow-400 font-medium">{s.review_count ?? '—'}</td>
                <td className="px-4 py-3">
                  <button onClick={() => navigate(`/sessions/${s.session_id}`)} className="text-xs text-[var(--accent)]">View →</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
