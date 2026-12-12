package com.faflow.teacher.ui.leaves

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.BeachAccess
import androidx.compose.material.icons.outlined.Cancel
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.DateRange
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.ExpandLess
import androidx.compose.material.icons.outlined.ExpandMore
import androidx.compose.material.icons.outlined.PendingActions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.faflow.teacher.data.remote.LeaveBalanceOut
import com.faflow.teacher.data.remote.LeaveBatchCreateRequest
import com.faflow.teacher.data.remote.LeaveOut
import com.faflow.teacher.data.remote.LeavePolicyOut
import com.faflow.teacher.data.repository.TeacherRepository
import com.faflow.teacher.ui.components.FaflowBanner
import com.faflow.teacher.ui.components.FaflowCard
import com.faflow.teacher.ui.components.FaflowEmptyState
import com.faflow.teacher.ui.components.FaflowOutlinedButton
import com.faflow.teacher.ui.components.FaflowPrimaryButton
import com.faflow.teacher.ui.components.FaflowSectionHeader
import com.faflow.teacher.ui.components.FaflowSkeletonCard
import com.faflow.teacher.ui.components.FaflowStatusBadge
import com.faflow.teacher.ui.components.FaflowTextField
import com.faflow.teacher.ui.components.FaflowTopBar
import com.faflow.teacher.ui.theme.FaflowColors
import com.faflow.teacher.ui.theme.FaflowRadii
import com.faflow.teacher.ui.theme.FaflowSpacing
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LeaveHistoryScreen(
    repository: TeacherRepository,
    unreadNotifications: Int,
    onNotificationsClick: () -> Unit,
    onApplyLeave: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var isLoading by remember { mutableStateOf(true) }
    var isRefreshing by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var leaves by remember { mutableStateOf<List<LeaveOut>>(emptyList()) }
    var balances by remember { mutableStateOf<List<LeaveBalanceOut>>(emptyList()) }
    var statusFilter by remember { mutableStateOf("All") }
    var pendingCancelLeave by remember { mutableStateOf<LeaveOut?>(null) }

    val filteredLeaves = remember(leaves, statusFilter) {
        if (statusFilter == "All") leaves
        else leaves.filter { it.status.equals(statusFilter, ignoreCase = true) }
    }

    suspend fun load(refresh: Boolean = false) {
        if (refresh) isRefreshing = true else isLoading = true
        error = null
        repository.getMyLeaves()
            .onSuccess { leaves = it.sortedByDescending { l -> l.date } }
            .onFailure { error = it.message }
        repository.getMyLeaveBalances()
            .onSuccess { balances = it }
        isLoading = false
        isRefreshing = false
    }

    LaunchedEffect(Unit) { load() }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(
                title = "Leaves",
                subtitle = "Balances & leave history",
                unreadNotifications = unreadNotifications,
                onNotificationsClick = onNotificationsClick,
            )
        },
        floatingActionButton = {
            ExtendedFloatingActionButton(
                onClick = onApplyLeave,
                containerColor = FaflowColors.Primary,
                contentColor = FaflowColors.OnPrimary,
                icon = { Icon(Icons.Outlined.Add, contentDescription = null) },
                text = { Text("Apply leave", style = MaterialTheme.typography.labelLarge, color = FaflowColors.OnPrimary) },
            )
        },
    ) { padding ->
        PullToRefreshBox(
            isRefreshing = isRefreshing,
            onRefresh = { scope.launch { load(refresh = true) } },
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
        ) {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(
                    start = FaflowSpacing.ScreenPadding,
                    end = FaflowSpacing.ScreenPadding,
                    top = FaflowSpacing.Space8,
                    bottom = 96.dp,
                ),
                verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
            ) {
                if (!error.isNullOrBlank()) {
                    item {
                        FaflowBanner(
                            message = error.orEmpty(),
                            icon = Icons.Outlined.ErrorOutline,
                            foregroundColor = FaflowColors.Error,
                            containerColor = FaflowColors.ErrorContainer,
                            actionLabel = "Retry",
                            onAction = { scope.launch { load() } },
                        )
                    }
                }

                if (balances.isNotEmpty()) {
                    item {
                        FaflowSectionHeader(title = "Leave balances")
                        Spacer(Modifier.height(FaflowSpacing.Space8))
                        LazyRow(horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12)) {
                            items(balances, key = { it.policyId }) { bal ->
                                FaflowCard(modifier = Modifier.fillParentMaxWidth(0.46f)) {
                                    Text(
                                        text = bal.policyCode.ifBlank { bal.code }.ifBlank { bal.name },
                                        style = MaterialTheme.typography.labelLarge,
                                        color = FaflowColors.TextSecondary,
                                    )
                                    Spacer(Modifier.height(FaflowSpacing.Space4))
                                    Text(
                                        text = "${bal.remaining} left",
                                        style = MaterialTheme.typography.titleLarge,
                                        fontWeight = FontWeight.Bold,
                                    )
                                    Text(
                                        text = "Used ${bal.consumed} / ${bal.entitlement}",
                                        style = MaterialTheme.typography.labelMedium,
                                    )
                                }
                            }
                        }
                    }
                }

                item {
                    FaflowSectionHeader(title = "My requests")
                    Spacer(Modifier.height(FaflowSpacing.Space4))
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8)) {
                        items(listOf("All", "Pending", "Approved", "Rejected", "Cancelled")) { filter ->
                            FilterChip(
                                selected = statusFilter == filter,
                                onClick = { statusFilter = filter },
                                label = { Text(filter) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = FaflowColors.PrimaryContainer,
                                    selectedLabelColor = FaflowColors.Primary,
                                    containerColor = FaflowColors.Surface,
                                ),
                            )
                        }
                    }
                }

                if (isLoading) {
                    items(3) { FaflowSkeletonCard(lines = 3) }
                } else if (leaves.isEmpty()) {
                    item {
                        FaflowEmptyState(
                            icon = Icons.Outlined.BeachAccess,
                            title = "No leave requests yet",
                            description = "Tap Apply leave below to submit a period or full-day leave request.",
                            actionLabel = "Apply leave",
                            onAction = onApplyLeave,
                        )
                    }
                } else if (filteredLeaves.isEmpty()) {
                    item {
                        FaflowEmptyState(
                            icon = Icons.Outlined.BeachAccess,
                            title = "No $statusFilter requests",
                            description = "Try switching filters to view other leave requests.",
                            actionLabel = "Show all",
                            onAction = { statusFilter = "All" },
                        )
                    }
                } else {
                    items(filteredLeaves, key = { it.id }) { leave ->
                        LeaveHistoryCard(
                            leave = leave,
                            onCancel = { pendingCancelLeave = leave },
                        )
                    }
                }
            }
        }
    }

    pendingCancelLeave?.let { target ->
        AlertDialog(
            onDismissRequest = { pendingCancelLeave = null },
            shape = RoundedCornerShape(FaflowRadii.Dialog),
            containerColor = FaflowColors.Surface,
            title = { Text("Cancel leave request?", style = MaterialTheme.typography.titleLarge) },
            text = {
                Text(
                    text = "This will cancel your leave request for ${target.date} (Period ${target.periodNumber}).",
                    style = MaterialTheme.typography.bodyMedium,
                    color = FaflowColors.TextSecondary,
                )
            },
            confirmButton = {
                FaflowPrimaryButton(
                    text = "Cancel request",
                    containerColor = FaflowColors.Error,
                    onClick = {
                        pendingCancelLeave = null
                        scope.launch {
                            repository.cancelLeave(target.id)
                                .onSuccess { load(refresh = true) }
                                .onFailure { error = it.message }
                        }
                    },
                )
            },
            dismissButton = {
                TextButton(
                    onClick = { pendingCancelLeave = null },
                    modifier = Modifier.heightIn(min = FaflowSpacing.TouchTarget),
                ) {
                    Text("Keep", color = FaflowColors.TextSecondary)
                }
            },
        )
    }
}

