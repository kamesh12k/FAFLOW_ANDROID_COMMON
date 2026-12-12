import React from 'react'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor, act, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import api from '../api/client'
import { authApi, dataImportService } from '../api/services'
import { AuthProvider, useAuth } from '../context/AuthContext'
import TopBar from '../components/layout/TopBar'

vi.mock('../context/DepartmentContext', () => ({
  useDepartment: () => ({
    departments: [{ id: 1, name: 'Computer Science' }],
    activeDepartmentId: null,
    setActiveDepartmentId: vi.fn(),
  }),
}))

vi.mock('../context/ThemeContext', () => ({
  useTheme: () => ({ app_name: 'FAFLOW' }),
}))

vi.mock('../components/layout/NotificationBell', () => ({
  default: () => <div data-testid="notification-bell" />,
}))

vi.mock('../components/layout/QuickSearch', () => ({
  default: () => null,
}))

function AuthProbe() {
  const auth = useAuth()
  if (auth.loading) return <div data-testid="auth-loading">loading</div>
  return (
    <div>
      <span data-testid="auth-user">{auth.user ? auth.user.name : 'anon'}</span>
      <span data-testid="auth-role">{auth.activeRole || 'none'}</span>
      <span data-testid="auth-roles">{(auth.roles || []).join(',')}</span>
      <span data-testid="auth-perms">{(auth.permissions || []).join(',')}</span>
      <span data-testid="is-hod">{String(auth.isHod)}</span>
      <span data-testid="is-coe">{String(auth.isControllerOfExams)}</span>
      <span data-testid="is-fin">{String(auth.isFinanceOfficer)}</span>
      <span data-testid="is-dean">{String(auth.isDean)}</span>
      <span data-testid="is-student">{String(auth.isStudent)}</span>
      <span data-testid="is-parent">{String(auth.isParent)}</span>
      <button type="button" onClick={() => auth.switchRole('TEACHER')}>
        switch-teacher
      </button>
      <button type="button" onClick={() => auth.logout()}>
        logout-btn
      </button>
    </div>
  )
}

