import { createContext, useContext, useState, useCallback } from 'react'

const ToastContext = createContext(null)

/**
 * Converts any value to a safe displayable string for toast messages.
 * Handles Pydantic v2 validation errors (array of {type, loc, msg, input, ctx})
 * and any other unexpected non-string API response shapes.
 */
function toSafeMessage(message) {
  if (typeof message === 'string') return message
  if (message == null) return 'An unexpected error occurred'

  // Pydantic v2 / FastAPI validation error — array of error objects
  if (Array.isArray(message)) {
    return message
      .map(e => {
        if (typeof e === 'string') return e
        if (e && typeof e === 'object') {
          // e.msg is the human-readable message in Pydantic v2
          const field = Array.isArray(e.loc) ? e.loc.filter(l => l !== 'body').join(' → ') : ''
          const msg = e.msg || e.message || JSON.stringify(e)
          return field ? `${field}: ${msg}` : msg
        }
        return String(e)
      })
      .join(' | ')
  }

  // Plain object (e.g. {detail: '...'})
  if (typeof message === 'object') {
    if (message.detail) return toSafeMessage(message.detail)
    if (message.msg) return String(message.msg)
    if (message.message) return String(message.message)
    return 'An unexpected error occurred'
  }

  return String(message)
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const addToast = useCallback((messageOrObj, maybeType = 'success') => {
    let message = messageOrObj
    let type = maybeType
    if (messageOrObj && typeof messageOrObj === 'object' && !Array.isArray(messageOrObj)) {
      if (messageOrObj.type) type = messageOrObj.type
      if (messageOrObj.message) message = messageOrObj.message
    }
    const safeMessage = toSafeMessage(message)
    const id = Date.now() + Math.random()
    setToasts(prev => [...prev, { id, message: safeMessage, type }])
    setTimeout(() => {
      setToasts(prev => prev.filter(t => t.id !== id))
    }, 4000)
  }, [])

  const removeToast = useCallback((id) => {
    setToasts(prev => prev.filter(t => t.id !== id))
  }, [])

  return (
    <ToastContext.Provider value={{ toast: addToast, showToast: addToast, addToast }}>
      {children}
      {/* Toast Render Portal Container */}
      <div className="fixed bottom-5 right-5 z-[9999] flex flex-col gap-2.5 max-w-sm w-full pointer-events-none">
        {toasts.map(t => (
          <div
            key={t.id}
            className={`pointer-events-auto flex items-center justify-between p-4 rounded-xl border shadow-lg transition-all duration-300 animate-[slideIn_0.2s_ease-out] bg-white ${
              t.type === 'error'
                ? 'border-rose-150 text-rose-800 bg-rose-50/50'
                : t.type === 'warn'
                ? 'border-amber-150 text-amber-800 bg-amber-50/50'
                : 'border-emerald-150 text-emerald-800 bg-emerald-50/50'
            }`}
          >
            <div className="flex items-center gap-3">
              <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${
                t.type === 'error' ? 'bg-rose-500' : t.type === 'warn' ? 'bg-amber-500' : 'bg-emerald-500'
              }`} />
              <p className="text-xs font-bold leading-relaxed">{t.message}</p>
            </div>
            <button
              onClick={() => removeToast(t.id)}
              className="text-slate-400 hover:text-slate-600 p-0.5 ml-4 shrink-0"
            >
              <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export const useToast = () => {
  const context = useContext(ToastContext)
  if (!context) {
    throw new Error('useToast must be used within a ToastProvider')
  }
  return context
}
