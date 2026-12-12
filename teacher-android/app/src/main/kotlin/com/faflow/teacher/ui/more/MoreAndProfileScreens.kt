package com.faflow.teacher.ui.more

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Logout
import androidx.compose.material.icons.outlined.AssignmentTurnedIn
import androidx.compose.material.icons.outlined.Campaign
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material.icons.outlined.Code
import androidx.compose.material.icons.outlined.Person
import androidx.compose.material.icons.outlined.Stars
import androidx.compose.material.icons.outlined.SwapHoriz
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material.icons.outlined.VerifiedUser
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.RadioButtonDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import com.faflow.teacher.data.remote.UserOut
import com.faflow.teacher.ui.components.FaflowAvatar
import com.faflow.teacher.ui.components.FaflowCard
import com.faflow.teacher.ui.components.FaflowOutlinedButton
import com.faflow.teacher.ui.components.FaflowPrimaryButton
import com.faflow.teacher.ui.components.FaflowStatusBadge
import com.faflow.teacher.ui.components.FaflowTopBar
import com.faflow.teacher.ui.theme.FaflowColors
import com.faflow.teacher.ui.theme.FaflowRadii
import com.faflow.teacher.ui.theme.FaflowSpacing

@Composable
fun MoreScreen(
    user: UserOut,
    activeRole: String,
    availableRoles: List<String> = listOf(activeRole),
    unreadNotifications: Int,
    onNotificationsClick: () -> Unit,
    onOpenSubstitutions: () -> Unit,
    onOpenCredits: () -> Unit,
    onOpenDuties: () -> Unit,
    onOpenAnnouncements: () -> Unit,
    onOpenPreferences: () -> Unit,
    onOpenProfile: () -> Unit,
    onOpenDeveloperOptions: () -> Unit,
    showDeveloperOptions: Boolean = true,
    onSwitchRole: (String) -> Unit = {},
    onLogout: () -> Unit,
) {
    var showLogoutDialog by remember { mutableStateOf(false) }
    var showRoleDialog by remember { mutableStateOf(false) }

    Column(modifier = Modifier.fillMaxSize()) {
        FaflowTopBar(
            title = "More",
            subtitle = "Tools, records & account",
            unreadNotifications = unreadNotifications,
            onNotificationsClick = onNotificationsClick,
        )

        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space16),
        ) {
            item {
                FaflowCard(onClick = onOpenProfile) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
                    ) {
                        val isHod = activeRole.equals("HOD", ignoreCase = true)
                        FaflowAvatar(
                            name = user.name,
                            size = 52.dp,
                            containerColor = if (isHod) FaflowColors.HodContainer else FaflowColors.TeacherContainer,
                            contentColor = if (isHod) FaflowColors.Hod else FaflowColors.Teacher,
                        )
                        Column(modifier = Modifier.weight(1f)) {
                            Text(user.name, style = MaterialTheme.typography.titleMedium)
                            Text(
                                text = user.email ?: user.username ?: "Faculty member",
                                style = MaterialTheme.typography.bodyMedium,
                            )
                            Spacer(Modifier.height(FaflowSpacing.Space4))
                            FaflowStatusBadge(
                                label = if (isHod) "HOD active" else "Teacher",
                                icon = Icons.Outlined.VerifiedUser,
                                foregroundColor = if (isHod) FaflowColors.Hod else FaflowColors.Teacher,
                                containerColor = if (isHod) FaflowColors.HodContainer else FaflowColors.TeacherContainer,
                            )
                        }
                        Icon(
                            imageVector = Icons.Outlined.ChevronRight,
                            contentDescription = "Open profile",
                            tint = FaflowColors.TextSecondary,
                        )
                    }
                }
            }

            item {
                FaflowCard(contentPadding = PaddingValues(vertical = FaflowSpacing.Space4)) {
                    MoreMenuRow(
                        icon = Icons.Outlined.SwapHoriz,
                        title = "Substitutions",
                        subtitle = "Assign & review class coverage",
                        onClick = onOpenSubstitutions,
                    )
                    HorizontalDivider(color = FaflowColors.OutlineVariant)
                    MoreMenuRow(
                        icon = Icons.Outlined.Stars,
                        title = "Credits",
                        subtitle = "Balance & credit ledger",
                        onClick = onOpenCredits,
                    )
                    HorizontalDivider(color = FaflowColors.OutlineVariant)
                    MoreMenuRow(
                        icon = Icons.Outlined.AssignmentTurnedIn,
                        title = "My duties",
                        subtitle = "Discipline, wing & exam duties",
                        onClick = onOpenDuties,
                    )
                    HorizontalDivider(color = FaflowColors.OutlineVariant)
                    MoreMenuRow(
                        icon = Icons.Outlined.Campaign,
                        title = "Announcements",
                        subtitle = "Institutional notices & threads",
                        onClick = onOpenAnnouncements,
                    )
                }
            }

            item {
                FaflowCard(contentPadding = PaddingValues(vertical = FaflowSpacing.Space4)) {
                    if (availableRoles.size > 1) {
                        MoreMenuRow(
                            icon = Icons.Outlined.VerifiedUser,
                            title = "Switch role",
                            subtitle = "Active: $activeRole (${availableRoles.joinToString(", ")})",
                            onClick = { showRoleDialog = true },
                        )
                        HorizontalDivider(color = FaflowColors.OutlineVariant)
                    }
                    MoreMenuRow(
                        icon = Icons.Outlined.Tune,
                        title = "Preferences",
                        subtitle = "Substitution & assignment settings",
                        onClick = onOpenPreferences,
                    )
                    HorizontalDivider(color = FaflowColors.OutlineVariant)
                    MoreMenuRow(
                        icon = Icons.Outlined.Person,
                        title = "Profile",
                        subtitle = "Account & department details",
                        onClick = onOpenProfile,
                    )
                    if (showDeveloperOptions) {
                        HorizontalDivider(color = FaflowColors.OutlineVariant)
                        MoreMenuRow(
                            icon = Icons.Outlined.Code,
                            title = "Developer options",
                            subtitle = "Endpoint health, HTTP logs & session info",
                            onClick = onOpenDeveloperOptions,
                        )
                    }
                }
            }

            item {
                FaflowOutlinedButton(
                    text = "Log out",
                    leadingIcon = Icons.AutoMirrored.Outlined.Logout,
                    contentColor = FaflowColors.Error,
                    onClick = { showLogoutDialog = true },
                )
            }
        }
    }

    if (showLogoutDialog) {
        LogoutConfirmDialog(
            onConfirm = {
                showLogoutDialog = false
                onLogout()
            },
            onDismiss = { showLogoutDialog = false },
        )
    }

    if (showRoleDialog) {
        var selectedRole by remember(activeRole) { mutableStateOf(activeRole) }
        AlertDialog(
            onDismissRequest = { showRoleDialog = false },
            shape = RoundedCornerShape(FaflowRadii.Dialog),
            containerColor = FaflowColors.Surface,
            title = { Text("Switch active role", style = MaterialTheme.typography.titleLarge) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space4)) {
                    availableRoles.forEach { role ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = FaflowSpacing.TouchTarget)
                                .clickable { selectedRole = role },
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            RadioButton(
                                selected = selectedRole.equals(role, ignoreCase = true),
                                onClick = { selectedRole = role },
                                colors = RadioButtonDefaults.colors(selectedColor = FaflowColors.Primary),
                            )
                            Text(
                                text = role.uppercase(),
                                style = MaterialTheme.typography.titleMedium,
                                color = FaflowColors.TextPrimary,
                            )
                        }
                    }
                }
            },
            confirmButton = {
                FaflowPrimaryButton(
                    text = "Switch",
                    onClick = {
                        showRoleDialog = false
                        if (!selectedRole.equals(activeRole, ignoreCase = true)) {
                            onSwitchRole(selectedRole)
                        }
                    },
                )
            },
            dismissButton = {
                TextButton(onClick = { showRoleDialog = false }) {
                    Text("Cancel", color = FaflowColors.TextSecondary)
                }
            },
        )
    }
}

