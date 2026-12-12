package com.faflow.teacher.ui.home

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.FactCheck
import androidx.compose.material.icons.outlined.AccessTime
import androidx.compose.material.icons.outlined.AssignmentTurnedIn
import androidx.compose.material.icons.outlined.BeachAccess
import androidx.compose.material.icons.outlined.CalendarToday
import androidx.compose.material.icons.outlined.Campaign
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.EventBusy
import androidx.compose.material.icons.outlined.MeetingRoom
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material.icons.outlined.Stars
import androidx.compose.material.icons.outlined.SwapHoriz
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.faflow.teacher.data.remote.InchargeClassOut
import com.faflow.teacher.data.remote.TeacherClassSlotOut
import com.faflow.teacher.data.remote.TeacherTodayAttendanceOut
import com.faflow.teacher.data.remote.TeacherTodaySummary
import com.faflow.teacher.data.remote.UserOut
import com.faflow.teacher.data.repository.TeacherRepository
import com.faflow.teacher.ui.components.FaflowAvatar
import com.faflow.teacher.ui.components.FaflowBanner
import com.faflow.teacher.ui.components.FaflowCard
import com.faflow.teacher.ui.components.FaflowEmptyState
import com.faflow.teacher.ui.components.FaflowPrimaryButton
import com.faflow.teacher.ui.components.FaflowSectionHeader
import com.faflow.teacher.ui.components.FaflowSkeletonCard
import com.faflow.teacher.ui.components.FaflowStatusBadge
import com.faflow.teacher.ui.components.FaflowTopBar
import com.faflow.teacher.ui.theme.FaflowColors
import com.faflow.teacher.ui.theme.FaflowSpacing
import kotlinx.coroutines.async
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HomeScreen(
    user: UserOut,
    activeRole: String,
    unreadNotifications: Int,
    repository: TeacherRepository,
    onNotificationsClick: () -> Unit,
    onMarkAttendance: (TeacherClassSlotOut) -> Unit,
    onOpenAttendance: () -> Unit,
    onOpenLeaves: () -> Unit,
    onOpenSubstitutions: () -> Unit,
    onOpenCredits: () -> Unit,
    onOpenAnnouncements: () -> Unit,
    onOpenDuties: () -> Unit,
    onOpenInchargeClass: (InchargeClassOut) -> Unit = {},
) {
    val scope = rememberCoroutineScope()
    var isLoading by remember { mutableStateOf(true) }
    var isRefreshing by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var summary by remember { mutableStateOf<TeacherTodaySummary?>(null) }
    var todayAttendance by remember { mutableStateOf<TeacherTodayAttendanceOut?>(null) }
    var creditBalance by remember { mutableStateOf<Int?>(null) }
    var pendingLeavesCount by remember { mutableStateOf<Int?>(null) }
    var inchargeClasses by remember { mutableStateOf<List<InchargeClassOut>>(emptyList()) }

    suspend fun loadData(refresh: Boolean = false) {
        if (refresh) isRefreshing = true else isLoading = true
        error = null
        val summaryDef = scope.async { repository.getMyTodaySummary() }
        val attendanceDef = scope.async { repository.getTodayAttendance() }
        val creditsDef = scope.async { repository.getTeacherCredits(user.id) }
        val leavesDef = scope.async { repository.getMyLeaves() }
        val inchargeDef = scope.async { repository.getMyInchargeClasses() }

        summaryDef.await().onSuccess { summary = it }
        attendanceDef.await()
            .onSuccess { todayAttendance = it }
            .onFailure { error = it.message }
        creditsDef.await().onSuccess { creditBalance = it.balance }
        leavesDef.await().onSuccess { leaves ->
            pendingLeavesCount = leaves.count { it.status.equals("pending", ignoreCase = true) }
        }
        inchargeDef.await().onSuccess { inchargeClasses = it }

        isLoading = false
        isRefreshing = false
    }

    LaunchedEffect(user.id) {
        loadData()
    }

    val allSlots = remember(todayAttendance) {
        val att = todayAttendance ?: return@remember emptyList()
        (att.scheduledClasses + att.substitutions).sortedBy { it.periodNumber }
    }

    val activeSlot = remember(allSlots, todayAttendance) {
        val currentPeriod = todayAttendance?.currentPeriod
        allSlots.firstOrNull { it.periodNumber == currentPeriod }
            ?: allSlots.firstOrNull { it.sessionStatus != "submitted" && it.sessionStatus != "locked" }
            ?: allSlots.firstOrNull()
    }

    Column(modifier = Modifier.fillMaxSize()) {
        val dayOrderNumber = summary?.dayOrder ?: todayAttendance?.dayOrder
        val isHod = activeRole.equals("HOD", ignoreCase = true)
        FaflowTopBar(
            title = "Hello, ${user.name}",
            subtitle = listOfNotNull(
                user.department?.takeIf { it.isNotBlank() },
                if (isHod) "HOD mode" else "Teacher",
            ).joinToString(" • ").ifBlank { "Faculty workspace" },
            unreadNotifications = unreadNotifications,
            onNotificationsClick = onNotificationsClick,
            actions = {
                if (dayOrderNumber != null) {
                    FaflowStatusBadge(
                        label = "DO $dayOrderNumber",
                        icon = Icons.Outlined.CalendarToday,
                        foregroundColor = FaflowColors.TextPrimary,
                        containerColor = FaflowColors.SurfaceVariant,
                        modifier = Modifier.padding(end = FaflowSpacing.Space4),
                    )
                }
            },
        )

        PullToRefreshBox(
            isRefreshing = isRefreshing,
            onRefresh = { scope.launch { loadData(refresh = true) } },
            modifier = Modifier.fillMaxSize(),
        ) {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(
                    start = FaflowSpacing.ScreenPadding,
                    end = FaflowSpacing.ScreenPadding,
                    top = FaflowSpacing.Space8,
                    bottom = FaflowSpacing.Space24,
                ),
                verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space16),
            ) {
                // TodayHero (Figma 13:3387)
                item {
                    val isHoliday = todayAttendance?.isBlockedDate == true || summary?.blocksOperations == true
                    FaflowCard(
                        containerColor = FaflowColors.SurfaceVariant,
                        borderColor = FaflowColors.Outline,
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                            ) {
                                Icon(
                                    imageVector = Icons.Outlined.CalendarToday,
                                    contentDescription = null,
                                    tint = FaflowColors.TextPrimary,
                                    modifier = Modifier.size(18.dp),
                                )
                                Text(
                                    text = summary?.date ?: todayAttendance?.date ?: "Today",
                                    style = MaterialTheme.typography.labelLarge,
                                    color = FaflowColors.TextPrimary,
                                )
                            }
                            if (summary != null || todayAttendance != null) FaflowStatusBadge(
                                label = if (isHoliday) "Holiday" else "Working day",
                                icon = if (isHoliday) Icons.Outlined.EventBusy else Icons.Outlined.CheckCircle,
                                foregroundColor = if (isHoliday) FaflowColors.Warning else FaflowColors.TextPrimary,
                                containerColor = FaflowColors.Surface,
                            )
                        }
                        Spacer(Modifier.height(FaflowSpacing.Space12))
                        Text(
                            text = when {
                                isHoliday -> "Holiday"
                                dayOrderNumber != null -> "Day Order $dayOrderNumber"
                                else -> "Today's overview"
                            },
                            style = MaterialTheme.typography.headlineLarge,
                            color = FaflowColors.TextPrimary,
                        )
                        Spacer(Modifier.height(FaflowSpacing.Space4))
                        Text(
                            text = when {
                                isHoliday -> todayAttendance?.blockReason ?: "Institutional holiday (${summary?.dayType ?: "blocked"})"
                                isLoading && todayAttendance == null -> "Loading today's schedule..."
                                todayAttendance == null -> "Schedule unavailable"
                                else -> "${allSlots.size} ${if (allSlots.size == 1) "class" else "classes"} today"
                            },
                            style = MaterialTheme.typography.bodyLarge,
                            color = FaflowColors.TextSecondary,
                        )
                    }
                }

                if (!error.isNullOrBlank()) {
                    item {
                        FaflowBanner(
                            message = error.orEmpty(),
                            icon = Icons.Outlined.ErrorOutline,
                            foregroundColor = FaflowColors.Error,
                            containerColor = FaflowColors.ErrorContainer,
                            actionLabel = "Retry",
                            onAction = { scope.launch { loadData() } },
                        )
                    }
                }

                if (isLoading && todayAttendance == null) {
                    item { FaflowSkeletonCard(lines = 4) }
                    item { FaflowSkeletonCard(lines = 2) }
                }

                // Active / Next Period Hero Card (Flow 2 entry point)
                if (activeSlot != null) {
                    item {
                        FaflowSectionHeader(
                            title = if (activeSlot.periodNumber == todayAttendance?.currentPeriod) {
                                "Active period"
                            } else {
                                "Next class"
                            },
                            actionLabel = "All sessions",
                            onActionClick = onOpenAttendance,
                        )
                        Spacer(Modifier.height(FaflowSpacing.Space8))
                        ActiveClassHeroCard(
                            slot = activeSlot,
                            onMarkAttendance = { onMarkAttendance(activeSlot) },
                        )
                    }
                } else if (todayAttendance != null && !isLoading) {
                    item {
                        FaflowEmptyState(
                            icon = Icons.AutoMirrored.Outlined.FactCheck,
                            title = "No scheduled classes today",
                            description = "Your timetable has no pending periods for today. You can still take emergency attendance from the Attendance tab.",
                            actionLabel = "Open attendance",
                            onAction = onOpenAttendance,
                        )
                    }
                }

                if (inchargeClasses.isNotEmpty()) {
                    items(inchargeClasses, key = { "incharge_${it.id}" }) { cls ->
                        FaflowCard(borderColor = FaflowColors.OutlineVariant) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                FaflowStatusBadge(
                                    label = "Class Incharge",
                                    icon = Icons.AutoMirrored.Outlined.FactCheck,
                                    foregroundColor = FaflowColors.TextPrimary,
                                    containerColor = FaflowColors.SurfaceVariant,
                                )
                                Text(
                                    text = "Sem ${cls.semester}",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = FaflowColors.TextSecondary,
                                )
                            }
                            Spacer(Modifier.height(FaflowSpacing.Space8))
                            Text(
                                text = "${cls.name} ${cls.section}".trim(),
                                style = MaterialTheme.typography.titleLarge,
                                color = FaflowColors.TextPrimary,
                            )
                            Text(
                                text = "View whole-day student attendance for your class",
                                style = MaterialTheme.typography.bodyMedium,
                                color = FaflowColors.TextSecondary,
                            )
                            Spacer(Modifier.height(FaflowSpacing.Space12))
                            FaflowPrimaryButton(
                                text = "View class attendance",
                                onClick = { onOpenInchargeClass(cls) },
                            )
                        }
                    }
                }

                // 2x2 Stat Grid
                item {
                    FaflowSectionHeader(title = "Today at a glance")
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    Column(verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
                        ) {
                            HomeStatCard(
                                title = "Scheduled",
                                value = todayAttendance?.let { allSlots.size.toString() } ?: "—",
                                subtitle = "Periods today",
                                icon = Icons.Outlined.Schedule,
                                accent = FaflowColors.TextPrimary,
                                container = FaflowColors.TodayContainer,
                                modifier = Modifier.weight(1f),
                                onClick = onOpenAttendance,
                            )
                            HomeStatCard(
                                title = "Substitutions",
                                value = todayAttendance?.substitutions?.size?.toString() ?: "—",
                                subtitle = "Manage swaps",
                                icon = Icons.Outlined.SwapHoriz,
                                accent = FaflowColors.Submitted,
                                container = FaflowColors.SubmittedContainer,
                                modifier = Modifier.weight(1f),
                                onClick = onOpenSubstitutions,
                            )
                        }
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
                        ) {
                            HomeStatCard(
                                title = "Pending leaves",
                                value = pendingLeavesCount?.toString() ?: "—",
                                subtitle = "Leave requests",
                                icon = Icons.Outlined.BeachAccess,
                                accent = FaflowColors.Pending,
                                container = FaflowColors.PendingContainer,
                                modifier = Modifier.weight(1f),
                                onClick = onOpenLeaves,
                            )
                            HomeStatCard(
                                title = "Credits",
                                value = creditBalance?.toString() ?: "—",
                                subtitle = "Ledger balance",
                                icon = Icons.Outlined.Stars,
                                accent = FaflowColors.Success,
                                container = FaflowColors.SuccessContainer,
                                modifier = Modifier.weight(1f),
                                onClick = onOpenCredits,
                            )
                        }
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
                        ) {
                            HomeQuickAccessCard(
                                title = "Announcements",
                                subtitle = "Circulars & notices",
                                icon = Icons.Outlined.Campaign,
                                accent = FaflowColors.Submitted,
                                container = FaflowColors.SubmittedContainer,
                                modifier = Modifier.weight(1f),
                                onClick = onOpenAnnouncements,
                            )
                            HomeQuickAccessCard(
                                title = "My duties",
                                subtitle = "Campus & exam",
                                icon = Icons.Outlined.AssignmentTurnedIn,
                                accent = FaflowColors.TextPrimary,
                                container = FaflowColors.TodayContainer,
                                modifier = Modifier.weight(1f),
                                onClick = onOpenDuties,
                            )
                        }
                    }
                }

                // Remaining schedule
                if (allSlots.size > 1) {
                    item {
                        FaflowSectionHeader(title = "Today's schedule")
                    }
                    items(allSlots.filter { it != activeSlot }, key = { "${it.periodNumber}_${it.classId}" }) { slot ->
                        ScheduleSlotRowCard(slot = slot, onClick = { onMarkAttendance(slot) })
                    }
                }
            }
        }
    }
}

