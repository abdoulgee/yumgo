/**
 * Authentication state for the whole app.
 *
 * On boot it revalidates any stored token against `/api/auth/me`, so an
 * expired or revoked session is cleared before the UI renders as logged in.
 */

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'

import { api, refreshSession, setSessionExpiredHandler } from '../api/client'
import { clearToken, getToken, setToken } from '../api/tokenStore'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  // `loading` is true until the stored token has been checked, so protected
  // routes don't bounce a signed-in user to the login page on refresh.
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false

    async function restoreSession() {
      try {
        // A held access token is tried first; otherwise the HttpOnly refresh
        // cookie is exchanged for a new one. Either way a returning visitor
        // with a live session lands signed in.
        if (getToken()) {
          const me = await api.me()
          if (!cancelled) setUser(me)
          return
        }
        const refreshed = await refreshSession()
        if (!cancelled) setUser(refreshed.user)
      } catch {
        clearToken()
        if (!cancelled) setUser(null)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    restoreSession()
    return () => {
      cancelled = true
    }
  }, [])

  // Drop to a signed-out state when a refresh fails mid-session.
  useEffect(() => {
    setSessionExpiredHandler(() => setUser(null))
    return () => setSessionExpiredHandler(() => {})
  }, [])

  const register = useCallback(async (data) => {
    const result = await api.register(data)
    setToken(result.access_token)
    setUser(result.user)
    return result.user
  }, [])

  const login = useCallback(async ({ identifier, password, rememberMe }) => {
    const result = await api.login({ identifier, password, remember_me: rememberMe })
    setToken(result.access_token)
    setUser(result.user)
    return result.user
  }, [])

  const logout = useCallback(async () => {
    try {
      await api.logout()
    } catch {
      // The token may already be expired — clearing it locally is what matters.
    }
    clearToken()
    setUser(null)
  }, [])

  const value = useMemo(
    () => ({
      user,
      loading,
      isAuthenticated: Boolean(user),
      isStaff: Boolean(user?.is_staff),
      register,
      login,
      logout,
    }),
    [user, loading, register, login, logout]
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside an <AuthProvider>.')
  return context
}