@Composable
private fun MoreMenuRow(
    icon: ImageVector,
    title: String,
    subtitle: String,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = FaflowSpacing.TouchTarget)
            .clickable(onClick = onClick)
            .padding(horizontal = FaflowSpacing.Space16, vertical = FaflowSpacing.Space12),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            tint = FaflowColors.Primary,
            modifier = Modifier.size(22.dp),
        )
        Column(modifier = Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            Text(subtitle, style = MaterialTheme.typography.bodyMedium)
        }
        Icon(
            imageVector = Icons.Outlined.ChevronRight,
            contentDescription = null,
            tint = FaflowColors.TextSecondary,
        )
    }
}

@Composable
fun ProfileScreen(
    user: UserOut,
    activeRole: String,
    onBack: () -> Unit,
    onLogout: () -> Unit,
) {
    var showLogoutDialog by remember { mutableStateOf(false) }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(
                title = "Profile",
                subtitle = "Faculty identity & governance",
                showBack = true,
                onBack = onBack,
            )
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(FaflowSpacing.ScreenPadding),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space16),
        ) {
            FaflowCard {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space16),
                ) {
                    val isHod = activeRole.equals("HOD", ignoreCase = true)
                    FaflowAvatar(
                        name = user.name,
                        size = 64.dp,
                        containerColor = if (isHod) FaflowColors.HodContainer else FaflowColors.TeacherContainer,
                        contentColor = if (isHod) FaflowColors.Hod else FaflowColors.Teacher,
                    )
                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(user.name, style = MaterialTheme.typography.titleLarge)
                        FaflowStatusBadge(
                            label = activeRole,
                            icon = Icons.Outlined.VerifiedUser,
                            foregroundColor = if (isHod) FaflowColors.Hod else FaflowColors.Teacher,
                            containerColor = if (isHod) FaflowColors.HodContainer else FaflowColors.TeacherContainer,
                        )
                    }
                }
            }

            FaflowCard {
                ProfileFieldRow("Email", user.email ?: "—")
                HorizontalDivider(color = FaflowColors.OutlineVariant, modifier = Modifier.padding(vertical = 8.dp))
                ProfileFieldRow("Username", user.username ?: "—")
                HorizontalDivider(color = FaflowColors.OutlineVariant, modifier = Modifier.padding(vertical = 8.dp))
                ProfileFieldRow("Department", user.department ?: "Institutional")
                HorizontalDivider(color = FaflowColors.OutlineVariant, modifier = Modifier.padding(vertical = 8.dp))
                ProfileFieldRow("Policy accepted", user.policyVersionAccepted ?: "Pending")
            }

            Spacer(Modifier.weight(1f))

            FaflowOutlinedButton(
                text = "Log out",
                leadingIcon = Icons.AutoMirrored.Outlined.Logout,
                contentColor = FaflowColors.Error,
                onClick = { showLogoutDialog = true },
            )
        }
    }

    if (showLogoutDialog) {
        LogoutConfirmDialog(
            onConfirm = {
                showLogoutDialog = false
                onLogout()
            },
            onDismiss = { showLogoutDialog = false },
        )
    }
}

@Composable
private fun ProfileFieldRow(label: String, value: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(label, style = MaterialTheme.typography.bodyMedium)
        Text(value, style = MaterialTheme.typography.titleMedium)
    }
}

@Composable
fun LogoutConfirmDialog(
    onConfirm: () -> Unit,
    onDismiss: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        shape = RoundedCornerShape(FaflowRadii.Dialog),
        containerColor = FaflowColors.Surface,
        title = { Text("Log out of FAFLOW?", style = MaterialTheme.typography.titleLarge) },
        text = {
            Text(
                "You will need to sign in again with your institutional credentials.",
                style = MaterialTheme.typography.bodyMedium,
            )
        },
        confirmButton = {
            FaflowPrimaryButton(
                text = "Log out",
                containerColor = FaflowColors.Error,
                onClick = onConfirm,
            )
        },
        dismissButton = {
            TextButton(
                onClick = onDismiss,
                modifier = Modifier.heightIn(min = FaflowSpacing.TouchTarget),
            ) {
                Text("Cancel", color = FaflowColors.TextSecondary)
            }
        },
    )
}
