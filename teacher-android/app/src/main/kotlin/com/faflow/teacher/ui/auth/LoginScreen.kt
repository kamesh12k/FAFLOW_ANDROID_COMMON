package com.faflow.teacher.ui.auth

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Dns
import androidx.compose.material.icons.outlined.Email
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import com.faflow.teacher.BuildConfig
import com.faflow.teacher.ui.components.FaflowBanner
import com.faflow.teacher.ui.components.FaflowCard
import com.faflow.teacher.ui.components.FaflowPrimaryButton
import com.faflow.teacher.ui.components.FaflowTextField
import com.faflow.teacher.ui.theme.FaflowColors
import com.faflow.teacher.ui.theme.FaflowRadii
import com.faflow.teacher.ui.theme.FaflowSpacing

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LoginScreen(
    uiState: AuthUiState,
    onLogin: (String, String) -> Unit,
    onUpdateServerUrl: (String) -> Unit,
    onClearError: () -> Unit,
    showEndpointSettings: Boolean = true,
) {
    var identifier by rememberSaveable { mutableStateOf("") }
    var password by rememberSaveable { mutableStateOf("") }
    var showPassword by rememberSaveable { mutableStateOf(false) }
    var showServerConfig by rememberSaveable { mutableStateOf(false) }
    var serverUrlDraft by rememberSaveable(uiState.serverUrl) { mutableStateOf(uiState.serverUrl) }

    Scaffold(containerColor = FaflowColors.Background) { padding ->
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Column(
                modifier = Modifier
                    .widthIn(max = 440.dp)
                    .fillMaxWidth()
                    .padding(padding)
                    .imePadding()
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = FaflowSpacing.ScreenPadding, vertical = FaflowSpacing.Space24),
                verticalArrangement = Arrangement.Center,
            ) {
                Spacer(Modifier.height(FaflowSpacing.Space16))

                Text(
                    text = "FAFLOW Teacher",
                    style = MaterialTheme.typography.titleMedium,
                    color = FaflowColors.TextPrimary,
                    fontWeight = FontWeight.SemiBold,
                )
                Spacer(Modifier.height(FaflowSpacing.Space24))

                Column {
                    Text(
                        text = "Sign in",
                        style = MaterialTheme.typography.headlineLarge,
                        color = FaflowColors.TextPrimary,
                    )
                    Spacer(Modifier.height(FaflowSpacing.Space24))

                    AnimatedVisibility(visible = !uiState.error.isNullOrBlank()) {
                        Column {
                            FaflowBanner(
                                message = uiState.error.orEmpty(),
                                icon = Icons.Outlined.ErrorOutline,
                                foregroundColor = FaflowColors.Error,
                                containerColor = FaflowColors.ErrorContainer,
                            )
                            Spacer(Modifier.height(FaflowSpacing.Space12))
                        }
                    }

                    FaflowTextField(
                        value = identifier,
                        onValueChange = {
                            identifier = it
                            onClearError()
                        },
                        label = "Institutional email or username",
                        leadingIcon = Icons.Outlined.Email,
                        keyboardOptions = KeyboardOptions(
                            keyboardType = KeyboardType.Email,
                            imeAction = ImeAction.Next,
                        ),
                        enabled = !uiState.isLoading,
                    )

                    Spacer(Modifier.height(FaflowSpacing.Space12))

                    FaflowTextField(
                        value = password,
                        onValueChange = {
                            password = it
                            onClearError()
                        },
                        label = "Password",
                        leadingIcon = Icons.Outlined.Lock,
                        visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                        trailingIcon = {
                            IconButton(
                                onClick = { showPassword = !showPassword },
                                modifier = Modifier.size(FaflowSpacing.TouchTarget),
                            ) {
                                Icon(
                                    imageVector = if (showPassword) Icons.Outlined.VisibilityOff else Icons.Outlined.Visibility,
                                    contentDescription = if (showPassword) "Hide password" else "Show password",
                                    tint = FaflowColors.TextSecondary,
                                )
                            }
                        },
                        keyboardOptions = KeyboardOptions(
                            keyboardType = KeyboardType.Password,
                            imeAction = ImeAction.Done,
                        ),
                        keyboardActions = KeyboardActions(onDone = { onLogin(identifier, password) }),
                        enabled = !uiState.isLoading,
                    )

                    Spacer(Modifier.height(FaflowSpacing.Space24))

                    FaflowPrimaryButton(
                        containerColor = FaflowColors.TextPrimary,
                        text = if (uiState.isLoading) "Signing in..." else "Sign in",
                        loading = uiState.isLoading,
                        onClick = { onLogin(identifier, password) },
                    )

                    Spacer(Modifier.height(FaflowSpacing.Space12))

                    Text(
                        text = "Can't sign in? Contact your department admin.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = FaflowColors.TextSecondary,
                    )
                }

                Spacer(Modifier.height(FaflowSpacing.Space16))

                if (showEndpointSettings) {
                // Server endpoint selector (for local/LAN testing)
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(FaflowRadii.Field))
                        .border(1.dp, FaflowColors.OutlineVariant, RoundedCornerShape(FaflowRadii.Field))
                        .background(FaflowColors.Surface)
                        .heightIn(min = FaflowSpacing.TouchTarget)
                        .clickable { showServerConfig = !showServerConfig }
                        .padding(horizontal = FaflowSpacing.Space16, vertical = FaflowSpacing.Space12),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                    ) {
                        Icon(
                            imageVector = Icons.Outlined.Dns,
                            contentDescription = null,
                            tint = FaflowColors.TextSecondary,
                            modifier = Modifier.size(18.dp),
                        )
                        Text(
                            text = "Server connection",
                            style = MaterialTheme.typography.labelLarge,
                            color = FaflowColors.TextPrimary,
                        )
                    }
                    Text(
                        text = if (showServerConfig) "Hide" else "Configure",
                        style = MaterialTheme.typography.labelMedium,
                        color = FaflowColors.TextPrimary,
                        fontWeight = FontWeight.SemiBold,
                    )
                }

                AnimatedVisibility(visible = showServerConfig) {
                    FaflowCard(modifier = Modifier.padding(top = FaflowSpacing.Space8)) {
                        FaflowTextField(
                            value = serverUrlDraft,
                            onValueChange = {
                                serverUrlDraft = it
                                onClearError()
                            },
                            label = "Backend API base URL",
                            placeholder = "http://127.0.0.1:8000/api/",
                            supportingText = "Use USB (127.0.0.1) with adb reverse, LAN IP on Wi-Fi, or 10.0.2.2 on Emulator.",
                        )
                        Spacer(Modifier.height(FaflowSpacing.Space8))
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                        ) {
                            val presets = listOf(
                                "USB (127.0.0.1)" to "http://127.0.0.1:8000/api/",
                                "Emulator (10.0.2.2)" to "http://10.0.2.2:8000/api/",
                            )
                            presets.forEach { (label, url) ->
                                FilterChip(
                                    selected = serverUrlDraft.trim() == url,
                                    onClick = {
                                        serverUrlDraft = url
                                        onUpdateServerUrl(url)
                                    },
                                    label = { Text(label) },
                                    colors = FilterChipDefaults.filterChipColors(
                                        selectedContainerColor = FaflowColors.TextPrimary,
                                        selectedLabelColor = FaflowColors.OnPrimary,
                                    ),
                                )
                            }
                        }
                        if (uiState.serverUrlSaved) {
                            Spacer(Modifier.height(FaflowSpacing.Space8))
                            Text(
                                text = "Server URL saved: ${uiState.serverUrl}",
                                style = MaterialTheme.typography.labelMedium,
                                color = FaflowColors.Success,
                            )
                        }
                        Spacer(Modifier.height(FaflowSpacing.Space12))
                        FaflowPrimaryButton(
                        containerColor = FaflowColors.TextPrimary,                            text = "Save server URL",
                            onClick = { onUpdateServerUrl(serverUrlDraft) },
                        )
                    }
                }
                }

                Spacer(Modifier.height(FaflowSpacing.Space24))
                Text(
                    text = "FAFLOW Teacher · v${BuildConfig.VERSION_NAME}",
                    style = MaterialTheme.typography.labelMedium,
                    color = FaflowColors.TextSecondary,
                    modifier = Modifier.align(Alignment.CenterHorizontally),
                )
            }
        }
    }
}
