package com.faflow.teacher.ui.attendance

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.FactCheck
import androidx.compose.material.icons.outlined.CalendarToday
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material.icons.outlined.PersonOff
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.SwapHoriz
import androidx.compose.material.icons.outlined.SwapVert
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import java.time.Duration
import java.time.LocalTime
import com.faflow.teacher.data.remote.AttendanceSessionOut
import com.faflow.teacher.data.remote.ClassPeriodMatrixOut
import com.faflow.teacher.data.remote.StudentOut
import com.faflow.teacher.data.remote.StudentStatusException
import com.faflow.teacher.data.remote.TeacherClassSlotOut
import com.faflow.teacher.data.remote.TeacherTodayAttendanceOut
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

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AttendanceSessionsScreen(
    repository: TeacherRepository,
    unreadNotifications: Int,
    onNotificationsClick: () -> Unit,
    onOpenRoster: (TeacherClassSlotOut) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var isLoading by remember { mutableStateOf(true) }
    var isRefreshing by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var today by remember { mutableStateOf<TeacherTodayAttendanceOut?>(null) }

    suspend fun load(refresh: Boolean = false) {
        if (refresh) isRefreshing = true else isLoading = true
        error = null
        repository.getTodayAttendance()
            .onSuccess { today = it }
            .onFailure { error = it.message }
        isLoading = false
        isRefreshing = false
    }

    LaunchedEffect(Unit) { load() }

    val scheduled = today?.scheduledClasses.orEmpty().sortedBy { it.periodNumber }
    val substitutions = today?.substitutions.orEmpty().sortedBy { it.periodNumber }

    Column(modifier = Modifier.fillMaxSize()) {
        FaflowTopBar(
            title = "Attendance",
            subtitle = today?.let { "Date: ${it.date}" + (it.dayOrder?.let { d -> " • Day Order $d" } ?: "") }
                ?: "Today's sessions",
            unreadNotifications = unreadNotifications,
            onNotificationsClick = onNotificationsClick,
        )

        PullToRefreshBox(
            isRefreshing = isRefreshing,
            onRefresh = { scope.launch { load(refresh = true) } },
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

                if (today != null) {
                    item {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(48.dp)
                                    .clip(RoundedCornerShape(FaflowRadii.Card))
                                    .background(FaflowColors.PrimaryContainer),
                                contentAlignment = Alignment.Center,
                            ) {
                                Icon(
                                    imageVector = Icons.Outlined.CalendarToday,
                                    contentDescription = null,
                                    tint = FaflowColors.Primary,
                                )
                            }
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = "Today • ${today?.date.orEmpty()}",
                                    style = MaterialTheme.typography.titleLarge,
                                    color = FaflowColors.TextPrimary,
                                )
                                Text(
                                    text = today?.dayOrder?.let { "Day Order $it" } ?: "Working day",
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = FaflowColors.TextSecondary,
                                )
                            }
                        }
                    }
                }

                if (isLoading) {
                    items(3) { FaflowSkeletonCard(lines = 3) }
                } else if (scheduled.isEmpty() && substitutions.isEmpty()) {
                    item {
                        FaflowEmptyState(
                            icon = Icons.AutoMirrored.Outlined.FactCheck,
                            title = "No attendance sessions today",
                            description = "Scheduled classes and substitution duties for today will appear here.",
                        )
                    }
                } else {
                    if (scheduled.isNotEmpty()) {
                        item { FaflowSectionHeader(title = "My scheduled classes (${scheduled.size})") }
                        items(scheduled, key = { "sched_${it.periodNumber}_${it.classId}" }) { slot ->
                            SessionSlotCard(
                                slot = slot,
                                isNow = slot.periodNumber == today?.currentPeriod,
                                onClick = { onOpenRoster(slot) },
                            )
                        }
                    }
                    if (substitutions.isNotEmpty()) {
                        item { FaflowSectionHeader(title = "Substitution duties (${substitutions.size})") }
                        items(substitutions, key = { "sub_${it.periodNumber}_${it.classId}" }) { slot ->
                            SessionSlotCard(
                                slot = slot,
                                isNow = slot.periodNumber == today?.currentPeriod,
                                onClick = { onOpenRoster(slot) },
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SessionSlotCard(
    slot: TeacherClassSlotOut,
    isNow: Boolean = false,
    onClick: () -> Unit,
) {
    val status = slot.sessionStatus?.lowercase() ?: "open"
    val (label, icon, fg, bg) = when (status) {
        "submitted" -> Quad("Submitted", Icons.Outlined.CheckCircle, FaflowColors.Submitted, FaflowColors.SubmittedContainer)
        "locked" -> Quad("Locked", Icons.Outlined.Lock, FaflowColors.Locked, FaflowColors.LockedContainer)
        "queued" -> Quad("Queued", Icons.Outlined.Schedule, FaflowColors.Queued, FaflowColors.QueuedContainer)
        else -> Quad("Pending", Icons.Outlined.Schedule, FaflowColors.Open, FaflowColors.OpenContainer)
    }

    FaflowCard(
        borderColor = if (isNow) FaflowColors.Primary else FaflowColors.OutlineVariant,
        onClick = onClick,
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            FaflowStatusBadge(
                label = "P${slot.periodNumber}",
                icon = if (slot.isSubstitution) Icons.Outlined.SwapHoriz else Icons.AutoMirrored.Outlined.FactCheck,
                foregroundColor = FaflowColors.Today,
                containerColor = FaflowColors.TodayContainer,
            )
            Row(
                horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                FaflowStatusBadge(label = label, icon = icon, foregroundColor = fg, containerColor = bg)
                if (isNow) {
                    Surface(
                        shape = RoundedCornerShape(FaflowRadii.Chip),
                        color = FaflowColors.Primary,
                    ) {
                        Text(
                            text = "NOW",
                            style = MaterialTheme.typography.labelMedium,
                            color = FaflowColors.OnPrimary,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                        )
                    }
                }
            }
        }
        Spacer(Modifier.height(FaflowSpacing.Space8))
        Text(
            text = "${slot.className} ${slot.section}".trim(),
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
}

private data class Quad<A, B, C, D>(val first: A, val second: B, val third: C, val fourth: D)

enum class MarkStatus(val code: String, val backendValue: String, val fg: Color, val bg: Color) {
    PRESENT("P", "present", FaflowColors.Present, FaflowColors.PresentContainer),
    ABSENT("A", "absent", FaflowColors.Absent, FaflowColors.AbsentContainer),
    ON_DUTY("OD", "on_duty", FaflowColors.Od, FaflowColors.OdContainer),
    LATE("L", "late", FaflowColors.Late, FaflowColors.LateContainer),
}

@Composable
fun AttendanceRosterScreen(
    slot: TeacherClassSlotOut,
    repository: TeacherRepository,
    onBack: () -> Unit,
    onSubmitted: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var isLoading by remember { mutableStateOf(true) }
    var isSubmitting by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var searchQuery by remember { mutableStateOf("") }
    var students by remember { mutableStateOf<List<StudentOut>>(emptyList()) }
    var activeSession by remember { mutableStateOf<AttendanceSessionOut?>(null) }
    var showReviewDialog by remember { mutableStateOf(false) }
    var sortAscending by remember { mutableStateOf(true) }
    var rosterFilter by remember { mutableStateOf("All") }
    var showBulkMenu by remember { mutableStateOf(false) }
    var quickAbsentInput by remember { mutableStateOf("") }
    var quickAbsentFeedback by remember { mutableStateOf<String?>(null) }
    var quickAbsentSuffixes by remember { mutableStateOf<Set<String>>(emptySet()) }
    val marks = remember { mutableStateMapOf<String, MarkStatus>() }

    val fallbackDeadline = remember(slot.periodNumber) { LocalTime.now().plusMinutes(15) }
    val cutoffTime = remember(slot.periodTime, fallbackDeadline) {
        parseCutoffTime(slot.periodTime) ?: fallbackDeadline
    }
    var remainingSeconds by remember(cutoffTime) {
        mutableStateOf(Duration.between(LocalTime.now(), cutoffTime).seconds)
    }

    fun applyQuickAbsentTokens(rawTokens: List<String>) {
        val nextMatched = mutableSetOf<String>()
        val unmatched = mutableListOf<String>()
        rawTokens.forEach { raw ->
            val token = raw.trim()
            if (token.isEmpty()) return@forEach
            val tokenInt = token.toIntOrNull()
            val matches = students.filter { s ->
                val rollDigits = Regex("(\\d+)$").find(s.rollNumber)?.value?.toIntOrNull()
                val suffixDigits = Regex("(\\d+)$").find(s.rollSuffix)?.value?.toIntOrNull()
                s.rollSuffix.equals(token, ignoreCase = true) ||
                    s.rollNumber.equals(token, ignoreCase = true) ||
                    s.rollSuffix.endsWith(token, ignoreCase = true) ||
                    s.rollNumber.endsWith(token, ignoreCase = true) ||
                    (tokenInt != null && (suffixDigits == tokenInt || rollDigits == tokenInt))
            }
            if (matches.isNotEmpty()) {
                matches.forEach { s -> nextMatched.add(s.rollSuffix) }
            } else {
                unmatched.add(token)
            }
        }
        // Revert students that were removed from the quick-absent field back to Present
        (quickAbsentSuffixes - nextMatched).forEach { removedSuffix ->
            if (marks[removedSuffix] == MarkStatus.ABSENT) {
                marks[removedSuffix] = MarkStatus.PRESENT
            }
        }
        // Mark all currently listed quick-absent students as Absent
        nextMatched.forEach { suffix ->
            marks[suffix] = MarkStatus.ABSENT
        }
        quickAbsentSuffixes = nextMatched
        quickAbsentFeedback = if (unmatched.isNotEmpty()) {
            "No student matched: ${unmatched.distinct().joinToString(", ")}"
        } else {
            null
        }
    }

    LaunchedEffect(slot.classId, slot.periodNumber, slot.sessionId) {
        isLoading = true
        error = null
        repository.getClassRoster(slot.classId)
            .onSuccess { roster ->
                students = roster.students.filter { it.isActive }
                students.forEach { s -> marks.putIfAbsent(s.rollSuffix, MarkStatus.PRESENT) }
            }
            .onFailure { error = it.message }

        slot.sessionId?.let { sid ->
            repository.getAttendanceSession(sid).onSuccess { session ->
                activeSession = session
                session.records.forEach { rec ->
                    val mapped = when (rec.status.lowercase()) {
                        "absent" -> MarkStatus.ABSENT
                        "on_duty" -> MarkStatus.ON_DUTY
                        "late" -> MarkStatus.LATE
                        else -> MarkStatus.PRESENT
                    }
                    marks[rec.studentSuffix] = mapped
                }
            }
        }
        isLoading = false
    }

    val unmarkedCount = students.count { marks[it.rollSuffix] == null }
    val exceptionCount = students.count {
        val m = marks[it.rollSuffix]
        m == MarkStatus.ABSENT || m == MarkStatus.ON_DUTY || m == MarkStatus.LATE
    }

    val filteredStudents = remember(students, searchQuery, sortAscending, rosterFilter, marks.toMap()) {
        val q = searchQuery.trim().lowercase()
        val searched = if (q.isEmpty()) students
        else students.filter {
            it.name.lowercase().contains(q) ||
                it.rollNumber.lowercase().contains(q) ||
                it.rollSuffix.lowercase().contains(q)
        }
        val filtered = when (rosterFilter) {
            "Unmarked" -> searched.filter { marks[it.rollSuffix] == null }
            "Exceptions" -> searched.filter {
                val m = marks[it.rollSuffix]
                m == MarkStatus.ABSENT || m == MarkStatus.ON_DUTY || m == MarkStatus.LATE
            }
            else -> searched
        }
        if (sortAscending) filtered.sortedBy { it.rollNumber }
        else filtered.sortedByDescending { it.rollNumber }
    }

    val presentCount = students.count { marks[it.rollSuffix] == MarkStatus.PRESENT }
    val absentCount = students.count { marks[it.rollSuffix] == MarkStatus.ABSENT }
    val odCount = students.count { marks[it.rollSuffix] == MarkStatus.ON_DUTY }
    val lateCount = students.count { marks[it.rollSuffix] == MarkStatus.LATE }
    val isLocked = activeSession?.status.equals("locked", ignoreCase = true)
    val isAlreadySubmitted = activeSession?.status.equals("submitted", ignoreCase = true)

    LaunchedEffect(cutoffTime, isLocked, isAlreadySubmitted) {
        if (isLocked || isAlreadySubmitted) return@LaunchedEffect
        while (true) {
            remainingSeconds = Duration.between(LocalTime.now(), cutoffTime).seconds
            delay(1_000L)
        }
    }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(
                title = "${slot.className} ${slot.section}".trim(),
                subtitle = "Period ${slot.periodNumber} • ${slot.subjectName ?: "Roster"}",
                showBack = true,
                onBack = onBack,
            )
        },
        bottomBar = {
            Surface(
                color = FaflowColors.Surface,
                border = BorderStroke(1.dp, FaflowColors.OutlineVariant),
            ) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .navigationBarsPadding()
                        .padding(
                            start = FaflowSpacing.ScreenPadding,
                            end = FaflowSpacing.ScreenPadding,
                            top = FaflowSpacing.Space12,
                            bottom = FaflowSpacing.Space24,
                        ),
                    verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text("P: $presentCount", style = MaterialTheme.typography.labelLarge, color = FaflowColors.Present)
                        Text("A: $absentCount", style = MaterialTheme.typography.labelLarge, color = FaflowColors.Absent)
                        Text("OD: $odCount", style = MaterialTheme.typography.labelLarge, color = FaflowColors.Od)
                        Text("L: $lateCount", style = MaterialTheme.typography.labelLarge, color = FaflowColors.Late)
                    }
                    FaflowPrimaryButton(
                        text = if (isLocked) "Session locked" else "Submit attendance",
                        enabled = !isLocked && students.isNotEmpty(),
                        loading = isSubmitting,
                        onClick = { showReviewDialog = true },
                    )
                }
            }
        },
    ) { padding ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
            contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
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

            if (isLocked) {
                item {
                    FaflowBanner(
                        message = "This attendance session is locked and can no longer be edited.",
                        icon = Icons.Outlined.Lock,
                        foregroundColor = FaflowColors.Locked,
                        containerColor = FaflowColors.LockedContainer,
                    )
                }
            } else if (!isAlreadySubmitted) {
                item {
                    val isLateWindow = remainingSeconds <= 0L
                    val mins = (remainingSeconds.coerceAtLeast(0L) / 60L)
                    val secs = (remainingSeconds.coerceAtLeast(0L) % 60L)
                    val formattedTime = "%02d:%02d".format(mins, secs)
                    FaflowBanner(
                        message = if (isLateWindow) {
                            "Submission window elapsed — submitting now will be recorded as late."
                        } else {
                            "Time remaining: $formattedTime — submit before cutoff or attendance will be marked late."
                        },
                        icon = if (isLateWindow) Icons.Outlined.WarningAmber else Icons.Outlined.Schedule,
                        foregroundColor = if (isLateWindow) FaflowColors.Error else FaflowColors.Warning,
                        containerColor = if (isLateWindow) FaflowColors.ErrorContainer else FaflowColors.WarningContainer,
                    )
                }
            }

            if (!isLocked && students.isNotEmpty()) {
                val absentStudents = students.filter { marks[it.rollSuffix] == MarkStatus.ABSENT }
                item {
                    FaflowCard(contentPadding = PaddingValues(FaflowSpacing.Space12)) {
                        FaflowTextField(
                            value = quickAbsentInput,
                            onValueChange = { updated ->
                                quickAbsentInput = updated
                                val hasTrailingSeparator = updated.endsWith(" ") || updated.endsWith(",") || updated.endsWith("\n")
                                val parts = updated.split(Regex("[\\s,]+")).filter { it.isNotBlank() }
                                val completedTokens = if (hasTrailingSeparator) parts else parts.dropLast(1)
                                applyQuickAbsentTokens(completedTokens)
                            },
                            label = "Quick absent (enter roll digits + space)",
                            placeholder = "e.g. 04 12 15 ",
                            leadingIcon = Icons.Outlined.PersonOff,
                            trailingIcon = if (quickAbsentInput.isNotEmpty()) {
                                {
                                    IconButton(onClick = {
                                        quickAbsentInput = ""
                                        applyQuickAbsentTokens(emptyList())
                                    }) {
                                        Icon(
                                            imageVector = Icons.Outlined.Close,
                                            contentDescription = "Clear",
                                            tint = FaflowColors.TextSecondary,
                                        )
                                    }
                                }
                            } else null,
                            keyboardOptions = KeyboardOptions(
                                keyboardType = KeyboardType.Number,
                                imeAction = ImeAction.Done,
                            ),
                            keyboardActions = KeyboardActions(
                                onDone = {
                                    val tokens = quickAbsentInput.split(Regex("[\\s,]+")).filter { it.isNotBlank() }
                                    if (tokens.isNotEmpty()) {
                                        applyQuickAbsentTokens(tokens)
                                    }
                                },
                            ),
                        )
                        if (!quickAbsentFeedback.isNullOrBlank()) {
                            Spacer(Modifier.height(FaflowSpacing.Space4))
                            Text(
                                text = quickAbsentFeedback.orEmpty(),
                                style = MaterialTheme.typography.labelMedium,
                                color = FaflowColors.Warning,
                            )
                        }
                        if (absentStudents.isNotEmpty()) {
                            Spacer(Modifier.height(FaflowSpacing.Space8))
                            Text(
                                text = "Marked absent (${absentStudents.size}):",
                                style = MaterialTheme.typography.labelLarge,
                                color = FaflowColors.Absent,
                            )
                            Spacer(Modifier.height(FaflowSpacing.Space4))
                            Text(
                                text = absentStudents.joinToString("\n") { "• ${it.name} (${it.rollNumber})" },
                                style = MaterialTheme.typography.bodyMedium,
                                color = FaflowColors.TextPrimary,
                            )
                        }
                    }
                }
            }

            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    FaflowTextField(
                        value = searchQuery,
                        onValueChange = { searchQuery = it },
                        label = "Search name or roll no.",
                        leadingIcon = Icons.Outlined.Search,
                        modifier = Modifier.weight(1f),
                    )
                    Surface(
                        shape = CircleShape,
                        color = FaflowColors.Surface,
                        border = BorderStroke(1.dp, FaflowColors.Outline),
                        modifier = Modifier.size(FaflowSpacing.TouchTarget),
                    ) {
                        IconButton(onClick = { sortAscending = !sortAscending }) {
                            Icon(
                                imageVector = Icons.Outlined.SwapVert,
                                contentDescription = "Toggle roll sort order",
                                tint = FaflowColors.TextPrimary,
                            )
                        }
                    }
                }
                if (!isLocked && students.isNotEmpty()) {
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Button(
                            onClick = { students.forEach { marks[it.rollSuffix] = MarkStatus.PRESENT } },
                            modifier = Modifier
                                .weight(1f)
                                .heightIn(min = FaflowSpacing.TouchTarget),
                            shape = RoundedCornerShape(FaflowRadii.Chip),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = FaflowColors.PrimaryContainer,
                                contentColor = FaflowColors.Primary,
                            ),
                            elevation = ButtonDefaults.buttonElevation(0.dp, 0.dp, 0.dp, 0.dp, 0.dp),
                        ) {
                            Text(
                                text = "Mark all present (${students.size})",
                                style = MaterialTheme.typography.labelLarge,
                                color = FaflowColors.Primary,
                            )
                        }
                        Box {
                            Surface(
                                shape = CircleShape,
                                color = FaflowColors.Surface,
                                border = BorderStroke(1.dp, FaflowColors.Outline),
                                modifier = Modifier.size(FaflowSpacing.TouchTarget),
                            ) {
                                IconButton(onClick = { showBulkMenu = true }) {
                                    Icon(
                                        imageVector = Icons.Outlined.MoreVert,
                                        contentDescription = "Bulk options",
                                        tint = FaflowColors.TextPrimary,
                                    )
                                }
                            }
                            DropdownMenu(
                                expanded = showBulkMenu,
                                onDismissRequest = { showBulkMenu = false },
                            ) {
                                DropdownMenuItem(
                                    text = { Text("Mark all present") },
                                    onClick = {
                                        students.forEach { marks[it.rollSuffix] = MarkStatus.PRESENT }
                                        showBulkMenu = false
                                    },
                                )
                                DropdownMenuItem(
                                    text = { Text("Mark all absent") },
                                    onClick = {
                                        students.forEach { marks[it.rollSuffix] = MarkStatus.ABSENT }
                                        showBulkMenu = false
                                    },
                                )
                                DropdownMenuItem(
                                    text = { Text("Reset all marks") },
                                    onClick = {
                                        marks.clear()
                                        showBulkMenu = false
                                    },
                                )
                            }
                        }
                    }
                }
                Spacer(Modifier.height(FaflowSpacing.Space8))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Row(horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8)) {
                        listOf(
                            "All" to "All (${students.size})",
                            "Exceptions" to "Exceptions ($exceptionCount)",
                            "Unmarked" to "Unmarked ($unmarkedCount)",
                        ).forEach { (key, label) ->
                            FilterChip(
                                selected = rosterFilter == key,
                                onClick = { rosterFilter = key },
                                label = { Text(label) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = FaflowColors.PrimaryContainer,
                                    selectedLabelColor = FaflowColors.Primary,
                                ),
                            )
                        }
                    }
                    Text(
                        text = if (sortAscending) "Roll ↑" else "Roll ↓",
                        style = MaterialTheme.typography.labelMedium,
                        color = FaflowColors.TextSecondary,
                    )
                }
                Spacer(Modifier.height(FaflowSpacing.Space4))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    AttendanceLegendItem("P", "Present", FaflowColors.PresentContainer, FaflowColors.Present)
                    AttendanceLegendItem("A", "Absent", FaflowColors.AbsentContainer, FaflowColors.Absent)
                    AttendanceLegendItem("OD", "On-duty", FaflowColors.OdContainer, FaflowColors.Od)
                    AttendanceLegendItem("L", "Late", FaflowColors.LateContainer, FaflowColors.Late)
                }
            }

            if (isLoading) {
                items(4) { FaflowSkeletonCard(lines = 2) }
            } else if (filteredStudents.isEmpty()) {
                item {
                    FaflowEmptyState(
                        icon = Icons.Outlined.Search,
                        title = "No matching students",
                        description = if (searchQuery.isNotBlank()) {
                            "No students matched \"$searchQuery\"."
                        } else {
                            "No students match the selected filter."
                        },
                        actionLabel = "Reset filter",
                        onAction = {
                            searchQuery = ""
                            rosterFilter = "All"
                        },
                    )
                }
            } else {
                items(filteredStudents, key = { it.id }) { student ->
                    val current = marks[student.rollSuffix] ?: MarkStatus.PRESENT
                    FaflowCard(contentPadding = PaddingValues(FaflowSpacing.Space12)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = student.name,
                                    style = MaterialTheme.typography.titleMedium,
                                )
                                Text(
                                    text = "Roll ${student.rollNumber} (#${student.rollSuffix})",
                                    style = MaterialTheme.typography.labelMedium,
                                )
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                MarkStatus.entries.forEach { option ->
                                    val selected = current == option
                                    Box(
                                        modifier = Modifier
                                            .size(width = 40.dp, height = 40.dp)
                                            .clip(RoundedCornerShape(10.dp))
                                            .background(if (selected) option.bg else FaflowColors.SurfaceVariant)
                                            .clickable(enabled = !isLocked) {
                                                marks[student.rollSuffix] = option
                                            },
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        Text(
                                            text = option.code,
                                            style = MaterialTheme.typography.labelLarge,
                                            fontWeight = FontWeight.Bold,
                                            color = if (selected) option.fg else FaflowColors.TextSecondary,
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    if (showReviewDialog) {
        AlertDialog(
            onDismissRequest = { showReviewDialog = false },
            shape = RoundedCornerShape(FaflowRadii.Dialog),
            containerColor = FaflowColors.Surface,
            title = {
                Text("Review & submit attendance", style = MaterialTheme.typography.titleLarge)
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12)) {
                    Text(
                        text = "${slot.className} ${slot.section} • Period ${slot.periodNumber} (${students.size} students)",
                        style = MaterialTheme.typography.bodyMedium,
                        color = FaflowColors.TextSecondary,
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                    ) {
                        ReviewSummaryTile("Present", presentCount, FaflowColors.Present, FaflowColors.PresentContainer, Modifier.weight(1f))
                        ReviewSummaryTile("Absent", absentCount, FaflowColors.Absent, FaflowColors.AbsentContainer, Modifier.weight(1f))
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
                    ) {
                        ReviewSummaryTile("On-duty", odCount, FaflowColors.Od, FaflowColors.OdContainer, Modifier.weight(1f))
                        ReviewSummaryTile("Late", lateCount, FaflowColors.Late, FaflowColors.LateContainer, Modifier.weight(1f))
                    }
                }
            },
            confirmButton = {
                FaflowPrimaryButton(
                    text = "Confirm & submit",
                    loading = isSubmitting,
                    onClick = {
                        scope.launch {
                            isSubmitting = true
                            error = null
                            val sessionIdResult = if (activeSession != null) {
                                Result.success(activeSession!!.id)
                            } else if (slot.sessionId != null) {
                                Result.success(slot.sessionId)
                            } else {
                                repository.createAttendanceSession(
                                    classId = slot.classId,
                                    periodNumber = slot.periodNumber,
                                    timetableSlotId = slot.timetableSlotId,
                                    subjectId = slot.subjectId,
                                    substitutionId = slot.substitutionId,
                                    attendanceType = if (slot.isSubstitution) "registered_substitution" else "normal",
                                ).map { it.id }
                            }

                            sessionIdResult.onSuccess { sid ->
                                val absents = students
                                    .filter { marks[it.rollSuffix] == MarkStatus.ABSENT }
                                    .map { it.rollSuffix }
                                val exceptions = students.mapNotNull { s ->
                                    when (marks[s.rollSuffix]) {
                                        MarkStatus.ON_DUTY -> StudentStatusException(s.rollSuffix, "on_duty")
                                        MarkStatus.LATE -> StudentStatusException(s.rollSuffix, "late")
                                        else -> null
                                    }
                                }
                                repository.submitAttendance(
                                    sessionId = sid,
                                    classId = slot.classId,
                                    periodNumber = slot.periodNumber,
                                    absentRollSuffixes = absents,
                                    exceptions = exceptions,
                                    timetableSlotId = slot.timetableSlotId,
                                    substitutionId = slot.substitutionId,
                                ).onSuccess {
                                    isSubmitting = false
                                    showReviewDialog = false
                                    onSubmitted("Attendance submitted ($presentCount/${students.size} present)")
                                }.onFailure { err ->
                                    isSubmitting = false
                                    showReviewDialog = false
                                    error = err.message
                                }
                            }.onFailure { err ->
                                isSubmitting = false
                                showReviewDialog = false
                                error = err.message
                            }
                        }
                    },
                )
            },
            dismissButton = {
                TextButton(
                    onClick = { showReviewDialog = false },
                    modifier = Modifier.heightIn(min = FaflowSpacing.TouchTarget),
                ) {
                    Text("Cancel", color = FaflowColors.TextSecondary)
                }
            },
        )
    }
}

@Composable
private fun AttendanceLegendItem(
    code: String,
    label: String,
    containerColor: Color,
    contentColor: Color,
) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space4),
    ) {
        Box(
            modifier = Modifier
                .size(24.dp)
                .clip(RoundedCornerShape(FaflowRadii.Field))
                .background(containerColor),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = code,
                style = MaterialTheme.typography.labelMedium,
                color = contentColor,
            )
        }
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = FaflowColors.TextSecondary,
        )
    }
}