@Composable
private fun ActiveClassHeroCard(
    slot: TeacherClassSlotOut,
    onMarkAttendance: () -> Unit,
) {
    FaflowCard(borderColor = FaflowColors.OutlineVariant) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            FaflowStatusBadge(
                label = "Period ${slot.periodNumber}",
                icon = Icons.Outlined.AccessTime,
                foregroundColor = FaflowColors.Today,
                containerColor = FaflowColors.TodayContainer,
            )
            val isSubmitted = slot.sessionStatus.equals("submitted", ignoreCase = true) ||
                slot.sessionStatus.equals("locked", ignoreCase = true)
            FaflowStatusBadge(
                label = if (isSubmitted) "Submitted" else if (slot.isSubstitution) "Substitution" else "Open",
                icon = if (isSubmitted) Icons.Outlined.CheckCircle else Icons.AutoMirrored.Outlined.FactCheck,
                foregroundColor = if (isSubmitted) FaflowColors.Submitted else FaflowColors.Open,
                containerColor = if (isSubmitted) FaflowColors.SubmittedContainer else FaflowColors.OpenContainer,
            )
        }

        Spacer(Modifier.height(FaflowSpacing.Space12))

        Text(
            text = "${slot.className} ${slot.section}".trim(),
            style = MaterialTheme.typography.titleLarge,
        )
        Text(
            text = slot.subjectName ?: "Scheduled class",
            style = MaterialTheme.typography.bodyLarge,
            color = FaflowColors.TextSecondary,
        )

        Spacer(Modifier.height(FaflowSpacing.Space8))

        Row(
            horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space16),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (slot.periodTime.isNotBlank()) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    Icon(
                        imageVector = Icons.Outlined.Schedule,
                        contentDescription = null,
                        tint = FaflowColors.TextSecondary,
                        modifier = Modifier.size(16.dp),
                    )
                    Text(slot.periodTime, style = MaterialTheme.typography.bodyMedium)
                }
            }
            if (!slot.roomNumber.isNullOrBlank()) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    Icon(
                        imageVector = Icons.Outlined.MeetingRoom,
                        contentDescription = null,
                        tint = FaflowColors.TextSecondary,
                        modifier = Modifier.size(16.dp),
                    )
                    Text("Room ${slot.roomNumber}", style = MaterialTheme.typography.bodyMedium)
                }
            }
        }

        Spacer(Modifier.height(FaflowSpacing.Space16))

        FaflowPrimaryButton(
            text = if (slot.sessionStatus.equals("submitted", ignoreCase = true)) {
                "View / update attendance"
            } else {
                "Mark attendance"
            },
            leadingIcon = Icons.AutoMirrored.Outlined.FactCheck,
            onClick = onMarkAttendance,
        )
    }
}

