package com.faflow.teacher.data.remote

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import okhttp3.Interceptor
import java.util.concurrent.atomic.AtomicLong

data class NetworkLogEntry(
    val id: Long,
    val method: String,
    val path: String,
    val statusCode: Int?,
    val durationMs: Long,
    val error: String? = null,
)

object NetworkLogBuffer {
    private const val MAX_ENTRIES = 30
    private val seq = AtomicLong(1)
    private val _entries = MutableStateFlow<List<NetworkLogEntry>>(emptyList())
    val entries: StateFlow<List<NetworkLogEntry>> = _entries.asStateFlow()

    fun record(
        method: String,
        path: String,
        statusCode: Int?,
        durationMs: Long,
        error: String? = null,
    ) {
        val entry = NetworkLogEntry(
            id = seq.getAndIncrement(),
            method = method,
            path = path,
            statusCode = statusCode,
            durationMs = durationMs,
            error = error,
        )
        synchronized(this) {
            _entries.value = (listOf(entry) + _entries.value).take(MAX_ENTRIES)
        }
    }

    fun clear() {
        synchronized(this) {
            _entries.value = emptyList()
        }
    }

    val interceptor: Interceptor = Interceptor { chain ->
        val req = chain.request()
        val startNs = System.nanoTime()
        try {
            val res = chain.proceed(req)
            val durationMs = (System.nanoTime() - startNs) / 1_000_000
            record(
                method = req.method,
                path = req.url.encodedPath,
                statusCode = res.code,
                durationMs = durationMs,
            )
            res
        } catch (t: Throwable) {
            val durationMs = (System.nanoTime() - startNs) / 1_000_000
            record(
                method = req.method,
                path = req.url.encodedPath,
                statusCode = null,
                durationMs = durationMs,
                error = t.message ?: t.javaClass.simpleName,
            )
            throw t
        }
    }
}
