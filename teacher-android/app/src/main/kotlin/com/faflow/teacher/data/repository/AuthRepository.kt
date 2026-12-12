package com.faflow.teacher.data.repository

import com.faflow.teacher.data.local.TokenStore
import com.faflow.teacher.data.remote.ApiErrorParser
import com.faflow.teacher.data.remote.CurrentPolicyOut
import com.faflow.teacher.data.remote.FaflowApiService
import com.faflow.teacher.data.remote.FirstLoginSetupRequest
import com.faflow.teacher.data.remote.PolicyAcceptRequest
import com.faflow.teacher.data.remote.SwitchRoleRequest
import com.faflow.teacher.data.remote.TokenResponse
import com.faflow.teacher.data.remote.UserLoginRequest
import com.faflow.teacher.data.remote.UserOut
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

sealed interface SessionState {
    data object Loading : SessionState
    data object Unauthenticated : SessionState
    data class NeedsFirstLoginSetup(val user: UserOut) : SessionState
    data class NeedsPolicyConsent(val user: UserOut, val policy: CurrentPolicyOut) : SessionState
    data class Authenticated(
        val user: UserOut,
        val activeRole: String,
        val availableRoles: List<String> = listOf(activeRole),
    ) : SessionState
}

class AuthRepository(
    private val api: FaflowApiService,
    private val tokenStore: TokenStore,
) {
    private val _sessionState = MutableStateFlow<SessionState>(SessionState.Loading)
    val sessionState: StateFlow<SessionState> = _sessionState.asStateFlow()

    val sessionExpiredEvents: StateFlow<Int> = tokenStore.sessionExpiredEvents

    fun getServerUrl(): String = tokenStore.getBaseUrl()

    fun setServerUrl(url: String) {
        tokenStore.saveBaseUrl(url)
    }

    suspend fun bootstrapSession() {
        val token = tokenStore.getAccessToken()
        if (token.isNullOrBlank()) {
            _sessionState.value = SessionState.Unauthenticated
            return
        }
        runCatching { api.getMe() }
            .onSuccess { me -> evaluateUserGate(me.user, me.activeRole, me.roles) }
            .onFailure {
                tokenStore.clearSession()
                _sessionState.value = SessionState.Unauthenticated
            }
    }

    suspend fun login(identifier: String, password: String): Result<SessionState> {
        return runCatching {
            val tokenRes: TokenResponse = api.login(UserLoginRequest(identifier.trim(), password))
            tokenStore.saveTokens(tokenRes.accessToken, tokenRes.refreshToken)
            tokenStore.saveDepartmentId(tokenRes.user.departmentId)
            val role = tokenRes.activeRole ?: tokenRes.user.role
            evaluateUserGate(tokenRes.user, role, tokenRes.roles)
        }.recoverCatching { throwable ->
            throw IllegalStateException(ApiErrorParser.messageFor(throwable), throwable)
        }
    }

    suspend fun completeFirstLoginSetup(
        user: UserOut,
        newIdentifier: String,
        newPassword: String,
        confirmPassword: String,
    ): Result<SessionState> {
        val isTeacher = user.role.equals("teacher", ignoreCase = true)
        return runCatching {
            val res = api.firstLoginSetup(
                FirstLoginSetupRequest(
                    newUsername = if (isTeacher) null else newIdentifier.trim(),
                    newEmail = if (isTeacher) newIdentifier.trim() else null,
                    newPassword = newPassword,
                    confirmPassword = confirmPassword,
                )
            )
            tokenStore.saveTokens(res.accessToken, res.refreshToken)
            evaluateUserGate(res.user, res.activeRole ?: res.user.role, res.roles)
        }.recoverCatching { throwable ->
            throw IllegalStateException(ApiErrorParser.messageFor(throwable), throwable)
        }
    }

    suspend fun acceptPolicy(version: String): Result<SessionState> {
        return runCatching {
            val res = api.acceptPolicy(PolicyAcceptRequest(version))
            runCatching { api.completeOnboarding() }
            val me = runCatching { api.getMe() }.getOrNull()
            val user = res.user ?: me?.user ?: throw IllegalStateException("Session expired")
            val role = me?.activeRole ?: user.role
            val roles = me?.roles?.ifEmpty { listOf(role) } ?: listOf(role)
            val state = SessionState.Authenticated(user, role, roles)
            _sessionState.value = state
            state
        }.recoverCatching { throwable ->
            throw IllegalStateException(ApiErrorParser.messageFor(throwable), throwable)
        }
    }

    suspend fun switchRole(targetRole: String): Result<SessionState> {
        return runCatching {
            val res = api.switchRole(
                SwitchRoleRequest(
                    targetRole = targetRole,
                    departmentId = tokenStore.getDepartmentId(),
                )
            )
            tokenStore.saveTokens(res.accessToken, res.refreshToken)
            val role = res.activeRole ?: targetRole
            val roles = res.roles.ifEmpty { listOf(role) }
            val state = SessionState.Authenticated(res.user, role, roles)
            _sessionState.value = state
            state
        }.recoverCatching { throwable ->
            throw IllegalStateException(ApiErrorParser.messageFor(throwable), throwable)
        }
    }

    suspend fun logout() {
        runCatching { api.logout() }
        tokenStore.clearSession()
        _sessionState.value = SessionState.Unauthenticated
    }

    fun forceLocalLogout() {
        tokenStore.clearSession()
        _sessionState.value = SessionState.Unauthenticated
    }

    private suspend fun evaluateUserGate(
        user: UserOut,
        activeRole: String,
        roles: List<String> = emptyList(),
    ): SessionState {
        if (user.mustChangeCredentials) {
            val state = SessionState.NeedsFirstLoginSetup(user)
            _sessionState.value = state
            return state
        }
        val policy = runCatching { api.getCurrentPolicy() }.getOrNull()
        val effectiveRoles = roles.ifEmpty { listOf(activeRole) }
        val state = if (policy != null && user.policyVersionAccepted != policy.version) {
            SessionState.NeedsPolicyConsent(user, policy)
        } else {
            SessionState.Authenticated(user, activeRole, effectiveRoles)
        }
        _sessionState.value = state
        return state
    }
}
