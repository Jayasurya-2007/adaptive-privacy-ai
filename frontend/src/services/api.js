import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 65000,
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('apai_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const path = window.location.pathname
      if (path !== '/login' && path !== '/register') {
        localStorage.removeItem('apai_token')
        localStorage.removeItem('apai_user')
        window.location.href = '/login'
      }
    }
    return Promise.reject(error)
  },
)

export function extractErrorMessage(err, fallback = 'An unexpected error occurred.') {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((d) => d.msg || JSON.stringify(d)).join('; ')
  }
  return err?.message || fallback
}

export default api
