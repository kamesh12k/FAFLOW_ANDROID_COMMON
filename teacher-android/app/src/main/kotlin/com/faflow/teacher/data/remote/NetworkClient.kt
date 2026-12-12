package com.faflow.teacher.data.remote

import com.faflow.teacher.BuildConfig
import com.faflow.teacher.data.local.TokenStore
import kotlinx.serialization.json.Json
import okhttp3.Authenticator
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.Route
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import java.util.concurrent.TimeUnit

object NetworkClient {

    val json: Json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
        isLenient = true
        explicitNulls = false
    }

    fun createApiService(tokenStore: TokenStore): FaflowApiService {
        val retrofitBaseUrl = tokenStore.getBaseUrl().toHttpUrlOrNull()
            ?: error("Invalid API base URL: ${tokenStore.getBaseUrl()}")
        if (!BuildConfig.DEBUG && retrofitBaseUrl.isHttps.not()) {
            error("Release builds require an HTTPS API base URL.")
        }
        val cookieJar = EncryptedCookieJar(tokenStore)
        val dynamicBaseUrlInterceptor = Interceptor { chain ->
            val original = chain.request()
            val configuredBase = tokenStore.getBaseUrl().toHttpUrlOrNull()
            if (configuredBase != null) {
                val oldUrl = original.url
                if (oldUrl.host != configuredBase.host ||
                    oldUrl.port != configuredBase.port ||
                    oldUrl.scheme != configuredBase.scheme ||
                    oldUrl.encodedPath.substringBeforeLast('/') != configuredBase.encodedPath.trimEnd('/')
                ) {
                    val oldBasePath = retrofitBaseUrl.encodedPath
                    val relativePath = oldUrl.encodedPath.removePrefix(oldBasePath)
                    val newUrl = oldUrl.newBuilder()
                        .scheme(configuredBase.scheme)
                        .host(configuredBase.host)
                        .port(configuredBase.port)
                        .encodedPath(configuredBase.encodedPath + relativePath)
                        .build()
                    return@Interceptor chain.proceed(original.newBuilder().url(newUrl).build())
                }
            }
            chain.proceed(original)
        }

        val authHeaderInterceptor = Interceptor { chain ->
            val original = chain.request()
            val path = original.url.encodedPath
            val builder = original.newBuilder()
                .header("Accept", "application/json")

            if (!path.endsWith("/auth/login") && !path.endsWith("/auth/refresh")) {
                tokenStore.getAccessToken()?.let { token ->
                    builder.header("Authorization", "Bearer $token")
                }
                tokenStore.getDepartmentId()?.let { deptId ->
                    builder.header("X-Department-ID", deptId.toString())
                }
            }
            chain.proceed(builder.build())
        }

        val tokenAuthenticator = object : Authenticator {
            private val lock = Any()

            override fun authenticate(route: Route?, response: Response): Request? {
                val path = response.request.url.encodedPath
                if (path.endsWith("/auth/login") || path.endsWith("/auth/refresh")) {
                    return null
                }
                if (responseCount(response) >= 2) {
                    tokenStore.clearSession(notifyExpired = true)
                    return null
                }

                synchronized(lock) {
                    val currentToken = tokenStore.getAccessToken()
                    val reqAuth = response.request.header("Authorization")
                    if (currentToken != null && reqAuth != "Bearer $currentToken") {
                        return response.request.newBuilder()
                            .header("Authorization", "Bearer $currentToken")
                            .build()
                    }

                    val refreshUrl = tokenStore.getBaseUrl().toHttpUrlOrNull()?.resolve("auth/refresh")
                    if (refreshUrl == null || !cookieJar.hasCookiesFor(refreshUrl)) {
                        tokenStore.clearSession(notifyExpired = true)
                        return null
                    }

                    val refreshReq = Request.Builder()
                        .url(refreshUrl)
                        .post(ByteArray(0).toRequestBody(null))
                        .build()

                    val refreshClient = OkHttpClient.Builder()
                        .cookieJar(cookieJar)
                        .connectTimeout(15, TimeUnit.SECONDS)
                        .readTimeout(15, TimeUnit.SECONDS)
                        .build()

                    return try {
                        refreshClient.newCall(refreshReq).execute().use { refreshRes ->
                            if (!refreshRes.isSuccessful) {
                                tokenStore.clearSession(notifyExpired = true)
                                null
                            } else {
                                val raw = refreshRes.body?.string().orEmpty()
                                val tokenRes = json.decodeFromString(TokenResponse.serializer(), raw)
                                tokenStore.saveTokens(tokenRes.accessToken, tokenRes.refreshToken)
                                response.request.newBuilder()
                                    .header("Authorization", "Bearer ${tokenRes.accessToken}")
                                    .build()
                            }
                        }
                    } catch (_: Exception) {
                        tokenStore.clearSession(notifyExpired = true)
                        null
                    }
                }
            }
        }

        val dynamicLogging = Interceptor { chain ->
            val logging = HttpLoggingInterceptor().apply {
                level = if (BuildConfig.DEBUG && tokenStore.isVerboseLoggingEnabled()) {
                    HttpLoggingInterceptor.Level.BODY
                } else {
                    HttpLoggingInterceptor.Level.NONE
                }
            }
            logging.intercept(chain)
        }

        val okHttp = OkHttpClient.Builder()
            .cookieJar(cookieJar)
            .addInterceptor(dynamicBaseUrlInterceptor)
            .addInterceptor(authHeaderInterceptor)
            .addInterceptor(NetworkLogBuffer.interceptor)
            .addInterceptor(dynamicLogging)
            .authenticator(tokenAuthenticator)
            .connectTimeout(20, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .build()

        val retrofit = Retrofit.Builder()
            .baseUrl(tokenStore.getBaseUrl())
            .client(okHttp)
            .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
            .build()

        return retrofit.create(FaflowApiService::class.java)
    }

    private fun responseCount(response: Response): Int {
        var res: Response? = response
        var count = 1
        while (res?.priorResponse != null) {
            count++
            res = res.priorResponse
        }
        return count
    }
}
