'use client'

import type { ReactNode } from 'react'
import { useRole } from '@/hooks/useRole'

interface RoleGuardProps {
  roles: Array<'Patient' | 'Doctor'>
  children: ReactNode
  fallback?: ReactNode
}

export function RoleGuard({ roles, children, fallback = null }: RoleGuardProps) {
  const { role } = useRole()

  if (!role || !roles.includes(role)) {
    return <>{fallback}</>
  }

  return <>{children}</>
}
