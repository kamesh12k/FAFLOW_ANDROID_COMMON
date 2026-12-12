package com.faflow.teacher.ui.more

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color as AndroidColor
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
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
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.OpenInNew
import androidx.compose.material.icons.automirrored.outlined.Send
import androidx.compose.material.icons.automirrored.outlined.TrendingDown
import androidx.compose.material.icons.automirrored.outlined.TrendingUp
import androidx.compose.material.icons.outlined.AssignmentTurnedIn
import androidx.compose.material.icons.outlined.AttachFile
import androidx.compose.material.icons.outlined.Campaign
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.DoneAll
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Image
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material.icons.outlined.PictureAsPdf
import androidx.compose.material.icons.outlined.PushPin
import androidx.compose.material.icons.outlined.Stars
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.PrimaryTabRow
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.core.content.FileProvider
import com.faflow.teacher.data.remote.AttachmentOut
import com.faflow.teacher.ui.components.FaflowOutlinedButton
import com.faflow.teacher.ui.theme.FaflowRadii
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.faflow.teacher.data.remote.AnnouncementDetailOut
import com.faflow.teacher.data.remote.AnnouncementListOut
import com.faflow.teacher.data.remote.AnnouncementMessageOut
import com.faflow.teacher.data.remote.CampusDutyOut
import com.faflow.teacher.data.remote.CreditTransactionOut
import com.faflow.teacher.data.remote.NotificationOut
import com.faflow.teacher.data.remote.SubstitutionPreferenceOut
import com.faflow.teacher.data.remote.SubstitutionPreferenceUpdate
import com.faflow.teacher.data.remote.UserOut
import com.faflow.teacher.data.repository.TeacherRepository
import com.faflow.teacher.ui.components.FaflowBanner
import com.faflow.teacher.ui.components.FaflowCard
import com.faflow.teacher.ui.components.FaflowEmptyState
import com.faflow.teacher.ui.components.FaflowPrimaryButton
import com.faflow.teacher.ui.components.FaflowSectionHeader
import com.faflow.teacher.ui.components.FaflowSkeletonCard
import com.faflow.teacher.ui.components.FaflowStatusBadge
import com.faflow.teacher.ui.components.FaflowTextField
import com.faflow.teacher.ui.components.FaflowTopBar
import com.faflow.teacher.ui.theme.FaflowColors
import com.faflow.teacher.ui.theme.FaflowSpacing
import kotlinx.coroutines.launch

