import { useState, useEffect } from 'react'
import {
  Button, StatusBadge, Badge, Spinner, ConfirmDialog, AlertBanner, Pagination
} from '../../../components/ui'
import {
  CloseIcon, DownloadIcon, UndoIcon, CheckCircleIcon, AlertTriangleIcon,
  DocIcon, RefreshIcon
} from '../../../components/icons'
import { dataImportService } from '../../../api/services'
import { useToast } from '../../../components/ui/Toast'

export default function BatchDetailDrawer({
  batchUuid,
  isOpen,
  onClose,
  onRollbackComplete = () => {},
}) {
  const { addToast } = useToast()
  const [loading, setLoading] = useState(false)
  const [batch, setBatch] = useState(null)
  
  // Rows pagination & filter
  const [rows, setRows] = useState([])
  const [rowStatusFilter, setRowStatusFilter] = useState('')
  const [page, setPage] = useState(1)
  const [totalRows, setTotalRows] = useState(0)
  const [loadingRows, setLoadingRows] = useState(false)

  // Rollback state
  const [showRollbackConfirm, setShowRollbackConfirm] = useState(false)
  const [isRollingBack, setIsRollingBack] = useState(false)
  const [isDownloadingReport, setIsDownloadingReport] = useState(false)

  const handleDownloadReport = async () => {
    if (!batchUuid) return
    try {
      setIsDownloadingReport(true)
      await dataImportService.downloadReport(batchUuid, 'all')
      addToast({ type: 'success', message: 'Batch report downloaded.' })
    } catch (err) {
      addToast({
        type: 'error',
        message: `Failed to download report: ${err.response?.data?.detail || err.message}`
      })
    } finally {
      setIsDownloadingReport(false)
    }
  }

  useEffect(() => {
    if (isOpen && batchUuid) {
      fetchBatchDetails()
      fetchBatchRows(1, '')
    } else {
      setBatch(null)
      setRows([])
      setPage(1)
    }
  }, [isOpen, batchUuid])

  const fetchBatchDetails = async () => {
    setLoading(true)
    try {
      const res = await dataImportService.getBatchDetails(batchUuid)
      setBatch(res.data)
    } catch (err) {
      addToast({ type: 'error', message: 'Failed to load batch details.' })
    } finally {
      setLoading(false)
    }
  }

  const fetchBatchRows = async (pageNum = 1, status = rowStatusFilter) => {
    setLoadingRows(true)
    try {
      const res = await dataImportService.getBatchRows(batchUuid, {
        status: status || undefined,
        page: pageNum,
        page_size: 25,
      })
      setRows(res.data)
      setPage(pageNum)
    } catch (err) {
      addToast({ type: 'error', message: 'Failed to load batch audit rows.' })
    } finally {
      setLoadingRows(false)
    }
  }

  const handleRollback = async () => {
    setIsRollingBack(true)
    try {
      const res = await dataImportService.rollbackBatch(batchUuid)
      addToast({
        type: 'success',
        message: `Rollback completed. Reverted ${res.data.reverted_count} entities.`,
      })
      setShowRollbackConfirm(false)
      fetchBatchDetails()
      fetchBatchRows(1, rowStatusFilter)
      onRollbackComplete(batchUuid)
    } catch (err) {
      addToast({
        type: 'error',
        message: err.response?.data?.detail || 'Failed to rollback import batch.',
      })
    } finally {
      setIsRollingBack(false)
    }
  }

  if (!isOpen) return null

  return (
    <div className="fixed inset-0 z-50 overflow-hidden bg-slate-900/40 backdrop-blur-sm flex justify-end">
      <div className="w-full max-w-2xl bg-white h-full shadow-2xl flex flex-col animate-in slide-in-from-right duration-200">
        
        {/* Drawer Header */}
        <div className="p-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
          <div>
            <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
              Import Batch Audit
            </span>
            <h3 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
              <span>{batch?.module_name ? batch.module_name.toUpperCase() : 'Loading...'}</span>
              {batch && <StatusBadge status={batch.status} />}
            </h3>
            <p className="text-xs text-slate-400 font-mono mt-0.5">{batchUuid}</p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-200/50"
          >
            <CloseIcon className="w-5 h-5" />
          </button>
        </div>

        {/* Drawer Body */}
        <div className="flex-1 overflow-y-auto p-4 space-y-5">
          {loading ? (
            <div className="flex flex-col items-center justify-center py-16 space-y-2">
              <Spinner size="lg" />
              <span className="text-xs text-slate-500 font-semibold">Loading audit record...</span>
            </div>
          ) : batch ? (
            <>
              {/* Batch Metadata Cards */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center text-xs">
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-lg">
                  <div className="text-slate-400 font-medium">Created</div>
                  <div className="text-sm font-extrabold text-emerald-700">{batch.created_count}</div>
                </div>
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-lg">
                  <div className="text-slate-400 font-medium">Updated</div>
                  <div className="text-sm font-extrabold text-blue-700">{batch.updated_count}</div>
                </div>
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-lg">
                  <div className="text-slate-400 font-medium">Skipped</div>
                  <div className="text-sm font-extrabold text-slate-600">{batch.skipped_count}</div>
                </div>
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-lg">
                  <div className="text-slate-400 font-medium">Errors</div>
                  <div className="text-sm font-extrabold text-red-700">{batch.error_count}</div>
                </div>
              </div>

              {/* File & Mode Specs */}
              <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 text-xs space-y-1.5 text-slate-700">
                <div className="flex justify-between">
                  <span className="text-slate-500">Original File:</span>
                  <span className="font-semibold text-slate-900">{batch.file_name} ({batch.file_format.toUpperCase()})</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Import Mode:</span>
                  <span className="font-semibold text-slate-900 uppercase font-mono">{batch.import_mode}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Executed At:</span>
                  <span>{new Date(batch.created_at).toLocaleString()}</span>
                </div>
              </div>

              {/* Rollback Safety Guard Section */}
              <div className="border border-slate-200 rounded-lg p-3.5 space-y-2 bg-white">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wide">
                    Recovery & Safe Rollback
                  </h4>
                  {batch.rollback_eligibility?.eligible ? (
                    <Badge variant="success">Eligible to Revert</Badge>
                  ) : (
                    <Badge variant="warning">Rollback Blocked</Badge>
                  )}
                </div>

                {batch.rollback_eligibility?.eligible ? (
                  <div className="space-y-2 text-xs">
                    <p className="text-slate-600">
                      This batch created <strong>{batch.rollback_eligibility.created_count}</strong> new entities. No downstream records currently depend on them.
                    </p>
                    {batch.status !== 'rolled_back' && (
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => setShowRollbackConfirm(true)}
                      >
                        <UndoIcon className="w-3.5 h-3.5 mr-1.5" /> Revert Batch Entities
                      </Button>
                    )}
                  </div>
                ) : (
                  <div className="text-xs text-amber-800 bg-amber-50 p-2.5 rounded border border-amber-200 space-y-1">
                    <p className="font-semibold">Cannot revert this batch safely:</p>
                    <ul className="list-disc pl-4 space-y-0.5">
                      {batch.rollback_eligibility?.blocking_reasons.map((r, i) => (
                        <li key={i}>{r}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {/* Row-Level Audit Table */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wide">
                    Row-Level Audit Trail
                  </h4>
                  <div className="flex items-center space-x-1">
                    {['', 'created', 'updated', 'skipped', 'error'].map((st) => (
                      <button
                        key={st}
                        onClick={() => {
                          setRowStatusFilter(st)
                          fetchBatchRows(1, st)
                        }}
                        className={`text-[10px] font-bold px-2 py-0.5 rounded capitalize ${
                          rowStatusFilter === st
                            ? 'bg-primary-600 text-white'
                            : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                        }`}
                      >
                        {st || 'All'}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="border border-slate-200 rounded-lg overflow-hidden max-h-72 overflow-y-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-100 border-b border-slate-200 text-slate-700 font-bold uppercase tracking-wider">
                      <tr>
                        <th className="py-2 px-2.5">Row</th>
                        <th className="py-2 px-2.5">Action</th>
                        <th className="py-2 px-2.5">Entity ID</th>
                        <th className="py-2 px-2.5">Outcome / Errors</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {loadingRows ? (
                        <tr>
                          <td colSpan={4} className="py-6 text-center text-slate-400">
                            <Spinner size="sm" className="inline mr-1" /> Loading rows...
                          </td>
                        </tr>
                      ) : rows.length === 0 ? (
                        <tr>
                          <td colSpan={4} className="py-6 text-center text-slate-400">
                            No rows match the selected filter.
                          </td>
                        </tr>
                      ) : (
                        rows.map((r) => (
                          <tr key={r.id} className="hover:bg-slate-50/50">
                            <td className="py-2 px-2.5 font-mono text-slate-600 font-bold">#{r.row_number}</td>
                            <td className="py-2 px-2.5">
                              <StatusBadge status={r.status} />
                            </td>
                            <td className="py-2 px-2.5 font-mono text-slate-700">
                              {r.target_entity_id ? `${r.target_entity_type} #${r.target_entity_id}` : '—'}
                            </td>
                            <td className="py-2 px-2.5 text-slate-600">
                              {r.errors?.map((e, idx) => (
                                <div key={idx} className="text-red-700 font-semibold">
                                  [{e.field}] {e.message}
                                </div>
                              ))}
                              {r.warnings?.map((w, idx) => (
                                <div key={idx} className="text-amber-700 font-semibold">
                                  [{w.field}] {w.message}
                                </div>
                              ))}
                              {!r.errors?.length && !r.warnings?.length && (
                                <span className="text-slate-400 text-[11px]">Committed cleanly</span>
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : null}
        </div>

        {/* Drawer Footer Actions */}
        <div className="p-4 border-t border-slate-200 bg-slate-50 flex items-center justify-between">
          <button
            type="button"
            onClick={handleDownloadReport}
            disabled={isDownloadingReport}
            className="inline-flex items-center text-xs font-semibold text-slate-700 bg-white hover:bg-slate-100 disabled:opacity-50 border border-slate-300 px-3 py-1.5 rounded cursor-pointer transition-colors"
          >
            <DownloadIcon className="w-3.5 h-3.5 mr-1.5" />
            {isDownloadingReport ? 'Downloading Report...' : 'Download Full CSV Report'}
          </button>
          <Button variant="outline" size="sm" onClick={onClose}>
            Close
          </Button>
        </div>

        {/* Rollback Confirm Dialog */}
        <ConfirmDialog
          open={showRollbackConfirm}
          title="Confirm Safe Batch Rollback"
          message={`Are you sure you want to revert this batch? This will permanently delete newly created entities belonging strictly to this batch. Downstream referential checks have confirmed this operation is safe.`}
          confirmText="Yes, Rollback Batch"
          confirmVariant="danger"
          loading={isRollingBack}
          onConfirm={handleRollback}
          onClose={() => setShowRollbackConfirm(false)}
        />
      </div>
    </div>
  )
}
