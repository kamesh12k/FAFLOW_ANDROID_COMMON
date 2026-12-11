import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import PageLoader from '../components/common/PageLoader'

export function ProtectedRoute() {
  const { user, loading, authLoading } = useAuth()
  if (loading || authLoading) return <PageLoader />
  return user ? <Outlet /> : <Navigate to="/login" replace />
}

export function GovernanceRoute() {
  const { user, loading, authLoading, isGovernance, isSystemAdmin } = useAuth()
  if (loading || authLoading) return <PageLoader />
  if (!user) return <Navigate to="/login" replace />
  if (!isGovernance && !isSystemAdmin) return <Navigate to="/login" replace />
  return <Outlet />
}

export function AdminRoute() {
  const { user, loading, authLoading, isAdmin, isPrincipal } = useAuth()
  if (loading || authLoading) return <PageLoader />
  if (!user) return <Navigate to="/login" replace />
  if (isPrincipal) return <Navigate to="/principal/dashboard" replace />
  if (!isAdmin) return <Navigate to="/teacher/dashboard" replace />
  return <Outlet />
}

export function SystemAdminRoute() {
  const { user, loading, authLoading, isSystemAdmin } = useAuth()
  if (loading || authLoading) return <PageLoader />
  if (!user) return <Navigate to="/login" replace />
  if (!isSystemAdmin) return <Navigate to="/admin/dashboard" replace />
  return <Outlet />
}

export function SystemAdminOrHodRoute() {
  const { user, loading, authLoading, isSystemAdmin, isSuperAdmin, isSecondaryAdmin, isHod } = useAuth()
  if (loading || authLoading) return <PageLoader />
  if (!user) return <Navigate to="/login" replace />
  if (!isSystemAdmin && !isSuperAdmin && !isSecondaryAdmin && !isHod) {
    return <Navigate to="/admin/dashboard" replace />
  }
  return <Outlet />
}

export function PrincipalRoute() {
  const { user, loading, authLoading, isPrincipal } = useAuth()
  if (loading || authLoading) return <PageLoader />
  if (!user) return <Navigate to="/login" replace />
  if (!isPrincipal) return <Navigate to="/login" replace />
  return <Outlet />
}

export function ManagerRoute() {
  const { user, loading, authLoading, isManager } = useAuth()
  if (loading || authLoading) return <PageLoader />
  if (!user) return <Navigate to="/login" replace />
  if (!isManager) return <Navigate to="/login" replace />
  return <Outlet />
}

export function StaffRoute() {
  const { user, loading, authLoading, isStaff, isManager, isAdmin } = useAuth()
  if (loading || authLoading) return <PageLoader />
  if (!user) return <Navigate to="/login" replace />
  if (!isStaff && !isManager && !isAdmin) return <Navigate to="/login" replace />
  return <Outlet />
}


export function TeacherRoute() {
  const { user, loading, authLoading, isPrincipal, isGovernance, isManager, isStaff, isAdmin } = useAuth()
  if (loading || authLoading) return <PageLoader />
  if (!user) return <Navigate to="/login" replace />
  if (isGovernance) return <Navigate to="/governance" replace />
  if (isPrincipal) return <Navigate to="/principal/dashboard" replace />
  if (isManager) return <Navigate to="/manager/dashboard" replace />
  if (isStaff) return <Navigate to="/staff/dashboard" replace />
  return <Outlet />
}


export function GuestRoute() {
  const { user, loading, authLoading, isAdmin, isPrincipal, isGovernance, isManager, isStaff, mustChangeCredentials } = useAuth()
  if (loading || authLoading) return <PageLoader />
  if (!user) return <Outlet />
  if (mustChangeCredentials) return <Navigate to="/first-login-setup" replace />
  if (isGovernance) return <Navigate to="/governance" replace />
  if (isPrincipal) return <Navigate to="/principal/dashboard" replace />
  if (isManager) return <Navigate to="/manager/dashboard" replace />
  if (isStaff) return <Navigate to="/staff/dashboard" replace />
  return <Navigate to={isAdmin ? '/admin/dashboard' : '/teacher/dashboard'} replace />
}

/** Sits between AdminRoute/TeacherRoute/ManagerRoute/StaffRoute and AppShell. Bounces anyone still
 * on default/reset credentials to the forced setup screen before they can
 * reach any dashboard route. */
export function RequireCredentialsSet() {
  const { mustChangeCredentials } = useAuth()
  if (mustChangeCredentials) return <Navigate to="/first-login-setup" replace />
  return <Outlet />
}

/** The setup screen itself: needs an authenticated session, but is the one place explicitly
 * exempt from the credentials gate (and irrelevant once credentials are
 * already set, so it bounces forward instead of back). */
export function FirstLoginSetupRoute() {
  const { user, loading, authLoading, isAdmin, isPrincipal, isGovernance, isManager, isStaff, mustChangeCredentials } = useAuth()
  if (loading || authLoading) return <PageLoader />
  if (!user) return <Navigate to="/login" replace />
  if (!mustChangeCredentials) {
    if (isGovernance) return <Navigate to="/governance" replace />
    if (isPrincipal) return <Navigate to="/principal/dashboard" replace />
    if (isManager) return <Navigate to="/manager/dashboard" replace />
    if (isStaff) return <Navigate to="/staff/dashboard" replace />
    return <Navigate to={isAdmin ? '/admin/dashboard' : '/teacher/dashboard'} replace />
  }
  return <Outlet />
}