describe('M4-3 P0-SEC-4 HttpOnly Cookie Session & Dynamic Role Switching', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.restoreAllMocks()
  })

  afterEach(() => {
    localStorage.clear()
    vi.restoreAllMocks()
  })

  it('enables withCredentials, strips localStorage tokens, and removes ?token= from import URLs', () => {
    expect(api.defaults.withCredentials).toBe(true)
    localStorage.setItem('credits_token', 'stale-should-never-be-read')

    const tplUrl = dataImportService.getTemplateUrl('departments', 'xlsx')
    const rptUrl = dataImportService.getReportUrl('batch-uuid-123', 'errors')

    expect(tplUrl).toBe('/api/data-import/modules/departments/template?format=xlsx')
    expect(rptUrl).toBe('/api/data-import/batches/batch-uuid-123/report?type=errors')
    expect(tplUrl).not.toContain('token=')
    expect(rptUrl).not.toContain('token=')
  })

  it('hydrates via /auth/me on mount without writing tokens to localStorage and switches role without reload', async () => {
    const setItemSpy = vi.spyOn(Storage.prototype, 'setItem')
    const reloadMock = vi.fn()
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: { ...window.location, reload: reloadMock, pathname: '/teacher/dashboard' },
    })

    vi.spyOn(authApi, 'me').mockResolvedValue({
      data: {
        user: { id: 7, name: 'Dr. Alice', email: 'alice@college.edu', role: 'hod' },
        active_role: 'HOD',
        roles: ['HOD', 'TEACHER', 'CONTROLLER_OF_EXAMS'],
        permissions: ['leave:approve_tier1', 'timetable:manage'],
        tenant_id: '00000000-0000-4000-8000-000000000001',
      },
    })

    vi.spyOn(authApi, 'switchRole').mockResolvedValue({
      data: {
        access_token: 'cookie-backed-jwt',
        user: { id: 7, name: 'Dr. Alice', email: 'alice@college.edu', role: 'hod' },
        active_role: 'TEACHER',
        roles: ['HOD', 'TEACHER', 'CONTROLLER_OF_EXAMS'],
        permissions: ['attendance:write', 'marks:enter'],
        tenant_id: '00000000-0000-4000-8000-000000000001',
      },
    })

    vi.spyOn(authApi, 'logout').mockResolvedValue({ data: { ok: true } })

    render(
      <MemoryRouter>
        <AuthProvider>
          <AuthProbe />
        </AuthProvider>
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByTestId('auth-user')).toHaveTextContent('Dr. Alice')
    })

    expect(screen.getByTestId('auth-role')).toHaveTextContent('HOD')
    expect(screen.getByTestId('is-hod')).toHaveTextContent('true')
    expect(screen.getByTestId('auth-perms')).toHaveTextContent('leave:approve_tier1,timetable:manage')
    expect(localStorage.getItem('credits_token')).toBeNull()
    expect(setItemSpy).not.toHaveBeenCalledWith('credits_token', expect.anything())

    // Dynamic role switch without page reload
    await act(async () => {
      fireEvent.click(screen.getByText('switch-teacher'))
    })

    expect(authApi.switchRole).toHaveBeenCalledWith({ target_role: 'TEACHER', department_id: null })
    expect(screen.getByTestId('auth-role')).toHaveTextContent('TEACHER')
    expect(screen.getByTestId('is-hod')).toHaveTextContent('false')
    expect(screen.getByTestId('auth-perms')).toHaveTextContent('attendance:write,marks:enter')
    expect(reloadMock).not.toHaveBeenCalled()
    expect(setItemSpy).not.toHaveBeenCalled()

    // Logout clears state via /auth/logout
    await act(async () => {
      fireEvent.click(screen.getByText('logout-btn'))
    })
    expect(authApi.logout).toHaveBeenCalledTimes(1)
    expect(screen.getByTestId('auth-user')).toHaveTextContent('anon')
  })

  it('TopBar renders multi-role switcher dropdown and triggers switchRole without reload', async () => {
    vi.spyOn(authApi, 'me').mockResolvedValue({
      data: {
        user: { id: 12, name: 'Dr. Bob', email: 'bob@college.edu', role: 'controller_of_exams' },
        active_role: 'CONTROLLER_OF_EXAMS',
        roles: ['CONTROLLER_OF_EXAMS', 'EXAM_SUPERINTENDENT', 'TEACHER'],
        permissions: ['exam:manage'],
        tenant_id: '00000000-0000-4000-8000-000000000001',
      },
    })
    vi.spyOn(authApi, 'switchRole').mockResolvedValue({
      data: {
        access_token: 'rotated',
        user: { id: 12, name: 'Dr. Bob', email: 'bob@college.edu', role: 'controller_of_exams' },
        active_role: 'EXAM_SUPERINTENDENT',
        roles: ['CONTROLLER_OF_EXAMS', 'EXAM_SUPERINTENDENT', 'TEACHER'],
        permissions: ['exam:invigilators'],
        tenant_id: '00000000-0000-4000-8000-000000000001',
      },
    })

    render(
      <MemoryRouter>
        <AuthProvider>
          <TopBar />
        </AuthProvider>
      </MemoryRouter>
    )

    const switcher = await screen.findByLabelText('Switch active role')
    expect(switcher).toHaveValue('CONTROLLER_OF_EXAMS')

    await act(async () => {
      fireEvent.change(switcher, { target: { value: 'EXAM_SUPERINTENDENT' } })
    })

    expect(authApi.switchRole).toHaveBeenCalledWith({
      target_role: 'EXAM_SUPERINTENDENT',
      department_id: null,
    })
    await waitFor(() => {
      expect(switcher).toHaveValue('EXAM_SUPERINTENDENT')
    })
  })

  it('performs single-flight /auth/refresh retry on 401 responses without reading localStorage tokens', async () => {
    localStorage.setItem('credits_token', 'must-not-be-sent')
    const originalAdapter = api.defaults.adapter
    let refreshCalls = 0
    let protectedAttempts = 0
    let sawAuthHeader = false

    api.defaults.adapter = async (config) => {
      if (config.headers?.Authorization) {
        sawAuthHeader = true
      }
      if (config.url === '/auth/refresh') {
        refreshCalls += 1
        return {
          data: { access_token: 'refreshed' },
          status: 200,
          statusText: 'OK',
          headers: {},
          config,
        }
      }
      protectedAttempts += 1
      if (!config._authRetried) {
        const err = new Error('Unauthorized')
        err.config = config
        err.response = { status: 401, data: { detail: 'Expired' }, headers: {}, config }
        throw err
      }
      return {
        data: { ok: true, url: config.url },
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      }
    }

    try {
      const [r1, r2] = await Promise.all([api.get('/teachers/me'), api.get('/leaves')])
      expect(r1.data).toEqual({ ok: true, url: '/teachers/me' })
      expect(r2.data).toEqual({ ok: true, url: '/leaves' })
      expect(refreshCalls).toBe(1)
      expect(protectedAttempts).toBe(4)
      expect(sawAuthHeader).toBe(false)
    } finally {
      api.defaults.adapter = originalAdapter
    }
  })
})
