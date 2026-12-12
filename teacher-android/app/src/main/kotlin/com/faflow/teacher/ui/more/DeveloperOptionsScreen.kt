package com.faflow.teacher.ui.more

import android.os.Build
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.Dns
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.FavoriteBorder
import androidx.compose.material.icons.outlined.Http
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Key
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.faflow.teacher.AppContainer
import com.faflow.teacher.BuildConfig
import com.faflow.teacher.data.remote.HealthOut
import com.faflow.teacher.data.remote.NetworkLogBuffer
import com.faflow.teacher.data.remote.UserOut
import com.faflow.teacher.ui.components.FaflowBanner
import com.faflow.teacher.ui.components.FaflowCard
import com.faflow.teacher.ui.components.FaflowEmptyState
import com.faflow.teacher.ui.components.FaflowOutlinedButton
import com.faflow.teacher.ui.components.FaflowPrimaryButton
import com.faflow.teacher.ui.components.FaflowSectionHeader
import com.faflow.teacher.ui.components.FaflowStatusBadge
import com.faflow.teacher.ui.components.FaflowTextField
import com.faflow.teacher.ui.components.FaflowTopBar
import com.faflow.teacher.ui.theme.FaflowColors
import com.faflow.teacher.ui.theme.FaflowSpacing
import kotlinx.coroutines.launch

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun DeveloperOptionsScreen(
    container: AppContainer,
    user: UserOut,
    activeRole: String,
    onBack: () -> Unit,
    onForceLogout: () -> Unit,
    onMessage: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    val tokenStore = container.tokenStore
    val repository = container.teacherRepository

    var serverUrl by remember { mutableStateOf(tokenStore.getBaseUrl()) }
    var verboseLogging by remember { mutableStateOf(tokenStore.isVerboseLoggingEnabled()) }
    var checkingHealth by remember { mutableStateOf(false) }
    var healthResult by remember { mutableStateOf<HealthOut?>(null) }
    var healthError by remember { mutableStateOf<String?>(null) }

    val logs by NetworkLogBuffer.entries.collectAsState()
    val hasAccessToken = !tokenStore.getAccessToken().isNullOrBlank()
    val hasRefreshToken = !tokenStore.getRefreshToken().isNullOrBlank()

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(
                title = "Developer options",
                subtitle = "${BuildConfig.BUILD_TYPE.uppercase()} • ${BuildConfig.VERSION_NAME}",
                showBack = true,
                onBack = onBack,
            )
        },
    ) { padding ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
            contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space16),
        ) {
            // 1. Server & Health Diagnostics
            item {
                FaflowSectionHeader(title = "Backend endpoint & health")
                Spacer(Modifier.height(FaflowSpacing.Space8))
                FaflowCard {
                    FaflowTextField(
                        value = serverUrl,
                        onValueChange = { serverUrl = it },
                        label = "API Base URL",
                        leadingIcon = Icons.Outlined.Dns,
                        placeholder = "http://10.0.2.2:8000/api/",
                    )
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                        verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                    ) {
                        val presets = listOf(
                            "Emulator" to "http://10.0.2.2:8000/api/",
                            "Localhost" to "http://127.0.0.1:8000/api/",
                        )
                        presets.forEach { (label, url) ->
                            FilterChip(
                                selected = serverUrl.trim() == url,
                                onClick = { serverUrl = url },
                                label = { Text(label) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = FaflowColors.Primary,
                                    selectedLabelColor = FaflowColors.OnPrimary,
                                ),
                            )
                        }
                    }
                    Spacer(Modifier.height(FaflowSpacing.Space12))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                    ) {
                        FaflowOutlinedButton(
                            text = "Save URL",
                            modifier = Modifier.weight(1f),
                            onClick = {
                                tokenStore.saveBaseUrl(serverUrl)
                                serverUrl = tokenStore.getBaseUrl()
                                onMessage("Base URL saved: $serverUrl")
                            },
                        )
                        FaflowPrimaryButton(
                            text = "Test /health",
                            loading = checkingHealth,
                            leadingIcon = Icons.Outlined.FavoriteBorder,
                            modifier = Modifier.weight(1f),
                            onClick = {
                                scope.launch {
                                    checkingHealth = true
                                    healthError = null
                                    healthResult = null
                                    repository.getHealth()
                                        .onSuccess { healthResult = it }
                                        .onFailure { healthError = it.message }
                                    checkingHealth = false
                                }
                            },
                        )
                    }

                    healthResult?.let { h ->
                        Spacer(Modifier.height(FaflowSpacing.Space12))
                        FaflowBanner(
                            message = "${h.service} (${h.version}) • DB: ${h.database} (${h.dbLatencyMs} ms)",
                            icon = Icons.Outlined.CheckCircle,
                            foregroundColor = FaflowColors.Success,
                            containerColor = FaflowColors.SuccessContainer,
                        )
                    }
                    if (!healthError.isNullOrBlank()) {
                        Spacer(Modifier.height(FaflowSpacing.Space12))
                        FaflowBanner(
                            message = healthError.orEmpty(),
                            icon = Icons.Outlined.ErrorOutline,
                            foregroundColor = FaflowColors.Error,
                            containerColor = FaflowColors.ErrorContainer,
                        )
                    }
                }
            }

            // 2. Session & Auth Diagnostics
            item {
                FaflowSectionHeader(title = "Session & auth diagnostics")
                Spacer(Modifier.height(FaflowSpacing.Space8))
                FaflowCard {
                    DevInfoRow("User ID", "#${user.id}")
                    HorizontalDivider(color = FaflowColors.OutlineVariant, modifier = Modifier.padding(vertical = 8.dp))
                    DevInfoRow("Active role", activeRole)
                    HorizontalDivider(color = FaflowColors.OutlineVariant, modifier = Modifier.padding(vertical = 8.dp))
                    DevInfoRow("X-Department-ID", tokenStore.getDepartmentId()?.toString() ?: "None")
                    HorizontalDivider(color = FaflowColors.OutlineVariant, modifier = Modifier.padding(vertical = 8.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("Tokens", style = MaterialTheme.typography.bodyMedium)
                        Row(horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8)) {
                            FaflowStatusBadge(
                                label = if (hasAccessToken) "Access OK" else "No Access",
                                icon = Icons.Outlined.Key,
                                foregroundColor = if (hasAccessToken) FaflowColors.Success else FaflowColors.Error,
                                containerColor = if (hasAccessToken) FaflowColors.SuccessContainer else FaflowColors.ErrorContainer,
                            )
                            FaflowStatusBadge(
                                label = if (hasRefreshToken) "Refresh OK" else "No Refresh",
                                icon = Icons.Outlined.Key,
                                foregroundColor = if (hasRefreshToken) FaflowColors.Submitted else FaflowColors.Queued,
                                containerColor = if (hasRefreshToken) FaflowColors.SubmittedContainer else FaflowColors.QueuedContainer,
                            )
                        }
                    }
                    Spacer(Modifier.height(FaflowSpacing.Space12))
                    FaflowOutlinedButton(
                        text = "Clear local session & sign out",
                        contentColor = FaflowColors.Error,
                        onClick = onForceLogout,
                    )
                }
            }

            // 3. HTTP Logging & Live Request Inspector
            item {
                FaflowSectionHeader(title = "Network inspector")
                Spacer(Modifier.height(FaflowSpacing.Space8))
                FaflowCard {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text("Verbose HTTP logging", style = MaterialTheme.typography.titleMedium)
                            Text("Log full request/response bodies to Logcat", style = MaterialTheme.typography.bodyMedium)
                        }
                        Switch(
                            checked = verboseLogging,
                            onCheckedChange = {
                                verboseLogging = it
                                tokenStore.setVerboseLoggingEnabled(it)
                            },
                        )
                    }
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "Recent requests (${logs.size})",
                            style = MaterialTheme.typography.labelLarge,
                            color = FaflowColors.TextSecondary,
                        )
                        if (logs.isNotEmpty()) {
                            TextButton(onClick = { NetworkLogBuffer.clear() }) {
                                Text("Clear logs", color = FaflowColors.Primary)
                            }
                        }
                    }
                }
            }

            if (logs.isEmpty()) {
                item {
                    FaflowEmptyState(
                        icon = Icons.Outlined.Http,
                        title = "No HTTP traffic recorded yet",
                        description = "Tap Test /health or navigate across screens to inspect live API calls.",
                    )
                }
            } else {
                items(logs, key = { it.id }) { entry ->
                    val ok = entry.statusCode != null && entry.statusCode in 200..299
                    FaflowCard(contentPadding = PaddingValues(FaflowSpacing.Space12)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                text = "${entry.method} ${entry.path}",
                                style = MaterialTheme.typography.labelLarge,
                                modifier = Modifier.weight(1f),
                            )
                            FaflowStatusBadge(
                                label = entry.statusCode?.let { "$it • ${entry.durationMs}ms" } ?: "ERR • ${entry.durationMs}ms",
                                icon = if (ok) Icons.Outlined.CheckCircle else Icons.Outlined.ErrorOutline,
                                foregroundColor = if (ok) FaflowColors.Success else FaflowColors.Error,
                                containerColor = if (ok) FaflowColors.SuccessContainer else FaflowColors.ErrorContainer,
                            )
                        }
                        if (!entry.error.isNullOrBlank()) {
                            Spacer(Modifier.height(4.dp))
                            Text(
                                text = entry.error,
                                style = MaterialTheme.typography.labelMedium,
                                color = FaflowColors.Error,
                            )
                        }
                    }
                }
            }

            // 4. Build & Device Info
            item {
                FaflowSectionHeader(title = "Build & device")
                Spacer(Modifier.height(FaflowSpacing.Space8))
                FaflowCard {
                    DevInfoRow("Application ID", BuildConfig.APPLICATION_ID)
                    HorizontalDivider(color = FaflowColors.OutlineVariant, modifier = Modifier.padding(vertical = 8.dp))
                    DevInfoRow("Version", "${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})")
                    HorizontalDivider(color = FaflowColors.OutlineVariant, modifier = Modifier.padding(vertical = 8.dp))
                    DevInfoRow("Device", "${Build.MANUFACTURER} ${Build.MODEL}")
                    HorizontalDivider(color = FaflowColors.OutlineVariant, modifier = Modifier.padding(vertical = 8.dp))
                    DevInfoRow("Android OS", "Android ${Build.VERSION.RELEASE} (API ${Build.VERSION.SDK_INT})")
                }
            }
        }
    }
}

@Composable
private fun DevInfoRow(label: String, value: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(label, style = MaterialTheme.typography.bodyMedium)
        Text(value, style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold)
    }
}
