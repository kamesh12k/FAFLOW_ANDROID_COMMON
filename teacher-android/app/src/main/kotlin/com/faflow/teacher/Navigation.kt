package com.faflow.teacher

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.core.content.ContextCompat
import com.faflow.teacher.notifications.NotificationDeepLink
import com.faflow.teacher.notifications.NotificationHelper
import kotlinx.coroutines.delay
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.FactCheck
import androidx.compose.material.icons.outlined.BeachAccess
import androidx.compose.material.icons.outlined.CalendarMonth
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Menu
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation3.runtime.entryProvider
import androidx.navigation3.runtime.rememberNavBackStack
import androidx.navigation3.ui.NavDisplay
import com.faflow.teacher.data.remote.UserOut
import com.faflow.teacher.BuildConfig
import com.faflow.teacher.data.repository.SessionState
import com.faflow.teacher.ui.attendance.AttendanceRosterScreen
import com.faflow.teacher.ui.attendance.AttendanceSessionsScreen
import com.faflow.teacher.ui.attendance.ClassInchargeAttendanceScreen
import com.faflow.teacher.ui.auth.AuthViewModel
import com.faflow.teacher.ui.auth.FirstLoginSetupScreen
import com.faflow.teacher.ui.auth.LoginScreen
import com.faflow.teacher.ui.auth.PolicyConsentScreen
import com.faflow.teacher.ui.components.FaflowSnackbarHost
import com.faflow.teacher.ui.home.HomeScreen
import com.faflow.teacher.ui.leaves.ApplyLeaveScreen
import com.faflow.teacher.ui.leaves.LeaveHistoryScreen
import com.faflow.teacher.ui.more.AnnouncementDetailScreen
import com.faflow.teacher.ui.more.AnnouncementsScreen
import com.faflow.teacher.ui.more.CreditsScreen
import com.faflow.teacher.ui.more.DeveloperOptionsScreen
import com.faflow.teacher.ui.more.MoreScreen
import com.faflow.teacher.ui.more.MyDutiesScreen
import com.faflow.teacher.ui.more.NotificationsScreen
import com.faflow.teacher.ui.more.PreferencesScreen
import com.faflow.teacher.ui.more.ProfileScreen
import com.faflow.teacher.ui.substitutions.SubstitutionsScreen
import com.faflow.teacher.ui.theme.FaflowColors
import com.faflow.teacher.ui.timetable.TimetableScreen
import kotlinx.coroutines.launch

@Composable
fun FaflowRootApp(
    container: AppContainer,
    pendingDeepLink: NotificationDeepLink? = null,
    onConsumeDeepLink: () -> Unit = {},
) {
    val authViewModel: AuthViewModel = viewModel(
        factory = AuthViewModel.Factory(container.authRepository),
    )
    val sessionState by authViewModel.sessionState.collectAsState()
    val uiState by authViewModel.uiState.collectAsState()
    val expiredCounter by authViewModel.sessionExpiredEvents.collectAsState()

    LaunchedEffect(expiredCounter) {
        if (expiredCounter > 0) {
            container.authRepository.forceLocalLogout()
        }
    }

    when (val state = sessionState) {
        SessionState.Loading -> {
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                CircularProgressIndicator(color = FaflowColors.Primary)
            }
        }
        SessionState.Unauthenticated -> {
            LoginScreen(
                uiState = uiState,
                onLogin = authViewModel::login,
                onUpdateServerUrl = authViewModel::updateServerUrl,
                onClearError = authViewModel::clearError,
                showEndpointSettings = BuildConfig.DEBUG,
            )
        }
        is SessionState.NeedsFirstLoginSetup -> {
            FirstLoginSetupScreen(
                user = state.user,
                uiState = uiState,
                onSubmit = authViewModel::completeFirstLoginSetup,
                onLogout = authViewModel::logout,
                onClearError = authViewModel::clearError,
            )
        }
        is SessionState.NeedsPolicyConsent -> {
            PolicyConsentScreen(
                user = state.user,
                policy = state.policy,
                uiState = uiState,
                onAccept = authViewModel::acceptPolicy,
            )
        }
        is SessionState.Authenticated -> {
            TeacherAuthenticatedFlow(
                container = container,
                user = state.user,
                activeRole = state.activeRole,
                availableRoles = state.availableRoles,
                pendingDeepLink = pendingDeepLink,
                onConsumeDeepLink = onConsumeDeepLink,
                onSwitchRole = { targetRole, onDone ->
                    authViewModel.switchRole(targetRole, onDone)
                },
                onLogout = authViewModel::logout,
            )
        }
    }
}

