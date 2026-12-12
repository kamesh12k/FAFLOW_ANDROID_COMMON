package com.faflow.teacher.ui.timetable

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CalendarMonth
import androidx.compose.material.icons.outlined.Class
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.MeetingRoom
import androidx.compose.material.icons.outlined.SwapHoriz
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.PrimaryTabRow
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import com.faflow.teacher.data.remote.ClassDirectoryItem
import com.faflow.teacher.data.remote.TimetableSlotOut
import com.faflow.teacher.data.remote.TodaySubstitutionItem
import com.faflow.teacher.data.remote.UserOut
import com.faflow.teacher.data.repository.TeacherRepository
import com.faflow.teacher.ui.components.FaflowBanner
import com.faflow.teacher.ui.components.FaflowCard
import com.faflow.teacher.ui.components.FaflowEmptyState
import com.faflow.teacher.ui.components.FaflowSkeletonCard
import com.faflow.teacher.ui.components.FaflowStatusBadge
import com.faflow.teacher.ui.components.FaflowTopBar
import com.faflow.teacher.ui.theme.FaflowColors
import com.faflow.teacher.ui.theme.FaflowRadii
import com.faflow.teacher.ui.theme.FaflowSpacing

@Composable
fun TimetableScreen(
    user: UserOut,
    repository: TeacherRepository,
    unreadNotifications: Int,
    onNotificationsClick: () -> Unit,
) {
    var selectedTab by remember { mutableIntStateOf(0) }
    val tabs = listOf("My timetable", "Class-wise", "Coverage")

    var isLoading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }

    var mySlots by remember { mutableStateOf<List<TimetableSlotOut>>(emptyList()) }
    var selectedDayOrder by remember { mutableIntStateOf(1) }
    var dayOrderMax by remember { mutableIntStateOf(6) }

    var classDirectory by remember { mutableStateOf<List<ClassDirectoryItem>>(emptyList()) }
    var selectedClass by remember { mutableStateOf<ClassDirectoryItem?>(null) }
    var classAttempt by remember(selectedClass?.id) { mutableIntStateOf(0) }
    var classResult by remember(selectedClass?.id, classAttempt) {
        mutableStateOf<Result<List<TimetableSlotOut>>?>(null)
    }

    var coverageItems by remember { mutableStateOf<List<TodaySubstitutionItem>>(emptyList()) }

    LaunchedEffect(user.id) {
        isLoading = true
        error = null
        repository.getPublicSettings().onSuccess { settings ->
            dayOrderMax = settings.dayOrderMax.coerceAtLeast(1)
            if (selectedDayOrder > dayOrderMax) selectedDayOrder = 1
        }
        repository.getTeacherTimetable(user.id)
            .onSuccess { mySlots = it }
            .onFailure { error = it.message }
        repository.getClassDirectory()
            .onSuccess { dirs ->
                classDirectory = dirs
                if (selectedClass == null && dirs.isNotEmpty()) {
                    selectedClass = dirs.first()
                }
            }
        repository.getTodaySubstitutions()
            .onSuccess { out ->
                coverageItems = out.substitutions
            }
        isLoading = false
    }

    LaunchedEffect(selectedClass?.id, classAttempt) {
        val cls = selectedClass ?: return@LaunchedEffect
        classResult = repository.getClassTimetable(cls.id)
    }

    Column(modifier = Modifier.fillMaxSize()) {
        FaflowTopBar(
            title = "Timetable",
            subtitle = "Schedule, class directory & coverage",
            unreadNotifications = unreadNotifications,
            onNotificationsClick = onNotificationsClick,
        )

        PrimaryTabRow(
            selectedTabIndex = selectedTab,
            containerColor = FaflowColors.SurfaceVariant,
            contentColor = FaflowColors.Primary,
        ) {
            tabs.forEachIndexed { index, title ->
                Tab(
                    selected = selectedTab == index,
                    onClick = { selectedTab = index },
                    text = {
                        Text(
                            text = title,
                            style = MaterialTheme.typography.labelLarge,
                            color = if (selectedTab == index) FaflowColors.Primary else FaflowColors.TextSecondary,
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
                items(4) { FaflowSkeletonCard(lines = 3) }
            }
        } else {
            when (selectedTab) {
                0 -> MyTimetableTab(
                    slots = mySlots,
                    selectedDayOrder = selectedDayOrder,
                    dayOrderMax = dayOrderMax,
                    onSelectDayOrder = { selectedDayOrder = it },
                )
                1 -> ClassWiseTimetableTab(
                    classes = classDirectory,
                    selectedClass = selectedClass,
                    onSelectClass = { selectedClass = it },
                    result = classResult,
                    onRetry = { classAttempt++ },
                    selectedDayOrder = selectedDayOrder,
                    dayOrderMax = dayOrderMax,
                    onSelectDayOrder = { selectedDayOrder = it },
                )
                2 -> CoverageTab(items = coverageItems, currentUserId = user.id)
            }
        }
    }
}

@Composable
private fun DayOrderFilterBar(
    selectedDayOrder: Int,
    dayOrderMax: Int,
    onSelectDayOrder: (Int) -> Unit,
) {
    LazyRow(
        contentPadding = PaddingValues(horizontal = FaflowSpacing.ScreenPadding, vertical = FaflowSpacing.Space8),
        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
    ) {
        items((1..dayOrderMax).toList()) { day ->
            FilterChip(
                selected = selectedDayOrder == day,
                onClick = { onSelectDayOrder(day) },
                label = { Text("Day $day") },
                colors = FilterChipDefaults.filterChipColors(
                    selectedContainerColor = FaflowColors.Primary,
                    selectedLabelColor = FaflowColors.OnPrimary,
                    containerColor = FaflowColors.Surface,
                    labelColor = FaflowColors.TextPrimary,
                ),
            )
        }
    }
}

@Composable
private fun MyTimetableTab(
    slots: List<TimetableSlotOut>,
    selectedDayOrder: Int,
    dayOrderMax: Int,
    onSelectDayOrder: (Int) -> Unit,
) {
    val daySlots = remember(slots, selectedDayOrder) {
        slots.filter { it.dayOrder == selectedDayOrder }.sortedBy { it.periodNumber }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        DayOrderFilterBar(selectedDayOrder, dayOrderMax, onSelectDayOrder)
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
        ) {
            if (daySlots.isEmpty()) {
                item {
                    FaflowEmptyState(
                        icon = Icons.Outlined.CalendarMonth,
                        title = "No periods on Day Order $selectedDayOrder",
                        description = "Select another Day Order above to inspect your teaching schedule.",
                    )
                }
            } else {
                items(daySlots, key = { it.id }) { slot ->
                    TimetableSlotCard(slot)
                }
            }
        }
    }
}

@Composable
private fun ClassWiseTimetableTab(
    classes: List<ClassDirectoryItem>,
    selectedClass: ClassDirectoryItem?,
    onSelectClass: (ClassDirectoryItem) -> Unit,
    result: Result<List<TimetableSlotOut>>?,
    onRetry: () -> Unit,
    selectedDayOrder: Int,
    dayOrderMax: Int,
    onSelectDayOrder: (Int) -> Unit,
) {
    val slots = result?.getOrNull().orEmpty()
    val daySlots = remember(slots, selectedDayOrder) {
        slots.filter { it.dayOrder == selectedDayOrder }.sortedBy { it.periodNumber }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        if (classes.isNotEmpty()) {
            LazyRow(
                contentPadding = PaddingValues(horizontal = FaflowSpacing.ScreenPadding, vertical = FaflowSpacing.Space8),
                horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8),
            ) {
                items(classes, key = { it.id }) { cls ->
                    FilterChip(
                        selected = selectedClass?.id == cls.id,
                        onClick = { onSelectClass(cls) },
                        label = { Text("${cls.name} ${cls.section}".trim()) },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = FaflowColors.TextPrimary,
                            selectedLabelColor = FaflowColors.OnPrimary,
                            containerColor = FaflowColors.Surface,
                        ),
                    )
                }
            }
        }
        DayOrderFilterBar(selectedDayOrder, dayOrderMax, onSelectDayOrder)
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(FaflowSpacing.ScreenPadding),
            verticalArrangement = Arrangement.spacedBy(FaflowSpacing.Space12),
        ) {
            if (selectedClass != null && result == null) {
                item { FaflowSkeletonCard(lines = 3) }
            } else if (result?.isFailure == true) {
                item {
                    Text("Timetable unavailable for ${selectedClass?.name.orEmpty()}.")
                    androidx.compose.material3.TextButton(onClick = onRetry) { Text("Retry") }
                }
            } else if (daySlots.isEmpty()) {
                item {
                    FaflowEmptyState(
                        icon = Icons.Outlined.Class,
                        title = "No periods for $selectedClass on Day $selectedDayOrder",
                        description = "Choose a different class or Day Order.",
                    )
                }
            } else {
                items(daySlots, key = { it.id }) { slot ->
                    TimetableSlotCard(slot, showTeacher = true)
                }
            }
        }
    }
}

