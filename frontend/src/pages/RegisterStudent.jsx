import { useState, useCallback } from 'react'
import { useDropzone } from 'react-dropzone'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { registerStudent } from '../utils/api'

export default function RegisterStudent() {
  const navigate = useNavigate()
  const [form, setForm] = useState({ name: '', roll_number: '', email: '' })
  const [files, setFiles] = useState([])
  const [loading, setLoading] = useState(false)
  const [previews, setPreviews] = useState([])

  const onDrop = useCallback((accepted) => {
    const combined = [...files, ...accepted].slice(0, 10)
    setFiles(combined)
    setPreviews(combined.map(f => URL.createObjectURL(f)))
  }, [files])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { 'image/*': ['.jpg', '.jpeg', '.png', '.webp'] },
    maxFiles: 10,
  })

  const removeFile = (idx) => {
    const newFiles = files.filter((_, i) => i !== idx)
    const newPreviews = previews.filter((_, i) => i !== idx)
    setFiles(newFiles)
    setPreviews(newPreviews)
  }

  const handleSubmit = async () => {
    if (!form.name.trim()) return toast.error('Name required')
    if (!form.roll_number.trim()) return toast.error('Roll number required')
    if (files.length < 1) return toast.error('Upload at least 1 face image')

    const fd = new FormData()
    fd.append('name', form.name.trim())
    fd.append('roll_number', form.roll_number.trim())
    if (form.email) fd.append('email', form.email.trim())
    files.forEach(f => fd.append('images', f))

    setLoading(true)
    try {
      const res = await registerStudent(fd)
      const { name, embeddings_extracted } = res.data
      toast.success(`${name} registered — ${embeddings_extracted} embeddings extracted`)
      navigate('/students')
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Registration failed')
    } finally {
      setLoading(false)
    }
  }

  const quality_tips = [
    'Front-facing, good lighting',
    'Slight left and right turns',
    'Slight up and down tilt',
    'Different expressions',
    'No heavy shadows on face',
  ]

  return (
    <div className="p-6 max-w-2xl space-y-6">
      <div>
        <h1 className="text-xl font-bold text-[var(--text-primary)]">Register Student</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-0.5">
          Upload 5–10 multi-angle face images for best accuracy
        </p>
      </div>

      {/* Form fields */}
      <div className="card space-y-4">
        <h2 className="font-semibold text-sm text-[var(--text-secondary)] uppercase tracking-wide">
          Student Info
        </h2>
        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="label">Full Name *</label>
            <input className="input" placeholder="Jane Doe"
              value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div>
            <label className="label">Roll Number *</label>
            <input className="input" placeholder="2024CS001"
              value={form.roll_number} onChange={e => setForm(p => ({ ...p, roll_number: e.target.value }))} />
          </div>
        </div>
        <div>
          <label className="label">Email (optional)</label>
          <input className="input" placeholder="jane@university.edu"
            value={form.email} onChange={e => setForm(p => ({ ...p, email: e.target.value }))} />
        </div>
      </div>

      {/* Image upload */}
      <div className="card space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold text-sm text-[var(--text-secondary)] uppercase tracking-wide">
            Face Images
          </h2>
          <span className={`text-xs font-mono px-2 py-0.5 rounded-full ${
            files.length >= 5 ? 'bg-green-500/15 text-green-400' : 'bg-yellow-500/15 text-yellow-400'
          }`}>
            {files.length} / 10
          </span>
        </div>

        {/* Tips */}
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
          {quality_tips.map((tip, i) => (
            <div key={i} className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
              <span className="text-green-400">✓</span> {tip}
            </div>
          ))}
        </div>

        {/* Dropzone */}
        <div
          {...getRootProps()}
          className={`
            border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition-all
            ${isDragActive ? 'border-[var(--accent)] bg-[var(--accent)]/5' : 'border-[var(--border)] hover:border-[var(--accent)]/50'}
          `}
        >
          <input {...getInputProps()} />
          <div className="text-2xl mb-2">🖼️</div>
          <p className="text-sm text-[var(--text-primary)]">
            {isDragActive ? 'Drop images here' : 'Click or drag face images here'}
          </p>
          <p className="text-xs text-[var(--text-secondary)] mt-1">JPG, PNG · up to 10 images</p>
        </div>

        {/* Previews */}
        {previews.length > 0 && (
          <div className="grid grid-cols-4 sm:grid-cols-5 gap-2">
            {previews.map((src, i) => (
              <div key={i} className="relative group aspect-square">
                <img src={src} alt={`face-${i}`}
                  className="w-full h-full object-cover rounded-lg border border-[var(--border)]" />
                <button
                  onClick={() => removeFile(i)}
                  className="absolute top-1 right-1 w-5 h-5 rounded-full bg-red-500 text-white text-xs items-center justify-center hidden group-hover:flex leading-none"
                >×</button>
                <div className="absolute bottom-0 left-0 right-0 text-center text-[9px] bg-black/50 text-white rounded-b-lg py-0.5">
                  #{i + 1}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Submit */}
      <div className="flex items-center gap-3">
        <button
          onClick={handleSubmit}
          disabled={loading}
          className="btn-primary"
        >
          {loading ? (
            <>
              <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
              Processing…
            </>
          ) : 'Register Student'}
        </button>
        <button onClick={() => navigate('/students')} className="btn-ghost">
          Cancel
        </button>
      </div>
    </div>
  )
}