@Composable
private fun TeacherAuthenticatedFlow(
    container: AppContainer,
    user: UserOut,
    activeRole: String,
    availableRoles: List<String>,
    pendingDeepLink: NotificationDeepLink?,
    onConsumeDeepLink: () -> Unit,
    onSwitchRole: (String, (Result<Unit>) -> Unit) -> Unit,
    onLogout: () -> Unit,
) {
    val context = LocalContext.current
    val repo = container.teacherRepository
    val tokenStore = container.tokenStore
    val scope = rememberCoroutineScope()
    val snackbarHostState = remember { SnackbarHostState() }
    val backStack = rememberNavBackStack(RootShellKey)
    var currentTab by rememberSaveable { mutableStateOf(RootTab.HOME) }
    var unreadCount by remember { mutableIntStateOf(0) }

    val permissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
        onResult = {},
    )

    LaunchedEffect(Unit) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val granted = ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.POST_NOTIFICATIONS,
            ) == PackageManager.PERMISSION_GRANTED
            if (!granted) {
                permissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
    }

    fun refreshUnread() {
        scope.launch {
            repo.getUnreadNotificationCount().onSuccess { unreadCount = it.count }
        }
    }

    fun showMessage(msg: String) {
        scope.launch { snackbarHostState.showSnackbar(msg) }
    }

    suspend fun navigateForNotification(
        notificationId: Int,
        eventType: String,
        title: String,
    ) {
        if (notificationId > 0) {
            repo.markNotificationRead(notificationId)
            refreshUnread()
        }
        val ev = eventType.lowercase()
        val ttl = title.lowercase()
        when {
            ev.contains("announcement") || ttl.contains("announcement") || ttl.contains("circular") -> {
                val list = repo.getAnnouncements().getOrNull().orEmpty()
                val matched = list.firstOrNull { ann ->
                    title.contains(ann.title, ignoreCase = true) || ann.title.contains(title, ignoreCase = true)
                } ?: list.firstOrNull { !it.isRead } ?: list.firstOrNull()
                if (matched != null) {
                    backStack.add(AnnouncementDetailKey(matched.id))
                } else {
                    backStack.add(AnnouncementsKey)
                }
            }
            ev.contains("substitut") || ttl.contains("substitut") -> backStack.add(SubstitutionsKey)
            ev.contains("leave") || ttl.contains("leave") -> {
                while (backStack.size > 1) backStack.removeLastOrNull()
                currentTab = RootTab.LEAVES
            }
            ev.contains("timetable") || ttl.contains("timetable") -> {
                while (backStack.size > 1) backStack.removeLastOrNull()
                currentTab = RootTab.TIMETABLE
            }
            ev.contains("duty") || ttl.contains("duty") -> backStack.add(MyDutiesKey)
            ev.contains("credit") || ttl.contains("credit") -> backStack.add(CreditsKey)
            ev.contains("attendance") || ttl.contains("attendance") -> {
                while (backStack.size > 1) backStack.removeLastOrNull()
                currentTab = RootTab.ATTENDANCE
            }
            else -> backStack.add(NotificationsKey)
        }
    }

    LaunchedEffect(pendingDeepLink) {
        val link = pendingDeepLink ?: return@LaunchedEffect
        onConsumeDeepLink()
        navigateForNotification(link.notificationId, link.eventType, link.title)
    }

    // Poll unread notifications every 20s and raise Android system notifications for new arrivals
    LaunchedEffect(user.id) {
        while (true) {
            repo.getNotifications(unreadOnly = true).onSuccess { unread ->
                unreadCount = unread.size
                val lastNotified = tokenStore.getLastNotifiedId()
                val fresh = unread.filter { it.id > lastNotified }.sortedBy { it.id }
                if (fresh.isNotEmpty()) {
                    fresh.forEach { note ->
                        NotificationHelper.showSystemNotification(context, note)
                    }
                    tokenStore.setLastNotifiedId(fresh.maxOf { it.id })
                }
            }
            delay(20_000L)
        }
    }

    Scaffold(
        containerColor = FaflowColors.Background,
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        snackbarHost = { FaflowSnackbarHost(hostState = snackbarHostState) },
    ) { outerPadding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(outerPadding),
        ) {
            NavDisplay(
                backStack = backStack,
                onBack = { backStack.removeLastOrNull() },
                entryProvider = entryProvider {
                    entry<RootShellKey> {
                        Scaffold(
                            containerColor = FaflowColors.Background,
                            bottomBar = {
                                Surface(
                                    color = FaflowColors.SurfaceVariant,
                                    border = BorderStroke(1.dp, FaflowColors.OutlineVariant),
                                ) {
                                    NavigationBar(containerColor = FaflowColors.SurfaceVariant, tonalElevation = 0.dp) {
                                        RootTab.entries.forEach { tab ->
                                            val icon = when (tab) {
                                                RootTab.HOME -> Icons.Outlined.Home
                                                RootTab.ATTENDANCE -> Icons.AutoMirrored.Outlined.FactCheck
                                                RootTab.TIMETABLE -> Icons.Outlined.CalendarMonth
                                                RootTab.LEAVES -> Icons.Outlined.BeachAccess
                                                RootTab.MORE -> Icons.Outlined.Menu
                                            }
                                            NavigationBarItem(
                                                selected = currentTab == tab,
                                                onClick = { currentTab = tab },
                                                icon = { Icon(icon, contentDescription = tab.label) },
                                                label = {
                                                    Text(
                                                        text = tab.label,
                                                        maxLines = 1,
                                                        softWrap = false,
                                                        overflow = TextOverflow.Ellipsis,
                                                    )
                                                },
                                                alwaysShowLabel = true,
                                                colors = NavigationBarItemDefaults.colors(
                                                    selectedIconColor = FaflowColors.OnPrimaryContainer,
                                                    selectedTextColor = FaflowColors.TextPrimary,
                                                    indicatorColor = FaflowColors.PrimaryContainer,
                                                    unselectedIconColor = FaflowColors.TextSecondary,
                                                    unselectedTextColor = FaflowColors.TextSecondary,
                                                ),
                                            )
                                        }
                                    }
                                }
                            },
                        ) { innerPadding ->
                            Box(
                                modifier = Modifier
                                    .fillMaxSize()
                                    .padding(innerPadding),
                            ) {
                                when (currentTab) {
                                    RootTab.HOME -> HomeScreen(
                                        user = user,
                                        activeRole = activeRole,
                                        unreadNotifications = unreadCount,
                                        repository = repo,
                                        onNotificationsClick = { backStack.add(NotificationsKey) },
                                        onMarkAttendance = { slot -> backStack.add(AttendanceRosterKey(slot)) },
                                        onOpenAttendance = { currentTab = RootTab.ATTENDANCE },
                                        onOpenLeaves = { currentTab = RootTab.LEAVES },
                                        onOpenSubstitutions = { backStack.add(SubstitutionsKey) },
                                        onOpenCredits = { backStack.add(CreditsKey) },
                                        onOpenAnnouncements = { backStack.add(AnnouncementsKey) },
                                        onOpenDuties = { backStack.add(MyDutiesKey) },
                                        onOpenInchargeClass = { cls ->
                                            backStack.add(ClassInchargeKey(cls.id, cls.name, cls.section))
                                        },
                                    )
                                    RootTab.ATTENDANCE -> AttendanceSessionsScreen(
                                        repository = repo,
                                        unreadNotifications = unreadCount,
                                        onNotificationsClick = { backStack.add(NotificationsKey) },
                                        onOpenRoster = { slot -> backStack.add(AttendanceRosterKey(slot)) },
                                    )
                                    RootTab.TIMETABLE -> TimetableScreen(
                                        user = user,
                                        repository = repo,
                                        unreadNotifications = unreadCount,
                                        onNotificationsClick = { backStack.add(NotificationsKey) },
                                    )
                                    RootTab.LEAVES -> LeaveHistoryScreen(
                                        repository = repo,
                                        unreadNotifications = unreadCount,
                                        onNotificationsClick = { backStack.add(NotificationsKey) },
                                        onApplyLeave = { backStack.add(ApplyLeaveKey) },
                                    )
                                    RootTab.MORE -> MoreScreen(
                                        user = user,
                                        activeRole = activeRole,
                                        availableRoles = availableRoles,
                                        unreadNotifications = unreadCount,
                                        onNotificationsClick = { backStack.add(NotificationsKey) },
                                        onOpenSubstitutions = { backStack.add(SubstitutionsKey) },
                                        onOpenCredits = { backStack.add(CreditsKey) },
                                        onOpenDuties = { backStack.add(MyDutiesKey) },
                                        onOpenAnnouncements = { backStack.add(AnnouncementsKey) },
                                        onOpenPreferences = { backStack.add(PreferencesKey) },
                                        onOpenProfile = { backStack.add(ProfileKey) },
                                        onOpenDeveloperOptions = { backStack.add(DeveloperOptionsKey) },
                                        showDeveloperOptions = BuildConfig.DEBUG,
                                        onSwitchRole = { targetRole ->
                                            onSwitchRole(targetRole) { res ->
                                                res.onSuccess { showMessage("Switched to $targetRole") }
                                                    .onFailure { showMessage(it.message ?: "Role switch failed") }
                                            }
                                        },
                                        onLogout = onLogout,
                                    )
                                }
                            }
                        }
                    }

                    entry<AttendanceRosterKey> { key ->
                        AttendanceRosterScreen(
                            slot = key.slot,
                            repository = repo,
                            onBack = { backStack.removeLastOrNull() },
                            onSubmitted = { message ->
                                backStack.removeLastOrNull()
                                currentTab = RootTab.ATTENDANCE
                                showMessage(message)
                            },
                        )
                    }

                    entry<ClassInchargeKey> { key ->
                        ClassInchargeAttendanceScreen(
                            classId = key.classId,
                            className = key.className,
                            section = key.section,
                            repository = repo,
                            onBack = { backStack.removeLastOrNull() },
                        )
                    }

                    entry<ApplyLeaveKey> {
                        ApplyLeaveScreen(
                            repository = repo,
                            onBack = { backStack.removeLastOrNull() },
                            onSubmitted = { message ->
                                backStack.removeLastOrNull()
                                currentTab = RootTab.LEAVES
                                showMessage(message)
                            },
                        )
                    }

                    entry<SubstitutionsKey> {
                        SubstitutionsScreen(
                            repository = repo,
                            onBack = { backStack.removeLastOrNull() },
                            onMessage = { showMessage(it) },
                        )
                    }

                    entry<NotificationsKey> {
                        NotificationsScreen(
                            repository = repo,
                            onBack = { backStack.removeLastOrNull() },
                            onUnreadChanged = { refreshUnread() },
                            onNotificationClick = { note ->
                                scope.launch {
                                    navigateForNotification(note.id, note.eventType, note.title)
                                }
                            },
                        )
                    }

                    entry<CreditsKey> {
                        CreditsScreen(
                            user = user,
                            repository = repo,
                            onBack = { backStack.removeLastOrNull() },
                        )
                    }

                    entry<MyDutiesKey> {
                        MyDutiesScreen(
                            repository = repo,
                            onBack = { backStack.removeLastOrNull() },
                        )
                    }

                    entry<AnnouncementsKey> {
                        AnnouncementsScreen(
                            repository = repo,
                            onBack = { backStack.removeLastOrNull() },
                            onOpenDetail = { id -> backStack.add(AnnouncementDetailKey(id)) },
                        )
                    }

                    entry<AnnouncementDetailKey> { key ->
                        AnnouncementDetailScreen(
                            announcementId = key.announcementId,
                            repository = repo,
                            onBack = { backStack.removeLastOrNull() },
                        )
                    }

                    entry<PreferencesKey> {
                        PreferencesScreen(
                            repository = repo,
                            onBack = { backStack.removeLastOrNull() },
                            onSaved = { message ->
                                backStack.removeLastOrNull()
                                showMessage(message)
                            },
                        )
                    }

                    entry<ProfileKey> {
                        ProfileScreen(
                            user = user,
                            activeRole = activeRole,
                            onBack = { backStack.removeLastOrNull() },
                            onLogout = onLogout,
                        )
                    }

                    entry<DeveloperOptionsKey> {
                        DeveloperOptionsScreen(
                            container = container,
                            user = user,
                            activeRole = activeRole,
                            onBack = { backStack.removeLastOrNull() },
                            onForceLogout = {
                                container.authRepository.forceLocalLogout()
                            },
                            onMessage = { showMessage(it) },
                        )
                    }
                },
            )
        }
    }
}
