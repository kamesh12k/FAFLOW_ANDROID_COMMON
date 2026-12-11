import { createContext, useContext, useState, useCallback, useEffect } from 'react'
import { authApi } from '../api/services'

const AuthContext = createContext(null)

function normalizeRoleUpper(role) {
  return role ? String(role).trim().toUpperCase() : null
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [activeRole, setActiveRole] = useState(null)
  const [roles, setRoles] = useState([])
  const [permissions, setPermissions] = useState([])
  const [tenantId, setTenantId] = useState(null)
  const [loading, setLoading] = useState(true)

  const clearSessionState = useCallback(() => {
    setUser(null)
    setActiveRole(null)
    setRoles([])
    setPermissions([])
    setTenantId(null)
  }, [])

  const applySessionPayload = useCallback((payload) => {
    if (!payload) {
      clearSessionState()
      return
    }
    const nextUser = payload.user || (payload.id ? payload : null)
    const nextRole = normalizeRoleUpper(payload.active_role || nextUser?.role)
    const nextRoles = Array.isArray(payload.roles) && payload.roles.length > 0
      ? payload.roles.map(normalizeRoleUpper).filter(Boolean)
      : (nextRole ? [nextRole] : [])
    setUser(nextUser)
    setActiveRole(nextRole)
    setRoles(nextRoles)
    setPermissions(Array.isArray(payload.permissions) ? payload.permissions : [])
    setTenantId(payload.tenant_id || null)
  }, [clearSessionState])

  useEffect(() => {
    let cancelled = false
    async function hydrateSession() {
      try {
        const { data } = await authApi.me()
        if (!cancelled) {
          applySessionPayload(data)
        }
      } catch {
        if (!cancelled) {
          clearSessionState()
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }
    hydrateSession()

    const handleSessionExpired = () => {
      if (!cancelled) {
        clearSessionState()
      }
    }
    window.addEventListener('faflow:session-expired', handleSessionExpired)
    return () => {
      cancelled = true
      window.removeEventListener('faflow:session-expired', handleSessionExpired)
    }
  }, [applySessionPayload, clearSessionState])

  const login = useCallback((sessionOrUser, maybeUserData) => {
    if (maybeUserData && typeof maybeUserData === 'object') {
      applySessionPayload({ user: maybeUserData })
      return
    }
    applySessionPayload(sessionOrUser)
  }, [applySessionPayload])

  const updateUser = useCallback((userData) => {
    setUser(userData)
  }, [])

  const logout = useCallback(async () => {
    try {
      await authApi.logout()
    } catch {
      // Best-effort cookie clear even if network/server fails
    } finally {
      clearSessionState()
    }
  }, [clearSessionState])

  const switchRole = useCallback(async (targetRole, departmentId = null) => {
    const { data } = await authApi.switchRole({
      target_role: targetRole,
      department_id: departmentId,
    })
    applySessionPayload(data)
    return data
  }, [applySessionPayload])

  const effectiveRoleUpper = normalizeRoleUpper(activeRole || user?.role)
  const hasPermission = useCallback(
    (perm) => permissions.includes('*') || permissions.includes(perm),
    [permissions]
  )

  return (
    <AuthContext.Provider value={{
      user,
      activeRole: effectiveRoleUpper,
      roles,
      permissions,
      tenantId,
      loading,
      authLoading: loading,
      isAuthenticated: !!user,
      login,
      updateUser,
      logout,
      switchRole,
      hasPermission,
      isAdmin: ['ADMIN', 'SYSTEM_ADMIN', 'PRINCIPAL', 'GOVERNANCE'].includes(effectiveRoleUpper),
      isSystemAdmin: ['SYSTEM_ADMIN', 'PLATFORMADMIN', 'PLATFORM_ADMIN'].includes(effectiveRoleUpper),
      isPrincipal: effectiveRoleUpper === 'PRINCIPAL',
      isGovernance: effectiveRoleUpper === 'GOVERNANCE',
      isManager: effectiveRoleUpper === 'MANAGER',
      isLabStaff: effectiveRoleUpper === 'LAB_STAFF',
      isNonTeachingStaff: effectiveRoleUpper === 'NON_TEACHING_STAFF',
      isStaff: ['LAB_STAFF', 'NON_TEACHING_STAFF'].includes(effectiveRoleUpper),
      isSuperAdmin: (effectiveRoleUpper === 'ADMIN' && user?.admin_level === 'super_admin') || effectiveRoleUpper === 'SYSTEM_ADMIN',
      isSecondaryAdmin: (effectiveRoleUpper === 'ADMIN' && user?.admin_level === 'secondary_admin') || effectiveRoleUpper === 'HOD',
      isHod: effectiveRoleUpper === 'HOD' || (effectiveRoleUpper === 'ADMIN' && user?.admin_level === 'secondary_admin'),
      isControllerOfExams: effectiveRoleUpper === 'CONTROLLER_OF_EXAMS',
      isExamSuperintendent: effectiveRoleUpper === 'EXAM_SUPERINTENDENT',
      isFinanceOfficer: effectiveRoleUpper === 'FINANCE_OFFICER',
      isDean: effectiveRoleUpper === 'DEAN',
      isStudent: effectiveRoleUpper === 'STUDENT',
      isParent: effectiveRoleUpper === 'PARENT',
      isTeacher: ['TEACHER', 'FACULTY'].includes(effectiveRoleUpper),
      mustChangeCredentials: !!user?.must_change_credentials,
    }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
