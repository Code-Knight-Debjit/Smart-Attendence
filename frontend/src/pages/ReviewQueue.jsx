import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import toast from 'react-hot-toast'
import { getReviewQueue, reviewAction, faceImageUrl, listStudents } from '../utils/api'

const reasonLabel = {
  quality: '⚠ Quality fail',
  low_conf_or_margin: '↔ Low confidence',
  temporal_not_confirmed: '⏱ Video: not confirmed',
}

function ReviewCard({ item, students, onAction }) {
  const [reassigning, setReassigning] = useState(false)
  const [selectedSid, setSelectedSid] = useState('')
  const [loading, setLoading] = useState(null)

  const handle = async (action, sid) => {
    setLoading(action)
    try {
      await onAction(item.review_id, action, sid)
    } finally {
      setLoading(null)
      setReassigning(false)
    }
  }

  return (
    <motion.div
      layout
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.9 }}
      className="card-sm space-y-3"
    >
      {/* Face image */}
      <div className="aspect-square rounded-lg overflow-hidden bg-[var(--bg-3)] flex items-center justify-center">
        <img
          src={faceImageUrl(item.review_id)}
          alt="face crop"
          className="w-full h-full object-cover"
          onError={e => { e.target.style.display = 'none' }}
        />
      </div>

      {/* Suggestion */}
      <div>
        <p className="text-xs text-[var(--text-secondary)]">
          {reasonLabel[item.reason] || item.reason}
        </p>
        {item.suggested_student_name ? (
          <div className="mt-1">
            <p className="text-sm font-semibold text-[var(--text-primary)]">
              {item.suggested_student_name}
            </p>
            <div className="flex items-center gap-2 mt-0.5">
              <div className="conf-bar flex-1">
                <div className="conf-bar-fill"
                  style={{
                    width: `${Math.round(item.confidence * 100)}%`,
                    background: item.confidence >= 0.75 ? '#22c55e' : '#eab308',
                  }} />
              </div>
              <span className="text-xs font-mono text-[var(--text-secondary)]">
                {Math.round(item.confidence * 100)}%
              </span>
            </div>
            {item.second_best_name && (
              <p className="text-xs text-[var(--text-secondary)] mt-1">
                2nd: {item.second_best_name} ({Math.round(item.second_confidence * 100)}%)
              </p>
            )}
          </div>
        ) : (
          <p className="text-sm text-[var(--text-secondary)] mt-1">Unknown face</p>
        )}
      </div>

      {/* Reassign picker */}
      {reassigning && (
        <div className="space-y-2">
          <select
            className="input text-xs"
            value={selectedSid}
            onChange={e => setSelectedSid(e.target.value)}
          >
            <option value="">Select student…</option>
            {students.map(s => (
              <option key={s.student_id} value={s.student_id}>
                {s.roll_number} — {s.name}
              </option>
            ))}
          </select>
          <div className="flex gap-2">
            <button
              onClick={() => handle('reassign', selectedSid)}
              disabled={!selectedSid || loading === 'reassign'}
              className="btn-primary text-xs py-1 flex-1"
            >
              {loading === 'reassign' ? '…' : 'Confirm'}
            </button>
            <button onClick={() => setReassigning(false)} className="btn-ghost text-xs py-1">
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Action buttons */}
      {!reassigning && (
        <div className="grid grid-cols-3 gap-1.5">
          <button
            onClick={() => handle('approve', null)}
            disabled={!item.suggested_student_id || !!loading}
            className="rounded-lg bg-green-500/15 text-green-400 text-xs py-1.5 font-medium hover:bg-green-500/25 disabled:opacity-40 transition-colors"
          >
            {loading === 'approve' ? '…' : '✓ OK'}
          </button>
          <button
            onClick={() => setReassigning(true)}
            disabled={!!loading}
            className="rounded-lg bg-blue-500/15 text-blue-400 text-xs py-1.5 font-medium hover:bg-blue-500/25 disabled:opacity-40 transition-colors"
          >
            ↔ Fix
          </button>
          <button
            onClick={() => handle('reject', null)}
            disabled={!!loading}
            className="rounded-lg bg-red-500/15 text-red-400 text-xs py-1.5 font-medium hover:bg-red-500/25 disabled:opacity-40 transition-colors"
          >
            {loading === 'reject' ? '…' : '✕ Skip'}
          </button>
        </div>
      )}
    </motion.div>
  )
}

export default function ReviewQueue() {
  const [params] = useSearchParams()
  const sessionId = params.get('session') || undefined
  const qc = useQueryClient()

  const { data: queueData, isLoading } = useQuery({
    queryKey: ['review-queue', sessionId],
    queryFn: () => getReviewQueue(sessionId).then(r => r.data),
    refetchInterval: 8000,
  })

  const { data: studentsData } = useQuery({
    queryKey: ['students'],
    queryFn: () => listStudents().then(r => r.data),
  })

  const items = queueData?.items ?? []
  const students = studentsData?.students ?? []

  const handleAction = async (reviewId, action, studentId) => {
    try {
      await reviewAction(reviewId, { action, student_id: studentId })
      const labels = { approve: 'Approved', reject: 'Rejected', reassign: 'Reassigned' }
      toast.success(labels[action] || action)
      qc.invalidateQueries(['review-queue'])
      qc.invalidateQueries(['sessions'])
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Action failed')
    }
  }

  return (
    <div className="p-6 space-y-5">
      <div>
        <h1 className="text-xl font-bold text-[var(--text-primary)]">Review Queue</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-0.5">
          {queueData?.total_pending ?? 0} pending faces need admin review
        </p>
      </div>

      {/* Legend */}
      <div className="flex gap-4 text-xs text-[var(--text-secondary)]">
        <span><span className="text-green-400">✓ OK</span> — approve suggestion</span>
        <span><span className="text-blue-400">↔ Fix</span> — reassign to correct student</span>
        <span><span className="text-red-400">✕ Skip</span> — reject / discard</span>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
          {[...Array(10)].map((_, i) => (
            <div key={i} className="card-sm space-y-3">
              <div className="aspect-square rounded-lg shimmer" />
              <div className="h-4 rounded shimmer w-3/4" />
              <div className="h-3 rounded shimmer w-1/2" />
            </div>
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="card text-center py-16">
          <p className="text-4xl mb-3">✓</p>
          <p className="font-semibold text-[var(--text-primary)]">Review queue empty</p>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            All faces have been reviewed or no ambiguous faces found
          </p>
        </div>
      ) : (
        <AnimatePresence mode="popLayout">
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
            {items.map(item => (
              <ReviewCard
                key={item.review_id}
                item={item}
                students={students}
                onAction={handleAction}
              />
            ))}
          </div>
        </AnimatePresence>
      )}
    </div>
  )
}
