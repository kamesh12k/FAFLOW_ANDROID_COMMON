package com.faflow.teacher.data.repository

import com.faflow.teacher.data.remote.*
import java.util.UUID

class TeacherRepository(private val api: FaflowApiService) {

    private suspend inline fun <T> safeCall(crossinline block: suspend () -> T): Result<T> {
        return runCatching { block() }.recoverCatching { t ->
            throw IllegalStateException(ApiErrorParser.messageFor(t), t)
        }
    }

    suspend fun getMyTodaySummary(date: String? = null) = safeCall { api.getMyTodaySummary(date) }
    suspend fun getTodayAttendance(date: String? = null) = safeCall { api.getTodayAttendance(date) }
    suspend fun getClassRoster(classId: Int) = safeCall { api.getClassRoster(classId) }
    suspend fun getAttendanceSession(sessionId: Int) = safeCall { api.getAttendanceSession(sessionId) }
    suspend fun createAttendanceSession(
        classId: Int,
        periodNumber: Int,
        timetableSlotId: Int? = null,
        subjectId: Int? = null,
        attendanceDate: String? = null,
        substitutionId: Int? = null,
        attendanceType: String? = null,
    ) = safeCall {
        api.createAttendanceSession(
            CreateAttendanceSessionRequest(
                classId = classId,
                periodNumber = periodNumber,
                timetableSlotId = timetableSlotId,
                subjectId = subjectId,
                attendanceDate = attendanceDate,
                substitutionId = substitutionId,
                attendanceType = attendanceType,
            )
        )
    }

    suspend fun submitAttendance(
        sessionId: Int,
        classId: Int,
        periodNumber: Int,
        absentRollSuffixes: List<String>,
        exceptions: List<StudentStatusException>,
        timetableSlotId: Int? = null,
        substitutionId: Int? = null,
    ) = safeCall {
        api.submitAttendance(
            sessionId = sessionId,
            request = SubmitAttendanceRequest(
                classId = classId,
                periodNumber = periodNumber,
                timetableSlotId = timetableSlotId,
                substitutionId = substitutionId,
                absentRollSuffixes = absentRollSuffixes,
                exceptions = exceptions.ifEmpty { null },
                idempotencyKey = UUID.randomUUID().toString(),
            ),
        )
    }

    suspend fun getTeacherTimetable(teacherId: Int) = safeCall { api.getTeacherTimetable(teacherId) }
    suspend fun getClassTimetable(classId: Int) = safeCall { api.getClassTimetable(classId) }
    suspend fun getClassDirectory() = safeCall { api.getClassDirectory() }
    suspend fun getMyInchargeClasses() = safeCall { api.getMyInchargeClasses() }
    suspend fun getInchargeClassMatrix(classId: Int, targetDate: String? = null) =
        safeCall { api.getInchargeClassMatrix(classId, targetDate) }
    suspend fun getTodaySubstitutions(date: String? = null) = safeCall { api.getTodaySubstitutions(date) }

    suspend fun getMyLeaves() = safeCall { api.getMyLeaves() }
    suspend fun getActiveLeavePolicies() = safeCall { api.getActiveLeavePolicies() }
    suspend fun getMyLeaveBalances() = safeCall { api.getMyLeaveBalances() }
    suspend fun applyLeaveBatch(request: LeaveBatchCreateRequest) = safeCall { api.applyLeaveBatch(request) }
    suspend fun cancelLeave(leaveId: Int) = safeCall { api.cancelLeave(leaveId) }

    suspend fun getMySubstitutionLeaves(includeExpired: Boolean = false) =
        safeCall { api.getMySubstitutionLeaves(includeExpired) }

    suspend fun getIncomingSubstitutions(includeExpired: Boolean = false) =
        safeCall { api.getIncomingSubstitutions(includeExpired) }

    suspend fun acceptIncomingSubstitution(assignmentId: Int) =
        safeCall { api.acceptIncomingSubstitution(assignmentId) }

    suspend fun declineIncomingSubstitution(assignmentId: Int) =
        safeCall { api.declineIncomingSubstitution(assignmentId) }

    suspend fun getSubstitutionCandidates(
        leaveId: Int,
        includeCrossDepartment: Boolean = false,
        onlyHandlesClass: Boolean = false,
    ) = safeCall {
        api.getSubstitutionCandidates(leaveId, includeCrossDepartment, onlyHandlesClass)
    }

    suspend fun assignSubstitute(leaveId: Int, substituteId: Int, includeCrossDepartment: Boolean = false) =
        safeCall { api.assignSubstitute(leaveId, substituteId, includeCrossDepartment) }

    suspend fun overrideSubstitute(leaveId: Int, substituteId: Int, includeCrossDepartment: Boolean = false) =
        safeCall { api.overrideSubstitute(leaveId, substituteId, includeCrossDepartment) }

    suspend fun getTeacherCredits(teacherId: Int) = safeCall { api.getTeacherCredits(teacherId) }
    suspend fun getMyCreditTransactions() = safeCall { api.getMyCreditTransactions() }
    suspend fun getMyDuties(targetDate: String? = null) = safeCall { api.getMyDuties(targetDate) }

    suspend fun getAnnouncements() = safeCall { api.getAnnouncements() }
    suspend fun getAnnouncementDetail(id: Int) = safeCall { api.getAnnouncementDetail(id) }
    suspend fun markAnnouncementRead(id: Int) = safeCall { api.markAnnouncementRead(id) }
    suspend fun acknowledgeAnnouncement(id: Int) = safeCall { api.acknowledgeAnnouncement(id) }
    suspend fun getAnnouncementMessages(id: Int) = safeCall { api.getAnnouncementMessages(id) }
    suspend fun postAnnouncementMessage(id: Int, content: String) =
        safeCall { api.postAnnouncementMessage(id, MessageCreateIn(content)) }

    suspend fun downloadAnnouncementAttachment(attachmentId: Int): Result<ByteArray> = safeCall {
        api.downloadAnnouncementAttachment(attachmentId).use { it.bytes() }
    }

    suspend fun getNotifications(unreadOnly: Boolean = false) = safeCall { api.getNotifications(unreadOnly) }
    suspend fun getUnreadNotificationCount() = safeCall { api.getUnreadNotificationCount() }
    suspend fun markNotificationRead(id: Int) = safeCall { api.markNotificationRead(id) }
    suspend fun markAllNotificationsRead() = safeCall { api.markAllNotificationsRead() }

    suspend fun getMyPreferences() = safeCall { api.getMyPreferences() }
    suspend fun updateMyPreferences(update: SubstitutionPreferenceUpdate) =
        safeCall { api.updateMyPreferences(update) }

    suspend fun getHealth() = safeCall { api.getHealth() }
    suspend fun getPublicSettings() = safeCall { api.getPublicSettings() }
}
