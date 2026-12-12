import api from './client'

export const publicSettingsApi = {
  get: () => api.get('/settings/public'),
}

export const authApi = {
  login: (data) => api.post('/auth/login', data),
  register: (data) => api.post('/auth/register', data),
  refresh: () => api.post('/auth/refresh'),
  logout: () => api.post('/auth/logout'),
  me: () => api.get('/auth/me', { _skipAuthRedirect: true }),
  switchRole: (data) => api.post('/auth/switch-role', data),
}

export const policyApi = {
  getCurrent: () => api.get('/policy/current'),
  acceptPolicy: (version) => api.post('/policy/accept', { version }),
  completeOnboarding: () => api.post('/policy/onboarding/complete'),
  resetOnboarding: () => api.post('/policy/onboarding/reset'),
}

export const adminApi = {
  firstLoginSetup: (data) => api.post('/admin/first-login/setup', data),
  listSecondaryAdmins: () => api.get('/admin/secondary-admins'),
  createSecondaryAdmin: (data) => api.post('/admin/secondary-admins', data),
  enableAdmin: (id) => api.patch(`/admin/secondary-admins/${id}/enable`),
  disableAdmin: (id) => api.patch(`/admin/secondary-admins/${id}/disable`),
  auditLogs: () => api.get('/admin/audit-logs'),
  factoryReset: (data) => api.post('/admin/factory-reset', data),
  clearCreditsHistory: () => api.post('/admin/clear-credits-history'),
  clearLeavesHistory: () => api.post('/admin/clear-leaves-history'),
  createDepartmentAdmin: (deptId, data) => api.post(`/departments/${deptId}/admin`, data),
  createPrincipal: (data) => api.post('/admin/principal', data),
  listGlobalUsers: () => api.get('/admin/global-users'),
  deleteGlobalUser: (id) => api.delete(`/admin/global-users/${id}`),
  getSystemMetrics: () => api.get('/admin/system-metrics'),
  clearTrafficLogs: () => api.post('/admin/system-metrics/clear-traffic'),
  masterExport: () => api.get('/admin/master-export', { responseType: 'blob' }),
}

export const setupGuideApi = {
  getReadiness: () => api.get('/admin/setup-readiness'),
}

export const backupApi = {
  create: () => api.post('/admin/backups'),
  importBackup: (file) => {
    const formData = new FormData()
    formData.append('file', file)
    return api.post('/admin/backups/import', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    })
  },
  list: () => api.get('/admin/backups'),
  summary: () => api.get('/admin/backups/summary'),
  getSchedule: () => api.get('/admin/backups/schedule'),
  updateSchedule: (data) => api.put('/admin/backups/schedule', data),
  runAutoBackupNow: () => api.post('/admin/backups/schedule/run-now'),
  get: (id) => api.get(`/admin/backups/${id}`),
  download: (id) => api.get(`/admin/backups/${id}/download`, { responseType: 'blob' }),
  validate: (id) => api.post(`/admin/backups/${id}/validate`),
  restore: (id, confirmationText) =>
    api.post(`/admin/backups/${id}/restore`, { confirmation_text: confirmationText }),
  delete: (id) => api.delete(`/admin/backups/${id}`),
}

export const dataRetentionApi = {
  getStats: () => api.get('/admin/data-retention/stats'),
  getPolicy: () => api.get('/admin/data-retention/policy'),
  updatePolicy: (data) => api.put('/admin/data-retention/policy', data),
  runAutoCleanupNow: () => api.post('/admin/data-retention/run-auto-cleanup'),
  previewPurge: (data) => api.post('/admin/data-retention/preview', data),
  executePurge: (data) => api.post('/admin/data-retention/purge', data),
}

export const teachersApi = {
  list: (includeCrossDepartment = false) => api.get('/teachers/', { params: { include_cross_department: includeCrossDepartment } }),
  create: (data) => api.post('/teachers/', data),
  bulkCreate: (data) => api.post('/teachers/bulk', data),
  update: (id, data) => api.put(`/teachers/${id}`, data),
  me: () => api.get('/teachers/me'),
  credits: (id) => api.get(`/teachers/${id}/credits`),
  remove: (id) => api.delete(`/teachers/${id}`),
}

