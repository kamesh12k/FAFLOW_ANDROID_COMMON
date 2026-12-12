import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'
import { useTheme } from '../../context/ThemeContext'
import { BRAND_CONFIG } from '../../config/branding'

import { authApi } from '../../api/services'
import { EyeIcon, EyeOffIcon, Spinner, AlertTriangleIcon } from '../../components/icons'
import { formatErrorMessage } from '../../utils/errorUtils'

export default function Login() {
  const [form, setForm] = useState({ identifier: '', password: '' })
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { login } = useAuth()
  const { app_name } = useTheme() || {}
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const sessionExpired = searchParams.get('reason') === 'session_expired'

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (loading) return
    setError('')
    setLoading(true)
    try {
      const { data } = await authApi.login(form)
      login(data)
      if (data.user.must_change_credentials) {
        navigate('/first-login-setup')
      } else {
        const role = data.user.role
        if (role === 'principal') {
          navigate('/principal/dashboard')
        } else if (role === 'admin' || role === 'system_admin') {
          navigate('/admin/dashboard')
        } else if (role === 'manager') {
          navigate('/manager/dashboard')
        } else if (role === 'lab_staff' || role === 'non_teaching_staff') {
          navigate('/staff/dashboard')
        } else {
          navigate('/teacher/dashboard')
        }
      }
    } catch (err) {
      setError(formatErrorMessage(err, 'Invalid username or password. Please try again.'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="min-h-screen flex flex-col items-center justify-center bg-[#f8f6ef] px-6 py-12 text-[#302e29]">
      <div className="w-full max-w-sm">
        <header className="mb-8">
          <div className="flex items-center gap-3 font-semibold">

            <span>{app_name || BRAND_CONFIG.appName}</span>
          </div>
          {BRAND_CONFIG.clientName && <p className="mt-2 text-sm text-[#57594b]">{BRAND_CONFIG.clientName}</p>}
        </header>
        <h1 className="mb-6 text-3xl font-semibold tracking-tight">Sign in</h1>
          <form onSubmit={handleSubmit} className="space-y-4">
            {/* Session Expired Notice */}
            {sessionExpired && (
              <div
                role="alert"
                className="flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl bg-amber-50 border border-amber-300 text-amber-900 text-xs font-semibold"
              >

                <span>Your session has expired. Please sign in again.</span>
              </div>
            )}

            {/* Error Banner */}
            {error && (
              <div
                role="alert"
                className="flex items-start gap-2.5 px-3.5 py-2.5 rounded-xl bg-red-50 border border-red-300 text-red-900 text-xs font-semibold animate-fadeIn"
              >
                <AlertTriangleIcon className="w-4 h-4 text-red-700 shrink-0 mt-0.5" />
                <span className="leading-relaxed">{formatErrorMessage(error)}</span>
              </div>
            )}

            {/* Username or email Input */}
            <div className="space-y-1.5">
              <label
                htmlFor="identifier-input"
                className="block text-sm font-semibold text-[#34362c]"
              >
                Username or email
              </label>
              <div className="relative">
                <input
                  id="identifier-input"
                  name="identifier"
                  type="text"
                  required
                  autoComplete="username"
                  value={form.identifier}
                  onChange={(e) => setForm({ ...form, identifier: e.target.value })}

                  className="w-full min-h-[48px] rounded-lg border border-[#858677] bg-[#fffdf7] px-3 py-2 text-base focus:outline focus:outline-2 focus:outline-offset-2 focus:outline-[#302e29]"
                />
              </div>
            </div>

            {/* Password Input with Visibility Toggle */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label
                  htmlFor="password-input"
                  className="block text-sm font-semibold text-[#34362c]"
                >
                  Password
                </label>
              </div>
              <div className="relative">
                <input
                  id="password-input"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  autoComplete="current-password"
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}

                  className="w-full min-h-[48px] rounded-lg border border-[#858677] bg-[#fffdf7] px-3 pr-14 py-2 text-base focus:outline focus:outline-2 focus:outline-offset-2 focus:outline-[#302e29]"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute inset-y-0 right-0 flex w-12 items-center justify-center rounded-lg text-[#57594b] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#302e29]"
                >
                  {showPassword ? (
                    <EyeOffIcon className="w-5 h-5" />
                  ) : (
                    <EyeIcon className="w-5 h-5" />
                  )}
                </button>
              </div>
            </div>

            {/* Submit Button */}
            <div className="pt-2">
              <button
                type="submit"
                disabled={loading}
                className="w-full min-h-[48px] flex items-center justify-center gap-2 rounded-lg bg-[#302e29] text-white font-semibold hover:bg-[#211f1c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#302e29] disabled:opacity-70"
              >
                {loading ? (
                  <>
                    <Spinner size="sm" className="border-t-white" />
                    <span>Signing in…</span>
                  </>
                ) : (
                  <span>Sign in</span>
                )}
              </button>
            </div>
          </form>

      </div>

      {/* Footer Copyright */}
      <div className="w-full max-w-md mx-auto text-center mt-10">
        <p className="text-[11px] text-[#57594b] font-medium">
          {BRAND_CONFIG.footerText || `© 2026 ${BRAND_CONFIG.appName}. All rights reserved.`}
        </p>
      </div>
    </main>
  )
}
