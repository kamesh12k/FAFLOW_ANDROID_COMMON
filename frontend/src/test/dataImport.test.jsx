import React from 'react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, act } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import ImportCenter from '../pages/admin/import/ImportCenter'
import ImportHistory from '../pages/admin/import/ImportHistory'
import { dataImportService } from '../api/services'
import { ToastProvider } from '../components/ui/Toast'

vi.mock('../api/services', () => ({
  dataImportService: {
    getModules: vi.fn(),
    getDependencyOrder: vi.fn(),
    getDashboard: vi.fn(),
    getBatches: vi.fn(),
    getBatchDetails: vi.fn(),
    getBatchRows: vi.fn(),
    getReportUrl: vi.fn(),
    getTemplateUrl: vi.fn(),
    downloadTemplate: vi.fn(),
    downloadReport: vi.fn(),
    inspectFile: vi.fn(),
    validateData: vi.fn(),
    executeImport: vi.fn(),
    rollbackBatch: vi.fn(),
  },
}))

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 1, username: 'admin', role: 'system_admin' },
    isSystemAdmin: true,
  }),
}))

describe('Advanced Data Import Module - Frontend', () => {
  const mockModules = [
    {
      id: 'departments',
      label: 'Departments',
      category: 'institutional_structure',
      category_label: 'Institutional Structure',
      description: 'Academic and administrative departments',
      prerequisites: [],
      unique_keys: ['code'],
      fields: [
        { name: 'code', label: 'Code', type: 'string', required: true, is_unique: true, aliases: [] },
        { name: 'name', label: 'Name', type: 'string', required: true, is_unique: false, aliases: [] },
      ],
      sample_data: { code: 'CSE', name: 'Computer Science' },
      allow_update: true,
      supports_rollback: true,
    },
    {
      id: 'classes',
      label: 'Classes & Sections',
      category: 'academic_operations',
      category_label: 'Academic Operations',
      description: 'Class cohorts by department, semester and section',
      prerequisites: ['departments'],
      unique_keys: ['department_code', 'name', 'section', 'batch'],
      fields: [],
      sample_data: {},
      allow_update: true,
      supports_rollback: true,
    },
  ]

  const mockDashboard = {
    total_batches: 5,
    completed_batches: 4,
    warning_batches: 1,
    failed_batches: 0,
    records_imported_total: 125,
    records_created_total: 100,
    records_updated_total: 25,
    recent_batches: [],
  }

  const mockBatches = [
    {
      id: 1,
      batch_uuid: 'b0123456-789a-bcde-f012-3456789abcde',
      module_name: 'departments',
      file_name: 'depts.csv',
      file_format: 'csv',
      import_mode: 'insert_only',
      status: 'completed',
      total_rows: 10,
      valid_rows: 10,
      created_count: 10,
      updated_count: 0,
      skipped_count: 0,
      error_count: 0,
      warning_count: 0,
      created_at: '2026-10-01T12:00:00Z',
    },
  ]

  beforeEach(() => {
    vi.clearAllMocks()
    dataImportService.getModules.mockResolvedValue({ data: mockModules })
    dataImportService.getDependencyOrder.mockResolvedValue({ data: ['departments', 'classes'] })
    dataImportService.getDashboard.mockResolvedValue({ data: mockDashboard })
    dataImportService.getBatches.mockResolvedValue({ data: mockBatches })
    dataImportService.getTemplateUrl.mockImplementation((mod, fmt) => `/api/data-import/modules/${mod}/template?format=${fmt}`)
  })

  it('renders Import Center with real metrics and module cards', async () => {
    render(
      <MemoryRouter>
        <ToastProvider>
          <ImportCenter />
        </ToastProvider>
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('Institutional Data Import Center')).toBeInTheDocument()
      expect(screen.getByText('Departments')).toBeInTheDocument()
      expect(screen.getByText('Classes & Sections')).toBeInTheDocument()
    })

    // Verify KPI card
    expect(screen.getByText('Total Batches')).toBeInTheDocument()
    expect(screen.getByText('5')).toBeInTheDocument()
  })

  it('triggers authenticated download when template button is clicked', async () => {
    dataImportService.downloadTemplate.mockResolvedValue({})
    render(
      <MemoryRouter>
        <ToastProvider>
          <ImportCenter />
        </ToastProvider>
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('Departments')).toBeInTheDocument()
    })

    const excelBtns = screen.getAllByTitle('Download Excel Template')
    expect(excelBtns.length).toBeGreaterThan(0)
    await act(async () => {
      excelBtns[0].click()
    })

    expect(dataImportService.downloadTemplate).toHaveBeenCalledWith('departments', 'xlsx')
  })

  it('renders Import History table with batches', async () => {
    render(
      <MemoryRouter>
        <ToastProvider>
          <ImportHistory />
        </ToastProvider>
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('Import History & Audit Logs')).toBeInTheDocument()
      expect(screen.getByText('depts.csv')).toBeInTheDocument()
    })
  })

  it('renders HOD scope banner and restricts root modules for Secondary Admins', async () => {
    // Re-mock useAuth to return HOD secondary admin
    const authModule = await import('../context/AuthContext')
    const originalUseAuth = authModule.useAuth
    vi.spyOn(authModule, 'useAuth').mockReturnValue({
      user: { id: 2, username: 'cse_hod', role: 'admin', admin_level: 'secondary_admin', department: 'Computer Science' },
      isSecondaryAdmin: true,
      isSystemAdmin: false,
      isSuperAdmin: false,
    })

    render(
      <MemoryRouter>
        <ToastProvider>
          <ImportCenter />
        </ToastProvider>
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText(/Department Head \(HOD\) Access/i)).toBeInTheDocument()
      expect(screen.getByText(/Computer Science/i)).toBeInTheDocument()
      expect(screen.getAllByText('System Admin Only').length).toBeGreaterThan(0)
    })
  })
})