export const timetableApi = {
  list: (params) => api.get('/timetable/', { params }),
  getByTeacher: (teacherId) => api.get(`/timetable/teacher/${teacherId}`),
  getByClass: (classId) => api.get(`/timetable/class/${classId}`),
  updateSlot: (id, data) => api.patch(`/timetable/slot/${id}`, data),
  createSlot: (data) => api.post('/timetable/slot', data),
  upload: (slots) => api.post('/timetable/', { slots }),
  deleteSlot: (id) => api.delete(`/timetable/${id}`),
  clearTeacherTimetable: (teacherId) => api.delete(`/timetable/teacher/${teacherId}`),
  submitMyEntry: (data) => api.post('/timetable/submissions', data),
  mySubmissions: () => api.get('/timetable/submissions/my'),
  pendingSubmissions: () => api.get('/timetable/submissions/pending'),
  reviewSubmission: (id, data) => api.post(`/timetable/submissions/${id}/review`, data),
  bulkReviewSubmissions: (submissionIds, approved) => api.post('/timetable/submissions/bulk-review', { submission_ids: submissionIds, approved }),
  cancelSubmission: (id) => api.delete(`/timetable/submissions/${id}`),
  reset: (data) => api.post('/timetable/reset', data),
}

export const departmentsApi = {
  list: (includeGlobal = false) => api.get('/departments/', { params: { include_global: includeGlobal } }),
  create: (data) => api.post('/departments/', data),
  update: (id, data) => api.patch(`/departments/${id}`, data),
  remove: (id) => api.delete(`/departments/${id}`),
}

export const subjectsApi = {
  list: (includeArchived = false, includeCrossDepartment = false) => api.get('/subjects/', { params: { include_archived: includeArchived, include_cross_department: includeCrossDepartment } }),
  create: (data) => api.post('/subjects/', data),
  update: (id, data) => api.patch(`/subjects/${id}`, data),
  remove: (id) => api.delete(`/subjects/${id}`),
  archive: (id) => api.patch(`/subjects/${id}/archive`),
  unarchive: (id) => api.patch(`/subjects/${id}/unarchive`),
}

export const classesApi = {
  list: () => api.get('/classes/'),
  create: (data) => api.post('/classes/', data),
  bulkCreate: (data) => api.post('/classes/bulk', data),
  update: (id, data) => api.patch(`/classes/${id}`, data),
  remove: (id) => api.delete(`/classes/${id}`),
  directory: () => api.get('/classes/directory'),
  faculty: (id) => api.get(`/classes/${id}/faculty`),
}

export const classRollRulesApi = {
  getRule: (classId, academicYearId) =>
    api.get(`/classes/${classId}/roll-rule`, { params: academicYearId ? { academic_year_id: academicYearId } : {} }),
  saveRule: (classId, data) =>
    api.post(`/classes/${classId}/roll-rule`, data),
  addException: (classId, data) =>
    api.post(`/classes/${classId}/roll-exceptions`, data),
  deleteException: (classId, exceptionId) =>
    api.delete(`/classes/${classId}/roll-exceptions/${exceptionId}`),
  getEffectiveRoster: (classId, academicYearId) =>
    api.get(`/classes/${classId}/effective-roster`, { params: academicYearId ? { academic_year_id: academicYearId } : {} }),
  previewImport: (classId, content, academicYearId) =>
    api.post(`/classes/${classId}/students/import/preview`, { content }, { params: academicYearId ? { academic_year_id: academicYearId } : {} }),
  commitImport: (classId, data) =>
    api.post(`/classes/${classId}/students/import/commit`, data),
  previewRollover: (fromYearId, toYearId, departmentId) =>
    api.post('/academic-years/rollover/preview', null, { params: { from_year_id: fromYearId, to_year_id: toYearId, ...(departmentId ? { department_id: departmentId } : {}) } }),
  executeRollover: (data) =>
    api.post('/academic-years/rollover/execute', data),
  updateStudent: (classId, studentId, data) =>
    api.patch(`/classes/${classId}/students/${studentId}`, data),
  deleteStudent: (classId, studentId) =>
    api.delete(`/classes/${classId}/students/${studentId}`),
  clearAllStudents: (classId) =>
    api.post(`/classes/${classId}/roster/clear-all`),
  deleteRule: (classId) =>
    api.delete(`/classes/${classId}/roll-rule`),
}