@Composable
private fun CoverageTab(
    items: List<TodaySubstitutionItem>,
    currentUserId: Int,
) {
    var filter by remember { mutableStateOf("All") }
    val coveredCount = items.count { it.substituteTeacher != null }
    val openCount = items.count { it.substituteTeacher == null }
    val filteredItems = remember(items, filter, currentUserId) {
        when (filter) {
            "Open" -> items.filter { it.substituteTeacher == null }
            "Covered" -> items.filter { it.substituteTeacher != null }
            "Mine" -> items.filter {
                it.substituteTeacher?.id == currentUserId || it.originalTeacher?.id == currentUserId
            }
            else -> items
        }
    }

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
                Text(
                    text = "Today's coverage",
                    style = MaterialTheme.typography.titleLarge,
                    color = FaflowColors.TextPrimary,
                )
                Spacer(Modifier.height(FaflowSpacing.Space4))
                Text(
                    text = if (items.isEmpty()) {
                        "All classes are running with their regular faculty today."
                    } else {
                        "${items.size} periods need cover • $coveredCount covered • $openCount open"
                    },
                    style = MaterialTheme.typography.bodyMedium,
                    color = FaflowColors.TextPrimary,
                )
                if (items.isNotEmpty()) {
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space4),
                    ) {
                        items.forEachIndexed { idx, _ ->
                            Box(
                                modifier = Modifier
                                    .weight(1f)
                                    .height(6.dp)
                                    .clip(RoundedCornerShape(FaflowRadii.Chip))
                                    .background(
                                        if (idx < coveredCount) FaflowColors.Primary else FaflowColors.Surface,
                                    ),
                            )
                        }
                    }
                }
            }
        }

        item {
            LazyRow(horizontalArrangement = Arrangement.spacedBy(FaflowSpacing.Space8)) {
                items(listOf("All", "Open", "Covered", "Mine")) { option ->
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

        if (filteredItems.isEmpty()) {
            item {
                FaflowEmptyState(
                    icon = Icons.Outlined.SwapHoriz,
                    title = if (items.isEmpty()) "No substitutions today" else "No matching coverage",
                    description = if (items.isEmpty()) {
                        "All classes are running with their regular faculty today."
                    } else {
                        "No coverage slots match the \"$filter\" filter."
                    },
                    actionLabel = if (filter != "All") "Show all" else null,
                    onAction = if (filter != "All") { { filter = "All" } } else null,
                )
            }
        } else {
            items(filteredItems, key = { "${it.periodNumber}_${it.className}_${it.leaveId ?: 0}" }) { item ->
                FaflowCard {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        FaflowStatusBadge(
                            label = "Period ${item.periodNumber}",
                            icon = Icons.Outlined.SwapHoriz,
                            foregroundColor = FaflowColors.Today,
                            containerColor = FaflowColors.TodayContainer,
                        )
                        FaflowStatusBadge(
                            label = if (item.substituteTeacher != null) "Covered" else "Open",
                            icon = Icons.Outlined.SwapHoriz,
                            foregroundColor = if (item.substituteTeacher != null) FaflowColors.Covered else FaflowColors.Pending,
                            containerColor = if (item.substituteTeacher != null) FaflowColors.CoveredContainer else FaflowColors.PendingContainer,
                        )
                    }
                    Spacer(Modifier.height(FaflowSpacing.Space8))
                    Text(
                        text = item.className,
                        style = MaterialTheme.typography.titleMedium,
                    )
                    Text(
                        text = listOfNotNull(
                            item.substituteTeacher?.name?.let { "Covered by $it" },
                            item.originalTeacher?.name?.let { "For $it" },
                        ).joinToString(" • "),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }
        }
    }
}

@Composable
private fun TimetableSlotCard(
    slot: TimetableSlotOut,
    showTeacher: Boolean = false,
) {
    FaflowCard {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            FaflowStatusBadge(
                label = "Period ${slot.periodNumber}",
                icon = Icons.Outlined.CalendarMonth,
                foregroundColor = FaflowColors.Primary,
                containerColor = FaflowColors.TodayContainer,
            )
            if (!slot.roomNumber.isNullOrBlank()) {
                FaflowStatusBadge(
                    label = "Room ${slot.roomNumber}",
                    icon = Icons.Outlined.MeetingRoom,
                    foregroundColor = FaflowColors.TextSecondary,
                    containerColor = FaflowColors.SurfaceVariant,
                )
            }
        }
        Spacer(Modifier.height(FaflowSpacing.Space8))
        Text(
            text = slot.subjectName ?: slot.subjectCode ?: "Subject",
            style = MaterialTheme.typography.titleMedium,
        )
        Text(
            text = listOfNotNull(
                listOfNotNull(slot.className, slot.classSection).joinToString(" ").takeIf { it.isNotBlank() },
                if (showTeacher) slot.teacherName else null,
            ).joinToString(" • "),
            style = MaterialTheme.typography.bodyMedium,
        )
    }
}
