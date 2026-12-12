import axios from 'axios'
import { formatErrorMessage } from '../utils/errorUtils'

const isPort5173 = window.location.port === '5173';
const api = axios.create({
  baseURL: import.meta.env.DEV
    ? '/api'
    : (isPort5173
        ? `${window.location.protocol}//${window.location.hostname}:8000`
        : '/api'),
  timeout: 30000,
  withCredentials: true,
})

// In-memory query cache & in-flight deduplication table
const queryCache = new Map() // key -> { data, timestamp, ttl }
const inFlightRequests = new Map() // key -> Promise

/**
 * Generate a deterministic cache key from request config
 */
function getCacheKey(url, params = {}) {
  const deptId = localStorage.getItem('active_department_id') || 'all'
  const paramStr = JSON.stringify(params, Object.keys(params).sort())
  return `${deptId}:${url}:${paramStr}`
}

/**
 * Invalidate cached entries matching a URL substring or regex
 */
export function invalidateCache(pattern) {
  if (!pattern) {
    queryCache.clear()
    return
  }
  const isRegex = pattern instanceof RegExp
  for (const key of queryCache.keys()) {
    if (isRegex ? pattern.test(key) : key.includes(pattern)) {
      queryCache.delete(key)
    }
  }
}

api.interceptors.request.use((config) => {
  config.withCredentials = true

  // System Admin department workspace context
  const deptId = localStorage.getItem('active_department_id')
  if (deptId) config.headers['X-Department-ID'] = deptId

  return config
})

// Single-flight refresh promise so concurrent 401 responses share one /auth/refresh call
let refreshPromise = null

function isAuthLifecycleUrl(url = '') {
  return (
    url.includes('/auth/login') ||
    url.includes('/auth/register') ||
    url.includes('/auth/refresh') ||
    url.includes('/auth/logout')
  )
}

// Retry logic for idempotent requests (GET/HEAD) on transient errors
const MAX_RETRIES = 2
const RETRY_STATUS_CODES = [502, 503, 504]

api.interceptors.response.use(
  (res) => {
    // Invalidate relevant cache on mutations (POST, PUT, PATCH, DELETE)
    const method = res.config.method?.toUpperCase()
    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
      const url = res.config.url || ''
      // Invalidate the entity path (e.g. /classes, /teachers, /leaves)
      const baseEntity = url.split('/')[1] || ''
      if (baseEntity) {
        invalidateCache(`/${baseEntity}`)
      }
    }
    return res
  },
  async (err) => {
    const config = err.config

    if (
      err.response?.status === 401 &&
      config &&
      !config._authRetried &&
      !isAuthLifecycleUrl(config.url || '')
    ) {
      config._authRetried = true
      try {
        if (!refreshPromise) {
          refreshPromise = api.post('/auth/refresh').finally(() => {
            refreshPromise = null
          })
        }
        await refreshPromise
        return api(config)
      } catch (refreshErr) {
        if (typeof window !== 'undefined') {
          window.dispatchEvent(new CustomEvent('faflow:session-expired'))
          if (!['/login', '/register'].includes(window.location.pathname) && !config._skipAuthRedirect) {
            window.location.href = '/login?reason=session_expired'
          }
        }
        return Promise.reject(refreshErr)
      }
    }

    // Auto-retry transient failures for idempotent GET requests
    if (config && config.method?.toUpperCase() === 'GET' && !config._isRetry) {
      config._retryCount = config._retryCount || 0

      const isNetworkError = !err.response && Boolean(err.message)
      const isTransientHttp = err.response && RETRY_STATUS_CODES.includes(err.response.status)

      if ((isNetworkError || isTransientHttp) && config._retryCount < MAX_RETRIES) {
        config._retryCount += 1
        const backoffDelay = Math.min(1000, Math.pow(2, config._retryCount) * 200 + Math.random() * 100)
        await new Promise((resolve) => setTimeout(resolve, backoffDelay))
        return api(config)
      }
    }

    return Promise.reject(err)
  }
)

/**
 * Enhanced GET with in-memory caching and concurrent request deduplication
 * @param {string} url - API endpoint
 * @param {object} config - Axios request config
 * @param {number} ttlMs - Cache duration in milliseconds (default: 15000ms = 15s)
 */
export async function cachedGet(url, config = {}, ttlMs = 15000) {
  const cacheKey = getCacheKey(url, config.params)
  const now = Date.now()

  // 1. Check valid cache entry
  const cached = queryCache.get(cacheKey)
  if (cached && now - cached.timestamp < cached.ttl) {
    return cached.data
  }

  // 2. Check in-flight deduplication
  if (inFlightRequests.has(cacheKey)) {
    return inFlightRequests.get(cacheKey)
  }

  // 3. Initiate request with deduplication tracking
  const requestPromise = api.get(url, config)
    .then((res) => {
      queryCache.set(cacheKey, {
        data: res,
        timestamp: Date.now(),
        ttl: ttlMs,
      })
      return res
    })
    .finally(() => {
      inFlightRequests.delete(cacheKey)
    })

  inFlightRequests.set(cacheKey, requestPromise)
  return requestPromise
}

export function getApiErrorMessage(err, fallbackMessage = 'An unexpected error occurred.') {
  if (!err) return fallbackMessage
  return formatErrorMessage(err, fallbackMessage)
}

export default api

