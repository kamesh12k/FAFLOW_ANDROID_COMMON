package com.faflow.teacher.data.remote

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement

@Serializable
data class UserOut(
    val id: Int,
    val name: String,
    val email: String? = null,
    val username: String? = null,
    val role: String = "teacher",
    @SerialName("admin_level") val adminLevel: String? = null,
    val department: String? = null,
    @SerialName("department_id") val departmentId: Int? = null,
    @SerialName("must_change_credentials") val mustChangeCredentials: Boolean = false,
    @SerialName("policy_version_accepted") val policyVersionAccepted: String? = null,
    @SerialName("policy_accepted_at") val policyAcceptedAt: String? = null,
    @SerialName("onboarding_completed") val onboardingCompleted: Boolean = false,
    @SerialName("is_active") val isActive: Boolean = true,
    @SerialName("created_at") val createdAt: String? = null,
)

@Serializable
data class UserLoginRequest(
    val identifier: String,
    val password: String,
)

@Serializable
data class RefreshTokenRequest(
    @SerialName("refresh_token") val refreshToken: String,
)

@Serializable
data class SwitchRoleRequest(
    @SerialName("target_role") val targetRole: String,
    @SerialName("department_id") val departmentId: Int? = null,
)

@Serializable
data class TokenResponse(
    @SerialName("access_token") val accessToken: String,
    @SerialName("refresh_token") val refreshToken: String? = null,
    @SerialName("token_type") val tokenType: String = "bearer",
    val user: UserOut,
    @SerialName("active_role") val activeRole: String? = null,
    val roles: List<String> = emptyList(),
    val permissions: List<String> = emptyList(),
    @SerialName("tenant_id") val tenantId: String? = null,
    @SerialName("department_id") val departmentId: JsonElement? = null,
    @SerialName("expires_in") val expiresIn: Int = 900,
)

@Serializable
data class AuthMeOut(
    val user: UserOut,
    @SerialName("active_role") val activeRole: String = "TEACHER",
    val roles: List<String> = emptyList(),
    val permissions: List<String> = emptyList(),
    @SerialName("tenant_id") val tenantId: String = "",
    @SerialName("department_id") val departmentId: JsonElement? = null,
)

@Serializable
data class FirstLoginSetupRequest(
    @SerialName("new_username") val newUsername: String? = null,
    @SerialName("new_email") val newEmail: String? = null,
    @SerialName("new_password") val newPassword: String,
    @SerialName("confirm_password") val confirmPassword: String,
)

@Serializable
data class PolicySection(
    val title: String = "",
    val content: String = "",
    val items: List<String> = emptyList(),
)

@Serializable
data class CurrentPolicyOut(
    val version: String = "1.0",
    val title: String = "Institutional Usage & Privacy Policy",
    val summary: String? = null,
    val sections: List<PolicySection> = emptyList(),
    val notices: List<String> = emptyList(),
    @SerialName("effective_date") val effectiveDate: String? = null,
)

@Serializable
data class PolicyAcceptRequest(
    val version: String,
)

@Serializable
data class PolicyAcceptResponse(
    val success: Boolean = true,
    @SerialName("version_accepted") val versionAccepted: String? = null,
    val user: UserOut? = null,
)

@Serializable
data class OnboardingStatusResponse(
    val success: Boolean = true,
    @SerialName("onboarding_completed") val onboardingCompleted: Boolean = true,
    val user: UserOut? = null,
)

// ── Student Attendance ───────────────────────────────────────────────────────

@Serializable
data class TeacherClassSlotOut(
    @SerialName("timetable_slot_id") val timetableSlotId: Int? = null,
    @SerialName("period_number") val periodNumber: Int,
    @SerialName("period_time") val periodTime: String = "",
    @SerialName("class_id") val classId: Int,
    @SerialName("class_name") val className: String,
    val section: String = "",
    @SerialName("subject_id") val subjectId: Int? = null,
    @SerialName("subject_name") val subjectName: String? = null,
    @SerialName("room_number") val roomNumber: String? = null,
    @SerialName("is_substitution") val isSubstitution: Boolean = false,
    @SerialName("scheduled_teacher_name") val scheduledTeacherName: String? = null,
    @SerialName("substitution_id") val substitutionId: Int? = null,
    @SerialName("session_id") val sessionId: Int? = null,
    @SerialName("session_status") val sessionStatus: String? = null,
    @SerialName("start_time") val startTime: String? = null,
    @SerialName("end_time") val endTime: String? = null,
    @SerialName("can_take_attendance") val canTakeAttendance: Boolean = true,
)