@Composable
fun NotificationsScreen(
    repository: TeacherRepository,
    onBack: () -> Unit,
    onUnreadChanged: () -> Unit,
    onNotificationClick: (NotificationOut) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var isLoading by remember { mutableStateOf(true) }
    var notifications by remember { mutableStateOf<List<NotificationOut>>(emptyList()) }
    var error by remember { mutableStateOf<String?>(null) }
    var filter by remember { mutableStateOf("All") }

    val filteredNotifications = remember(notifications, filter) {
        when (filter) {
            "Unread" -> notifications.filter { !it.isRead }
            else -> notifications
        }
    }

    suspend fun load() {
        isLoading = true
        error = null
        repository.getNotifications()
            .onSuccess { notifications = it }
            .onFailure { error = it.message }
        isLoading = false
    }

    LaunchedEffect(Unit) { load() }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(
                title = "Notifications",
                subtitle = "${notifications.count { !it.isRead }} unread",
                showBack = true,
                onBack = onBack,
                actions = {
                    if (notifications.any { !it.isRead }) {
                        TextButton(
                            onClick = {
                                scope.launch {
                                    repository.markAllNotificationsRead().onSuccess {
                                        load()
                                        onUnreadChanged()
                                    }
                                }
                            },
                        ) {
                            Icon(Icons.Outlined.DoneAll, contentDescription = null, tint = FaflowColors.Primary)
                            Text("Read all", color = FaflowColors.Primary)
                        }
                    }
                },
            )
        },
    ) { padding ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
            contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
        ) {
            if (!error.isNullOrBlank()) {
                item {
                    FaflowBanner(
                        message = error.orEmpty(),
                        icon = Icons.Outlined.ErrorOutline,
                        foregroundColor = FaflowColors.Error,
                        containerColor = FaflowColors.ErrorContainer,
                    )
                }
            }
            item {
                LazyRow(horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8)) {
                    items(listOf("All", "Unread")) { option ->
                        FilterChip(
                            selected = filter == option,
                            onClick = { filter = option },
                            label = { Text(option) },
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
                items(3) { FaflowSkeletonCard(lines = 2) }
            } else if (filteredNotifications.isEmpty()) {
                item {
                    FaflowEmptyState(
                        icon = Icons.Outlined.Notifications,
                        title = "All caught up",
                        description = if (filter == "Unread") {
                            "You have no unread notifications."
                        } else {
                            "Notifications for substitutions, leaves, and duties will appear here."
                        },
                        actionLabel = if (filter != "All") "Show all" else null,
                        onAction = if (filter != "All") { { filter = "All" } } else null,
                    )
                }
            } else {
                items(filteredNotifications, key = { it.id }) { item ->
                    FaflowCard(
                        containerColor = if (item.isRead) FaflowColors.Surface else FaflowColors.SubmittedContainer.copy(alpha = 0.35f),
                        onClick = {
                            onNotificationClick(item)
                        },
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(item.title, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                            if (!item.isRead) {
                                FaflowStatusBadge(
                                    label = "New",
                                    icon = Icons.Outlined.Notifications,
                                    foregroundColor = FaflowColors.Submitted,
                                    containerColor = FaflowColors.SubmittedContainer,
                                )
                            }
                        }
                        Spacer(Modifier.height(FaflowSpacing.Space4))
                        Text(item.body, style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
        }
    }
}

@Composable
fun CreditsScreen(
    user: UserOut,
    repository: TeacherRepository,
    onBack: () -> Unit,
) {
    var isLoading by remember { mutableStateOf(true) }
    var balance by remember { mutableStateOf(0) }
    var transactions by remember { mutableStateOf<List<CreditTransactionOut>>(emptyList()) }
    var error by remember { mutableStateOf<String?>(null) }
    var txFilter by remember { mutableStateOf("All") }

    val filteredTx = remember(transactions, txFilter) {
        when (txFilter) {
            "Earned" -> transactions.filter { it.change >= 0 }
            "Used" -> transactions.filter { it.change < 0 }
            else -> transactions
        }
    }

    LaunchedEffect(user.id) {
        isLoading = true
        repository.getTeacherCredits(user.id).onSuccess { balance = it.balance }.onFailure { error = it.message }
        repository.getMyCreditTransactions().onSuccess { transactions = it }
        isLoading = false
    }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(title = "Credits", subtitle = "Substitution credit ledger", showBack = true, onBack = onBack)
        },
    ) { padding ->
        LazyColumn(
            modifier = Modifier.fillMaxSize().padding(padding),
            contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
        ) {
            item {
                FaflowCard(borderColor = FaflowColors.Primary.copy(alpha = 0.3f)) {
                    FaflowStatusBadge(
                        label = "Current balance",
                        icon = Icons.Outlined.Stars,
                        foregroundColor = FaflowColors.Success,
                        containerColor = FaflowColors.SuccessContainer,
                    )
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    Text("$balance credits", style = MaterialTheme.typography.displayMedium)
                }
            }
            if (!error.isNullOrBlank()) {
                item {
                    FaflowBanner(
                        message = error.orEmpty(),
                        icon = Icons.Outlined.ErrorOutline,
                        foregroundColor = FaflowColors.Error,
                        containerColor = FaflowColors.ErrorContainer,
                    )
                }
            }
            item {
                FaflowSectionHeader(title = "Transactions")
                Spacer(Modifier.height(FaflowSpacing.Space4))
                LazyRow(horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8)) {
                    items(listOf("All", "Earned", "Used")) { option ->
                        FilterChip(
                            selected = txFilter == option,
                            onClick = { txFilter = option },
                            label = { Text(option) },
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
                items(3) { FaflowSkeletonCard(lines = 2) }
            } else if (filteredTx.isEmpty()) {
                item {
                    FaflowEmptyState(
                        icon = Icons.Outlined.Stars,
                        title = "No credit transactions",
                        description = "Earned and redeemed substitution credits will appear here.",
                    )
                }
            } else {
                items(filteredTx, key = { it.id }) { tx ->
                    val positive = tx.change >= 0
                    FaflowCard {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(tx.reason, style = MaterialTheme.typography.titleMedium)
                                Text(tx.createdAt.take(10), style = MaterialTheme.typography.labelMedium)
                            }
                            FaflowStatusBadge(
                                label = if (positive) "+${tx.change}" else "${tx.change}",
                                icon = if (positive) Icons.AutoMirrored.Outlined.TrendingUp else Icons.AutoMirrored.Outlined.TrendingDown,
                                foregroundColor = if (positive) FaflowColors.Success else FaflowColors.Error,
                                containerColor = if (positive) FaflowColors.SuccessContainer else FaflowColors.ErrorContainer,
                            )
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MyDutiesScreen(
    repository: TeacherRepository,
    onBack: () -> Unit,
) {
    var isLoading by remember { mutableStateOf(true) }
    var duties by remember { mutableStateOf<List<CampusDutyOut>>(emptyList()) }
    var error by remember { mutableStateOf<String?>(null) }
    var selectedTab by remember { mutableStateOf(0) }
    var selectedDuty by remember { mutableStateOf<CampusDutyOut?>(null) }

    val filteredDuties = remember(duties, selectedTab) {
        if (selectedTab == 0) duties.filter { !it.status.equals("completed", ignoreCase = true) }
        else duties.filter { it.status.equals("completed", ignoreCase = true) }
    }

    LaunchedEffect(Unit) {
        isLoading = true
        repository.getMyDuties().onSuccess { duties = it }.onFailure { error = it.message }
        isLoading = false
    }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(title = "My duties", subtitle = "Assigned campus & exam duties", showBack = true, onBack = onBack)
        },
    ) { padding ->
        Column(modifier = Modifier.fillMaxSize().padding(padding)) {
            PrimaryTabRow(
                selectedTabIndex = selectedTab,
                containerColor = FaflowColors.SurfaceVariant,
                contentColor = FaflowColors.Primary,
            ) {
                listOf("Upcoming", "Past").forEachIndexed { idx, label ->
                    Tab(
                        selected = selectedTab == idx,
                        onClick = { selectedTab = idx },
                        text = {
                            Text(
                                text = label,
                                style = MaterialTheme.typography.labelLarge,
                                color = if (selectedTab == idx) FaflowColors.Primary else FaflowColors.TextSecondary,
                            )
                        },
                    )
                }
            }
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
                verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
            ) {
                if (!error.isNullOrBlank()) {
                    item {
                        FaflowBanner(
                            message = error.orEmpty(),
                            icon = Icons.Outlined.ErrorOutline,
                            foregroundColor = FaflowColors.Error,
                            containerColor = FaflowColors.ErrorContainer,
                        )
                    }
                }
                if (isLoading) {
                    items(3) { FaflowSkeletonCard(lines = 2) }
                } else if (filteredDuties.isEmpty()) {
                    item {
                        FaflowEmptyState(
                            icon = Icons.Outlined.AssignmentTurnedIn,
                            title = if (selectedTab == 0) "No upcoming duties" else "No past duties",
                            description = "Campus discipline, wing, and exam duties assigned to you will appear here.",
                        )
                    }
                } else {
                    items(filteredDuties, key = { it.id }) { duty ->
                        FaflowCard(onClick = { selectedDuty = duty }) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(duty.title, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                                FaflowStatusBadge(
                                    label = duty.status.replaceFirstChar { it.uppercase() },
                                    icon = Icons.Outlined.AssignmentTurnedIn,
                                    foregroundColor = FaflowColors.Primary,
                                    containerColor = FaflowColors.TodayContainer,
                                )
                            }
                            Spacer(Modifier.height(FaflowSpacing.Space4))
                            Text(
                                text = listOfNotNull(
                                    duty.areaName,
                                    duty.dutyDate.takeIf { it.isNotBlank() },
                                    if (duty.startTime.isNotBlank() && duty.endTime.isNotBlank()) {
                                        "${duty.startTime.take(5)} - ${duty.endTime.take(5)}"
                                    } else null,
                                ).joinToString(" • "),
                                style = MaterialTheme.typography.bodyMedium,
                            )
                        }
                    }
                }
            }
        }
    }

    selectedDuty?.let { duty ->
        AlertDialog(
            onDismissRequest = { selectedDuty = null },
            shape = RoundedCornerShape(FaflowRadii.Dialog),
            containerColor = FaflowColors.Surface,
            title = { Text(duty.title, style = MaterialTheme.typography.titleLarge) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8)) {
                    Text("Area: ${duty.areaName ?: "Campus"}", style = MaterialTheme.typography.bodyMedium)
                    if (duty.dutyDate.isNotBlank()) {
                        Text("Date: ${duty.dutyDate}", style = MaterialTheme.typography.bodyMedium)
                    }
                    if (duty.startTime.isNotBlank() && duty.endTime.isNotBlank()) {
                        Text("Time: ${duty.startTime.take(5)} – ${duty.endTime.take(5)}", style = MaterialTheme.typography.bodyMedium)
                    }
                    Text("Status: ${duty.status.replaceFirstChar { it.uppercase() }}", style = MaterialTheme.typography.labelLarge, color = FaflowColors.Primary)
                }
            },
            confirmButton = {
                TextButton(onClick = { selectedDuty = null }) {
                    Text("Close", color = FaflowColors.Primary)
                }
            },
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AnnouncementsScreen(
    repository: TeacherRepository,
    onBack: () -> Unit,
    onOpenDetail: (Int) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var isLoading by remember { mutableStateOf(true) }
    var isRefreshing by remember { mutableStateOf(false) }
    var announcements by remember { mutableStateOf<List<AnnouncementListOut>>(emptyList()) }
    var error by remember { mutableStateOf<String?>(null) }
    var filter by remember { mutableStateOf("All") }

    val filteredAnnouncements = remember(announcements, filter) {
        if (filter == "Unread") announcements.filter { !it.isRead } else announcements
    }

    suspend fun load(refresh: Boolean = false) {
        if (refresh) isRefreshing = true else isLoading = true
        error = null
        repository.getAnnouncements().onSuccess { announcements = it }.onFailure { error = it.message }
        isLoading = false
        isRefreshing = false
    }

    LaunchedEffect(Unit) { load() }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(title = "Announcements", subtitle = "Institutional circulars & updates", showBack = true, onBack = onBack)
        },
    ) { padding ->
        PullToRefreshBox(
            isRefreshing = isRefreshing,
            onRefresh = { scope.launch { load(refresh = true) } },
            modifier = Modifier.fillMaxSize().padding(padding),
        ) {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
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
                item {
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8)) {
                        items(listOf("All", "Unread")) { option ->
                            FilterChip(
                                selected = filter == option,
                                onClick = { filter = option },
                                label = { Text(option) },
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
                } else if (filteredAnnouncements.isEmpty()) {
                    item {
                        FaflowEmptyState(
                            icon = Icons.Outlined.Campaign,
                            title = if (filter == "Unread") "No unread announcements" else "No announcements",
                            description = "Published institutional announcements will appear here.",
                            actionLabel = if (filter != "All") "Show all" else null,
                            onAction = if (filter != "All") { { filter = "All" } } else null,
                        )
                    }
                } else {
                    items(filteredAnnouncements, key = { it.id }) { ann ->
                    val (fg, bg) = when (ann.priority.lowercase()) {
                        "urgent" -> FaflowColors.Urgent to FaflowColors.UrgentContainer
                        "important" -> FaflowColors.Important to FaflowColors.ImportantContainer
                        else -> FaflowColors.General to FaflowColors.GeneralContainer
                    }
                    FaflowCard(onClick = { onOpenDetail(ann.id) }) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                FaflowStatusBadge(
                                    label = ann.priority.replaceFirstChar { it.uppercase() },
                                    icon = Icons.Outlined.Campaign,
                                    foregroundColor = fg,
                                    containerColor = bg,
                                )
                                if (ann.type.isNotBlank() && !ann.type.equals("general", ignoreCase = true)) {
                                    FaflowStatusBadge(
                                        label = ann.type.replaceFirstChar { it.uppercase() },
                                        icon = Icons.Outlined.Campaign,
                                        foregroundColor = FaflowColors.Primary,
                                        containerColor = FaflowColors.TodayContainer,
                                    )
                                }
                                if (ann.isPinned) {
                                    FaflowStatusBadge(
                                        label = "Pinned",
                                        icon = Icons.Outlined.PushPin,
                                        foregroundColor = FaflowColors.Submitted,
                                        containerColor = FaflowColors.SubmittedContainer,
                                    )
                                }
                            }
                            if (!ann.isRead) {
                                Text("Unread", style = MaterialTheme.typography.labelMedium, color = FaflowColors.Submitted, fontWeight = FontWeight.Bold)
                            }
                        }
                        Spacer(Modifier.height(FaflowSpacing.Space8))
                        Text(ann.title, style = MaterialTheme.typography.titleMedium)
                        if (ann.bodySnippet.isNotBlank()) {
                            Spacer(Modifier.height(4.dp))
                            Text(ann.bodySnippet, style = MaterialTheme.typography.bodyMedium)
                        }
                        Spacer(Modifier.height(FaflowSpacing.Space8))
                        val dateText = (ann.publishedAt ?: ann.createdAt).take(10)
                        val meta = listOfNotNull(
                            ann.authorName.takeIf { it.isNotBlank() },
                            ann.targetSummary.takeIf { it.isNotBlank() },
                            dateText.takeIf { it.isNotBlank() },
                            if (ann.attachmentCount > 0) "${ann.attachmentCount} file(s)" else null,
                            if (ann.replyCount > 0) "${ann.replyCount} replies" else null,
                        ).joinToString(" • ")
                        if (meta.isNotBlank()) {
                            Text(meta, style = MaterialTheme.typography.labelMedium, color = FaflowColors.TextSecondary)
                        }
                    }
                }
            }
        }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun AnnouncementDetailScreen(
    announcementId: Int,
    repository: TeacherRepository,
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var detail by remember { mutableStateOf<AnnouncementDetailOut?>(null) }
    var messages by remember { mutableStateOf<List<AnnouncementMessageOut>>(emptyList()) }
    var replyText by remember { mutableStateOf("") }
    var isLoading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(announcementId) {
        isLoading = true
        error = null
        repository.getAnnouncementDetail(announcementId)
            .onSuccess { detail = it }
            .onFailure { error = it.message }
        repository.markAnnouncementRead(announcementId)
        repository.getAnnouncementMessages(announcementId).onSuccess { messages = it }
        isLoading = false
    }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(
                title = detail?.type?.replaceFirstChar { it.uppercase() } ?: "Announcement",
                subtitle = detail?.targetSummary?.takeIf { it.isNotBlank() },
                showBack = true,
                onBack = onBack,
            )
        },
        bottomBar = {
            if (detail?.allowReplies != false) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .imePadding()
                        .padding(FaflowSpacing.ScreenPadding),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                ) {
                    FaflowTextField(
                        value = replyText,
                        onValueChange = { replyText = it },
                        label = "Reply in thread",
                        modifier = Modifier.weight(1f),
                    )
                    IconButton(
                        onClick = {
                            if (replyText.isNotBlank()) {
                                val text = replyText.trim()
                                replyText = ""
                                scope.launch {
                                    repository.postAnnouncementMessage(announcementId, text).onSuccess {
                                        repository.getAnnouncementMessages(announcementId).onSuccess { messages = it }
                                    }
                                }
                            }
                        },
                    ) {
                        Icon(Icons.AutoMirrored.Outlined.Send, contentDescription = "Send", tint = FaflowColors.Primary)
                    }
                }
            }
        },
    ) { padding ->
        LazyColumn(
            modifier = Modifier.fillMaxSize().padding(padding),
            contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
        ) {
            if (!error.isNullOrBlank()) {
                item {
                    FaflowBanner(
                        message = error.orEmpty(),
                        icon = Icons.Outlined.ErrorOutline,
                        foregroundColor = FaflowColors.Error,
                        containerColor = FaflowColors.ErrorContainer,
                    )
                }
            }
            if (isLoading) {
                item {
                    Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                        CircularProgressIndicator(color = FaflowColors.Primary)
                    }
                }
            } else if (detail != null) {
                val ann = detail!!
                item {
                    val (fg, bg) = when (ann.priority.lowercase()) {
                        "urgent" -> FaflowColors.Urgent to FaflowColors.UrgentContainer
                        "important" -> FaflowColors.Important to FaflowColors.ImportantContainer
                        else -> FaflowColors.General to FaflowColors.GeneralContainer
                    }
                    FaflowCard {
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            FaflowStatusBadge(
                                label = ann.priority.replaceFirstChar { it.uppercase() },
                                icon = Icons.Outlined.Campaign,
                                foregroundColor = fg,
                                containerColor = bg,
                            )
                            if (ann.type.isNotBlank()) {
                                FaflowStatusBadge(
                                    label = ann.type.replaceFirstChar { it.uppercase() },
                                    icon = Icons.Outlined.Campaign,
                                    foregroundColor = FaflowColors.Primary,
                                    containerColor = FaflowColors.TodayContainer,
                                )
                            }
                            if (ann.isPinned) {
                                FaflowStatusBadge(
                                    label = "Pinned",
                                    icon = Icons.Outlined.PushPin,
                                    foregroundColor = FaflowColors.Submitted,
                                    containerColor = FaflowColors.SubmittedContainer,
                                )
                            }
                            if (ann.version > 1) {
                                FaflowStatusBadge(
                                    label = "v${ann.version}",
                                    icon = Icons.Outlined.Campaign,
                                    foregroundColor = FaflowColors.TextSecondary,
                                    containerColor = FaflowColors.SurfaceVariant,
                                )
                            }
                        }
                        Spacer(Modifier.height(FaflowSpacing.Space12))
                        Text(ann.title, style = MaterialTheme.typography.titleLarge)
                        Spacer(Modifier.height(4.dp))
                        val authorMeta = listOfNotNull(
                            ann.authorName.takeIf { it.isNotBlank() }?.let { "By $it" },
                            ann.authorRole.takeIf { it.isNotBlank() },
                            ann.departmentName?.takeIf { it.isNotBlank() },
                        ).joinToString(" • ")
                        if (authorMeta.isNotBlank()) {
                            Text(authorMeta, style = MaterialTheme.typography.labelMedium, color = FaflowColors.TextSecondary)
                        }
                        val timeMeta = listOfNotNull(
                            (ann.publishedAt ?: ann.createdAt).take(10).takeIf { it.isNotBlank() }?.let { "Published $it" },
                            ann.expiresAt?.take(10)?.takeIf { it.isNotBlank() }?.let { "Expires $it" },
                            ann.targetSummary.takeIf { it.isNotBlank() }?.let { "Audience: $it" },
                        ).joinToString(" • ")
                        if (timeMeta.isNotBlank()) {
                            Text(timeMeta, style = MaterialTheme.typography.labelMedium, color = FaflowColors.TextSecondary)
                        }
                        if (!ann.revisionNotes.isNullOrBlank()) {
                            Spacer(Modifier.height(FaflowSpacing.Space8))
                            FaflowBanner(
                                message = "Revision note: ${ann.revisionNotes}",
                                icon = Icons.Outlined.Campaign,
                                foregroundColor = FaflowColors.Warning,
                                containerColor = FaflowColors.WarningContainer,
                            )
                        }
                        HorizontalDivider(color = FaflowColors.OutlineVariant, modifier = Modifier.padding(vertical = FaflowSpacing.Space12))
                        Text(ann.body, style = MaterialTheme.typography.bodyLarge)
                        if (ann.requiresAcknowledgement) {
                            Spacer(Modifier.height(FaflowSpacing.Space16))
                            if (ann.isAcknowledged) {
                                FaflowStatusBadge(
                                    label = "Acknowledged",
                                    icon = Icons.Outlined.CheckCircle,
                                    foregroundColor = FaflowColors.Success,
                                    containerColor = FaflowColors.SuccessContainer,
                                )
                            } else {
                                FaflowPrimaryButton(
                                    text = "Acknowledge receipt",
                                    leadingIcon = Icons.Outlined.CheckCircle,
                                    onClick = {
                                        scope.launch {
                                            repository.acknowledgeAnnouncement(ann.id).onSuccess {
                                                detail = ann.copy(isAcknowledged = true)
                                            }
                                        }
                                    },
                                )
                            }
                        }
                    }
                }
                if (ann.attachments.isNotEmpty()) {
                    item { FaflowSectionHeader(title = "Attachments (${ann.attachments.size})") }
                    items(ann.attachments, key = { it.id }) { att ->
                        AnnouncementAttachmentCard(
                            attachment = att,
                            allowDownload = ann.allowDownload,
                            repository = repository,
                            context = context,
                            onError = { error = it },
                        )
                    }
                }
                if (messages.isNotEmpty()) {
                    item { FaflowSectionHeader(title = "Discussion (${messages.size})") }
                    items(messages, key = { it.id }) { msg ->
                        FaflowCard {
                            Text("${msg.authorName} • ${msg.authorRole}", style = MaterialTheme.typography.labelLarge)
                            Spacer(Modifier.height(4.dp))
                            Text(msg.content, style = MaterialTheme.typography.bodyMedium)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun AnnouncementAttachmentCard(
    attachment: AttachmentOut,
    allowDownload: Boolean,
    repository: TeacherRepository,
    context: Context,
    onError: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    val isImage = attachment.fileType.startsWith("image/", ignoreCase = true) ||
        attachment.fileName.lowercase().let { it.endsWith(".png") || it.endsWith(".jpg") || it.endsWith(".jpeg") || it.endsWith(".webp") }
    val isPdf = attachment.fileType.equals("application/pdf", ignoreCase = true) ||
        attachment.fileName.lowercase().endsWith(".pdf")

    var imageBitmap by remember(attachment.id) { mutableStateOf<ImageBitmap?>(null) }
    var loadingPreview by remember(attachment.id) { mutableStateOf(isImage) }
    var openingFile by remember { mutableStateOf(false) }
    var viewerBytes by remember { mutableStateOf<ByteArray?>(null) }

    LaunchedEffect(attachment.id, isImage) {
        if (isImage) {
            loadingPreview = true
            repository.downloadAnnouncementAttachment(attachment.id)
                .onSuccess { bytes ->
                    val bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
                    imageBitmap = bmp?.asImageBitmap()
                    viewerBytes = if (viewerBytes != null) bytes else null
                }
            loadingPreview = false
        }
    }

    FaflowCard {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
        ) {
            Icon(
                imageVector = when {
                    isImage -> Icons.Outlined.Image
                    isPdf -> Icons.Outlined.PictureAsPdf
                    else -> Icons.Outlined.AttachFile
                },
                contentDescription = null,
                tint = if (isPdf) FaflowColors.Error else FaflowColors.Primary,
                modifier = Modifier.size(24.dp),
            )
            Column(modifier = Modifier.weight(1f)) {
                Text(attachment.fileName, style = MaterialTheme.typography.titleMedium)
                Text(
                    text = "${formatFileSize(attachment.fileSize)} • ${attachment.fileType}",
                    style = MaterialTheme.typography.labelMedium,
                    color = FaflowColors.TextSecondary,
                )
            }
        }

        if (isImage) {
            Spacer(Modifier.height(FaflowSpacing.Space12))
            if (loadingPreview) {
                Box(modifier = Modifier.fillMaxWidth().height(160.dp), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(color = FaflowColors.Primary)
                }
            } else if (imageBitmap != null) {
                Image(
                    bitmap = imageBitmap!!,
                    contentDescription = attachment.fileName,
                    contentScale = ContentScale.FillWidth,
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(max = 280.dp)
                        .clip(RoundedCornerShape(FaflowRadii.Field))
                        .clickable {
                            scope.launch {
                                openingFile = true
                                repository.downloadAnnouncementAttachment(attachment.id)
                                    .onSuccess { viewerBytes = it }
                                    .onFailure { onError(it.message ?: "Failed to load image.") }
                                openingFile = false
                            }
                        },
                )
            }
        }

        Spacer(Modifier.height(FaflowSpacing.Space12))
        FaflowOutlinedButton(
            text = if (openingFile) "Loading..." else if (isPdf) "View PDF" else if (isImage) "View full image" else "Open attachment",
            leadingIcon = Icons.AutoMirrored.Outlined.OpenInNew,
            enabled = !openingFile,
            onClick = {
                scope.launch {
                    openingFile = true
                    repository.downloadAnnouncementAttachment(attachment.id)
                        .onSuccess { bytes ->
                            if (isImage || isPdf) {
                                viewerBytes = bytes
                            } else if (allowDownload) {
                                openExternalFile(context, attachment, bytes, onError)
                            }
                        }
                        .onFailure { err ->
                            onError(err.message ?: "Failed to download attachment.")
                        }
                    openingFile = false
                }
            },
        )
    }

    val activeBytes = viewerBytes
    if (activeBytes != null) {
        AttachmentViewerDialog(
            attachment = attachment,
            bytes = activeBytes,
            isImage = isImage,
            isPdf = isPdf,
            allowDownload = allowDownload,
            context = context,
            onError = onError,
            onDismiss = { viewerBytes = null },
        )
    }
}

@Composable
private fun AttachmentViewerDialog(
    attachment: AttachmentOut,
    bytes: ByteArray,
    isImage: Boolean,
    isPdf: Boolean,
    allowDownload: Boolean,
    context: Context,
    onError: (String) -> Unit,
    onDismiss: () -> Unit,
) {
    var pdfPages by remember(attachment.id, bytes) { mutableStateOf<List<ImageBitmap>>(emptyList()) }
    var renderingPdf by remember(attachment.id, bytes) { mutableStateOf(isPdf) }

    LaunchedEffect(attachment.id, bytes, isPdf) {
        if (isPdf) {
            renderingPdf = true
            pdfPages = withContext(Dispatchers.IO) {
                runCatching {
                    val dir = File(context.cacheDir, "attachments").apply { mkdirs() }
                    val tempPdf = File(dir, "preview_${attachment.id}.pdf")
                    tempPdf.writeBytes(bytes)
                    val pfd = ParcelFileDescriptor.open(tempPdf, ParcelFileDescriptor.MODE_READ_ONLY)
                    pfd.use { fd ->
                        PdfRenderer(fd).use { renderer ->
                            val pages = mutableListOf<ImageBitmap>()
                            for (i in 0 until renderer.pageCount) {
                                renderer.openPage(i).use { page ->
                                    val scale = 2
                                    val bmp = Bitmap.createBitmap(
                                        (page.width * scale).coerceAtLeast(1),
                                        (page.height * scale).coerceAtLeast(1),
                                        Bitmap.Config.ARGB_8888,
                                    )
                                    bmp.eraseColor(AndroidColor.WHITE)
                                    page.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                                    pages.add(bmp.asImageBitmap())
                                }
                            }
                            pages
                        }
                    }
                }.getOrElse { emptyList() }
            }
            renderingPdf = false
        }
    }

    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false),
    ) {
        Scaffold(
            containerColor = FaflowColors.Background,
            topBar = {
                FaflowTopBar(
                    title = attachment.fileName,
                    subtitle = formatFileSize(attachment.fileSize),
                    showBack = false,
                    actions = {
                        if (allowDownload) {
                            IconButton(onClick = { openExternalFile(context, attachment, bytes, onError) }) {
                                Icon(Icons.AutoMirrored.Outlined.OpenInNew, contentDescription = "Open externally")
                            }
                        }
                        IconButton(onClick = onDismiss) {
                            Icon(Icons.Outlined.Close, contentDescription = "Close")
                        }
                    },
                )
            },
        ) { padding ->
            if (isImage) {
                val bmp = remember(bytes) { BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap() }
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(padding)
                        .background(FaflowColors.NavyDeep),
                    contentAlignment = Alignment.Center,
                ) {
                    if (bmp != null) {
                        Image(
                            bitmap = bmp,
                            contentDescription = attachment.fileName,
                            contentScale = ContentScale.Fit,
                            modifier = Modifier.fillMaxSize().padding(FaflowSpacing.Space16),
                        )
                    } else {
                        Text("Unable to decode image.", color = FaflowColors.OnPrimary)
                    }
                }
            } else if (isPdf) {
                if (renderingPdf) {
                    Box(modifier = Modifier.fillMaxSize().padding(padding), contentAlignment = Alignment.Center) {
                        CircularProgressIndicator(color = FaflowColors.Primary)
                    }
                } else if (pdfPages.isEmpty()) {
                    Box(modifier = Modifier.fillMaxSize().padding(padding).padding(FaflowSpacing.Space16), contentAlignment = Alignment.Center) {
                        FaflowEmptyState(
                            icon = Icons.Outlined.PictureAsPdf,
                            title = "Could not preview PDF in-app",
                            description = "Tap Open externally in the top bar to view this PDF.",
                        )
                    }
                } else {
                    LazyColumn(
                        modifier = Modifier.fillMaxSize().padding(padding),
                        contentPadding = PaddingValues(FaflowSpacing.Space12),
                        verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
                    ) {
                        items(pdfPages.size) { index ->
                            FaflowCard(contentPadding = PaddingValues(FaflowSpacing.Space8)) {
                                Text(
                                    text = "Page ${index + 1} of ${pdfPages.size}",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = FaflowColors.TextSecondary,
                                    modifier = Modifier.padding(bottom = 4.dp),
                                )
                                Image(
                                    bitmap = pdfPages[index],
                                    contentDescription = "Page ${index + 1}",
                                    contentScale = ContentScale.FillWidth,
                                    modifier = Modifier.fillMaxWidth(),
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun openExternalFile(
    context: Context,
    attachment: AttachmentOut,
    bytes: ByteArray,
    onError: (String) -> Unit,
) {
    runCatching {
        val dir = File(context.cacheDir, "attachments").apply { mkdirs() }
        val safeName = attachment.fileName.replace(Regex("[^A-Za-z0-9._-]"), "_")
        val target = File(dir, "${attachment.id}_$safeName")
        target.writeBytes(bytes)
        val uri = FileProvider.getUriForFile(
            context,
            "${context.packageName}.fileprovider",
            target,
        )
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, attachment.fileType)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(Intent.createChooser(intent, "Open ${attachment.fileName}"))
    }.onFailure {
        onError("No app installed on device to open ${attachment.fileName}.")
    }
}

private fun formatFileSize(bytes: Long): String {
    return when {
        bytes < 1024 -> "$bytes B"
        bytes < 1024 * 1024 -> "${bytes / 1024} KB"
        else -> String.format("%.1f MB", bytes / (1024.0 * 1024.0))
    }
}

@Composable
fun PreferencesScreen(
    repository: TeacherRepository,
    onBack: () -> Unit,
    onSaved: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var prefs by remember { mutableStateOf<SubstitutionPreferenceOut?>(null) }
    var isLoading by remember { mutableStateOf(true) }
    var isSaving by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        isLoading = true
        error = null
        repository.getMyPreferences()
            .onSuccess { prefs = it }
            .onFailure { error = it.message }
        isLoading = false
    }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(title = "Preferences", subtitle = "Substitution rules", showBack = true, onBack = onBack)
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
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
            if (isLoading) {
                Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(color = FaflowColors.Primary)
                }
            } else if (prefs != null) {
                val p = prefs!!
                FaflowCard {
                    PreferenceToggleRow("Accept auto assignments", p.acceptAutoAssignments) {
                        prefs = p.copy(acceptAutoAssignments = it)
                    }
                    PreferenceToggleRow("Allow emergency assignments", p.allowEmergencyAssignments) {
                        prefs = p.copy(allowEmergencyAssignments = it)
                    }
                    PreferenceToggleRow("Prefer morning classes", p.preferMorningClasses) {
                        prefs = p.copy(preferMorningClasses = it)
                    }
                    PreferenceToggleRow("Prefer same department", p.preferSameDepartment) {
                        prefs = p.copy(preferSameDepartment = it)
                    }
                    PreferenceToggleRow("Only my classes", p.onlyMyClasses) {
                        prefs = p.copy(onlyMyClasses = it)
                    }
                }
                FaflowPrimaryButton(
                    text = "Save preferences",
                    loading = isSaving,
                    onClick = {
                        val current = prefs ?: return@FaflowPrimaryButton
                        scope.launch {
                            isSaving = true
                            error = null
                            repository.updateMyPreferences(
                                SubstitutionPreferenceUpdate(
                                    acceptAutoAssignments = current.acceptAutoAssignments,
                                    allowEmergencyAssignments = current.allowEmergencyAssignments,
                                    preferMorningClasses = current.preferMorningClasses,
                                    preferSameDepartment = current.preferSameDepartment,
                                    onlyMyClasses = current.onlyMyClasses,
                                )
                            ).onSuccess {
                                isSaving = false
                                onSaved("Preferences updated")
                            }.onFailure { err ->
                                isSaving = false
                                error = err.message
                            }
                        }
                    },
                )
            }
        }
    }
}

@Composable
private fun PreferenceToggleRow(
    title: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = FaflowSpacing.Space8),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(title, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
        Switch(checked = checked, onCheckedChange = onCheckedChange)
    }
}