export const roomsApi = {
  list: (roomType) => api.get('/rooms/', { params: roomType ? { room_type: roomType } : {} }),
  create: (data) => api.post('/rooms/', data),
  bulkCreate: (data) => api.post('/rooms/bulk', data),
  bulkAssign: (data) => api.post('/rooms/bulk-assign', data),
  bulkDelete: (roomIds) => api.post('/rooms/bulk-delete', { room_ids: roomIds }),
  update: (id, data) => api.patch(`/rooms/${id}`, data),
  remove: (id) => api.delete(`/rooms/${id}`),
  availabilityDashboard: (dayOrder, periodNumber) =>
    api.get('/rooms/availability/dashboard', { params: { day_order: dayOrder, period_number: periodNumber } }),
  checkAvailability: (roomId, dayOrder, periodNumber) =>
    api.get(`/rooms/${roomId}/check-availability`, { params: { day_order: dayOrder, period_number: periodNumber } }),
  getOccupancy: (params) => api.get('/rooms/occupancy', { params }),
}


export const dayOrderApi = {
  getRange: (start, end) => api.get('/day-order-calendar/', { params: { start, end } }),
  bulkSet: (entries) => api.post('/day-order-calendar/bulk-set', entries),
  resolve: (params) => api.get('/day-order-calendar/resolve', { params }), // { date }
}

// New: Academic Calendar & Holiday Management
export const academicCalendarApi = {
  // Academic years
  listAcademicYears: () => api.get('/academic-calendar/academic-years'),
  createAcademicYear: (data) => api.post('/academic-calendar/academic-years', data),

  // Semesters
  listSemesters: (academicYearId) => api.get('/academic-calendar/semesters', { params: academicYearId ? { academic_year_id: academicYearId } : {} }),
  createSemester: (data) => api.post('/academic-calendar/semesters', data),

  // Calendar days (holidays + day order)
  getRange: (start, end) => api.get('/academic-calendar/days', { params: { start, end } }),
  getDay: (date) => api.get(`/academic-calendar/days/${date}`),
  markDay: (data) => api.post('/academic-calendar/days/mark', data),
  bulkMarkDays: (data) => api.post('/academic-calendar/days/bulk-mark', data),
  assignDayOrder: (data) => api.post('/academic-calendar/days/day-order/assign', data),
  skipDayOrder: (data) => api.post('/academic-calendar/days/day-order/skip', data),
  clearOverride: (date) => api.delete(`/academic-calendar/days/${date}/override`),
  deleteDay: (date) => api.delete(`/academic-calendar/days/${date}`),

  // Resolve
  resolve: (date) => api.get('/academic-calendar/resolve', { params: { date } }),

  // Reports
  workingDayReport: (start, end) => api.get('/academic-calendar/reports/working-days', { params: { start, end } }),
  holidayReport: (start, end) => api.get('/academic-calendar/reports/holidays', { params: { start, end } }),
  dayOrderReport: (start, end) => api.get('/academic-calendar/reports/day-orders', { params: { start, end } }),
  facultyWorkloadReport: () => api.get('/academic-calendar/reports/faculty-workload'),

  // Today / Home summary
  todaySummary: (date) => api.get('/academic-calendar/today-summary', { params: date ? { date } : {} }),
  myTodaySummary: (date) => api.get('/academic-calendar/my-today-summary', { params: date ? { date } : {} }),
}