@Composable
private fun LeaveHistoryCard(
    leave: LeaveOut,
    onCancel: () -> Unit,
) {
    var expanded by remember { mutableStateOf(false) }
    val status = leave.status.lowercase()
    val (label, icon, fg, bg) = when (status) {
        "approved" -> TripleOrQuad("Approved", Icons.Outlined.CheckCircle, FaflowColors.Approved, FaflowColors.ApprovedContainer)
        "rejected" -> TripleOrQuad("Rejected", Icons.Outlined.Cancel, FaflowColors.Rejected, FaflowColors.RejectedContainer)
        "cancelled" -> TripleOrQuad("Cancelled", Icons.Outlined.Cancel, FaflowColors.Cancelled, FaflowColors.CancelledContainer)
        else -> TripleOrQuad("Pending", Icons.Outlined.PendingActions, FaflowColors.Pending, FaflowColors.PendingContainer)
    }

    FaflowCard(onClick = { expanded = !expanded }) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = "${leave.date} • Period ${leave.periodNumber}",
                style = MaterialTheme.typography.titleMedium,
            )
            Row(
                horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space4),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                FaflowStatusBadge(label = label, icon = icon, foregroundColor = fg, containerColor = bg)
                Icon(
                    imageVector = if (expanded) Icons.Outlined.ExpandLess else Icons.Outlined.ExpandMore,
                    contentDescription = if (expanded) "Collapse" else "Expand",
                    tint = FaflowColors.TextSecondary,
                )
            }
        }
        Spacer(Modifier.height(FaflowSpacing.Space4))
        if (!leave.leavePolicyName.isNullOrBlank()) {
            Text(
                text = leave.leavePolicyName,
                style = MaterialTheme.typography.labelMedium,
                color = FaflowColors.Primary,
            )
        }
        Text(
            text = leave.reason,
            style = MaterialTheme.typography.bodyMedium,
        )
        AnimatedVisibility(visible = expanded) {
            Column {
                if (leave.alterAssignment?.substitute != null) {
                    Spacer(Modifier.height(FaflowSpacing.Space4))
                    Text(
                        text = "Substitute: ${leave.alterAssignment.substitute.name}",
                        style = MaterialTheme.typography.labelMedium,
                        color = FaflowColors.Covered,
                    )
                }
                if (status == "pending") {
                    Spacer(Modifier.height(FaflowSpacing.Space12))
                    FaflowOutlinedButton(
                        text = "Cancel request",
                        onClick = onCancel,
                        contentColor = FaflowColors.Error,
                    )
                }
            }
        }
    }
}

