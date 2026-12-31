import React, { createContext, useContext, useEffect, useState } from 'react'
import {
  getCurrentUser,
  loginAccount,
  logoutAccount,
  registerAccount,
} from '../services/api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    getCurrentUser()
      .then(payload => { if (active) setUser(payload.user || null) })
      .catch(() => { if (active) setUser(null) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  const login = async credentials => {
    const payload = await loginAccount(credentials)
    setUser(payload.user)
    return payload.user
  }

  const register = async account => {
    await registerAccount(account)
    return login({ email: account.email, password: account.password })
  }

  const logout = async () => {
    await logoutAccount()
    setUser(null)
  }

  return <AuthContext.Provider value={{ user, loading, login, register, logout }}>
    {children}
  </AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used within AuthProvider')
  return context
}
