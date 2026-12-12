import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import {
  PageHeader, Breadcrumbs, StatCard, Card, Button, StatusBadge, Badge,
  Spinner, EmptyState, Modal
} from '../../../components/ui'
import {
  DownloadIcon, PlusIcon, RefreshIcon, DatabaseIcon, DocIcon,
  CheckCircleIcon, AlertTriangleIcon, ChevronRightIcon, SparklesIcon,
  UsersIcon, BookIcon, BuildingIcon, DoorIcon, AcademicCapIcon, CalIcon,
  ShieldIcon
} from '../../../components/icons'
import { useAuth } from '../../../context/AuthContext'
import { dataImportService } from '../../../api/services'
import { useToast } from '../../../components/ui/Toast'
import ImportWizardModal from './ImportWizardModal'
import BatchDetailDrawer from './BatchDetailDrawer'

const ROOT_MODULES = ['departments', 'academic_years', 'semesters', 'campus_blocks']

export default function ImportCenter() {
  const { user, isSecondaryAdmin, isSystemAdmin, isSuperAdmin } = useAuth()
  const { addToast } = useToast()
  const [loading, setLoading] = useState(true)
  const [modules, setModules] = useState([])
  const [dependencyOrder, setDependencyOrder] = useState([])
  const [dashboardStats, setDashboardStats] = useState(null)

  // Filters
  const [selectedCategory, setSelectedCategory] = useState('all')
  const [searchQuery, setSearchQuery] = useState('')

  // Modals & Drawers
  const [wizardOpen, setWizardOpen] = useState(false)
  const [wizardModuleId, setWizardModuleId] = useState(null)
  const [selectedBatchUuid, setSelectedBatchUuid] = useState(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [showDependencyModal, setShowDependencyModal] = useState(false)
  const [downloadingModule, setDownloadingModule] = useState(null)

  const handleDownloadTemplate = async (moduleId, format) => {
    const key = `${moduleId}-${format}`
    try {
      setDownloadingModule(key)
      await dataImportService.downloadTemplate(moduleId, format)
      addToast({
        type: 'success',
        message: `${format.toUpperCase()} template downloaded.`
      })
    } catch (err) {
      addToast({
        type: 'error',
        message: `Failed to download ${format.toUpperCase()} template: ${err.response?.data?.detail || err.message}`
      })
    } finally {
      setDownloadingModule(null)
    }
  }

  const fetchData = async () => {
    setLoading(true)
    try {
      const [modulesRes, orderRes, dashRes] = await Promise.all([
        dataImportService.getModules(),
        dataImportService.getDependencyOrder(),
        dataImportService.getDashboard(),
      ])
      setModules(modulesRes.data)
      setDependencyOrder(orderRes.data)
      setDashboardStats(dashRes.data)
    } catch (err) {
      addToast({ type: 'error', message: 'Failed to load import center data.' })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchData()
  }, [])

  const categories = [
    { id: 'all', label: 'All Modules' },
    { id: 'institutional_structure', label: 'Institutional Structure' },
    { id: 'people_and_enrollment', label: 'People & Enrollment' },
    { id: 'academic_operations', label: 'Academic Operations' },
    { id: 'academic_records', label: 'Academic Records' },
  ]

  const filteredModules = modules.filter((m) => {
    const matchesCategory = selectedCategory === 'all' || m.category === selectedCategory
    const matchesSearch =
      m.label.toLowerCase().includes(searchQuery.toLowerCase()) ||
      m.description.toLowerCase().includes(searchQuery.toLowerCase()) ||
      m.id.toLowerCase().includes(searchQuery.toLowerCase())
    return matchesCategory && matchesSearch
  })

  const openWizardForModule = (moduleId) => {
    setWizardModuleId(moduleId)
    setWizardOpen(true)
  }

  const openBatchDrawer = (uuid) => {
    setSelectedBatchUuid(uuid)
    setDrawerOpen(true)
  }

  return (
    <div className="space-y-6">
      <Breadcrumbs
        links={[
          { label: 'Home', to: '/admin/dashboard' },
          { label: 'Data Management' },
          { label: 'Import Center' },
        ]}
      />

      <PageHeader
        title="Institutional Data Import Center"
        description="Centralized, dependency-aware data import and validation system for institutional rosters, calendars, and academic records."
        actions={
          <div className="flex items-center space-x-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setShowDependencyModal(true)}
            >
              <SparklesIcon className="w-3.5 h-3.5 mr-1.5" /> Dependency Guide
            </Button>
            <Link to="/admin/import/history">
              <Button variant="outline" size="sm">
                <DocIcon className="w-3.5 h-3.5 mr-1.5" /> Import History
              </Button>
            </Link>
            <Button
              variant="primary"
              size="sm"
              onClick={() => {
                setWizardModuleId(null)
                setWizardOpen(true)
              }}
            >
              <PlusIcon className="w-3.5 h-3.5 mr-1.5" /> Start New Import
            </Button>
          </div>
        }
      />

      {/* Department Head (HOD) Access Scope Banner */}
      {isSecondaryAdmin && (
        <div className="bg-primary-50 border border-primary-200 rounded-lg p-3.5 flex items-start space-x-3 text-xs text-primary-900">
          <ShieldIcon className="w-5 h-5 text-primary-700 flex-shrink-0 mt-0.5" />
          <div>
            <span className="font-bold text-primary-950">
              Department Head (HOD) Access — Scoped to Department: {user?.department || 'Department Scoped'}
            </span>
            <p className="mt-0.5 text-primary-800">
              You are authorized to import and validate faculty, student rosters, courses, class schedules, and attendance records for your department. Institutional infrastructure (departments, academic years, semesters, blocks) is restricted to System Administrators.
            </p>
          </div>
        </div>
      )}

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <StatCard
          label="Total Batches"
          value={dashboardStats?.total_batches ?? (loading ? '...' : 0)}
          sub="All historical batches"
          accent="navy"
        />
        <StatCard
          label="Successful Imports"
          value={dashboardStats?.completed_batches ?? (loading ? '...' : 0)}
          sub="100% clean imports"
          accent="emerald"
        />
        <StatCard
          label="Requires Attention"
          value={dashboardStats?.warning_batches ?? (loading ? '...' : 0)}
          sub="Completed w/ warnings"
          accent="amber"
        />
        <StatCard
          label="Failed Imports"
          value={dashboardStats?.failed_batches ?? (loading ? '...' : 0)}
          sub="Aborted or rolled back"
          accent="rose"
        />
        <StatCard
          label="Records Imported"
          value={dashboardStats?.records_imported_total ?? (loading ? '...' : 0)}
          sub="Created + updated"
          accent="indigo"
        />
      </div>

      {/* Category Tabs & Search Bar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3 border-b border-slate-200 pb-3">
        <div className="flex items-center space-x-1 overflow-x-auto w-full sm:w-auto">
          {categories.map((cat) => (
            <button
              key={cat.id}
              onClick={() => setSelectedCategory(cat.id)}
              className={`text-xs px-3.5 py-1.5 rounded-lg font-bold transition-all whitespace-nowrap ${
                selectedCategory === cat.id
                  ? 'bg-primary-600 text-white shadow-sm'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              {cat.label}
            </button>
          ))}
        </div>

        <div className="w-full sm:w-64">
          <input
            type="text"
            placeholder="Search modules..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full text-xs rounded-lg border border-slate-300 px-3 py-1.5 bg-white focus:ring-1 focus:ring-primary-500 focus:border-primary-500"
          />
        </div>
      </div>

      {/* Module Cards Grid */}
      {loading ? (
        <div className="py-20 text-center">
          <Spinner size="lg" className="mx-auto mb-2" />
          <p className="text-xs text-slate-500 font-semibold">Loading supported import modules...</p>
        </div>
      ) : filteredModules.length === 0 ? (
        <EmptyState
          title="No Modules Found"
          message="No import modules match your search query."
          icon={<DatabaseIcon className="w-10 h-10 text-slate-300 mx-auto mb-2" />}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredModules.map((m) => {
            const orderIndex = dependencyOrder.indexOf(m.id) + 1
            return (
              <Card
                key={m.id}
                className="p-4 flex flex-col justify-between hover:shadow-md transition-shadow border-slate-200"
              >
                <div className="space-y-2.5">
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="flex items-center space-x-1.5">
                        <span className="w-5 h-5 rounded-full bg-slate-100 text-slate-700 text-[10px] font-bold flex items-center justify-center font-mono">
                          {orderIndex > 0 ? orderIndex : '•'}
                        </span>
                        <h4 className="text-sm font-extrabold text-slate-900">{m.label}</h4>
                      </div>
                      <span className="text-[11px] text-slate-400 font-mono mt-0.5 block">{m.id}</span>
                    </div>
                    <div className="flex flex-col items-end space-y-1">
                      <Badge variant={m.category === 'institutional_structure' ? 'info' : 'neutral'}>
                        {m.category_label}
                      </Badge>
                      {isSecondaryAdmin && ROOT_MODULES.includes(m.id) && (
                        <span className="text-[10px] font-bold text-amber-700 bg-amber-50 border border-amber-200 px-1.5 py-0.5 rounded">
                          System Admin Only
                        </span>
                      )}
                    </div>
                  </div>

                  <p className="text-xs text-slate-600 leading-relaxed">{m.description}</p>

                  {/* Prerequisites */}
                  <div className="space-y-1">
                    <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                      Prerequisites:
                    </span>
                    {m.prerequisites.length === 0 ? (
                      <span className="text-[11px] text-emerald-700 font-semibold">None (Root Entity)</span>
                    ) : (
                      <div className="flex flex-wrap gap-1">
                        {m.prerequisites.map((p) => (
                          <span
                            key={p}
                            className="text-[10px] font-mono bg-slate-100 text-slate-700 px-2 py-0.5 rounded border border-slate-200"
                          >
                            {p}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Unique Keys */}
                  <div className="space-y-1">
                    <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                      Unique Match Key:
                    </span>
                    <span className="text-[11px] font-mono text-slate-600 bg-slate-50 px-2 py-0.5 rounded border border-slate-100 inline-block">
                      {m.unique_keys.join(' + ') || 'Auto'}
                    </span>
                  </div>
                </div>

                {/* Card Actions */}
                <div className="pt-4 mt-4 border-t border-slate-100 flex items-center justify-between">
                  <div className="flex items-center space-x-1.5">
                    <button
                      type="button"
                      onClick={() => handleDownloadTemplate(m.id, 'xlsx')}
                      disabled={downloadingModule === `${m.id}-xlsx`}
                      className="text-[11px] font-bold text-slate-700 hover:text-primary-700 bg-slate-50 hover:bg-slate-100 disabled:opacity-50 px-2.5 py-1.5 rounded border border-slate-200 flex items-center cursor-pointer transition-colors"
                      title="Download Excel Template"
                    >
                      <DownloadIcon className="w-3 h-3 mr-1" />
                      {downloadingModule === `${m.id}-xlsx` ? '...' : 'Excel'}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDownloadTemplate(m.id, 'csv')}
                      disabled={downloadingModule === `${m.id}-csv`}
                      className="text-[11px] font-bold text-slate-700 hover:text-primary-700 bg-slate-50 hover:bg-slate-100 disabled:opacity-50 px-2.5 py-1.5 rounded border border-slate-200 flex items-center cursor-pointer transition-colors"
                      title="Download CSV Template"
                    >
                      <DownloadIcon className="w-3 h-3 mr-1" />
                      {downloadingModule === `${m.id}-csv` ? '...' : 'CSV'}
                    </button>
                  </div>

                  {isSecondaryAdmin && ROOT_MODULES.includes(m.id) ? (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled
                      title="Institutional infrastructure is restricted to System Administrators"
                      className="opacity-50 cursor-not-allowed text-xs"
                    >
                      System Admin Only
                    </Button>
                  ) : (
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => openWizardForModule(m.id)}
                    >
                      Import Data <ChevronRightIcon className="w-3.5 h-3.5 ml-1 inline" />
                    </Button>
                  )}
                </div>
              </Card>
            )
          })}
        </div>
      )}

      {/* Recent Batches Preview */}
      {dashboardStats?.recent_batches?.length > 0 && (
        <div className="space-y-3 pt-6 border-t border-slate-200">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Recent Import Activity</h3>
              <p className="text-xs text-slate-500">Latest execution batches across all departments</p>
            </div>
            <Link to="/admin/import/history">
              <Button variant="outline" size="sm">
                View Full Audit History
              </Button>
            </Link>
          </div>

          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-100 border-b border-slate-200 text-slate-700 font-bold uppercase tracking-wider">
                  <tr>
                    <th className="py-2.5 px-3">Module</th>
                    <th className="py-2.5 px-3">Source File</th>
                    <th className="py-2.5 px-3">Mode</th>
                    <th className="py-2.5 px-3">Status</th>
                    <th className="py-2.5 px-3 text-center">Rows (C / U / S / E)</th>
                    <th className="py-2.5 px-3">Time</th>
                    <th className="py-2.5 px-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {dashboardStats.recent_batches.map((b) => (
                    <tr key={b.id} className="hover:bg-slate-50/50">
                      <td className="py-2 px-3 font-bold uppercase text-slate-800">{b.module_name}</td>
                      <td className="py-2 px-3 text-slate-600">{b.file_name}</td>
                      <td className="py-2 px-3 font-mono text-[11px] uppercase">{b.import_mode}</td>
                      <td className="py-2 px-3">
                        <StatusBadge status={b.status} />
                      </td>
                      <td className="py-2 px-3 text-center font-mono">
                        <span className="text-emerald-700 font-bold">{b.created_count}</span> /{' '}
                        <span className="text-blue-700 font-bold">{b.updated_count}</span> /{' '}
                        <span className="text-slate-500 font-semibold">{b.skipped_count}</span> /{' '}
                        <span className="text-red-700 font-bold">{b.error_count}</span>
                      </td>
                      <td className="py-2 px-3 text-slate-500">
                        {new Date(b.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </td>
                      <td className="py-2 px-3 text-right">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => openBatchDrawer(b.batch_uuid)}
                        >
                          Audit
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      {/* Dependency Roadmap Modal */}
      <Modal
        open={showDependencyModal}
        onClose={() => setShowDependencyModal(false)}
        title="Topological Import Sequence & Multi-Pass Resolution"
        size="lg"
      >
        <div className="space-y-4 text-xs text-slate-700">
          <p>
            FAFLOW enforces relational integrity at the database engine level. To avoid foreign key violations, institutional data must be imported following the verified topological sequence below:
          </p>

          <div className="space-y-2 border border-slate-200 rounded-lg p-3 bg-slate-50">
            {dependencyOrder.map((modId, idx) => {
              const mod = modules.find((m) => m.id === modId)
              return (
                <div key={modId} className="flex items-center justify-between p-2 bg-white rounded border border-slate-200">
                  <div className="flex items-center space-x-2">
                    <span className="w-5 h-5 rounded-full bg-primary-100 text-primary-800 font-bold flex items-center justify-center font-mono text-[10px]">
                      {idx + 1}
                    </span>
                    <div>
                      <strong className="text-slate-900">{mod?.label || modId}</strong>
                      <span className="text-slate-400 font-mono ml-2">({modId})</span>
                    </div>
                  </div>
                  <div className="text-[11px] text-slate-500">
                    {mod?.prerequisites?.length ? `Requires: ${mod.prerequisites.join(', ')}` : 'Independent'}
                  </div>
                </div>
              )
            })}
          </div>

          <div className="bg-blue-50 border border-blue-200 p-3 rounded-lg space-y-1 text-blue-900">
            <h5 className="font-bold">Circular Foreign Key Handling (Rooms & Classes):</h5>
            <p className="text-[11px] leading-relaxed">
              <code>rooms.primary_class_id</code> and <code>classes.default_room_id</code> form a circular foreign key constraint. The FAFLOW import engine resolves this safely via a 2-pass strategy:
            </p>
            <ol className="list-decimal pl-4 text-[11px] space-y-0.5">
              <li>Rooms are imported first in Stage 6 with <code>primary_class_id = NULL</code>.</li>
              <li>Classes are imported in Stage 7 with <code>default_room_id</code> linked.</li>
              <li>A safe automatic reconciliation pass updates <code>room.primary_class_id</code> in the same transaction.</li>
            </ol>
          </div>

          <div className="flex justify-end pt-3 border-t border-slate-200">
            <Button variant="primary" onClick={() => setShowDependencyModal(false)}>
              Got it
            </Button>
          </div>
        </div>
      </Modal>

      {/* Import Wizard Modal */}
      <ImportWizardModal
        isOpen={wizardOpen}
        onClose={() => setWizardOpen(false)}
        initialModuleId={wizardModuleId}
        modules={modules}
        onImportComplete={() => fetchData()}
      />

      {/* Batch Audit Slide-over Drawer */}
      <BatchDetailDrawer
        batchUuid={selectedBatchUuid}
        isOpen={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        onRollbackComplete={() => fetchData()}
      />
    </div>
  )
}