export const leavesApi = {
  apply: (data) => api.post('/leaves/', data),
  applyBatch: (data) => api.post('/leaves/batch', data),
  myLeaves: () => api.get('/leaves/my'),
  all: () => api.get('/leaves/'),
  approve: (id) => api.patch(`/leaves/${id}/approve`),
  reject: (id) => api.patch(`/leaves/${id}/reject`),
  bulkApprove: (leaveIds) => api.post('/leaves/bulk-approve', { leave_ids: leaveIds }),
  bulkReject: (leaveIds) => api.post('/leaves/bulk-reject', { leave_ids: leaveIds }),
  assignSubstitute: (id, substituteId, filters = {}, overrideLimit = false) => api.post(`/leaves/${id}/assign`, { substitute_teacher_id: substituteId, override_substitution_limit: overrideLimit }, { params: filters }),
  freeTeachers: (id, filters = {}) => api.get(`/leaves/${id}/free-teachers`, { params: filters }),
  // Autonomous Substitution Engine
  recommendations: (id, limit = 5, filters = {}) => api.get(`/leaves/${id}/recommendations`, { params: { limit, ...filters } }),
  assignRecommended: (id, substituteId, filters = {}, overrideLimit = false) => api.post(`/leaves/${id}/assign-recommended`, { substitute_teacher_id: substituteId, override_substitution_limit: overrideLimit }, { params: filters }),
  overrideSubstitute: (id, newSubstituteId, filters = {}, overrideLimit = false) => api.post(`/leaves/${id}/override`, { new_substitute_teacher_id: newSubstituteId, override_substitution_limit: overrideLimit }, { params: filters }),
  undoAssignment: (id) => api.post(`/leaves/${id}/undo-assignment`),
  setLock: (id, locked) => api.post(`/leaves/${id}/lock`, { locked }),
  cancel: (id) => api.post(`/leaves/${id}/cancel`),
  adminCancel: (id, reason) => api.post(`/leaves/${id}/admin-cancel`, { reason }),
  cancelImpact: (id) => api.get(`/leaves/${id}/cancel-impact`),
  adminCreate: (data) => api.post('/leaves/admin-create', data),
  slotCandidates: (params) => api.get('/leaves/slot-candidates', { params }),
  evaluatePolicy: (data) => api.post('/leaves/evaluate-policy', data),
  approveWithException: (id, data) => api.patch(`/leaves/${id}/approve-with-exception`, data),
}

export const policyEnforcementApi = {
  getMode: () => api.get('/policy-settings/enforcement-mode'),
  setMode: (data) => api.patch('/policy-settings/enforcement-mode', data),
  getAudit: () => api.get('/policy-settings/enforcement-mode/audit'),
  getComplianceReport: () => api.get('/policy-settings/enforcement-mode/compliance-report'),
}

export const leavePoliciesApi = {
  getActive: () => api.get('/leave-policies/active'),
  getActivePolicies: () => api.get('/leave-policies/active'),
  getById: (id) => api.get(`/leave-policies/${id}`),
  update: (id, data) => api.put(`/leave-policies/${id}`, data),
  validate: (data) => api.post('/leaves/validate', data),
}

export const leaveBalancesApi = {
  getMyBalances: (academicYear) => api.get('/leave-balances/me', { params: academicYear ? { academic_year: academicYear } : {} }),
  getMyPolicyBalance: (leaveType, academicYear) => api.get(`/leave-balances/me/${leaveType}`, { params: academicYear ? { academic_year: academicYear } : {} }),
  getActivePolicies: () => api.get('/leave-policies/active'),
  getDepartmentOverview: (deptIdOrParams, maybeAy) => {
    let params = {}
    if (typeof deptIdOrParams === 'object' && deptIdOrParams !== null) {
      params = deptIdOrParams
    } else {
      if (deptIdOrParams !== undefined && deptIdOrParams !== null) params.department_id = deptIdOrParams
      if (maybeAy) params.academic_year = maybeAy
    }
    return api.get('/leave-balances/department', { params })
  },
  getDepartmentTeacherDetail: (teacherId, academicYear) => api.get(`/leave-balances/department/${teacherId}`, { params: academicYear ? { academic_year: academicYear } : {} }),
  getTeacherLedger: (teacherId, params) => api.get(`/leave-balances/${teacherId}/ledger`, { params }),
  adjustBalance: (teacherIdOrPayload, maybeData) => {
    if (typeof teacherIdOrPayload === 'object' && teacherIdOrPayload !== null) {
      const { teacher_id, policy_id, days, change, reason } = teacherIdOrPayload
      return api.post(`/leave-balances/${teacher_id}/adjust`, {
        policy_id: Number(policy_id),
        change: change !== undefined ? Number(change) : Number(days),
        reason: reason || '',
      })
    }
    const data = maybeData || {}
    const changeVal = data.change !== undefined ? data.change : data.days
    return api.post(`/leave-balances/${teacherIdOrPayload}/adjust`, {
      policy_id: Number(data.policy_id),
      change: Number(changeVal),
      reason: data.reason || '',
    })
  },
  consumeLeave: (leaveId) => api.post(`/leaves/${leaveId}/consume`),
  consumeDueLeaves: () => api.post('/leaves/consume-due'),
}

