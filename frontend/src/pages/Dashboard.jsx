import { useState, useCallback, useEffect } from 'react'
import { useDropzone } from 'react-dropzone'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import toast from 'react-hot-toast'
import { listStudents, getFaissStats, listSessions, uploadMedia } from '../utils/api'

function StatCard({ label, value, sub, color = 'text-[var(--text-primary)]' }) {
  return (
    <div className="card">
      <p className="label">{label}</p>
      <p className={`stat-number ${color}`}>{value}</p>
      {sub && <p className="text-xs text-[var(--text-secondary)] mt-1">{sub}</p>}
    </div>
  )
}

function ProgressRing({ value, max, size = 80, stroke = 7 }) {
  const r = (size - stroke) / 2
  const circ = 2 * Math.PI * r
  const pct = max > 0 ? value / max : 0
  const dash = pct * circ
  return (
    <svg width={size} height={size} style={{ transform: 'rotate(-90deg)' }}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none"
        stroke="var(--bg-3)" strokeWidth={stroke} />
      <circle cx={size / 2} cy={size / 2} r={r} fill="none"
        stroke="var(--accent)" strokeWidth={stroke}
        strokeDasharray={`${dash} ${circ}`}
        strokeLinecap="round"
        style={{ transition: 'stroke-dasharray 0.8s ease' }}
      />
    </svg>
  )
}

export default function Dashboard() {
  const navigate = useNavigate()
  const [uploading, setUploading] = useState(false)
  const [className, setClassName] = useState('')

  const { data: studentsData } = useQuery({
    queryKey: ['students'],
    queryFn: () => listStudents().then(r => r.data),
  })
  const { data: faissData } = useQuery({
    queryKey: ['faiss-stats'],
    queryFn: () => getFaissStats().then(r => r.data),
  })
  const { data: sessionsData } = useQuery({
    queryKey: ['sessions'],
    queryFn: () => listSessions(0, 5).then(r => r.data),
    refetchInterval: 5000,
  })

  const onDrop = useCallback(async (accepted) => {
    if (!accepted.length) return
    const file = accepted[0]
    const fd = new FormData()
    fd.append('media', file)
    if (className) fd.append('class_name', className)

    setUploading(true)
    try {
      const res = await uploadMedia(fd)
      const { session_id } = res.data
      toast.success(`Processing started — session ${session_id.slice(0, 8)}…`)
      navigate(`/sessions/${session_id}`)
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Upload failed')
    } finally {
      setUploading(false)
    }
  }, [className, navigate])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'image/*': ['.jpg', '.jpeg', '.png', '.webp'],
      'video/*': ['.mp4', '.avi', '.mov', '.mkv'],
    },
    maxFiles: 1,
    disabled: uploading,
  })

  const totalStudents = studentsData?.total ?? 0
  const totalEmbeddings = faissData?.total_embeddings ?? 0
  const recentSessions = sessionsData?.sessions ?? []

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-xl font-bold text-[var(--text-primary)]">Dashboard</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-0.5">
          ArcFace + FAISS attendance — class size 50
        </p>
      </div>

      {/* Stats row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Registered Students" value={totalStudents} sub={`of 50 max`} />
        <StatCard label="FAISS Embeddings" value={totalEmbeddings}
          sub="stored vectors" color="text-[var(--accent)]" />
        <StatCard label="Total Sessions" value={sessionsData?.total ?? 0} sub="all time" />
        <StatCard label="Pending Reviews"
          value={recentSessions.reduce((a, s) => a + (s.review_count || 0), 0)}
          sub="across sessions" color="text-yellow-400" />
      </div>

      {/* Upload panel */}
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="card space-y-4">
          <h2 className="font-semibold text-[var(--text-primary)]">Process Attendance</h2>

          <div>
            <label className="label">Class Name (optional)</label>
            <input
              className="input"
              placeholder="e.g. CS101 Morning"
              value={className}
              onChange={e => setClassName(e.target.value)}
            />
          </div>

          <div
            {...getRootProps()}
            className={`
              relative border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-all
              ${isDragActive
                ? 'border-[var(--accent)] bg-[var(--accent)]/5'
                : 'border-[var(--border)] hover:border-[var(--accent)]/50 hover:bg-[var(--bg-2)]'}
              ${uploading ? 'opacity-50 cursor-wait' : ''}
            `}
          >
            <input {...getInputProps()} />
            {uploading ? (
              <div className="space-y-2">
                <div className="w-10 h-10 border-2 border-[var(--accent)] border-t-transparent rounded-full animate-spin mx-auto" />
                <p className="text-sm text-[var(--text-secondary)]">Uploading…</p>
              </div>
            ) : isDragActive ? (
              <p className="text-[var(--accent)] font-medium">Drop to upload</p>
            ) : (
              <div className="space-y-2">
                <div className="text-3xl">📸</div>
                <p className="text-sm font-medium text-[var(--text-primary)]">
                  Drop image or video here
                </p>
                <p className="text-xs text-[var(--text-secondary)]">
                  JPG, PNG, MP4, AVI, MOV · max 1 file
                </p>
              </div>
            )}
          </div>
        </div>

        {/* Recent sessions */}
        <div className="card space-y-3">
          <h2 className="font-semibold text-[var(--text-primary)]">Recent Sessions</h2>
          {recentSessions.length === 0 ? (
            <p className="text-sm text-[var(--text-secondary)] py-4 text-center">No sessions yet</p>
          ) : (
            <div className="space-y-2">
              {recentSessions.map(s => (
                <button
                  key={s.session_id}
                  onClick={() => navigate(`/sessions/${s.session_id}`)}
                  className="w-full flex items-center justify-between rounded-lg border border-[var(--border)] px-3 py-2.5 hover:border-[var(--accent)]/50 hover:bg-[var(--bg-2)] transition-all text-left"
                >
                  <div>
                    <p className="text-sm font-medium text-[var(--text-primary)]">
                      {s.class_name || 'Untitled Session'}
                    </p>
                    <p className="text-xs text-[var(--text-secondary)]">
                      {new Date(s.date).toLocaleDateString()} · {s.media_type}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {s.status === 'processing' && (
                      <span className="w-2 h-2 rounded-full bg-yellow-400 animate-pulse" />
                    )}
                    <span className={`text-xs font-medium ${
                      s.status === 'completed' ? 'text-green-400'
                      : s.status === 'failed' ? 'text-red-400'
                      : 'text-yellow-400'
                    }`}>{s.status}</span>
                    {s.status === 'completed' && (
                      <span className="text-xs text-[var(--text-secondary)]">
                        {s.present_count}/{s.total_students} present
                      </span>
                    )}
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* FAISS index ring */}
      {totalStudents > 0 && (
        <div className="card flex items-center gap-6">
          <ProgressRing value={totalStudents} max={50} />
          <div>
            <p className="text-sm font-semibold text-[var(--text-primary)]">
              FAISS index coverage
            </p>
            <p className="text-xs text-[var(--text-secondary)] mt-0.5">
              {totalStudents} / 50 students · {totalEmbeddings} embedding vectors
            </p>
            <p className="text-xs text-[var(--text-secondary)]">
              Avg {totalStudents > 0 ? (totalEmbeddings / totalStudents).toFixed(1) : 0} embeddings/student
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
