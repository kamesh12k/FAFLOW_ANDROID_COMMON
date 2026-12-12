package com.faflow.teacher.ui.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.faflow.teacher.data.remote.CurrentPolicyOut
import com.faflow.teacher.data.remote.UserOut
import com.faflow.teacher.data.repository.AuthRepository
import com.faflow.teacher.data.repository.SessionState
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class AuthUiState(
    val isLoading: Boolean = false,
    val error: String? = null,
    val serverUrl: String = "",
    val serverUrlSaved: Boolean = false,
)

class AuthViewModel(private val authRepository: AuthRepository) : ViewModel() {

    val sessionState: StateFlow<SessionState> = authRepository.sessionState
    val sessionExpiredEvents: StateFlow<Int> = authRepository.sessionExpiredEvents

    private val _uiState = MutableStateFlow(AuthUiState(serverUrl = authRepository.getServerUrl()))
    val uiState: StateFlow<AuthUiState> = _uiState.asStateFlow()

    init {
        viewModelScope.launch {
            authRepository.bootstrapSession()
        }
    }

    fun clearError() {
        _uiState.value = _uiState.value.copy(error = null, serverUrlSaved = false)
    }

    fun updateServerUrl(url: String) {
        authRepository.setServerUrl(url)
        _uiState.value = _uiState.value.copy(
            serverUrl = authRepository.getServerUrl(),
            serverUrlSaved = true,
            error = null,
        )
    }

    fun login(identifier: String, password: String) {
        if (identifier.isBlank() || password.isBlank()) {
            _uiState.value = _uiState.value.copy(error = "Enter both institutional email/username and password.")
            return
        }
        viewModelScope.launch {
            _uiState.value = _uiState.value.copy(isLoading = true, error = null)
            authRepository.login(identifier, password)
                .onSuccess {
                    _uiState.value = _uiState.value.copy(isLoading = false, error = null)
                }
                .onFailure { err ->
                    _uiState.value = _uiState.value.copy(isLoading = false, error = err.message)
                }
        }
    }

    fun completeFirstLoginSetup(
        user: UserOut,
        newIdentifier: String,
        newPassword: String,
        confirmPassword: String,
    ) {
        val isTeacher = user.role.equals("teacher", ignoreCase = true)
        if (newIdentifier.isBlank()) {
            _uiState.value = _uiState.value.copy(
                error = if (isTeacher) "Enter your institutional email." else "Enter a new username."
            )
            return
        }
        if (newPassword.length < 8) {
            _uiState.value = _uiState.value.copy(error = "Password must be at least 8 characters.")
            return
        }
        if (newPassword != confirmPassword) {
            _uiState.value = _uiState.value.copy(error = "Passwords do not match.")
            return
        }
        viewModelScope.launch {
            _uiState.value = _uiState.value.copy(isLoading = true, error = null)
            authRepository.completeFirstLoginSetup(user, newIdentifier, newPassword, confirmPassword)
                .onSuccess {
                    _uiState.value = _uiState.value.copy(isLoading = false, error = null)
                }
                .onFailure { err ->
                    _uiState.value = _uiState.value.copy(isLoading = false, error = err.message)
                }
        }
    }

    fun acceptPolicy(policy: CurrentPolicyOut) {
        viewModelScope.launch {
            _uiState.value = _uiState.value.copy(isLoading = true, error = null)
            authRepository.acceptPolicy(policy.version)
                .onSuccess {
                    _uiState.value = _uiState.value.copy(isLoading = false, error = null)
                }
                .onFailure { err ->
                    _uiState.value = _uiState.value.copy(isLoading = false, error = err.message)
                }
        }
    }

    fun logout() {
        viewModelScope.launch {
            authRepository.logout()
        }
    }

    fun switchRole(targetRole: String, onResult: (Result<Unit>) -> Unit = {}) {
        viewModelScope.launch {
            _uiState.value = _uiState.value.copy(isLoading = true, error = null)
            authRepository.switchRole(targetRole)
                .onSuccess {
                    _uiState.value = _uiState.value.copy(isLoading = false, error = null)
                    onResult(Result.success(Unit))
                }
                .onFailure { err ->
                    _uiState.value = _uiState.value.copy(isLoading = false, error = err.message)
                    onResult(Result.failure(err))
                }
        }
    }

    class Factory(private val authRepository: AuthRepository) : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T {
            return AuthViewModel(authRepository) as T
        }
    }
}