@Serializable
data class TeacherTodayAttendanceOut(
    val date: String,
    @SerialName("day_order") val dayOrder: Int? = null,
    @SerialName("is_blocked_date") val isBlockedDate: Boolean = false,
    @SerialName("block_reason") val blockReason: String? = null,
    @SerialName("current_period") val currentPeriod: Int? = null,
    @SerialName("scheduled_classes") val scheduledClasses: List<TeacherClassSlotOut> = emptyList(),
    val substitutions: List<TeacherClassSlotOut> = emptyList(),
)

@Serializable
data class StudentOut(
    val id: Int,
    @SerialName("roll_number") val rollNumber: String,
    @SerialName("roll_suffix") val rollSuffix: String,
    val name: String,
    @SerialName("class_id") val classId: Int,
    @SerialName("department_id") val departmentId: Int,
    @SerialName("is_active") val isActive: Boolean = true,
)

@Serializable
data class ClassRosterOut(
    @SerialName("class_id") val classId: Int,
    @SerialName("class_name") val className: String,
    val section: String = "",
    @SerialName("department_id") val departmentId: Int,
    @SerialName("department_name") val departmentName: String? = null,
    @SerialName("total_students") val totalStudents: Int = 0,
    val students: List<StudentOut> = emptyList(),
)

@Serializable
data class StudentAttendanceRecordOut(
    val id: Int,
    @SerialName("student_id") val studentId: Int,
    @SerialName("student_roll") val studentRoll: String,
    @SerialName("student_suffix") val studentSuffix: String,
    @SerialName("student_name") val studentName: String,
    val status: String,
    @SerialName("marked_at") val markedAt: String? = null,
)

@Serializable
data class AttendanceSessionOut(
    val id: Int,
    @SerialName("attendance_date") val attendanceDate: String,
    @SerialName("period_number") val periodNumber: Int,
    @SerialName("day_order") val dayOrder: Int? = null,
    @SerialName("class_id") val classId: Int,
    @SerialName("class_name") val className: String,
    val section: String = "",
    @SerialName("subject_id") val subjectId: Int? = null,
    @SerialName("subject_name") val subjectName: String? = null,
    @SerialName("scheduled_teacher_id") val scheduledTeacherId: Int? = null,
    @SerialName("scheduled_teacher_name") val scheduledTeacherName: String? = null,
    @SerialName("actual_teacher_id") val actualTeacherId: Int = 0,
    @SerialName("actual_teacher_name") val actualTeacherName: String = "",
    @SerialName("attendance_type") val attendanceType: String = "normal",
    val status: String = "open",
    @SerialName("submitted_at") val submittedAt: String? = null,
    @SerialName("correction_allowed") val correctionAllowed: Boolean = false,
    @SerialName("can_edit") val canEdit: Boolean = false,
    @SerialName("total_students") val totalStudents: Int = 0,
    @SerialName("present_count") val presentCount: Int = 0,
    @SerialName("absent_count") val absentCount: Int = 0,
    @SerialName("late_count") val lateCount: Int = 0,
    @SerialName("on_duty_count") val onDutyCount: Int = 0,
    @SerialName("leave_count") val leaveCount: Int = 0,
    @SerialName("medical_count") val medicalCount: Int = 0,
    val records: List<StudentAttendanceRecordOut> = emptyList(),
)

@Serializable
data class CreateAttendanceSessionRequest(
    @SerialName("class_id") val classId: Int,
    @SerialName("period_number") val periodNumber: Int,
    @SerialName("timetable_slot_id") val timetableSlotId: Int? = null,
    @SerialName("subject_id") val subjectId: Int? = null,
    @SerialName("attendance_date") val attendanceDate: String? = null,
    @SerialName("substitution_id") val substitutionId: Int? = null,
    @SerialName("attendance_type") val attendanceType: String? = null,
)

