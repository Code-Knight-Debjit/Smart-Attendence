import axios from 'axios'

const BASE = import.meta.env.VITE_API_URL || '/api/v1'

const api = axios.create({ baseURL: BASE, timeout: 120_000 })

// Attach JWT token to every request
api.interceptors.request.use(cfg => {
  const token = localStorage.getItem('token')
  if (token) cfg.headers.Authorization = `Bearer ${token}`
  return cfg
})

// Redirect to login on 401
api.interceptors.response.use(
  r => r,
  err => {
    if (err.response?.status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('user')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  }
)

// ── Auth ──────────────────────────────────────────────────────────
export const login = (data) => api.post('/auth/login', data)
export const changePassword = (data) => api.post('/auth/change-password', data)
export const getMe = () => api.get('/auth/me')
export const createAdmin = (data) => api.post('/auth/create-admin', data)
export const listUsers = () => api.get('/auth/users')

// ── Students (admin) ──────────────────────────────────────────────
export const registerStudent = (fd) =>
  api.post('/students/register', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
export const listStudents = (skip=0, limit=100) =>
  api.get('/students/', { params: { skip, limit } })
export const deleteStudent = (id) => api.delete(`/students/${id}`)
export const getFaissStats = () => api.get('/students/system/faiss-stats')

// ── Attendance ────────────────────────────────────────────────────
export const uploadMedia = (fd) =>
  api.post('/attendance/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
export const getSession = (id) => api.get(`/attendance/session/${id}`)
export const listSessions = (skip=0, limit=20) =>
  api.get('/attendance/sessions', { params: { skip, limit } })
export const renameSession = (id, class_name) =>
  api.patch(`/attendance/session/${id}/rename`, null, { params: { class_name } })
export const exportCSV = (id) => `${BASE}/attendance/session/${id}/export-csv`
export const myAttendance = () => api.get('/attendance/my-attendance')

// ── Review (admin) ────────────────────────────────────────────────
export const getReviewQueue = (session_id, skip=0, limit=50) =>
  api.get('/review/queue', { params: { session_id, skip, limit } })
export const reviewAction = (id, payload) => api.post(`/review/${id}/action`, payload)
export const faceImageUrl = (id) => `${BASE}/review/face-image/${id}`

export default api
