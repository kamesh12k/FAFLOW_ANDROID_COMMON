package com.faflow.teacher.ui.auth

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Email
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Person
import androidx.compose.material.icons.outlined.RadioButtonUnchecked
import androidx.compose.material.icons.outlined.Shield
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import com.faflow.teacher.data.remote.UserOut
import com.faflow.teacher.ui.components.FaflowBanner
import com.faflow.teacher.ui.components.FaflowCard
import com.faflow.teacher.ui.components.FaflowOutlinedButton
import com.faflow.teacher.ui.components.FaflowPrimaryButton
import com.faflow.teacher.ui.components.FaflowStatusBadge
import com.faflow.teacher.ui.components.FaflowTextField
import com.faflow.teacher.ui.theme.FaflowColors
import com.faflow.teacher.ui.theme.FaflowRadii
import com.faflow.teacher.ui.theme.FaflowSpacing

@Composable
fun FirstLoginSetupScreen(
    user: UserOut,
    uiState: AuthUiState,
    onSubmit: (UserOut, String, String, String) -> Unit,
    onLogout: () -> Unit,
    onClearError: () -> Unit,
) {
    val isTeacher = user.role.equals("teacher", ignoreCase = true)
    var identifier by rememberSaveable(user.id) {
        mutableStateOf(if (isTeacher) (user.email ?: "") else (user.username ?: ""))
    }
    var newPassword by rememberSaveable { mutableStateOf("") }
    var confirmPassword by rememberSaveable { mutableStateOf("") }
    var showPassword by rememberSaveable { mutableStateOf(false) }

    val hasMinLength = newPassword.length >= 8
    val hasMixedCase = newPassword.any { it.isUpperCase() } && newPassword.any { it.isLowerCase() }
    val hasDigit = newPassword.any { it.isDigit() }
    val metCount = listOf(hasMinLength, hasMixedCase, hasDigit).count { it }
    val passwordsMismatch = confirmPassword.isNotEmpty() && confirmPassword != newPassword
    val isFormValid = identifier.isNotBlank() && metCount == 3 && confirmPassword == newPassword

    val (strengthLabel, strengthColor, filledSegments) = when {
        newPassword.isEmpty() -> Triple("Not set", FaflowColors.Outline, 0)
        metCount <= 1 -> Triple("Weak", FaflowColors.Error, 1)
        metCount == 2 -> Triple("Fair", FaflowColors.Warning, 2)
        newPassword.length >= 12 -> Triple("Strong", FaflowColors.Success, 4)
        else -> Triple("Good", FaflowColors.Success, 3)
    }

    Scaffold(
        containerColor = FaflowColors.Background,
        bottomBar = {
            Surface(
                color = FaflowColors.SurfaceVariant,
                border = BorderStroke(1.dp, FaflowColors.Outline),
            ) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = FaflowSpacing.Space24, vertical = FaflowSpacing.Space16),
                    verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                ) {
                    FaflowPrimaryButton(
                        text = if (uiState.isLoading) "Saving..." else "Save and continue",
                        loading = uiState.isLoading,
                        enabled = isFormValid,
                        onClick = { onSubmit(user, identifier, newPassword, confirmPassword) },
                    )
                    FaflowOutlinedButton(
                        text = "Sign out",
                        onClick = onLogout,
                        enabled = !uiState.isLoading,
                    )
                }
            }
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(FaflowSpacing.ScreenPadding),
            verticalArrangement = Arrangement.Top,
        ) {
            FaflowStatusBadge(
                label = "First-time security setup",
                icon = Icons.Outlined.Shield,
                foregroundColor = FaflowColors.Pending,
                containerColor = FaflowColors.PendingContainer,
            )
            Spacer(Modifier.height(FaflowSpacing.Space12))
            Text(
                text = "Set your personal password",
                style = MaterialTheme.typography.headlineMedium,
            )
            Spacer(Modifier.height(FaflowSpacing.Space4))
            Text(
                text = "Welcome, ${user.name}. Your account requires updated credentials before accessing FAFLOW Teacher.",
                style = MaterialTheme.typography.bodyMedium,
                color = FaflowColors.TextSecondary,
            )

            Spacer(Modifier.height(FaflowSpacing.Space24))

            FaflowCard {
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
                    label = if (isTeacher) "Institutional email" else "New username",
                    leadingIcon = if (isTeacher) Icons.Outlined.Email else Icons.Outlined.Person,
                    keyboardOptions = KeyboardOptions(
                        keyboardType = if (isTeacher) KeyboardType.Email else KeyboardType.Text,
                        imeAction = ImeAction.Next,
                    ),
                )

                Spacer(Modifier.height(FaflowSpacing.Space12))

                FaflowTextField(
                    value = newPassword,
                    onValueChange = {
                        newPassword = it
                        onClearError()
                    },
                    label = "New password",
                    leadingIcon = Icons.Outlined.Lock,
                    supportingText = "Minimum 8 characters.",
                    visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                    trailingIcon = {
                        IconButton(
                            onClick = { showPassword = !showPassword },
                            modifier = Modifier.size(FaflowSpacing.TouchTarget),
                        ) {
                            Icon(
                                imageVector = if (showPassword) Icons.Outlined.VisibilityOff else Icons.Outlined.Visibility,
                                contentDescription = "Toggle password",
                            )
                        }
                    },
                    keyboardOptions = KeyboardOptions(
                        keyboardType = KeyboardType.Password,
                        imeAction = ImeAction.Next,
                    ),
                )

                Spacer(Modifier.height(FaflowSpacing.Space12))

                // Password strength & requirements card (Figma 9:1647)
                FaflowCard(
                    containerColor = FaflowColors.Surface,
                    borderColor = FaflowColors.Outline,
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "Password strength",
                            style = MaterialTheme.typography.labelLarge,
                            color = FaflowColors.TextPrimary,
                        )
                        Text(
                            text = strengthLabel,
                            style = MaterialTheme.typography.labelLarge,
                            color = strengthColor,
                        )
                    }
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space4),
                    ) {
                        repeat(4) { index ->
                            Box(
                                modifier = Modifier
                                    .weight(1f)
                                    .height(8.dp)
                                    .clip(RoundedCornerShape(FaflowRadii.Chip))
                                    .background(
                                        if (index < filledSegments) strengthColor else FaflowColors.Outline,
                                    ),
                            )
                        }
                    }
                    Spacer(Modifier.height(FaflowSpacing.Space4))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text("Weak", style = MaterialTheme.typography.labelMedium, color = FaflowColors.TextSecondary)
                        Text("Strong", style = MaterialTheme.typography.labelMedium, color = FaflowColors.TextSecondary)
                    }
                    HorizontalDivider(
                        modifier = Modifier.padding(vertical = FaflowSpacing.Space12),
                        color = FaflowColors.Outline,
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "Password requirements",
                            style = MaterialTheme.typography.labelLarge,
                            color = FaflowColors.TextPrimary,
                        )
                        Text(
                            text = "$metCount of 3 met",
                            style = MaterialTheme.typography.labelMedium,
                            color = FaflowColors.TextSecondary,
                        )
                    }
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    PasswordRequirementRow("8+ characters", hasMinLength)
                    PasswordRequirementRow("Upper and lower case", hasMixedCase)
                    PasswordRequirementRow("A number", hasDigit)
                }

                Spacer(Modifier.height(FaflowSpacing.Space12))

                FaflowTextField(
                    value = confirmPassword,
                    onValueChange = {
                        confirmPassword = it
                        onClearError()
                    },
                    label = "Confirm password",
                    leadingIcon = Icons.Outlined.Lock,
                    isError = passwordsMismatch,
                    supportingText = if (passwordsMismatch) "Passwords do not match." else null,
                    visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(
                        keyboardType = KeyboardType.Password,
                        imeAction = ImeAction.Done,
                    ),
                )
            }
        }
    }
}

@Composable
private fun PasswordRequirementRow(
    label: String,
    met: Boolean,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = FaflowSpacing.Space4),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
    ) {
        Icon(
            imageVector = if (met) Icons.Outlined.CheckCircle else Icons.Outlined.RadioButtonUnchecked,
            contentDescription = null,
            tint = if (met) FaflowColors.Success else FaflowColors.TextSecondary,
            modifier = Modifier.size(20.dp),
        )
        Text(
            text = label,
            style = MaterialTheme.typography.bodyMedium,
            color = if (met) FaflowColors.TextPrimary else FaflowColors.TextSecondary,
        )
    }
}