@Serializable
data class StudentStatusException(
    @SerialName("roll_suffix") val rollSuffix: String,
    val status: String,
)

@Serializable
data class SubmitAttendanceRequest(
    @SerialName("class_id") val classId: Int? = null,
    @SerialName("period_number") val periodNumber: Int? = null,
    @SerialName("attendance_date") val attendanceDate: String? = null,
    @SerialName("timetable_slot_id") val timetableSlotId: Int? = null,
    @SerialName("substitution_id") val substitutionId: Int? = null,
    @SerialName("absent_roll_suffixes") val absentRollSuffixes: List<String> = emptyList(),
    val exceptions: List<StudentStatusException>? = null,
    @SerialName("idempotency_key") val idempotencyKey: String? = null,
)

// ── Timetable & Academic Calendar ────────────────────────────────────────────

@Serializable
data class TimetableSlotOut(
    val id: Int,
    @SerialName("teacher_id") val teacherId: Int,
    @SerialName("subject_id") val subjectId: Int? = null,
    @SerialName("class_id") val classId: Int,
    @SerialName("room_id") val roomId: Int? = null,
    @SerialName("day_order") val dayOrder: Int,
    @SerialName("period_number") val periodNumber: Int,
    @SerialName("subject_name") val subjectName: String? = null,
    @SerialName("subject_code") val subjectCode: String? = null,
    @SerialName("class_name") val className: String? = null,
    @SerialName("class_section") val classSection: String? = null,
    @SerialName("room_number") val roomNumber: String? = null,
    @SerialName("teacher_name") val teacherName: String? = null,
)

@Serializable
data class ClassDirectoryItem(
    val id: Int,
    val name: String,
    val section: String = "",
    @SerialName("department_id") val departmentId: Int? = null,
    @SerialName("department_name") val departmentName: String? = null,
)

@Serializable
data class TeacherTodaySummary(
    val date: String,
    @SerialName("day_type") val dayType: String = "working",
    @SerialName("day_order") val dayOrder: Int? = null,
    @SerialName("blocks_operations") val blocksOperations: Boolean = false,
    @SerialName("is_on_leave_today") val isOnLeaveToday: Boolean = false,
    @SerialName("periods_today") val periodsToday: Int = 0,
)

@Serializable
data class SubstitutionTeacherRef(
    val id: Int? = null,
    val name: String = "",
    val department: String? = null,
)

@Serializable
data class TodaySubstitutionItem(
    @SerialName("leave_id") val leaveId: Int? = null,
    @SerialName("period_number") val periodNumber: Int,
    @SerialName("class_name") val className: String = "",
    @SerialName("original_teacher") val originalTeacher: SubstitutionTeacherRef? = null,
    @SerialName("substitute_teacher") val substituteTeacher: SubstitutionTeacherRef? = null,
    @SerialName("assignment_type") val assignmentType: String? = null,
    @SerialName("is_locked") val isLocked: Boolean = false,
    val reason: String? = null,
    @SerialName("is_emergency") val isEmergency: Boolean = false,
    @SerialName("is_expired") val isExpired: Boolean = false,
)

@Serializable
data class TodaySubstitutionsOut(
    val date: String = "",
    @SerialName("day_order") val dayOrder: String? = null,
    @SerialName("day_type") val dayType: String? = null,
    val substitutions: List<TodaySubstitutionItem> = emptyList(),
)

// ── Leaves & Balances ────────────────────────────────────────────────────────

@Serializable
data class LeavePolicyOut(
    val id: Int,
    val code: String,
    val name: String,
    val description: String? = null,
    @SerialName("requires_document") val requiresDocument: Boolean = false,
)

@Serializable
data class LeaveBalanceOut(
    @SerialName("policy_id") val policyId: Int,
    val code: String = "",
    @SerialName("policy_code") val policyCode: String = "",
    val name: String = "",
    @SerialName("policy_name") val policyName: String = "",
    val entitlement: Double = 0.0,
    val consumed: Double = 0.0,
    val pending: Double = 0.0,
    val remaining: Double = 0.0,
)