@Composable
private fun ReviewSummaryTile(
    label: String,
    count: Int,
    foregroundColor: Color,
    containerColor: Color,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(FaflowRadii.Card),
        color = containerColor,
    ) {
        Column(
            modifier = Modifier.padding(FaflowSpacing.Space12),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space4),
        ) {
            Text(
                text = count.toString(),
                style = MaterialTheme.typography.headlineMedium,
                color = foregroundColor,
            )
            Text(
                text = label,
                style = MaterialTheme.typography.labelMedium,
                color = FaflowColors.TextPrimary,
            )
        }
    }
}

private fun parseCutoffTime(periodTime: String): LocalTime? {
    val matches = Regex("""(\d{1,2}):(\d{2})""").findAll(periodTime).toList()
    val target = matches.lastOrNull() ?: return null
    val hour = target.groupValues[1].toIntOrNull()?.coerceIn(0, 23) ?: return null
    val minute = target.groupValues[2].toIntOrNull()?.coerceIn(0, 59) ?: return null
    return LocalTime.of(hour, minute)
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ClassInchargeAttendanceScreen(
    classId: Int,
    className: String,
    section: String,
    repository: TeacherRepository,
    onBack: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var selectedDate by remember { mutableStateOf(java.time.LocalDate.now().toString()) }
    var isLoading by remember { mutableStateOf(true) }
    var isRefreshing by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var matrix by remember { mutableStateOf<ClassPeriodMatrixOut?>(null) }
    var filterMode by remember { mutableStateOf("All") }
    var searchQuery by remember { mutableStateOf("") }

    suspend fun load(refresh: Boolean = false) {
        if (refresh) isRefreshing = true else isLoading = true
        error = null
        repository.getInchargeClassMatrix(classId, selectedDate)
            .onSuccess { matrix = it }
            .onFailure { error = it.message }
        isLoading = false
        isRefreshing = false
    }

    LaunchedEffect(classId, selectedDate) { load() }

    val students = matrix?.students.orEmpty()
    val filteredStudents = remember(students, filterMode, searchQuery) {
        val q = searchQuery.trim().lowercase()
        students.filter { row ->
            val matchesQuery = q.isEmpty() ||
                row.name.lowercase().contains(q) ||
                row.rollNumber.lowercase().contains(q)
            val hasAbsent = row.periodMarks.values.any { it.equals("ABSENT", ignoreCase = true) }
            val matchesFilter = when (filterMode) {
                "Absent" -> hasAbsent
                "Present" -> !hasAbsent && row.dayEligible > 0
                else -> true
            }
            matchesQuery && matchesFilter
        }
    }

    Scaffold(
        containerColor = FaflowColors.Background,
        topBar = {
            FaflowTopBar(
                title = "$className $section".trim(),
                subtitle = "Class Incharge • Whole-day attendance",
                showBack = true,
                onBack = onBack,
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
                contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
                verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
            ) {
                item {
                    FaflowCard(
                        containerColor = FaflowColors.PrimaryContainer,
                        borderColor = FaflowColors.Outline,
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column {
                                Text(
                                    text = "Class Incharge Overview",
                                    style = MaterialTheme.typography.titleMedium,
                                    color = FaflowColors.TextPrimary,
                                )
                                Text(
                                    text = matrix?.let {
                                        "${it.date}" + (it.dayOrder?.let { d -> " • Day Order $d" } ?: "") + " • ${it.totalStudents} students"
                                    } ?: "Date: $selectedDate",
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = FaflowColors.TextSecondary,
                                )
                            }
                            FaflowStatusBadge(
                                label = "Incharge",
                                icon = Icons.AutoMirrored.Outlined.FactCheck,
                                foregroundColor = FaflowColors.Primary,
                                containerColor = FaflowColors.Surface,
                            )
                        }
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
                            onAction = { scope.launch { load() } },
                        )
                    }
                }

                val periods = matrix?.scheduledPeriods.orEmpty()
                if (periods.isNotEmpty()) {
                    item {
                        FaflowSectionHeader(title = "Today's periods (${periods.size})")
                        Spacer(Modifier.height(FaflowSpacing.Space4))
                        LazyRow(horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8)) {
                            items(periods, key = { it.periodNumber }) { p ->
                                val isDone = p.status.equals("submitted", ignoreCase = true) ||
                                    p.status.equals("locked", ignoreCase = true)
                                FaflowCard(
                                    containerColor = FaflowColors.Surface,
                                    contentPadding = PaddingValues(FaflowSpacing.Space12),
                                ) {
                                    Text(
                                        text = "P${p.periodNumber} • ${p.subjectName ?: "Class"}",
                                        style = MaterialTheme.typography.labelLarge,
                                        color = FaflowColors.TextPrimary,
                                    )
                                    Text(
                                        text = p.actualTeacher ?: p.scheduledTeacher ?: p.periodTime,
                                        style = MaterialTheme.typography.labelMedium,
                                        color = if (isDone) FaflowColors.Success else FaflowColors.Warning,
                                    )
                                }
                            }
                        }
                    }
                }

                item {
                    FaflowTextField(
                        value = searchQuery,
                        onValueChange = { searchQuery = it },
                        label = "Search student or roll no.",
                        leadingIcon = Icons.Outlined.Search,
                    )
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    Row(horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8)) {
                        listOf("All", "Absent", "Present").forEach { mode ->
                            FilterChip(
                                selected = filterMode == mode,
                                onClick = { filterMode = mode },
                                label = { Text(mode) },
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
                    items(4) { FaflowSkeletonCard(lines = 2) }
                } else if (filteredStudents.isEmpty()) {
                    item {
                        FaflowEmptyState(
                            icon = Icons.AutoMirrored.Outlined.FactCheck,
                            title = "No attendance records",
                            description = "No students match this filter for $selectedDate.",
                        )
                    }
                } else {
                    items(filteredStudents, key = { it.studentId }) { row ->
                        FaflowCard(contentPadding = PaddingValues(FaflowSpacing.Space12)) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(row.name, style = MaterialTheme.typography.titleMedium)
                                    Text(
                                        text = "Roll ${row.rollNumber} • Day: ${row.dayAttended}/${row.dayEligible} (${row.dayPercentage.toInt()}%)",
                                        style = MaterialTheme.typography.labelMedium,
                                        color = FaflowColors.TextSecondary,
                                    )
                                }
                            }
                            if (periods.isNotEmpty()) {
                                Spacer(Modifier.height(FaflowSpacing.Space8))
                                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                    periods.forEach { p ->
                                        val rawMark = row.periodMarks[p.periodNumber.toString()]?.uppercase() ?: "-"
                                        val (code, fg, bg) = when (rawMark) {
                                            "PRESENT" -> Triple("P", FaflowColors.Present, FaflowColors.PresentContainer)
                                            "ABSENT" -> Triple("A", FaflowColors.Absent, FaflowColors.AbsentContainer)
                                            "ON_DUTY", "OD" -> Triple("OD", FaflowColors.Od, FaflowColors.OdContainer)
                                            "LATE" -> Triple("L", FaflowColors.Late, FaflowColors.LateContainer)
                                            else -> Triple("-", FaflowColors.TextSecondary, FaflowColors.SurfaceVariant)
                                        }
                                        Surface(
                                            shape = RoundedCornerShape(FaflowRadii.Field),
                                            color = bg,
                                        ) {
                                            Text(
                                                text = "P${p.periodNumber}: $code",
                                                style = MaterialTheme.typography.labelMedium,
                                                color = fg,
                                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
