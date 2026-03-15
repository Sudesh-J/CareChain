'use client'

import { createContext, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import type { User } from '@/types'

interface AuthContextValue {
  user: User | null
  token: string | null
  login: (token: string, userId: string, role: 'Patient' | 'Doctor') => void
  logout: () => void
  isAuthenticated: boolean
  isLoading: boolean
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [token, setToken] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    const storedToken = localStorage.getItem('token')
    const storedUserId = localStorage.getItem('user_id')
    const storedRole = localStorage.getItem('role') as 'Patient' | 'Doctor' | null

    if (storedToken && storedUserId && storedRole) {
      setToken(storedToken)
      setUser({ id: storedUserId, name: '', email: '', role: storedRole })
    }

    setIsLoading(false)
  }, [])

  const login = (newToken: string, userId: string, role: 'Patient' | 'Doctor') => {
    localStorage.setItem('token', newToken)
    localStorage.setItem('user_id', userId)
    localStorage.setItem('role', role)
    setToken(newToken)
    setUser({ id: userId, name: '', email: '', role })
  }

  const logout = () => {
    localStorage.removeItem('token')
    localStorage.removeItem('user_id')
    localStorage.removeItem('role')
    setToken(null)
    setUser(null)
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        login,
        logout,
        isAuthenticated: !!token,
        isLoading,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export { AuthContext }