@Serializable
data class AlterAssignmentOut(
    val id: Int,
    @SerialName("leave_request_id") val leaveRequestId: Int,
    @SerialName("substitute_teacher_id") val substituteTeacherId: Int,
    @SerialName("assigned_at") val assignedAt: String,
    @SerialName("assignment_type") val assignmentType: String,
    @SerialName("compatibility_score") val compatibilityScore: Double? = null,
    @SerialName("is_locked") val isLocked: Boolean = false,
    val substitute: UserOut? = null,
)

@Serializable
data class LeaveOut(
    val id: Int,
    @SerialName("teacher_id") val teacherId: Int,
    @SerialName("leave_policy_id") val leavePolicyId: Int? = null,
    val date: String,
    @SerialName("day_order") val dayOrder: Int = 0,
    @SerialName("period_number") val periodNumber: Int,
    val reason: String,
    val status: String,
    @SerialName("created_at") val createdAt: String,
    @SerialName("is_emergency") val isEmergency: Boolean = false,
    @SerialName("proposed_substitute_id") val proposedSubstituteId: Int? = null,
    @SerialName("proposed_substitute") val proposedSubstitute: UserOut? = null,
    @SerialName("leave_policy_code") val leavePolicyCode: String? = null,
    @SerialName("leave_policy_name") val leavePolicyName: String? = null,
    @SerialName("is_expired") val isExpired: Boolean = false,
    val teacher: UserOut? = null,
    @SerialName("alter_assignment") val alterAssignment: AlterAssignmentOut? = null,
)

@Serializable
data class LeaveBatchCreateRequest(
    val date: String,
    @SerialName("whole_day") val wholeDay: Boolean = false,
    @SerialName("period_numbers") val periodNumbers: List<Int>? = null,
    val reason: String,
    @SerialName("leave_policy_id") val leavePolicyId: Int? = null,
    @SerialName("leave_type") val leaveType: String? = null,
    @SerialName("proposed_substitute_id") val proposedSubstituteId: Int? = null,
    @SerialName("policy_warning_acknowledged") val policyWarningAcknowledged: Boolean = false,
)

@Serializable
data class RecommendationOut(
    val rank: Int = 1,
    val teacher: UserOut,
    val score: Int = 0,
    val tier: String = "GOOD",
    val eligible: Boolean = true,
    val reasons: List<String> = emptyList(),
    @SerialName("today_workload") val todayWorkload: Int = 0,
    @SerialName("week_workload") val weekWorkload: Int = 0,
    @SerialName("today_periods") val todayPeriods: List<Int> = emptyList(),
    @SerialName("department_name") val departmentName: String? = null,
)

@Serializable
data class IncomingSubstitutionOut(
    @SerialName("assignment_id") val assignmentId: Int,
    @SerialName("leave_request_id") val leaveRequestId: Int,
    val date: String,
    @SerialName("day_order") val dayOrder: Int,
    @SerialName("period_number") val periodNumber: Int,
    @SerialName("class_name") val className: String? = null,
    @SerialName("subject_name") val subjectName: String? = null,
    val reason: String,
    @SerialName("original_teacher") val originalTeacher: UserOut,
    @SerialName("is_locked") val isLocked: Boolean = false,
    @SerialName("is_expired") val isExpired: Boolean = false,
    @SerialName("response_status") val responseStatus: String = "pending",
    @SerialName("assigned_at") val assignedAt: String = "",
)

@Serializable
data class InchargeClassOut(
    val id: Int,
    val name: String,
    val section: String,
    @SerialName("department_id") val departmentId: Int,
    val semester: Int,
    @SerialName("default_room_number") val defaultRoomNumber: String? = null,
    @SerialName("incharge_teacher_id") val inchargeTeacherId: Int? = null,
    @SerialName("incharge_teacher_name") val inchargeTeacherName: String? = null,
)

@Serializable
data class ClassPeriodSlotInfo(
    @SerialName("period_number") val periodNumber: Int,
    @SerialName("period_time") val periodTime: String = "",
    @SerialName("subject_name") val subjectName: String? = null,
    @SerialName("scheduled_teacher") val scheduledTeacher: String? = null,
    @SerialName("actual_teacher") val actualTeacher: String? = null,
    val status: String = "pending",
)