export const campusOperationsApi = {
  getMode: () => api.get('/campus-operations/mode'),
  setMode: (data) => api.put('/campus-operations/mode', data),
  myPreferences: () => api.get('/campus-operations/preferences/me'),
  updateMyPreferences: (data) => api.put('/campus-operations/preferences/me', data),
  teacherPreferences: (teacherId) => api.get(`/campus-operations/preferences/${teacherId}`),
  updateTeacherPreferences: (teacherId, data) => api.put(`/campus-operations/preferences/${teacherId}`, data),
  bulkUpdateTeacherPreferences: (data) => api.put('/campus-operations/preferences/bulk-override', data),
  getSystemAnalytics: () => api.get('/campus-operations/system-analytics'),
  runDryRun: (data) => api.post('/campus-operations/dry-run', data),
  bulkConfigure: (data) => api.post('/campus-operations/bulk-config', data),
  getCrossDepartmentSubstitutions: () => api.get('/campus-operations/cross-department-substitutions'),
  setCrossDepartmentSubstitutions: (enabled) => api.put('/campus-operations/cross-department-substitutions', null, { params: { enabled } }),
}

export const notificationsApi = {
  list: (unreadOnly = false) => api.get('/notifications/', { params: { unread_only: unreadOnly } }),
  unreadCount: () => api.get('/notifications/unread-count'),
  markRead: (id) => api.patch(`/notifications/${id}/read`),
  markAllRead: () => api.patch('/notifications/read-all'),
  clearAll: () => api.delete('/notifications/'),
  delete: (id) => api.delete(`/notifications/${id}`),
  vapidPublicKey: () => api.get('/notifications/vapid-public-key'),
  subscribe: (subscription) => api.post('/notifications/subscribe', subscription),
  unsubscribe: (payload) => api.post('/notifications/unsubscribe', payload),
  testPush: () => api.post('/notifications/test-push'),
}

export const creditsApi = {
  myTransactions: () => api.get('/credits/my/transactions'),
  allTransactions: () => api.get('/credits/transactions'),
  report: () => api.get('/credits/report'),
  adjust: (data) => api.post('/credits/adjust', data), // data: { teacher_id, change, reason, category? }
}

export const teacherSubstitutionApi = {
  enabled: () => api.get('/teacher/substitution/enabled'),
  myLeaves: () => api.get('/teacher/substitution/my-leaves'),
  candidates: (leaveId, params = {}) => api.get(`/teacher/substitution/leave/${leaveId}/candidates`, { params }),
  freeTeachers: (leaveId, params = {}) => api.get(`/teacher/substitution/leave/${leaveId}/free-teachers`, { params }),
  assign: (leaveId, substituteId, params = {}, overrideLimit = false) => api.post(`/teacher/substitution/leave/${leaveId}/assign/${substituteId}`, null, { params: { ...params, override_substitution_limit: overrideLimit } }),
  override: (leaveId, substituteId, params = {}, overrideLimit = false) => api.put(`/teacher/substitution/leave/${leaveId}/override/${substituteId}`, null, { params: { ...params, override_substitution_limit: overrideLimit } }),
  undoAssignment: (leaveId) => api.post(`/teacher/substitution/leave/${leaveId}/undo-assignment`),
  lock: (leaveId, locked) => api.post(`/teacher/substitution/leave/${leaveId}/lock`, { locked }),
  clearAllAssignments: () => api.delete('/teacher/substitution/clear-all-assignments'),
  resetPreferences: () => api.delete('/teacher/substitution/reset-preferences'),
}

export const teachersModeApi = {
  getConfig: () => api.get('/teacher/substitution/config'),
  updateConfig: (data) => api.put('/teacher/substitution/config', data),
}

export const substitutionsApi = {
  getToday: (dateStr) => api.get('/substitutions/today', { params: dateStr ? { date: dateStr } : {} }),
}

