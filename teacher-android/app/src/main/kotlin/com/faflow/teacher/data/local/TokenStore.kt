package com.faflow.teacher.data.local

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.faflow.teacher.BuildConfig
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class TokenStore(context: Context) {
    private val prefs: SharedPreferences = run {
        val masterKey = MasterKey.Builder(context)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build()
        EncryptedSharedPreferences.create(
            context,
            "faflow_secure_prefs",
            masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    }

    private val _sessionExpiredEvents = MutableStateFlow(0)
    val sessionExpiredEvents: StateFlow<Int> = _sessionExpiredEvents.asStateFlow()

    fun getAccessToken(): String? = prefs.getString(KEY_ACCESS_TOKEN, null)

    fun getRefreshToken(): String? = prefs.getString(KEY_REFRESH_TOKEN, null)

    fun saveTokens(accessToken: String, refreshToken: String?) {
        prefs.edit().apply {
            putString(KEY_ACCESS_TOKEN, accessToken)
            if (!refreshToken.isNullOrBlank()) {
                putString(KEY_REFRESH_TOKEN, refreshToken)
            }
        }.apply()
    }

    fun getDepartmentId(): Int? {
        val v = prefs.getInt(KEY_DEPARTMENT_ID, -1)
        return if (v > 0) v else null
    }

    fun saveDepartmentId(departmentId: Int?) {
        prefs.edit().apply {
            if (departmentId != null && departmentId > 0) {
                putInt(KEY_DEPARTMENT_ID, departmentId)
            } else {
                remove(KEY_DEPARTMENT_ID)
            }
        }.apply()
    }

    fun getBaseUrl(): String {
        val saved = prefs.getString(KEY_BASE_URL, null)?.trim()
        val raw = if (!saved.isNullOrBlank()) saved else BuildConfig.DEFAULT_BASE_URL
        return if (raw.endsWith("/")) raw else "$raw/"
    }

    fun saveBaseUrl(url: String) {
        var normalized = url.trim()
        if (normalized.isBlank()) return
        if (!normalized.startsWith("http://", ignoreCase = true) &&
            !normalized.startsWith("https://", ignoreCase = true)
        ) {
            normalized = "http://$normalized"
        }
        normalized = normalized.trimEnd('/')
        if (!normalized.endsWith("/api", ignoreCase = true)) {
            normalized = "$normalized/api"
        }
        normalized = "$normalized/"
        if (!BuildConfig.DEBUG && !normalized.startsWith("https://", ignoreCase = true)) {
            return
        }
        prefs.edit().putString(KEY_BASE_URL, normalized).apply()
    }

    fun isVerboseLoggingEnabled(): Boolean =
        BuildConfig.DEBUG && prefs.getBoolean(KEY_VERBOSE_LOGGING, false)

    fun setVerboseLoggingEnabled(enabled: Boolean) {
        prefs.edit().putBoolean(KEY_VERBOSE_LOGGING, enabled).apply()
    }

    fun getLastNotifiedId(): Int = prefs.getInt(KEY_LAST_NOTIFIED_ID, 0)

    fun setLastNotifiedId(id: Int) {
        prefs.edit().putInt(KEY_LAST_NOTIFIED_ID, id).apply()
    }

    fun getAuthCookies(host: String, port: Int): List<String> =
        prefs.getString(cookieKey(host, port), null)
            ?.lineSequence()
            ?.filter(String::isNotBlank)
            ?.toList()
            .orEmpty()

    fun saveAuthCookies(host: String, port: Int, cookies: List<String>) {
        val key = cookieKey(host, port)
        if (cookies.isEmpty()) {
            prefs.edit().remove(key).apply()
        } else {
            prefs.edit().putString(key, cookies.joinToString("\n")).apply()
        }
    }

    fun clearSession(notifyExpired: Boolean = false) {
        val editor = prefs.edit()
            .remove(KEY_ACCESS_TOKEN)
            .remove(KEY_REFRESH_TOKEN)
            .remove(KEY_DEPARTMENT_ID)
        prefs.all.keys
            .filter { it.startsWith(KEY_AUTH_COOKIE_PREFIX) }
            .forEach { key -> editor.remove(key) }
        editor.apply()
        if (notifyExpired) {
            _sessionExpiredEvents.value += 1
        }
    }

    companion object {
        private const val KEY_ACCESS_TOKEN = "access_token"
        private const val KEY_REFRESH_TOKEN = "refresh_token"
        private const val KEY_DEPARTMENT_ID = "department_id"
        private const val KEY_BASE_URL = "base_url"
        private const val KEY_VERBOSE_LOGGING = "verbose_http_logging"
        private const val KEY_LAST_NOTIFIED_ID = "last_notified_id"
        private const val KEY_AUTH_COOKIE_PREFIX = "auth_cookie_"

        private fun cookieKey(host: String, port: Int): String =
            "$KEY_AUTH_COOKIE_PREFIX${host.lowercase()}_$port"
    }
}
