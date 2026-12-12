import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import {
  PageHeader, Breadcrumbs, Card, StatusBadge, Button, Spinner,
  EmptyState, Select, Pagination, Badge
} from '../../../components/ui'
import {
  DownloadIcon, RefreshIcon, EyeIcon, DatabaseIcon, DocIcon
} from '../../../components/icons'
import { dataImportService } from '../../../api/services'
import { useToast } from '../../../components/ui/Toast'
import BatchDetailDrawer from './BatchDetailDrawer'

export default function ImportHistory() {
  const { addToast } = useToast()
  const [loading, setLoading] = useState(true)
  const [batches, setBatches] = useState([])
  const [modules, setModules] = useState([])

  // Filters & Pagination
  const [selectedModule, setSelectedModule] = useState('')
  const [selectedStatus, setSelectedStatus] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize] = useState(15)

  // Drawer
  const [selectedBatchUuid, setSelectedBatchUuid] = useState(null)
  const [isDrawerOpen, setIsDrawerOpen] = useState(false)
  const [downloadingBatchUuid, setDownloadingBatchUuid] = useState(null)

  const handleDownloadReport = async (batchUuid) => {
    try {
      setDownloadingBatchUuid(batchUuid)
      await dataImportService.downloadReport(batchUuid, 'all')
      addToast({ type: 'success', message: 'Batch report downloaded.' })
    } catch (err) {
      addToast({
        type: 'error',
        message: `Failed to download report: ${err.response?.data?.detail || err.message}`
      })
    } finally {
      setDownloadingBatchUuid(null)
    }
  }

  const fetchBatches = async () => {
    setLoading(true)
    try {
      const res = await dataImportService.getBatches({
        module_name: selectedModule || undefined,
        status: selectedStatus || undefined,
        page,
        page_size: pageSize,
      })
      setBatches(res.data)
    } catch (err) {
      addToast({ type: 'error', message: 'Failed to load import batches.' })
    } finally {
      setLoading(false)
    }
  }

  const fetchModules = async () => {
    try {
      const res = await dataImportService.getModules()
      setModules(res.data)
    } catch (err) {
      console.error('Failed to load modules list', err)
    }
  }

  useEffect(() => {
    fetchModules()
  }, [])

  useEffect(() => {
    fetchBatches()
  }, [selectedModule, selectedStatus, page])

  const openDrawer = (uuid) => {
    setSelectedBatchUuid(uuid)
    setIsDrawerOpen(true)
  }

  return (
    <div className="space-y-6">
      <Breadcrumbs
        links={[
          { label: 'Home', to: '/admin/dashboard' },
          { label: 'Import Center', to: '/admin/import' },
          { label: 'Import History' },
        ]}
      />

      <PageHeader
        title="Import History & Audit Logs"
        description="Inspect all historical institutional data imports, download execution logs, and perform safe rollbacks."
        actions={
          <div className="flex items-center space-x-2">
            <Button variant="outline" size="sm" onClick={fetchBatches}>
              <RefreshIcon className="w-3.5 h-3.5 mr-1.5" /> Refresh
            </Button>
            <Link to="/admin/import">
              <Button variant="primary" size="sm">
                <DatabaseIcon className="w-3.5 h-3.5 mr-1.5" /> New Import
              </Button>
            </Link>
          </div>
        }
      />

      {/* Filter Toolbar */}
      <Card className="p-4">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">Filter by Module</label>
            <select
              value={selectedModule}
              onChange={(e) => {
                setSelectedModule(e.target.value)
                setPage(1)
              }}
              className="w-full text-xs rounded border border-slate-300 px-3 py-2 bg-white"
            >
              <option value="">All Modules</option>
              {modules.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">Filter by Status</label>
            <select
              value={selectedStatus}
              onChange={(e) => {
                setSelectedStatus(e.target.value)
                setPage(1)
              }}
              className="w-full text-xs rounded border border-slate-300 px-3 py-2 bg-white"
            >
              <option value="">All Statuses</option>
              <option value="completed">Completed</option>
              <option value="completed_with_warnings">Completed with Warnings</option>
              <option value="failed">Failed</option>
              <option value="rolled_back">Rolled Back</option>
            </select>
          </div>

          <div className="flex items-end">
            <Button
              variant="outline"
              size="sm"
              className="w-full"
              onClick={() => {
                setSelectedModule('')
                setSelectedStatus('')
                setPage(1)
              }}
            >
              Clear Filters
            </Button>
          </div>
        </div>
      </Card>

      {/* Batches Table */}
      <Card className="overflow-hidden">
        {loading ? (
          <div className="py-16 text-center">
            <Spinner size="lg" className="mx-auto mb-2" />
            <p className="text-xs text-slate-500 font-semibold">Loading import history...</p>
          </div>
        ) : batches.length === 0 ? (
          <div className="py-12">
            <EmptyState
              title="No Import Batches Found"
              message="No data import sessions match your current filter criteria."
              icon={<DatabaseIcon className="w-12 h-12 text-slate-300 mx-auto mb-2" />}
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-100 border-b border-slate-200 text-slate-700 font-bold uppercase tracking-wider">
                <tr>
                  <th className="py-3 px-3">Batch / Module</th>
                  <th className="py-3 px-3">Source File</th>
                  <th className="py-3 px-3">Mode</th>
                  <th className="py-3 px-3">Status</th>
                  <th className="py-3 px-3 text-center">Outcome (C / U / S / E)</th>
                  <th className="py-3 px-3">Timestamp</th>
                  <th className="py-3 px-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {batches.map((b) => (
                  <tr key={b.id} className="hover:bg-slate-50/50">
                    <td className="py-3 px-3">
                      <div className="font-extrabold text-slate-900 uppercase">
                        {b.module_name}
                      </div>
                      <div className="text-[11px] text-slate-400 font-mono">
                        {b.batch_uuid.slice(0, 13)}...
                      </div>
                    </td>
                    <td className="py-3 px-3 text-slate-700 font-medium">
                      {b.file_name}
                      <span className="text-[10px] text-slate-400 ml-1">
                        ({b.file_format.toUpperCase()})
                      </span>
                    </td>
                    <td className="py-3 px-3">
                      <span className="text-[11px] font-mono uppercase bg-slate-100 px-2 py-0.5 rounded text-slate-700">
                        {b.import_mode}
                      </span>
                    </td>
                    <td className="py-3 px-3">
                      <StatusBadge status={b.status} />
                    </td>
                    <td className="py-3 px-3 text-center font-mono">
                      <span className="text-emerald-700 font-bold">{b.created_count}</span>
                      <span className="text-slate-300 mx-1">/</span>
                      <span className="text-blue-700 font-bold">{b.updated_count}</span>
                      <span className="text-slate-300 mx-1">/</span>
                      <span className="text-slate-500 font-semibold">{b.skipped_count}</span>
                      <span className="text-slate-300 mx-1">/</span>
                      <span className="text-red-700 font-bold">{b.error_count}</span>
                    </td>
                    <td className="py-3 px-3 text-slate-500">
                      {new Date(b.created_at).toLocaleDateString()}{' '}
                      <span className="text-[10px] text-slate-400">
                        {new Date(b.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-right space-x-1.5 whitespace-nowrap">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => openDrawer(b.batch_uuid)}
                      >
                        <EyeIcon className="w-3.5 h-3.5 mr-1" /> Audit
                      </Button>
                      <button
                        type="button"
                        onClick={() => handleDownloadReport(b.batch_uuid)}
                        disabled={downloadingBatchUuid === b.batch_uuid}
                        className="inline-flex items-center text-xs font-semibold text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-100 disabled:opacity-50 border border-slate-300 px-2.5 py-1.5 rounded cursor-pointer transition-colors"
                        title="Download Report"
                      >
                        <DownloadIcon className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Row details slide-over drawer */}
      <BatchDetailDrawer
        batchUuid={selectedBatchUuid}
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        onRollbackComplete={() => fetchBatches()}
      />
    </div>
  )
}