@Composable
private fun HomeStatCard(
    title: String,
    value: String,
    subtitle: String,
    icon: ImageVector,
    accent: Color,
    container: Color,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    FaflowCard(modifier = modifier, onClick = onClick) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.labelLarge,
                color = FaflowColors.TextSecondary,
            )
            FaflowStatusBadge(
                label = "",
                icon = icon,
                foregroundColor = accent,
                containerColor = container,
            )
        }
        Spacer(Modifier.height(FaflowSpacing.Space8))
        Text(
            text = value,
            style = MaterialTheme.typography.headlineMedium,
            fontWeight = FontWeight.Bold,
        )
        Text(
            text = subtitle,
            style = MaterialTheme.typography.labelMedium,
            color = FaflowColors.TextSecondary,
        )
    }
}

@Composable
private fun HomeQuickAccessCard(
    title: String,
    subtitle: String,
    icon: ImageVector,
    accent: Color,
    container: Color,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    FaflowCard(modifier = modifier, onClick = onClick) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            FaflowStatusBadge(
                label = "",
                icon = icon,
                foregroundColor = accent,
                containerColor = container,
            )
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleMedium,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = subtitle,
                    style = MaterialTheme.typography.labelMedium,
                    color = FaflowColors.TextSecondary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

@Composable
private fun ScheduleSlotRowCard(
    slot: TeacherClassSlotOut,
    onClick: () -> Unit,
) {
    FaflowCard(onClick = onClick) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "Period ${slot.periodNumber} • ${slot.className} ${slot.section}".trim(),
                    style = MaterialTheme.typography.titleMedium,
                )
                Text(
                    text = listOfNotNull(
                        slot.subjectName,
                        slot.roomNumber?.let { "Room $it" },
                        slot.periodTime.takeIf { it.isNotBlank() },
                    ).joinToString(" • "),
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
            val submitted = slot.sessionStatus.equals("submitted", ignoreCase = true) ||
                slot.sessionStatus.equals("locked", ignoreCase = true)
            FaflowStatusBadge(
                label = if (submitted) "Submitted" else "Pending",
                icon = if (submitted) Icons.Outlined.CheckCircle else Icons.Outlined.Schedule,
                foregroundColor = if (submitted) FaflowColors.Submitted else FaflowColors.Pending,
                containerColor = if (submitted) FaflowColors.SubmittedContainer else FaflowColors.PendingContainer,
            )
        }
    }
}