export const managersApi = {
  list: () => api.get('/admin/managers'),
  create: (data) => api.post('/admin/managers', data),
  get: (id) => api.get(`/admin/managers/${id}`),
  update: (id, data) => api.put(`/admin/managers/${id}`, data),
  delete: (id) => api.delete(`/admin/managers/${id}`),
}

export const operationalStaffApi = {
  getStats: () => api.get('/manager/dashboard'),
  list: (params) => api.get('/manager/staff', { params }),
  create: (data) => api.post('/manager/staff', data),
  get: (id) => api.get(`/manager/staff/${id}`),
  update: (id, data) => api.put(`/manager/staff/${id}`, data),
  toggleStatus: (id, status) => api.patch(`/manager/staff/${id}/status`, null, { params: { employment_status: status } }),
  delete: (id) => api.delete(`/manager/staff/${id}`),
  getLabs: () => api.get('/manager/labs'),
}

export const staffPortalApi = {
  getMyProfile: () => api.get('/staff/me'),
  getDashboard: (params) => api.get('/staff/dashboard', { params }),
  applyLeave: (data) => api.post('/staff/leaves', data),
  getMyLeaves: (params) => api.get('/staff/leaves', { params }),
  cancelLeave: (id) => api.delete(`/staff/leaves/${id}`),
  getMyLedger: () => api.get('/staff/ledger'),
}

export const managerLeavesApi = {
  list: (params) => api.get('/manager/leaves', { params }),
  approve: (id, remarks) => api.post(`/manager/leaves/${id}/approve`, { approval_remarks: remarks }),
  reject: (id, remarks) => api.post(`/manager/leaves/${id}/reject`, { approval_remarks: remarks }),
  getCredits: (params) => api.get('/manager/credits', { params }),
  getStaffLedger: (staffId) => api.get(`/manager/credits/${staffId}/ledger`),
  adjustCredit: (data) => api.post('/manager/credits/adjust', data),
  updateQuota: (data) => api.post('/manager/credits/quota', data),
}

export const governanceApi = {
  getOverview: () => api.get('/governance/overview'),
  search: (q) => api.get('/governance/search', { params: { q } }),
  getCandidates: (leaveId) => api.get(`/governance/candidates/${leaveId}`),
  emergencyOverride: (data) => api.post('/governance/emergency-override', data),
  assignSubstitute: (data) => api.post('/governance/assign-substitute', data),
}

export const studentAttendanceApi = {
  getTodaySchedule: (date) => api.get('/student-attendance/today', { params: date ? { target_date: date } : {} }),
  getClassRoster: (classId) => api.get(`/student-attendance/classes/${classId}/roster`),
  getSession: (sessionId) => api.get(`/student-attendance/sessions/${sessionId}`),
  createSession: (data) => api.post('/student-attendance/sessions', data),
  submitAttendance: (sessionId, data) => api.post(`/student-attendance/sessions/${sessionId}/submit`, data),
  emergencyAttendance: (data) => api.post('/student-attendance/emergency', data),
  correctAttendance: (sessionId, studentId, data) => api.patch(`/student-attendance/sessions/${sessionId}/students/${studentId}`, data),
  getHodOverview: (date) => api.get('/student-attendance/hod/overview', { params: date ? { target_date: date } : {} }),
  syncOfflineBatch: (data) => api.post('/student-attendance/sync', data),

  // Principal & Institutional Governance Endpoints
  getPrincipalOverview: (date, deptId) => {
    const params = {}
    if (date) params.target_date = date
    if (deptId) params.department_id = deptId
    return api.get('/student-attendance/principal/overview', { params })
  },
  getPrincipalSessions: (params) => api.get('/student-attendance/principal/sessions', { params }),
  getClassPeriodMatrix: (classId, date) => api.get(`/student-attendance/principal/classes/${classId}/matrix`, { params: date ? { target_date: date } : {} }),
  getStudentProfile: (studentId, params) => api.get(`/student-attendance/principal/students/${studentId}`, { params }),
  getTeacherCompliance: (params) => api.get('/student-attendance/principal/teacher-compliance', { params }),
  getPrincipalExceptions: (params) => api.get('/student-attendance/principal/exceptions', { params }),
  adminLockSession: (sessionId, data) => api.post(`/student-attendance/principal/sessions/${sessionId}/lock`, data),
  adminOverrideAttendance: (sessionId, studentId, data) => api.post(`/student-attendance/principal/sessions/${sessionId}/students/${studentId}/override`, data),
  exportReport: (params) => api.get('/student-attendance/principal/export', { params, responseType: 'blob' }),
  getLiveAbsentees: (params) => api.get('/student-attendance/absentees/live', { params }),
  getClassEodAttendance: (classId, params) => api.get(`/student-attendance/classes/${classId}/eod-summary`, { params }),
}

