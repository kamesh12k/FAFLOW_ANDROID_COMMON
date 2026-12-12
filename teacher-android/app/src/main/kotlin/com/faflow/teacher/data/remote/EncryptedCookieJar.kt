package com.faflow.teacher.data.remote

import com.faflow.teacher.data.local.TokenStore
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl

/** Persists backend auth cookies in the app's encrypted preferences. */
class EncryptedCookieJar(private val tokenStore: TokenStore) : CookieJar {
    override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
        val current = loadSaved(url).associateBy { cookieIdentity(it) }.toMutableMap()
        cookies.forEach { cookie ->
            val key = cookieIdentity(cookie)
            if (cookie.expiresAt <= System.currentTimeMillis()) {
                current.remove(key)
            } else {
                current[key] = cookie
            }
        }
        tokenStore.saveAuthCookies(url.host, url.port, current.values.map(Cookie::toString))
    }

    override fun loadForRequest(url: HttpUrl): List<Cookie> {
        val now = System.currentTimeMillis()
        val saved = loadSaved(url)
        val valid = saved.filter { it.expiresAt > now && it.matches(url) }
        if (valid.size != saved.size) {
            tokenStore.saveAuthCookies(url.host, url.port, valid.map(Cookie::toString))
        }
        return valid
    }

    fun hasCookiesFor(url: HttpUrl): Boolean = loadForRequest(url).isNotEmpty()

    private fun loadSaved(url: HttpUrl): List<Cookie> = tokenStore
        .getAuthCookies(url.host, url.port)
        .mapNotNull { Cookie.parse(url, it) }

    private fun cookieIdentity(cookie: Cookie): String =
        "${cookie.name}|${cookie.domain}|${cookie.path}"
}
