package com.faflow.teacher.data.remote

import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import retrofit2.HttpException
import java.io.IOException

object ApiErrorParser {
    fun messageFor(throwable: Throwable): String {
        return when (throwable) {
            is HttpException -> {
                val raw = try {
                    throwable.response()?.errorBody()?.string()
                } catch (_: Exception) {
                    null
                }
                val parsed = raw?.let { body ->
                    runCatching {
                        val obj = NetworkClient.json.parseToJsonElement(body).jsonObject
                        obj["detail"]?.jsonPrimitive?.content
                            ?: obj["message"]?.jsonPrimitive?.content
                    }.getOrNull()
                }
                parsed ?: when (throwable.code()) {
                    401 -> "Session expired or invalid credentials."
                    403 -> "You do not have permission for this action."
                    404 -> "Requested record was not found."
                    422 -> "Please check your inputs and try again."
                    else -> "Server error (${throwable.code()}). Please try again."
                }
            }
            is IOException -> "Cannot reach FAFLOW server. Check your connection or server URL."
            else -> throwable.message ?: "Unexpected error occurred."
        }
    }
}
