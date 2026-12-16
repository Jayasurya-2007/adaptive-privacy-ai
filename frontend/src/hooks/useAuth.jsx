import React, { createContext, useContext, useEffect, useState } from 'react'
import api from '../services/api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('apai_user')
      return saved ? JSON.parse(saved) : null
    } catch {
      return null
    }
  })
  const [token, setToken] = useState(() => localStorage.getItem('apai_token'))
  const [loading, setLoading] = useState(Boolean(localStorage.getItem('apai_token')))

  useEffect(() => {
    let active = true
    if (!token) {
      setLoading(false)
      return
    }
    api
      .get('/auth/me')
      .then((res) => {
        if (active) {
          setUser(res.data)
          localStorage.setItem('apai_user', JSON.stringify(res.data))
        }
      })
      .catch(() => {
        if (active) {
          localStorage.removeItem('apai_token')
          localStorage.removeItem('apai_user')
          setToken(null)
          setUser(null)
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [token])

  const setSession = (authPayload) => {
    localStorage.setItem('apai_token', authPayload.access_token)
    localStorage.setItem('apai_user', JSON.stringify(authPayload.user))
    setToken(authPayload.access_token)
    setUser(authPayload.user)
  }

  const login = async (usernameOrEmail, password) => {
    const res = await api.post('/auth/login', {
      username_or_email: usernameOrEmail,
      password,
    })
    setSession(res.data)
    return res.data
  }

  const register = async (username, email, password) => {
    const res = await api.post('/auth/register', { username, email, password })
    setSession(res.data)
    return res.data
  }

  const logout = async () => {
    try {
      if (token) await api.post('/auth/logout')
    } catch {
      // Ignore network errors on logout
    } finally {
      localStorage.removeItem('apai_token')
      localStorage.removeItem('apai_user')
      setToken(null)
      setUser(null)
    }
  }

  return (
    <AuthContext.Provider value={{ user, token, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
