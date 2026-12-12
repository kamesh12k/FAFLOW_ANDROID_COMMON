package com.faflow.teacher

import androidx.navigation3.runtime.NavKey
import com.faflow.teacher.data.remote.TeacherClassSlotOut
import kotlinx.serialization.Serializable

enum class RootTab(val label: String) {
    HOME("Home"),
    ATTENDANCE("Attendance"),
    TIMETABLE("Timetable"),
    LEAVES("Leaves"),
    MORE("More"),
}

@Serializable
data object RootShellKey : NavKey

@Serializable
data class AttendanceRosterKey(val slot: TeacherClassSlotOut) : NavKey

@Serializable
data class ClassInchargeKey(val classId: Int, val className: String, val section: String) : NavKey

@Serializable
data object ApplyLeaveKey : NavKey

@Serializable
data object SubstitutionsKey : NavKey

@Serializable
data object NotificationsKey : NavKey

@Serializable
data object CreditsKey : NavKey

@Serializable
data object MyDutiesKey : NavKey

@Serializable
data object AnnouncementsKey : NavKey

@Serializable
data class AnnouncementDetailKey(val announcementId: Int) : NavKey

@Serializable
data object PreferencesKey : NavKey

@Serializable
data object ProfileKey : NavKey

@Serializable
data object DeveloperOptionsKey : NavKey
