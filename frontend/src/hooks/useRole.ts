import { useAuth } from '@/hooks/useAuth'

export function useRole() {
  const { user } = useAuth()
  const role = user?.role ?? null

  return {
    role,
    isPatient: role === 'Patient',
    isDoctor: role === 'Doctor',
  }
}