private data class TripleOrQuad<A, B, C, D>(val first: A, val second: B, val third: C, val fourth: D)

@OptIn(ExperimentalLayoutApi::class, ExperimentalMaterial3Api::class)
@Composable
fun ApplyLeaveScreen(
    repository: TeacherRepository,
    onBack: () -> Unit,
    onSubmitted: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var policies by remember { mutableStateOf<List<LeavePolicyOut>>(emptyList()) }
    var selectedPolicy by remember { mutableStateOf<LeavePolicyOut?>(null) }
    var periodsPerDay by remember { mutableStateOf(5) }
    var dateText by remember { mutableStateOf(LocalDate.now().toString()) }
    var showDatePicker by remember { mutableStateOf(false) }
    var wholeDay by remember { mutableStateOf(false) }
    val selectedPeriods = remember { mutableStateListOf(1) }
    var reason by remember { mutableStateOf("") }
    var isSubmitting by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        repository.getPublicSettings().onSuccess { settings ->
            val maxP = settings.periodsPerDay.coerceAtLeast(1)
            periodsPerDay = maxP
            selectedPeriods.removeAll { it > maxP }
            if (selectedPeriods.isEmpty()) selectedPeriods.add(1)
        }
        repository.getActiveLeavePolicies().onSuccess { list ->
            policies = list
            selectedPolicy = list.firstOrNull()
        }
    }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(
                title = "Apply leave",
                subtitle = "Submit period or full-day request",
                showBack = true,
                onBack = onBack,
            )
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(FaflowSpacing.ScreenPadding),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space16),
        ) {
            if (!error.isNullOrBlank()) {
                FaflowBanner(
                    message = error.orEmpty(),
                    icon = Icons.Outlined.ErrorOutline,
                    foregroundColor = FaflowColors.Error,
                    containerColor = FaflowColors.ErrorContainer,
                )
            }

            FaflowCard {
                FaflowTextField(
                    value = dateText,
                    onValueChange = { dateText = it },
                    label = "Leave date (YYYY-MM-DD)",
                    leadingIcon = Icons.Outlined.DateRange,
                    trailingIcon = {
                        IconButton(onClick = { showDatePicker = true }) {
                            Icon(Icons.Outlined.DateRange, contentDescription = "Pick date")
                        }
                    },
                )

                if (policies.isNotEmpty()) {
                    Spacer(Modifier.height(FaflowSpacing.Space16))
                    Text("Leave type", style = MaterialTheme.typography.titleMedium)
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                        verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                    ) {
                        policies.forEach { policy ->
                            FilterChip(
                                selected = selectedPolicy?.id == policy.id,
                                onClick = { selectedPolicy = policy },
                                label = { Text("${policy.name} (${policy.code})") },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = FaflowColors.Primary,
                                    selectedLabelColor = FaflowColors.OnPrimary,
                                ),
                            )
                        }
                    }
                }

                Spacer(Modifier.height(FaflowSpacing.Space16))

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column {
                        Text("Whole day", style = MaterialTheme.typography.titleMedium)
                        Text("Apply for all scheduled periods", style = MaterialTheme.typography.bodyMedium)
                    }
                    Switch(checked = wholeDay, onCheckedChange = { wholeDay = it })
                }

                if (!wholeDay) {
                    Spacer(Modifier.height(FaflowSpacing.Space12))
                    Text("Affected periods", style = MaterialTheme.typography.titleMedium)
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                        verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                    ) {
                        (1..periodsPerDay).forEach { p ->
                            val active = p in selectedPeriods
                            FilterChip(
                                selected = active,
                                onClick = {
                                    if (active && selectedPeriods.size > 1) selectedPeriods.remove(p)
                                    else if (!active) selectedPeriods.add(p)
                                },
                                label = { Text("P$p") },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = FaflowColors.Primary,
                                    selectedLabelColor = FaflowColors.OnPrimary,
                                ),
                            )
                        }
                    }
                }

                Spacer(Modifier.height(FaflowSpacing.Space16))

                FaflowTextField(
                    value = reason,
                    onValueChange = { if (it.length <= 250) reason = it },
                    label = "Reason for leave",
                    placeholder = "Briefly describe the reason...",
                    supportingText = "${reason.length}/250",
                    singleLine = false,
                    minLines = 3,
                )
            }

            FaflowPrimaryButton(
                text = "Submit request",
                loading = isSubmitting,
                enabled = reason.isNotBlank() && dateText.isNotBlank(),
                onClick = {
                    if (reason.isBlank()) {
                        error = "Please enter a reason for your leave request."
                        return@FaflowPrimaryButton
                    }
                    scope.launch {
                        isSubmitting = true
                        error = null
                        repository.applyLeaveBatch(
                            LeaveBatchCreateRequest(
                                date = dateText.trim(),
                                wholeDay = wholeDay,
                                periodNumbers = if (wholeDay) null else selectedPeriods.sorted(),
                                reason = reason.trim(),
                                leavePolicyId = selectedPolicy?.id,
                                leaveType = selectedPolicy?.code,
                            )
                        ).onSuccess {
                            isSubmitting = false
                            onSubmitted("Leave request submitted")
                        }.onFailure { err ->
                            isSubmitting = false
                            error = err.message
                        }
                    }
                },
            )
            TextButton(
                onClick = onBack,
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = FaflowSpacing.TouchTarget),
            ) {
                Text("Cancel", color = FaflowColors.TextSecondary)
            }
        }
    }

    if (showDatePicker) {
        val datePickerState = rememberDatePickerState()
        DatePickerDialog(
            onDismissRequest = { showDatePicker = false },
            confirmButton = {
                TextButton(
                    onClick = {
                        datePickerState.selectedDateMillis?.let { millis ->
                            dateText = Instant.ofEpochMilli(millis).atZone(ZoneOffset.UTC).toLocalDate().toString()
                        }
                        showDatePicker = false
                    },
                ) {
                    Text("Select", color = FaflowColors.Primary)
                }
            },
            dismissButton = {
                TextButton(onClick = { showDatePicker = false }) {
                    Text("Cancel", color = FaflowColors.TextSecondary)
                }
            },
        ) {
            DatePicker(state = datePickerState)
        }
    }
}
