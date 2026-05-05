import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { listStudents, deleteStudent } from '../utils/api'

export default function Students() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [search, setSearch] = useState('')
  const [deleting, setDeleting] = useState(null)

  const { data, isLoading } = useQuery({
    queryKey: ['students'],
    queryFn: () => listStudents().then(r => r.data),
  })

  const students = (data?.students ?? []).filter(s =>
    s.name.toLowerCase().includes(search.toLowerCase()) ||
    s.roll_number.toLowerCase().includes(search.toLowerCase())
  )

  const handleDelete = async (student) => {
    if (!window.confirm(`Remove ${student.name}? This also removes their embeddings from FAISS.`)) return
    setDeleting(student.student_id)
    try {
      await deleteStudent(student.student_id)
      toast.success(`${student.name} removed`)
      qc.invalidateQueries(['students'])
      qc.invalidateQueries(['faiss-stats'])
    } catch {
      toast.error('Delete failed')
    } finally {
      setDeleting(null)
    }
  }

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[var(--text-primary)]">Students</h1>
          <p className="text-sm text-[var(--text-secondary)] mt-0.5">
            {data?.total ?? 0} registered
          </p>
        </div>
        <button onClick={() => navigate('/register')} className="btn-primary">
          + Register Student
        </button>
      </div>

      {/* Search */}
      <input
        className="input max-w-xs"
        placeholder="Search by name or roll…"
        value={search}
        onChange={e => setSearch(e.target.value)}
      />

      {/* Table */}
      <div className="card p-0 overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)]">
              {['Roll No', 'Name', 'Email', 'Embeddings', 'Registered', ''].map(h => (
                <th key={h} className="text-left px-4 py-3 text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wide">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {isLoading ? (
              [...Array(5)].map((_, i) => (
                <tr key={i} className="border-b border-[var(--border)]">
                  {[...Array(6)].map((_, j) => (
                    <td key={j} className="px-4 py-3">
                      <div className="h-4 rounded shimmer" style={{ width: `${60 + (j * 10) % 30}%` }} />
                    </td>
                  ))}
                </tr>
              ))
            ) : students.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-12 text-center text-[var(--text-secondary)]">
                  {search ? 'No matching students' : 'No students registered yet'}
                </td>
              </tr>
            ) : (
              students.map(s => (
                <tr key={s.student_id}
                  className="border-b border-[var(--border)] hover:bg-[var(--bg-2)] transition-colors">
                  <td className="px-4 py-3 font-mono text-xs text-[var(--accent)]">
                    {s.roll_number}
                  </td>
                  <td className="px-4 py-3 font-medium">{s.name}</td>
                  <td className="px-4 py-3 text-[var(--text-secondary)]">{s.email || '—'}</td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <span className={`inline-block w-2 h-2 rounded-full ${
                        s.embedding_count >= 5 ? 'bg-green-400' : 'bg-yellow-400'
                      }`} />
                      <span className="font-mono text-xs">{s.embedding_count}</span>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-[var(--text-secondary)] text-xs">
                    {new Date(s.created_at).toLocaleDateString()}
                  </td>
                  <td className="px-4 py-3">
                    <button
                      onClick={() => handleDelete(s)}
                      disabled={deleting === s.student_id}
                      className="text-xs text-red-400 hover:text-red-300 disabled:opacity-40"
                    >
                      {deleting === s.student_id ? '…' : 'Remove'}
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