@Serializable
data class ClassStudentMatrixRowOut(
    @SerialName("student_id") val studentId: Int,
    @SerialName("roll_number") val rollNumber: String,
    @SerialName("roll_suffix") val rollSuffix: String,
    val name: String,
    @SerialName("period_marks") val periodMarks: Map<String, String> = emptyMap(),
    @SerialName("day_attended") val dayAttended: Int = 0,
    @SerialName("day_eligible") val dayEligible: Int = 0,
    @SerialName("day_percentage") val dayPercentage: Double = 0.0,
    @SerialName("cumulative_percentage") val cumulativePercentage: Double = 0.0,
    @SerialName("is_shortage") val isShortage: Boolean = false,
)

@Serializable
data class ClassPeriodMatrixOut(
    @SerialName("class_id") val classId: Int,
    @SerialName("class_name") val className: String,
    val section: String,
    @SerialName("department_id") val departmentId: Int,
    @SerialName("department_name") val departmentName: String = "",
    val date: String,
    @SerialName("day_order") val dayOrder: Int? = null,
    @SerialName("total_students") val totalStudents: Int = 0,
    @SerialName("scheduled_periods") val scheduledPeriods: List<ClassPeriodSlotInfo> = emptyList(),
    val students: List<ClassStudentMatrixRowOut> = emptyList(),
)

// ── Credits, Duties, Announcements, Notifications, Preferences ───────────────

@Serializable
data class CreditBalanceOut(
    @SerialName("teacher_id") val teacherId: Int,
    val balance: Int = 0,
)

@Serializable
data class CreditTransactionOut(
    val id: Int,
    @SerialName("teacher_id") val teacherId: Int,
    val change: Int,
    val reason: String,
    val category: String? = "other",
    @SerialName("related_leave_id") val relatedLeaveId: Int? = null,
    @SerialName("created_at") val createdAt: String,
)

@Serializable
data class CampusDutyOut(
    val id: Int,
    @SerialName("duty_type") val dutyType: String = "discipline",
    val title: String = "Campus Duty",
    @SerialName("duty_date") val dutyDate: String = "",
    @SerialName("start_time") val startTime: String = "",
    @SerialName("end_time") val endTime: String = "",
    @SerialName("area_name") val areaName: String? = null,
    @SerialName("block_name") val blockName: String? = null,
    @SerialName("room_number") val roomNumber: String? = null,
    @SerialName("day_order") val dayOrder: Int? = null,
    val status: String = "assigned",
)

@Serializable
data class AttachmentOut(
    val id: Int,
    @SerialName("announcement_id") val announcementId: Int,
    @SerialName("file_name") val fileName: String,
    @SerialName("file_type") val fileType: String = "application/octet-stream",
    @SerialName("file_size") val fileSize: Long = 0L,
    @SerialName("storage_key") val storageKey: String = "",
    @SerialName("download_url") val downloadUrl: String? = null,
)

@Serializable
data class AnnouncementListOut(
    val id: Int,
    val title: String,
    @SerialName("body_snippet") val bodySnippet: String = "",
    val type: String = "general",
    val priority: String = "general",
    val status: String = "published",
    @SerialName("target_summary") val targetSummary: String = "",
    @SerialName("is_pinned") val isPinned: Boolean = false,
    @SerialName("author_name") val authorName: String = "",
    @SerialName("author_role") val authorRole: String = "",
    @SerialName("department_name") val departmentName: String? = null,
    @SerialName("created_at") val createdAt: String = "",
    @SerialName("published_at") val publishedAt: String? = null,
    @SerialName("is_read") val isRead: Boolean = false,
    @SerialName("is_acknowledged") val isAcknowledged: Boolean = false,
    @SerialName("requires_acknowledgement") val requiresAcknowledgement: Boolean = false,
    @SerialName("attachment_count") val attachmentCount: Int = 0,
    val attachments: List<AttachmentOut> = emptyList(),
    @SerialName("reply_count") val replyCount: Int = 0,
)