export const intelligenceApi = {
  getLive: (params) => api.get('/intelligence/live', { params }),
  getEvents: (params) => api.get('/intelligence/events', { params }),
  getEventDetail: (id) => api.get(`/intelligence/events/${id}`),
  acknowledgeEvent: (id) => api.patch(`/intelligence/events/${id}/acknowledge`),
}

export const campusStructureApi = {
  // Tree & Dashboard
  getTree: () => api.get('/campus-structure/tree'),
  getMetrics: () => api.get('/campus-structure/metrics'),
  search: (q) => api.get('/campus-structure/search', { params: { q } }),

  // Blocks
  listBlocks: (activeOnly = true) => api.get('/campus-structure/blocks', { params: { is_active_only: activeOnly } }),
  createBlock: (data) => api.post('/campus-structure/blocks', data),
  updateBlock: (id, data) => api.put(`/campus-structure/blocks/${id}`, data),
  deleteBlock: (id) => api.delete(`/campus-structure/blocks/${id}`),
  duplicateBlock: (id, data) => api.post(`/campus-structure/blocks/${id}/duplicate`, data),

  // Floors
  listFloors: (blockId) => api.get(`/campus-structure/blocks/${blockId}/floors`),
  createFloor: (data) => api.post('/campus-structure/floors', data),

  // Room Generation & Assignment
  previewRooms: (data) => api.post('/campus-structure/preview-rooms', data),
  generateRooms: (data) => api.post('/campus-structure/generate-rooms', data),
  smartAutofill: (data) => api.post('/campus-structure/smart-autofill', data),
  bulkAssign: (data) => api.post('/campus-structure/rooms/bulk-assign', data),
  bulkAssignFloorDepartment: (floorId, data) => api.post(`/campus-structure/floors/${floorId}/bulk-assign-department`, data),
  bulkAssignBlockDepartment: (blockId, data) => api.post(`/campus-structure/blocks/${blockId}/bulk-assign-department`, data),
  allocateBlockDepartments: (blockId, data) => api.post(`/campus-structure/blocks/${blockId}/allocate-departments`, data),
  configureBlockDuties: (blockId, data) => api.post(`/campus-structure/blocks/${blockId}/duties/configure-and-assign`, data),

  // Export / Import
  exportCsv: () => api.get('/campus-structure/export', { responseType: 'blob' }),
  validateImport: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return api.post('/campus-structure/import/validate', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
  },
  commitImport: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return api.post('/campus-structure/import/commit', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
  },
}

