package com.faflow.teacher.ui.auth

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Gavel
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.HorizontalDivider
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
import androidx.compose.ui.unit.dp
import com.faflow.teacher.data.remote.CurrentPolicyOut
import com.faflow.teacher.data.remote.UserOut
import com.faflow.teacher.ui.components.FaflowBanner
import com.faflow.teacher.ui.components.FaflowCard
import com.faflow.teacher.ui.components.FaflowPrimaryButton
import com.faflow.teacher.ui.components.FaflowStatusBadge
import com.faflow.teacher.ui.theme.FaflowColors
import com.faflow.teacher.ui.theme.FaflowRadii
import com.faflow.teacher.ui.theme.FaflowSpacing

@Composable
fun PolicyConsentScreen(
    user: UserOut,
    policy: CurrentPolicyOut,
    uiState: AuthUiState,
    onAccept: (CurrentPolicyOut) -> Unit,
) {
    var agreed by rememberSaveable { mutableStateOf(false) }

    Scaffold(containerColor = FaflowColors.Background) { padding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(FaflowColors.TextPrimary.copy(alpha = 0.32f))
                .padding(padding)
                .padding(top = FaflowSpacing.Space32),
            contentAlignment = Alignment.BottomCenter,
        ) {
            Surface(
                modifier = Modifier.fillMaxSize(),
                shape = RoundedCornerShape(
                    topStart = FaflowRadii.Sheet,
                    topEnd = FaflowRadii.Sheet,
                ),
                color = FaflowColors.Surface,
            ) {
                Column(modifier = Modifier.fillMaxSize()) {
                    // DragHandleArea
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(24.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        Box(
                            modifier = Modifier
                                .width(32.dp)
                                .height(4.dp)
                                .clip(RoundedCornerShape(FaflowRadii.Chip))
                                .background(FaflowColors.TextSecondary),
                        )
                    }

                    Column(
                        modifier = Modifier
                            .weight(1f)
                            .padding(horizontal = FaflowSpacing.Space24),
                    ) {
                        FaflowStatusBadge(
                            label = "Policy v${policy.version}",
                            icon = Icons.Outlined.Gavel,
                            foregroundColor = FaflowColors.Submitted,
                            containerColor = FaflowColors.SubmittedContainer,
                        )
                        Spacer(Modifier.height(FaflowSpacing.Space8))
                        Text(
                            text = policy.title.ifBlank { "Privacy & usage policy" },
                            style = MaterialTheme.typography.titleLarge,
                            color = FaflowColors.TextPrimary,
                        )
                        Spacer(Modifier.height(FaflowSpacing.Space4))
                        Text(
                            text = "Signed in as ${user.name}. Review and accept the institutional terms to continue.",
                            style = MaterialTheme.typography.bodyMedium,
                            color = FaflowColors.TextSecondary,
                        )

                        Spacer(Modifier.height(FaflowSpacing.Space16))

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

                        Column(
                            modifier = Modifier
                                .weight(1f)
                                .verticalScroll(rememberScrollState()),
                            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space16),
                        ) {
                            if (!policy.summary.isNullOrBlank()) {
                                FaflowCard(containerColor = FaflowColors.Background) {
                                    Text(
                                        text = policy.summary,
                                        style = MaterialTheme.typography.bodyMedium,
                                        color = FaflowColors.TextPrimary,
                                    )
                                }
                            }

                            if (policy.sections.isEmpty() && policy.notices.isEmpty()) {
                                PolicyNumberedSection(
                                    number = "01",
                                    title = "Data we collect",
                                    body = "We collect account details, such as your name and institution username, and the attendance, timetable, and leave records you enter.",
                                )
                                HorizontalDivider(color = FaflowColors.Outline)
                                PolicyNumberedSection(
                                    number = "02",
                                    title = "How it's used",
                                    body = "This information helps your institution manage class attendance, coordinate teaching schedules, and process staff leave requests.",
                                )
                                HorizontalDivider(color = FaflowColors.Outline)
                                PolicyNumberedSection(
                                    number = "03",
                                    title = "Your responsibilities",
                                    body = "Keep your sign-in details private, enter accurate records, and only access student information for your assigned duties.",
                                )
                            } else {
                                policy.sections.forEachIndexed { index, section ->
                                    if (index > 0) {
                                        HorizontalDivider(color = FaflowColors.Outline)
                                    }
                                    PolicyNumberedSection(
                                        number = (index + 1).toString().padStart(2, '0'),
                                        title = section.title.ifBlank { "Section ${index + 1}" },
                                        body = buildString {
                                            if (section.content.isNotBlank()) append(section.content)
                                            section.items.forEach { item ->
                                                if (isNotEmpty()) append("\n")
                                                append("• $item")
                                            }
                                        },
                                    )
                                }
                                if (policy.notices.isNotEmpty()) {
                                    HorizontalDivider(color = FaflowColors.Outline)
                                    PolicyNumberedSection(
                                        number = (policy.sections.size + 1).toString().padStart(2, '0'),
                                        title = "Key notices",
                                        body = policy.notices.joinToString("\n") { "• $it" },
                                    )
                                }
                            }
                            Spacer(Modifier.height(FaflowSpacing.Space8))
                        }
                    }

                    // Sticky consent footer
                    Surface(
                        color = FaflowColors.SurfaceVariant,
                        border = androidx.compose.foundation.BorderStroke(1.dp, FaflowColors.Outline),
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = FaflowSpacing.Space24, vertical = FaflowSpacing.Space16),
                        ) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .heightIn(min = FaflowSpacing.TouchTarget)
                                    .clip(RoundedCornerShape(FaflowRadii.Field))
                                    .clickable { agreed = !agreed }
                                    .padding(vertical = FaflowSpacing.Space4),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Checkbox(
                                    checked = agreed,
                                    onCheckedChange = { agreed = it },
                                    colors = CheckboxDefaults.colors(checkedColor = FaflowColors.Primary),
                                )
                                Text(
                                    text = "I have read and agree to the institutional policy",
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = FaflowColors.TextPrimary,
                                )
                            }

                            Spacer(Modifier.height(FaflowSpacing.Space12))

                            FaflowPrimaryButton(
                                text = if (uiState.isLoading) "Submitting..." else "Accept & continue",
                                enabled = agreed,
                                loading = uiState.isLoading,
                                onClick = { onAccept(policy) },
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun PolicyNumberedSection(
    number: String,
    title: String,
    body: String,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
        verticalAlignment = Alignment.Top,
    ) {
        Box(
            modifier = Modifier
                .size(28.dp)
                .clip(RoundedCornerShape(FaflowRadii.Field))
                .background(FaflowColors.SurfaceVariant),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = number,
                style = MaterialTheme.typography.labelMedium,
                color = FaflowColors.Primary,
            )
        }
        Column(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space4),
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleMedium,
                color = FaflowColors.TextPrimary,
            )
            if (body.isNotBlank()) {
                Text(
                    text = body,
                    style = MaterialTheme.typography.bodyMedium,
                    color = FaflowColors.TextSecondary,
                )
            }
        }
    }
}