@Serializable
data class AnnouncementDetailOut(
    val id: Int,
    val title: String,
    val body: String = "",
    val type: String = "general",
    val priority: String = "general",
    val status: String = "published",
    @SerialName("target_summary") val targetSummary: String = "",
    @SerialName("is_pinned") val isPinned: Boolean = false,
    @SerialName("author_name") val authorName: String = "",
    @SerialName("author_role") val authorRole: String = "",
    @SerialName("department_name") val departmentName: String? = null,
    @SerialName("created_at") val createdAt: String = "",
    @SerialName("published_at") val publishedAt: String? = null,
    @SerialName("expires_at") val expiresAt: String? = null,
    val version: Int = 1,
    @SerialName("revision_notes") val revisionNotes: String? = null,
    @SerialName("is_read") val isRead: Boolean = false,
    @SerialName("is_acknowledged") val isAcknowledged: Boolean = false,
    @SerialName("acknowledged_at") val acknowledgedAt: String? = null,
    @SerialName("requires_acknowledgement") val requiresAcknowledgement: Boolean = false,
    @SerialName("allow_replies") val allowReplies: Boolean = true,
    @SerialName("allow_download") val allowDownload: Boolean = true,
    @SerialName("can_reply") val canReply: Boolean = true,
    @SerialName("can_acknowledge") val canAcknowledge: Boolean = true,
    val attachments: List<AttachmentOut> = emptyList(),
)

@Serializable
data class AnnouncementMessageOut(
    val id: Int,
    @SerialName("announcement_id") val announcementId: Int,
    @SerialName("author_name") val authorName: String = "",
    @SerialName("author_role") val authorRole: String = "",
    val content: String = "",
    @SerialName("is_pinned") val isPinned: Boolean = false,
    @SerialName("created_at") val createdAt: String = "",
)

@Serializable
data class MessageCreateIn(
    val content: String,
)

@Serializable
data class NotificationOut(
    val id: Int,
    val title: String,
    val body: String,
    @SerialName("event_type") val eventType: String = "general",
    @SerialName("related_leave_id") val relatedLeaveId: Int? = null,
    @SerialName("is_read") val isRead: Boolean = false,
    @SerialName("created_at") val createdAt: String,
)

@Serializable
data class UnreadCountOut(
    val count: Int = 0,
)

@Serializable
data class SubstitutionPreferenceOut(
    @SerialName("teacher_id") val teacherId: Int,
    @SerialName("accept_auto_assignments") val acceptAutoAssignments: Boolean = true,
    @SerialName("allow_emergency_assignments") val allowEmergencyAssignments: Boolean = true,
    @SerialName("max_weekly_substitutions") val maxWeeklySubstitutions: Int? = null,
    @SerialName("prefer_morning_classes") val preferMorningClasses: Boolean = false,
    @SerialName("prefer_same_department") val preferSameDepartment: Boolean = true,
    @SerialName("only_my_classes") val onlyMyClasses: Boolean = false,
)

@Serializable
data class SubstitutionPreferenceUpdate(
    @SerialName("accept_auto_assignments") val acceptAutoAssignments: Boolean? = null,
    @SerialName("allow_emergency_assignments") val allowEmergencyAssignments: Boolean? = null,
    @SerialName("max_weekly_substitutions") val maxWeeklySubstitutions: Int? = null,
    @SerialName("prefer_morning_classes") val preferMorningClasses: Boolean? = null,
    @SerialName("prefer_same_department") val preferSameDepartment: Boolean? = null,
    @SerialName("only_my_classes") val onlyMyClasses: Boolean? = null,
)

@Serializable
data class HealthOut(
    val status: String = "ok",
    val service: String = "FAFLOW API",
    val database: String = "connected",
    @SerialName("db_latency_ms") val dbLatencyMs: Double = 0.0,
    @SerialName("uptime_seconds") val uptimeSeconds: Long = 0L,
    val version: String = "",
)

@Serializable
data class PublicSettingsOut(
    @SerialName("app_name") val appName: String = "FAFLOW",
    @SerialName("periods_per_day") val periodsPerDay: Int = 5,
    @SerialName("day_order_max") val dayOrderMax: Int = 6,
)
