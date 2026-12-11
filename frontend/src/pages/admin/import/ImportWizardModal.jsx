import { useState, useEffect, useRef } from 'react'
import {
  Modal, Button, StatusBadge, Badge, Spinner, AlertBanner
} from '../../../components/ui'
import {
  DownloadIcon, CheckCircleIcon, XCircleIcon, AlertTriangleIcon,
  ChevronRightIcon, RefreshIcon, DocIcon, BookIcon, UsersIcon,
  BuildingIcon, DoorIcon, AcademicCapIcon, CalIcon
} from '../../../components/icons'
import { dataImportService } from '../../../api/services'
import { useToast } from '../../../components/ui/Toast'

export default function ImportWizardModal({
  isOpen,
  onClose,
  initialModuleId = null,
  modules = [],
  onImportComplete = () => {},
}) {
  const { addToast } = useToast()
  const fileInputRef = useRef(null)

  // Wizard Step: 1 = Module, 2 = Upload, 3 = Mapping, 4 = Validation, 5 = Configuration, 6 = Preview, 7 = Execute, 8 = Summary
  const [step, setStep] = useState(1)
  const [selectedModuleId, setSelectedModuleId] = useState(initialModuleId || '')
  
  // File state
  const [selectedFile, setSelectedFile] = useState(null)
  const [inspectData, setInspectData] = useState(null)
  const [isInspecting, setIsInspecting] = useState(false)

  // Mapping state: { [app_field_name]: uploaded_header }
  const [columnMapping, setColumnMapping] = useState({})

  // Validation state
  const [isValidating, setIsValidating] = useState(false)
  const [validationReport, setValidationReport] = useState(null)
  const [validationFilter, setValidationFilter] = useState('all') // 'all', 'error', 'warning', 'valid'

  // Configuration state
  const [importMode, setImportMode] = useState('insert_only') // 'insert_only', 'update_existing', 'upsert'
  const [skipInvalid, setSkipInvalid] = useState(true)
  const [confirmedImpact, setConfirmedImpact] = useState(false)

  // Execution state
  const [isExecuting, setIsExecuting] = useState(false)
  const [executionResult, setExecutionResult] = useState(null)
  const [downloadingFormat, setDownloadingFormat] = useState(null)
  const [isDownloadingReport, setIsDownloadingReport] = useState(false)

  const handleDownloadTemplate = async (format) => {
    if (!selectedModule) return
    try {
      setDownloadingFormat(format)
      await dataImportService.downloadTemplate(selectedModule.id, format)
      addToast({
        type: 'success',
        message: `${selectedModule.label} (${format.toUpperCase()}) template downloaded.`
      })
    } catch (err) {
      addToast({
        type: 'error',
        message: `Failed to download ${format.toUpperCase()} template: ${err.response?.data?.detail || err.message}`
      })
    } finally {
      setDownloadingFormat(null)
    }
  }

  const handleDownloadBatchReport = async () => {
    if (!executionResult?.batch_uuid) return
    try {
      setIsDownloadingReport(true)
      await dataImportService.downloadReport(executionResult.batch_uuid, 'all')
      addToast({ type: 'success', message: 'Batch execution log downloaded.' })
    } catch (err) {
      addToast({
        type: 'error',
        message: `Failed to download execution report: ${err.response?.data?.detail || err.message}`
      })
    } finally {
      setIsDownloadingReport(false)
    }
  }

  // Reset or initialize on open
  useEffect(() => {
    if (isOpen) {
      setStep(initialModuleId ? 2 : 1)
      setSelectedModuleId(initialModuleId || '')
      setSelectedFile(null)
      setInspectData(null)
      setColumnMapping({})
      setValidationReport(null)
      setExecutionResult(null)
      setConfirmedImpact(false)
      setImportMode('insert_only')
      setSkipInvalid(true)
    }
  }, [isOpen, initialModuleId])

  const selectedModule = modules.find((m) => m.id === selectedModuleId)

  // Step 2: Handle file drop/upload & inspection
  const handleFileSelect = async (file) => {
    if (!file) return
    const ext = file.name.split('.').pop().toLowerCase()
    if (!['csv', 'tsv', 'xlsx'].includes(ext)) {
      addToast({ type: 'error', message: 'Unsupported file format. Please upload .xlsx, .csv, or .tsv.' })
      return
    }

    setSelectedFile(file)
    setIsInspecting(true)
    try {
      const formData = new FormData()
      formData.append('module_name', selectedModuleId)
      formData.append('file', file)

      const res = await dataImportService.inspectFile(formData)
      setInspectData(res.data)
      setColumnMapping(res.data.suggested_mapping || {})
      setStep(3) // Advance to Column Mapping
    } catch (err) {
      addToast({
        type: 'error',
        message: err.response?.data?.detail || 'Failed to inspect spreadsheet file.',
      })
      setSelectedFile(null)
    } finally {
      setIsInspecting(false)
    }
  }

  // Step 4: Run Data Validation against live DB
  const handleRunValidation = async () => {
    if (!selectedFile || !selectedModuleId) return
    setIsValidating(true)
    try {
      const formData = new FormData()
      formData.append('module_name', selectedModuleId)
      formData.append('mapping_config', JSON.stringify(columnMapping))
      formData.append('file', selectedFile)

      const res = await dataImportService.validateData(formData)
      setValidationReport(res.data)
      setStep(4)
    } catch (err) {
      addToast({
        type: 'error',
        message: err.response?.data?.detail || 'Validation failed. Please verify field mappings.',
      })
    } finally {
      setIsValidating(false)
    }
  }

  // Step 7: Execute Import
  const handleExecuteImport = async () => {
    if (!selectedFile || !selectedModuleId) return
    setIsExecuting(true)
    try {
      const formData = new FormData()
      formData.append('module_name', selectedModuleId)
      formData.append('mapping_config', JSON.stringify(columnMapping))
      formData.append('import_mode', importMode)
      formData.append('skip_invalid', skipInvalid ? 'true' : 'false')
      formData.append('dry_run', 'false')
      formData.append('file', selectedFile)

      const res = await dataImportService.executeImport(formData)
      setExecutionResult(res.data)
      setStep(8) // Summary step
      addToast({ type: 'success', message: 'Import executed successfully!' })
      onImportComplete(res.data)
    } catch (err) {
      addToast({
        type: 'error',
        message: err.response?.data?.detail || 'Failed to execute import batch.',
      })
    } finally {
      setIsExecuting(false)
    }
  }

  return (
    <Modal
      open={isOpen}
      onClose={onClose}
      title={`Import Data: ${selectedModule ? selectedModule.label : 'Select Module'}`}
      size="xl"
    >
      {/* Wizard Progress Stepper */}
      <div className="mb-6 border-b border-slate-200 pb-4">
        <div className="flex items-center justify-between overflow-x-auto text-xs font-semibold text-slate-500 py-1">
          {[
            { id: 1, label: '1. Module' },
            { id: 2, label: '2. Upload' },
            { id: 3, label: '3. Mapping' },
            { id: 4, label: '4. Validate' },
            { id: 5, label: '5. Configure' },
            { id: 6, label: '6. Preview' },
            { id: 8, label: '7. Result' },
          ].map((s) => (
            <div
              key={s.id}
              className={`flex items-center space-x-1.5 whitespace-nowrap px-2 py-1 rounded ${
                step === s.id
                  ? 'text-primary-700 bg-primary-50 font-bold border border-primary-200'
                  : step > s.id
                  ? 'text-emerald-700'
                  : 'text-slate-400'
              }`}
            >
              <span>{s.label}</span>
              {step > s.id && <CheckCircleIcon className="w-3.5 h-3.5 text-emerald-600 inline" />}
            </div>
          ))}
        </div>
      </div>

      {/* ── STEP 1: SELECT MODULE ── */}
      {step === 1 && (
        <div className="space-y-4">
          <p className="text-sm text-slate-600">
            Choose an institutional module to import. Required foreign-key dependencies are indicated on each module.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-h-96 overflow-y-auto pr-1">
            {modules.map((m) => (
              <div
                key={m.id}
                onClick={() => setSelectedModuleId(m.id)}
                className={`p-3.5 rounded-lg border cursor-pointer transition-all ${
                  selectedModuleId === m.id
                    ? 'border-primary-600 bg-primary-50/50 shadow-sm'
                    : 'border-slate-200 hover:border-slate-300 bg-white'
                }`}
              >
                <div className="flex items-start justify-between">
                  <div>
                    <h4 className="text-sm font-bold text-slate-900">{m.label}</h4>
                    <p className="text-xs text-slate-500 mt-0.5">{m.description}</p>
                  </div>
                  <Badge variant={m.category === 'institutional_structure' ? 'info' : 'neutral'}>
                    {m.category_label}
                  </Badge>
                </div>
                {m.prerequisites.length > 0 && (
                  <div className="mt-2.5 flex items-center gap-1.5 flex-wrap">
                    <span className="text-[11px] font-semibold text-slate-400">Prerequisites:</span>
                    {m.prerequisites.map((p) => (
                      <span key={p} className="text-[10px] bg-slate-100 text-slate-700 px-1.5 py-0.5 rounded font-mono">
                        {p}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          <div className="flex justify-end pt-4 border-t border-slate-200">
            <Button
              variant="primary"
              disabled={!selectedModuleId}
              onClick={() => setStep(2)}
            >
              Next: Upload Spreadsheet <ChevronRightIcon className="w-4 h-4 ml-1 inline" />
            </Button>
          </div>
        </div>
      )}

      {/* ── STEP 2: UPLOAD FILE ── */}
      {step === 2 && selectedModule && (
        <div className="space-y-5">
          <div className="flex items-center justify-between bg-slate-50 p-3 rounded-lg border border-slate-200">
            <div>
              <span className="text-xs font-semibold text-slate-500 uppercase tracking-wide">Selected Module</span>
              <h3 className="text-base font-bold text-slate-900">{selectedModule.label}</h3>
              <p className="text-xs text-slate-500">{selectedModule.description}</p>
            </div>
            <div className="flex items-center space-x-2">
              <button
                type="button"
                onClick={() => handleDownloadTemplate('xlsx')}
                disabled={downloadingFormat === 'xlsx'}
                className="inline-flex items-center text-xs font-semibold text-primary-700 bg-primary-50 hover:bg-primary-100 disabled:opacity-50 border border-primary-200 px-3 py-1.5 rounded cursor-pointer transition-colors"
              >
                <DownloadIcon className="w-3.5 h-3.5 mr-1.5" />
                {downloadingFormat === 'xlsx' ? 'Downloading...' : 'Download Excel Template'}
              </button>
              <button
                type="button"
                onClick={() => handleDownloadTemplate('csv')}
                disabled={downloadingFormat === 'csv'}
                className="inline-flex items-center text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 disabled:opacity-50 border border-slate-300 px-3 py-1.5 rounded cursor-pointer transition-colors"
              >
                <DownloadIcon className="w-3.5 h-3.5 mr-1.5" />
                {downloadingFormat === 'csv' ? 'Downloading...' : 'CSV Template'}
              </button>
            </div>
          </div>

          {/* Drag and Drop Zone */}
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              if (e.dataTransfer.files?.[0]) handleFileSelect(e.dataTransfer.files[0])
            }}
            onClick={() => fileInputRef.current?.click()}
            className="border-2 border-dashed border-slate-300 hover:border-primary-500 rounded-xl p-8 text-center cursor-pointer transition-colors bg-slate-50/50 hover:bg-primary-50/20"
          >
            <input
              type="file"
              ref={fileInputRef}
              onChange={(e) => {
                if (e.target.files?.[0]) handleFileSelect(e.target.files[0])
              }}
              accept=".csv,.xlsx,.tsv"
              className="hidden"
            />
            {isInspecting ? (
              <div className="flex flex-col items-center justify-center space-y-2 py-4">
                <Spinner size="lg" />
                <p className="text-sm font-semibold text-slate-700">Inspecting spreadsheet structure & headers...</p>
              </div>
            ) : (
              <div className="space-y-2">
                <DocIcon className="w-10 h-10 text-slate-400 mx-auto" />
                <h4 className="text-sm font-bold text-slate-800">
                  Click to browse or drag and drop your spreadsheet here
                </h4>
                <p className="text-xs text-slate-500">
                  Supported formats: <strong>.xlsx</strong> (Excel Workbook), <strong>.csv</strong> (Comma-separated), or <strong>.tsv</strong> (Max 25MB)
                </p>
              </div>
            )}
          </div>

          {/* Prerequisite Check Alert */}
          {selectedModule.prerequisites.length > 0 && (
            <AlertBanner type="info" title="Prerequisites Notice">
              This module requires existing records in: <strong>{selectedModule.prerequisites.join(', ')}</strong>. Ensure parent records exist before importing.
            </AlertBanner>
          )}

          <div className="flex justify-between pt-4 border-t border-slate-200">
            <Button variant="outline" onClick={() => setStep(1)}>
              Back
            </Button>
          </div>
        </div>
      )}

      {/* ── STEP 3: COLUMN MAPPING ── */}
      {step === 3 && inspectData && selectedModule && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h4 className="text-sm font-bold text-slate-900">Map Spreadsheet Columns to Application Fields</h4>
              <p className="text-xs text-slate-500">
                Detected <strong>{inspectData.total_rows_detected}</strong> rows in format <strong>{inspectData.file_format.toUpperCase()}</strong>.
              </p>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setColumnMapping(inspectData.suggested_mapping || {})
                addToast({ type: 'info', message: 'Auto-mapping reset to defaults.' })
              }}
            >
              Reset Auto-Mapping
            </Button>
          </div>

          <div className="border border-slate-200 rounded-lg overflow-hidden max-h-80 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-100 border-b border-slate-200 text-slate-700 font-bold uppercase tracking-wider">
                <tr>
                  <th className="py-2.5 px-3">Application Field</th>
                  <th className="py-2.5 px-3">Type</th>
                  <th className="py-2.5 px-3">Uploaded Spreadsheet Column</th>
                  <th className="py-2.5 px-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {selectedModule.fields.map((f) => {
                  const mappedCol = columnMapping[f.name] || ''
                  const isMatched = Boolean(mappedCol)
                  return (
                    <tr key={f.name} className="hover:bg-slate-50/50">
                      <td className="py-2 px-3">
                        <div className="font-bold text-slate-900">
                          {f.label} {f.required && <span className="text-red-500">*</span>}
                        </div>
                        <div className="text-[11px] text-slate-400 font-mono">{f.name}</div>
                      </td>
                      <td className="py-2 px-3 text-slate-600 font-mono text-[11px]">
                        {f.type}
                      </td>
                      <td className="py-2 px-3">
                        <select
                          value={mappedCol}
                          onChange={(e) =>
                            setColumnMapping((prev) => ({
                              ...prev,
                              [f.name]: e.target.value || null,
                            }))
                          }
                          className={`w-full text-xs rounded border px-2.5 py-1.5 bg-white ${
                            f.required && !isMatched
                              ? 'border-red-300 text-red-700 bg-red-50/30'
                              : 'border-slate-300 text-slate-800'
                          }`}
                        >
                          <option value="">-- Ignore / Unmapped --</option>
                          {inspectData.headers.map((h) => (
                            <option key={h} value={h}>
                              {h}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="py-2 px-3">
                        {isMatched ? (
                          <span className="inline-flex items-center text-[11px] font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                            <CheckCircleIcon className="w-3 h-3 mr-1" /> Mapped
                          </span>
                        ) : f.required ? (
                          <span className="inline-flex items-center text-[11px] font-bold text-red-700 bg-red-50 px-2 py-0.5 rounded border border-red-200">
                            <XCircleIcon className="w-3 h-3 mr-1" /> Required
                          </span>
                        ) : (
                          <span className="text-[11px] text-slate-400 font-semibold">Optional</span>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <div className="flex justify-between pt-4 border-t border-slate-200">
            <Button variant="outline" onClick={() => setStep(2)}>
              Back
            </Button>
            <Button
              variant="primary"
              disabled={isValidating || selectedModule.fields.some((f) => f.required && !columnMapping[f.name])}
              onClick={handleRunValidation}
            >
              {isValidating ? (
                <>
                  <Spinner size="sm" className="mr-1.5 inline" /> Validating Database References...
                </>
              ) : (
                <>
                  Validate Data <ChevronRightIcon className="w-4 h-4 ml-1 inline" />
                </>
              )}
            </Button>
          </div>
        </div>
      )}

      {/* ── STEP 4: DATA VALIDATION REPORT ── */}
      {step === 4 && validationReport && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-5 gap-2 text-center">
            <div className="p-2.5 rounded-lg border border-slate-200 bg-slate-50">
              <div className="text-xs font-semibold text-slate-500">Total Rows</div>
              <div className="text-lg font-extrabold text-slate-900">{validationReport.total_rows}</div>
            </div>
            <div className="p-2.5 rounded-lg border border-emerald-200 bg-emerald-50/50">
              <div className="text-xs font-semibold text-emerald-700">Valid Rows</div>
              <div className="text-lg font-extrabold text-emerald-700">{validationReport.valid_rows}</div>
            </div>
            <div className="p-2.5 rounded-lg border border-amber-200 bg-amber-50/50">
              <div className="text-xs font-semibold text-amber-700">Warnings</div>
              <div className="text-lg font-extrabold text-amber-700">{validationReport.warning_rows}</div>
            </div>
            <div className="p-2.5 rounded-lg border border-red-200 bg-red-50/50">
              <div className="text-xs font-semibold text-red-700">Errors</div>
              <div className="text-lg font-extrabold text-red-700">{validationReport.error_rows}</div>
            </div>
            <div className="p-2.5 rounded-lg border border-blue-200 bg-blue-50/50">
              <div className="text-xs font-semibold text-blue-700">Existing Records</div>
              <div className="text-lg font-extrabold text-blue-700">{validationReport.existing_records_count}</div>
            </div>
          </div>

          {/* Validation Filter Tabs */}
          <div className="flex items-center space-x-2 border-b border-slate-200 pb-2">
            {[
              { id: 'all', label: `All Sample Rows (${validationReport.sample_results.length})` },
              { id: 'error', label: `Errors Only (${validationReport.sample_results.filter((r) => r.status === 'error').length})` },
              { id: 'warning', label: `Warnings (${validationReport.sample_results.filter((r) => r.status === 'warning').length})` },
            ].map((t) => (
              <button
                key={t.id}
                onClick={() => setValidationFilter(t.id)}
                className={`text-xs px-3 py-1 rounded font-bold transition-colors ${
                  validationFilter === t.id
                    ? 'bg-primary-600 text-white'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {/* Row-Level Issue Table */}
          <div className="border border-slate-200 rounded-lg overflow-hidden max-h-60 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-100 border-b border-slate-200 text-slate-700 font-bold uppercase tracking-wider">
                <tr>
                  <th className="py-2 px-3">Row</th>
                  <th className="py-2 px-3">Status</th>
                  <th className="py-2 px-3">Target Match</th>
                  <th className="py-2 px-3">Details / Proposed Fix</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {validationReport.sample_results
                  .filter((r) => (validationFilter === 'all' ? true : r.status === validationFilter))
                  .map((r) => (
                    <tr key={r.row_number} className="hover:bg-slate-50/50">
                      <td className="py-2 px-3 font-mono font-bold text-slate-700">#{r.row_number}</td>
                      <td className="py-2 px-3">
                        <StatusBadge status={r.status} />
                      </td>
                      <td className="py-2 px-3 text-slate-600">
                        {r.is_existing ? (
                          <span className="text-blue-700 font-bold">Existing (ID: {r.existing_id})</span>
                        ) : (
                          <span className="text-emerald-700 font-semibold">New Entity</span>
                        )}
                      </td>
                      <td className="py-2 px-3">
                        {r.errors?.map((e, idx) => (
                          <div key={idx} className="text-red-700 font-semibold mb-0.5">
                            • [{e.field}] {e.message}
                            {e.suggestion && <span className="text-slate-500 font-normal italic ml-1">({e.suggestion})</span>}
                          </div>
                        ))}
                        {r.warnings?.map((w, idx) => (
                          <div key={idx} className="text-amber-700 font-semibold mb-0.5">
                            • [{w.field}] {w.message}
                          </div>
                        ))}
                        {!r.errors?.length && !r.warnings?.length && (
                          <span className="text-slate-400">Ready for database commit</span>
                        )}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>

          <div className="flex justify-between pt-4 border-t border-slate-200">
            <Button variant="outline" onClick={() => setStep(3)}>
              Back to Mapping
            </Button>
            <Button
              variant="primary"
              disabled={validationReport.error_rows > 0 && !skipInvalid}
              onClick={() => setStep(5)}
            >
              Next: Configure Import <ChevronRightIcon className="w-4 h-4 ml-1 inline" />
            </Button>
          </div>
        </div>
      )}

      {/* ── STEP 5: IMPORT CONFIGURATION ── */}
      {step === 5 && (
        <div className="space-y-4">
          <h4 className="text-sm font-bold text-slate-900">Select Import Mode & Conflict Resolution</h4>
          
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {[
              {
                id: 'insert_only',
                title: 'Insert Only',
                desc: 'Creates new records. Existing records with matching unique keys are safely skipped without overwriting.',
                badge: 'Recommended for initial batch',
              },
              {
                id: 'update_existing',
                title: 'Update Existing',
                desc: 'Updates matching records in place. Will not create new unrelated entities.',
                badge: 'Safe bulk modification',
              },
              {
                id: 'upsert',
                title: 'Insert & Update (Upsert)',
                desc: 'Creates new records and updates existing matches with newly provided values.',
                badge: 'High Impact',
              },
            ].map((m) => (
              <div
                key={m.id}
                onClick={() => setImportMode(m.id)}
                className={`p-3.5 rounded-lg border cursor-pointer transition-all ${
                  importMode === m.id
                    ? 'border-primary-600 bg-primary-50/50 shadow-sm'
                    : 'border-slate-200 hover:border-slate-300 bg-white'
                }`}
              >
                <div className="flex items-center justify-between mb-1">
                  <h5 className="text-sm font-bold text-slate-900">{m.title}</h5>
                  <input
                    type="radio"
                    name="importMode"
                    checked={importMode === m.id}
                    onChange={() => setImportMode(m.id)}
                    className="text-primary-600"
                  />
                </div>
                <p className="text-xs text-slate-600 mb-2">{m.desc}</p>
                <span className="text-[10px] bg-slate-100 text-slate-700 px-2 py-0.5 rounded font-bold">
                  {m.badge}
                </span>
              </div>
            ))}
          </div>

          <div className="bg-slate-50 p-3.5 rounded-lg border border-slate-200 space-y-2">
            <label className="flex items-center space-x-2 text-xs font-bold text-slate-800 cursor-pointer">
              <input
                type="checkbox"
                checked={skipInvalid}
                onChange={(e) => setSkipInvalid(e.target.checked)}
                className="rounded border-slate-300 text-primary-600 focus:ring-primary-500"
              />
              <span>Skip invalid rows and proceed with valid records</span>
            </label>
            <p className="text-[11px] text-slate-500 pl-6">
              When checked, rows containing format or foreign-key errors will be recorded in the audit log but skipped, allowing all valid rows to commit safely.
            </p>
          </div>

          <div className="flex justify-between pt-4 border-t border-slate-200">
            <Button variant="outline" onClick={() => setStep(4)}>
              Back
            </Button>
            <Button variant="primary" onClick={() => setStep(6)}>
              Preview Impact <ChevronRightIcon className="w-4 h-4 ml-1 inline" />
            </Button>
          </div>
        </div>
      )}

      {/* ── STEP 6: PREVIEW & CONFIRMATION ── */}
      {step === 6 && validationReport && (
        <div className="space-y-4">
          <div className="bg-amber-50 border border-amber-200 p-4 rounded-lg">
            <div className="flex items-start space-x-3">
              <AlertTriangleIcon className="w-5 h-5 text-amber-600 flex-shrink-0 mt-0.5" />
              <div>
                <h4 className="text-sm font-bold text-amber-900">Confirm Institutional Data Import</h4>
                <p className="text-xs text-amber-800 mt-1">
                  You are about to execute an import for <strong>{selectedModule?.label}</strong> in{' '}
                  <span className="font-bold underline">{importMode.toUpperCase()}</span> mode.
                </p>
              </div>
            </div>
          </div>

          <div className="border border-slate-200 rounded-lg p-4 bg-slate-50 space-y-2 text-xs text-slate-700">
            <div className="flex justify-between py-1 border-b border-slate-200">
              <span>Total rows to process:</span>
              <strong className="text-slate-900">{validationReport.total_rows}</strong>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-200">
              <span>Projected new entities created:</span>
              <strong className="text-emerald-700">
                {importMode === 'update_existing'
                  ? 0
                  : validationReport.valid_rows - validationReport.existing_records_count}
              </strong>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-200">
              <span>Projected entities updated:</span>
              <strong className="text-blue-700">
                {importMode === 'insert_only' ? 0 : validationReport.existing_records_count}
              </strong>
            </div>
            <div className="flex justify-between py-1">
              <span>Projected skipped rows:</span>
              <strong className="text-slate-500">
                {importMode === 'insert_only'
                  ? validationReport.existing_records_count + (skipInvalid ? validationReport.error_rows : 0)
                  : skipInvalid
                  ? validationReport.error_rows
                  : 0}
              </strong>
            </div>
          </div>

          <label className="flex items-start space-x-2 text-xs font-bold text-slate-800 cursor-pointer pt-2">
            <input
              type="checkbox"
              checked={confirmedImpact}
              onChange={(e) => setConfirmedImpact(e.target.checked)}
              className="mt-0.5 rounded border-slate-300 text-primary-600 focus:ring-primary-500"
            />
            <span>
              I have reviewed the mapped fields and understand that database records will be modified according to the selected mode.
            </span>
          </label>

          <div className="flex justify-between pt-4 border-t border-slate-200">
            <Button variant="outline" onClick={() => setStep(5)}>
              Back
            </Button>
            <Button
              variant="primary"
              disabled={!confirmedImpact || isExecuting}
              onClick={handleExecuteImport}
            >
              {isExecuting ? (
                <>
                  <Spinner size="sm" className="mr-1.5 inline" /> Committing Transaction...
                </>
              ) : (
                'Commit Import to Database'
              )}
            </Button>
          </div>
        </div>
      )}

      {/* ── STEP 8: SUMMARY & REPORTING ── */}
      {step === 8 && executionResult && (
        <div className="space-y-5 text-center py-4">
          <div className="w-12 h-12 bg-emerald-100 text-emerald-700 rounded-full flex items-center justify-center mx-auto">
            <CheckCircleIcon className="w-8 h-8" />
          </div>
          <div>
            <h3 className="text-base font-extrabold text-slate-900">Import Batch Completed</h3>
            <p className="text-xs text-slate-500 font-mono mt-0.5">
              Batch Reference UUID: {executionResult.batch_uuid}
            </p>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-center max-w-lg mx-auto">
            <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg">
              <div className="text-[11px] font-semibold text-slate-500">Processed</div>
              <div className="text-base font-bold text-slate-900">{executionResult.total_rows}</div>
            </div>
            <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg">
              <div className="text-[11px] font-semibold text-emerald-700">Created</div>
              <div className="text-base font-bold text-emerald-700">{executionResult.created_count}</div>
            </div>
            <div className="p-3 bg-blue-50 border border-blue-200 rounded-lg">
              <div className="text-[11px] font-semibold text-blue-700">Updated</div>
              <div className="text-base font-bold text-blue-700">{executionResult.updated_count}</div>
            </div>
            <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg">
              <div className="text-[11px] font-semibold text-amber-700">Skipped</div>
              <div className="text-base font-bold text-amber-700">{executionResult.skipped_count}</div>
            </div>
          </div>

          <div className="flex items-center justify-center space-x-3 pt-4">
            <button
              type="button"
              onClick={handleDownloadBatchReport}
              disabled={isDownloadingReport}
              className="inline-flex items-center text-xs font-semibold text-primary-700 bg-primary-50 hover:bg-primary-100 disabled:opacity-50 border border-primary-200 px-4 py-2 rounded-lg cursor-pointer transition-colors"
            >
              <DownloadIcon className="w-4 h-4 mr-1.5" />
              {isDownloadingReport ? 'Downloading Log...' : 'Download Full Batch Report (CSV)'}
            </button>
            <Button variant="primary" onClick={onClose}>
              Done
            </Button>
          </div>
        </div>
      )}
    </Modal>
  )
}
