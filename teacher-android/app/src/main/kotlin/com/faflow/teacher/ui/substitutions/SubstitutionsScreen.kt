package com.faflow.teacher.ui.substitutions

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Cancel
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.PersonSearch
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material.icons.outlined.SwapHoriz
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.PrimaryTabRow
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.faflow.teacher.data.remote.IncomingSubstitutionOut
import com.faflow.teacher.data.remote.LeaveOut
import com.faflow.teacher.data.remote.RecommendationOut
import com.faflow.teacher.data.remote.TodaySubstitutionItem
import com.faflow.teacher.data.repository.TeacherRepository
import com.faflow.teacher.ui.components.FaflowAvatar
import com.faflow.teacher.ui.components.FaflowBanner
import com.faflow.teacher.ui.components.FaflowCard
import com.faflow.teacher.ui.components.FaflowEmptyState
import com.faflow.teacher.ui.components.FaflowOutlinedButton
import com.faflow.teacher.ui.components.FaflowPrimaryButton
import com.faflow.teacher.ui.components.FaflowSkeletonCard
import com.faflow.teacher.ui.components.FaflowStatusBadge
import com.faflow.teacher.ui.components.FaflowTopBar
import com.faflow.teacher.ui.theme.FaflowColors
import com.faflow.teacher.ui.theme.FaflowRadii
import com.faflow.teacher.ui.theme.FaflowSpacing
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SubstitutionsScreen(
    repository: TeacherRepository,
    onBack: () -> Unit,
    onMessage: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var selectedTab by remember { mutableIntStateOf(0) }
    val tabs = listOf("Incoming", "Outgoing", "History")

    var isLoading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var incomingSubs by remember { mutableStateOf<List<IncomingSubstitutionOut>>(emptyList()) }
    var myLeaveSubs by remember { mutableStateOf<List<LeaveOut>>(emptyList()) }
    var todayCoverage by remember { mutableStateOf<List<TodaySubstitutionItem>>(emptyList()) }

    var activeLeaveForPicker by remember { mutableStateOf<LeaveOut?>(null) }
    var pendingDeclineItem by remember { mutableStateOf<IncomingSubstitutionOut?>(null) }
    var respondingId by remember { mutableStateOf<Int?>(null) }
    var candidates by remember { mutableStateOf<List<RecommendationOut>>(emptyList()) }
    var loadingCandidates by remember { mutableStateOf(false) }
    var assigningId by remember { mutableStateOf<Int?>(null) }

    suspend fun load() {
        isLoading = true
        error = null
        repository.getIncomingSubstitutions()
            .onSuccess { incomingSubs = it }
        repository.getMySubstitutionLeaves()
            .onSuccess { myLeaveSubs = it }
            .onFailure { error = it.message }
        repository.getTodaySubstitutions()
            .onSuccess { todayCoverage = it.substitutions }
        isLoading = false
    }

    LaunchedEffect(Unit) { load() }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(
                title = "Substitutions",
                subtitle = "Manage swaps & class coverage",
                showBack = true,
                onBack = onBack,
            )
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
        ) {
            PrimaryTabRow(
                selectedTabIndex = selectedTab,
                containerColor = FaflowColors.SurfaceVariant,
                contentColor = FaflowColors.Primary,
            ) {
                tabs.forEachIndexed { idx, title ->
                    Tab(
                        selected = selectedTab == idx,
                        onClick = { selectedTab = idx },
                        text = {
                            Text(
                                text = title,
                                style = MaterialTheme.typography.labelLarge,
                                color = if (selectedTab == idx) FaflowColors.Primary else FaflowColors.TextSecondary,
                            )
                        },
                    )
                }
            }

            if (!error.isNullOrBlank()) {
                Box(modifier = Modifier.padding(FaflowSpacing.ScreenPadding)) {
                    FaflowBanner(
                        message = error.orEmpty(),
                        icon = Icons.Outlined.ErrorOutline,
                        foregroundColor = FaflowColors.Error,
                        containerColor = FaflowColors.ErrorContainer,
                    )
                }
            }

            if (isLoading) {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
                    verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
                ) {
                    items(3) { FaflowSkeletonCard(lines = 3) }
                }
            } else if (selectedTab == 0) {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
                    verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
                ) {
                    if (incomingSubs.isEmpty()) {
                        item {
                            FaflowEmptyState(
                                icon = Icons.Outlined.SwapHoriz,
                                title = "No incoming swap requests",
                                description = "Incoming substitution assignments assigned to you will appear here.",
                            )
                        }
                    } else {
                        items(incomingSubs, key = { it.assignmentId }) { item ->
                            val isAccepted = item.responseStatus.equals("accepted", ignoreCase = true) || item.isLocked
                            val isExpired = item.isExpired || item.responseStatus.equals("expired", ignoreCase = true)
                            FaflowCard {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        text = "${item.date} • Period ${item.periodNumber}",
                                        style = MaterialTheme.typography.titleMedium,
                                    )
                                    FaflowStatusBadge(
                                        label = when {
                                            isAccepted -> "Accepted"
                                            isExpired -> "Expired"
                                            else -> "Pending"
                                        },
                                        icon = when {
                                            isAccepted -> Icons.Outlined.CheckCircle
                                            isExpired -> Icons.Outlined.Cancel
                                            else -> Icons.Outlined.Schedule
                                        },
                                        foregroundColor = when {
                                            isAccepted -> FaflowColors.Accepted
                                            isExpired -> FaflowColors.Expired
                                            else -> FaflowColors.Pending
                                        },
                                        containerColor = when {
                                            isAccepted -> FaflowColors.AcceptedContainer
                                            isExpired -> FaflowColors.ExpiredContainer
                                            else -> FaflowColors.PendingContainer
                                        },
                                    )
                                }
                                Spacer(Modifier.height(FaflowSpacing.Space4))
                                Text(
                                    text = listOfNotNull(
                                        item.className,
                                        item.subjectName,
                                        "For ${item.originalTeacher.name}",
                                    ).joinToString(" • "),
                                    style = MaterialTheme.typography.bodyMedium,
                                )
                                if (!isAccepted && !isExpired) {
                                    Spacer(Modifier.height(FaflowSpacing.Space12))
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                                    ) {
                                        FaflowOutlinedButton(
                                            text = "Decline",
                                            contentColor = FaflowColors.Error,
                                            enabled = respondingId != item.assignmentId,
                                            modifier = Modifier.weight(1f),
                                            onClick = { pendingDeclineItem = item },
                                        )
                                        FaflowPrimaryButton(
                                            text = "Accept",
                                            loading = respondingId == item.assignmentId,
                                            modifier = Modifier.weight(1f),
                                            onClick = {
                                                scope.launch {
                                                    respondingId = item.assignmentId
                                                    repository.acceptIncomingSubstitution(item.assignmentId)
                                                        .onSuccess {
                                                            onMessage("Substitution accepted")
                                                            load()
                                                        }
                                                        .onFailure { error = it.message }
                                                    respondingId = null
                                                }
                                            },
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            } else if (selectedTab == 1) {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
                    verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
                ) {
                    if (myLeaveSubs.isEmpty()) {
                        item {
                            FaflowEmptyState(
                                icon = Icons.Outlined.SwapHoriz,
                                title = "No outgoing requests",
                                description = "Leave periods requiring a substitute will appear here.",
                            )
                        }
                    } else {
                        items(myLeaveSubs, key = { it.id }) { leave ->
                            val assigned = leave.alterAssignment?.substitute
                            FaflowCard {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        text = "${leave.date} • Period ${leave.periodNumber}",
                                        style = MaterialTheme.typography.titleMedium,
                                    )
                                    FaflowStatusBadge(
                                        label = if (assigned != null) "Covered" else "Needs cover",
                                        icon = if (assigned != null) Icons.Outlined.CheckCircle else Icons.Outlined.SwapHoriz,
                                        foregroundColor = if (assigned != null) FaflowColors.Covered else FaflowColors.Pending,
                                        containerColor = if (assigned != null) FaflowColors.CoveredContainer else FaflowColors.PendingContainer,
                                    )
                                }
                                Spacer(Modifier.height(FaflowSpacing.Space4))
                                Text(
                                    text = assigned?.let { "Substitute: ${it.name}" } ?: "No substitute assigned yet",
                                    style = MaterialTheme.typography.bodyMedium,
                                )
                                Spacer(Modifier.height(FaflowSpacing.Space12))
                                val openPicker = {
                                    activeLeaveForPicker = leave
                                    loadingCandidates = true
                                    scope.launch {
                                        repository.getSubstitutionCandidates(leave.id)
                                            .onSuccess { candidates = it }
                                            .onFailure { error = it.message }
                                        loadingCandidates = false
                                    }
                                }
                                if (assigned != null) {
                                    FaflowOutlinedButton(
                                        text = "Choose another",
                                        leadingIcon = Icons.Outlined.PersonSearch,
                                        onClick = { openPicker() },
                                    )
                                } else {
                                    FaflowPrimaryButton(
                                        text = "Choose substitute",
                                        leadingIcon = Icons.Outlined.PersonSearch,
                                        onClick = { openPicker() },
                                    )
                                }
                            }
                        }
                    }
                }
            } else {
                val history = myLeaveSubs.filter { it.alterAssignment?.substitute != null }
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
                    verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
                ) {
                    if (history.isEmpty()) {
                        item {
                            FaflowEmptyState(
                                icon = Icons.Outlined.SwapHoriz,
                                title = "No substitution history",
                                description = "Completed and covered substitution requests will appear here.",
                            )
                        }
                    } else {
                        items(history, key = { "hist_${it.id}" }) { leave ->
                            FaflowCard {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        text = "${leave.date} • Period ${leave.periodNumber}",
                                        style = MaterialTheme.typography.titleMedium,
                                    )
                                    FaflowStatusBadge(
                                        label = "Completed",
                                        icon = Icons.Outlined.CheckCircle,
                                        foregroundColor = FaflowColors.Completed,
                                        containerColor = FaflowColors.CompletedContainer,
                                    )
                                }
                                Spacer(Modifier.height(FaflowSpacing.Space4))
                                Text(
                                    text = "Covered by ${leave.alterAssignment?.substitute?.name ?: "Faculty"}",
                                    style = MaterialTheme.typography.bodyMedium,
                                )
                            }
                        }
                    }
                }
            }
        }
    }

    val leaveTarget = activeLeaveForPicker
    if (leaveTarget != null) {
        ModalBottomSheet(
            onDismissRequest = { activeLeaveForPicker = null },
            sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
            shape = RoundedCornerShape(topStart = FaflowRadii.Sheet, topEnd = FaflowRadii.Sheet),
            containerColor = FaflowColors.Surface,
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = FaflowSpacing.ScreenPadding)
                    .padding(bottom = FaflowSpacing.Space24),
                verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
            ) {
                Text(
                    text = "Choose substitute",
                    style = MaterialTheme.typography.titleLarge,
                )
                Text(
                    text = "${leaveTarget.date} • Period ${leaveTarget.periodNumber}",
                    style = MaterialTheme.typography.bodyMedium,
                )

                if (loadingCandidates) {
                    Column(verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8)) {
                        FaflowSkeletonCard(lines = 2)
                        FaflowSkeletonCard(lines = 2)
                    }
                } else if (candidates.isEmpty()) {
                    FaflowEmptyState(
                        icon = Icons.Outlined.PersonSearch,
                        title = "No eligible candidates found",
                        description = "All department faculty are currently busy for this period.",
                    )
                } else {
                    LazyColumn(
                        verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                        modifier = Modifier.height(360.dp),
                    ) {
                        items(candidates, key = { it.teacher.id }) { rec ->
                            FaflowCard(containerColor = FaflowColors.Background) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
                                ) {
                                    FaflowAvatar(name = rec.teacher.name)
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(rec.teacher.name, style = MaterialTheme.typography.titleMedium)
                                        Text(
                                            text = "Score ${rec.score} (${rec.tier}) • ${rec.todayWorkload} periods today",
                                            style = MaterialTheme.typography.labelMedium,
                                        )
                                    }
                                    FaflowPrimaryButton(
                                        text = if (assigningId == rec.teacher.id) "..." else "Assign",
                                        loading = assigningId == rec.teacher.id,
                                        modifier = Modifier.fillMaxWidth(0.32f),
                                        onClick = {
                                            scope.launch {
                                                assigningId = rec.teacher.id
                                                val isOverride = leaveTarget.alterAssignment != null
                                                val res = if (isOverride) {
                                                    repository.overrideSubstitute(leaveTarget.id, rec.teacher.id)
                                                } else {
                                                    repository.assignSubstitute(leaveTarget.id, rec.teacher.id)
                                                }
                                                assigningId = null
                                                res.onSuccess {
                                                    activeLeaveForPicker = null
                                                    onMessage("Substitute assigned: ${rec.teacher.name}")
                                                    load()
                                                }.onFailure { err ->
                                                    error = err.message
                                                    activeLeaveForPicker = null
                                                }
                                            }
                                        },
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    pendingDeclineItem?.let { target ->
        AlertDialog(
            onDismissRequest = { pendingDeclineItem = null },
            shape = RoundedCornerShape(FaflowRadii.Dialog),
            containerColor = FaflowColors.Surface,
            title = { Text("Decline substitution?", style = MaterialTheme.typography.titleLarge) },
            text = {
                Text(
                    text = "Declining Period ${target.periodNumber} on ${target.date} will reopen the slot for another faculty member.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = FaflowColors.TextSecondary,
                )
            },
            confirmButton = {
                FaflowPrimaryButton(
                    text = "Decline request",
                    containerColor = FaflowColors.Error,
                    onClick = {
                        pendingDeclineItem = null
                        scope.launch {
                            respondingId = target.assignmentId
                            repository.declineIncomingSubstitution(target.assignmentId)
                                .onSuccess {
                                    onMessage("Substitution declined")
                                    load()
                                }
                                .onFailure { error = it.message }
                            respondingId = null
                        }
                    },
                )
            },
            dismissButton = {
                TextButton(
                    onClick = { pendingDeclineItem = null },
                    modifier = Modifier.heightIn(min = FaflowSpacing.TouchTarget),
                ) {
                    Text("Keep", color = FaflowColors.TextSecondary)
                }
            },
        )
    }
}