export const campusDutiesApi = {
  getMyDuties: (params) => api.get('/campus-duties/my', { params }),
  listDuties: (params) => api.get('/campus-duties', { params }),
  getDuty: (id) => api.get(`/campus-duties/${id}`),
  createDuty: (data) => api.post('/campus-duties', data),
  generateDiscipline: (data) => api.post('/campus-duties/generate-discipline', data),
  generateWingDuties: (data) => api.post('/campus-duties/generate-wing-duties', data),
  generateExamDuties: (data) => api.post('/campus-duties/generate-exam-duties', data),
  // Autonomous 6-day-order schedule generation & governance toggle
  autonomousActivate: (data) => api.post('/campus-duties/autonomous-activate', data),
  getNext6DayOrders: (params) => api.get('/campus-duties/next-6-day-orders', { params }),
  toggleAutonomousSchedule: (data) => api.post('/campus-duties/autonomous-toggle', data),
  getCandidates: (dutyId) => api.get(`/campus-duties/${dutyId}/candidates`),
  autoAssign: (dutyId) => api.post(`/campus-duties/${dutyId}/auto-assign`),
  autoAssignAll: (data) => api.post('/campus-duties/auto-assign-all', data),
  manualAssign: (dutyId, data) => api.post(`/campus-duties/${dutyId}/assign`, data),
  overrideAssignment: (assignmentId, data) => api.post(`/campus-duties/assignments/${assignmentId}/override`, data),
  setLock: (dutyId, data) => api.post(`/campus-duties/${dutyId}/lock`, data),
  replaceTeacher: (assignmentId, data) => api.post(`/campus-duties/assignments/${assignmentId}/replace`, data),
  getMetrics: (params) => api.get('/campus-duties/metrics', { params }),
  getAreas: () => api.get('/campus-duties/areas'),
  createArea: (data) => api.post('/campus-duties/areas', data),
  getBreakPeriods: (params) => api.get('/campus-duties/break-periods', { params }),
  createBreakPeriod: (data) => api.post('/campus-duties/break-periods', data),
  updateBreakPeriod: (id, data) => api.put(`/campus-duties/break-periods/${id}`, data),
  deleteBreakPeriod: (id) => api.delete(`/campus-duties/break-periods/${id}`),
  resetBreakPeriods: () => api.post('/campus-duties/reset-break-periods'),
  triggerAutoReplace: (targetDate) => api.post('/campus-duties/auto-replace-absent', { target_date: targetDate }),
  resetDuty: (dutyId) => api.post(`/campus-duties/${dutyId}/reset`),
  toggleDutyActive: (dutyId) => api.post(`/campus-duties/${dutyId}/toggle-active`),
  deleteDuty: (dutyId) => api.delete(`/campus-duties/${dutyId}`),
  bulkDelete: (data) => api.post('/campus-duties/bulk-delete', data),
  bulkReset: (data) => api.post('/campus-duties/bulk-reset', data),
  getRules: () => api.get('/campus-duties/rules'),
  updateRules: (data) => api.put('/campus-duties/rules', data),
}

export const triggerBlobDownload = (blobData, filename, mimeType = 'text/csv;charset=utf-8;') => {
  const blob = blobData instanceof Blob ? blobData : new Blob([blobData], { type: mimeType })
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  window.URL.revokeObjectURL(url)
}

export const dataImportService = {
  getModules: () => api.get('/data-import/modules'),
  getDependencyOrder: () => api.get('/data-import/dependency-order'),
  getDashboard: () => api.get('/data-import/dashboard'),
  getTemplateUrl: (moduleId, format = 'xlsx') =>
    `/api/data-import/modules/${moduleId}/template?format=${format}`,
  downloadTemplate: async (moduleId, format = 'xlsx') => {
    const res = await api.get(`/data-import/modules/${moduleId}/template`, {
      params: { format },
      responseType: 'blob',
    })
    const mimeType = format === 'xlsx'
      ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
      : 'text/csv;charset=utf-8;'
    triggerBlobDownload(res.data, `${moduleId}_template.${format}`, mimeType)
  },
  inspectFile: (formData) => api.post('/data-import/inspect', formData, { headers: { 'Content-Type': 'multipart/form-data' } }),
  validateData: (formData) => api.post('/data-import/validate', formData, { headers: { 'Content-Type': 'multipart/form-data' } }),
  executeImport: (formData) => api.post('/data-import/execute', formData, { headers: { 'Content-Type': 'multipart/form-data' } }),
  getBatches: (params) => api.get('/data-import/batches', { params }),
  getBatchDetails: (batchUuid) => api.get(`/data-import/batches/${batchUuid}`),
  getBatchRows: (batchUuid, params) => api.get(`/data-import/batches/${batchUuid}/rows`, { params }),
  getReportUrl: (batchUuid, type = 'all') =>
    `/api/data-import/batches/${batchUuid}/report?type=${type}`,
  downloadReport: async (batchUuid, type = 'all') => {
    const res = await api.get(`/data-import/batches/${batchUuid}/report`, {
      params: { type },
      responseType: 'blob',
    })
    triggerBlobDownload(res.data, `import_report_${batchUuid.slice(0, 8)}_${type}.csv`, 'text/csv;charset=utf-8;')
  },
  rollbackBatch: (batchUuid) => api.post(`/data-import/batches/${batchUuid}/rollback`),
  getSavedMappings: (params) => api.get('/data-import/saved-mappings', { params }),
  saveMapping: (data) => api.post('/data-import/saved-mappings', data),
}





