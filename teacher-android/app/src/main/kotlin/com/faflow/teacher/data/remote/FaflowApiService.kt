package com.faflow.teacher.data.remote

import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.Streaming
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Path
import retrofit2.http.Query

interface FaflowApiService {

    // ── Auth & Onboarding ────────────────────────────────────────────────────
    @POST("auth/login")
    suspend fun login(@Body request: UserLoginRequest): TokenResponse

    @POST("auth/logout")
    suspend fun logout(): Response<Unit>

    @GET("auth/me")
    suspend fun getMe(): AuthMeOut

    @POST("auth/switch-role")
    suspend fun switchRole(@Body request: SwitchRoleRequest): TokenResponse

    @POST("admin/first-login/setup")
    suspend fun firstLoginSetup(@Body request: FirstLoginSetupRequest): TokenResponse

    @GET("policy/current")
    suspend fun getCurrentPolicy(): CurrentPolicyOut

    @POST("policy/accept")
    suspend fun acceptPolicy(@Body request: PolicyAcceptRequest): PolicyAcceptResponse

    @POST("policy/onboarding/complete")
    suspend fun completeOnboarding(): OnboardingStatusResponse

    // ── Home & Academic Calendar ─────────────────────────────────────────────
    @GET("academic-calendar/my-today-summary")
    suspend fun getMyTodaySummary(@Query("date") date: String? = null): TeacherTodaySummary

    // ── Student Attendance ───────────────────────────────────────────────────
    @GET("student-attendance/today")
    suspend fun getTodayAttendance(@Query("target_date") targetDate: String? = null): TeacherTodayAttendanceOut

    @GET("student-attendance/classes/{classId}/roster")
    suspend fun getClassRoster(@Path("classId") classId: Int): ClassRosterOut

    @GET("student-attendance/sessions/{sessionId}")
    suspend fun getAttendanceSession(@Path("sessionId") sessionId: Int): AttendanceSessionOut

    @POST("student-attendance/sessions")
    suspend fun createAttendanceSession(@Body request: CreateAttendanceSessionRequest): AttendanceSessionOut

    @POST("student-attendance/sessions/{sessionId}/submit")
    suspend fun submitAttendance(
        @Path("sessionId") sessionId: Int,
        @Body request: SubmitAttendanceRequest,
    ): AttendanceSessionOut

    // ── Timetable & Coverage ─────────────────────────────────────────────────
    @GET("timetable/teacher/{teacherId}")
    suspend fun getTeacherTimetable(@Path("teacherId") teacherId: Int): List<TimetableSlotOut>

    @GET("timetable/class/{classId}")
    suspend fun getClassTimetable(@Path("classId") classId: Int): List<TimetableSlotOut>

    @GET("classes/directory")
    suspend fun getClassDirectory(): List<ClassDirectoryItem>

    @GET("classes/my-incharge")
    suspend fun getMyInchargeClasses(): List<InchargeClassOut>

    @GET("student-attendance/incharge/classes/{classId}/matrix")
    suspend fun getInchargeClassMatrix(
        @Path("classId") classId: Int,
        @Query("target_date") targetDate: String? = null,
    ): ClassPeriodMatrixOut

    @GET("substitutions/today")
    suspend fun getTodaySubstitutions(@Query("date") date: String? = null): TodaySubstitutionsOut

    // ── Leaves & Balances ────────────────────────────────────────────────────
    @GET("leaves/my")
    suspend fun getMyLeaves(): List<LeaveOut>

    @POST("leaves/batch")
    suspend fun applyLeaveBatch(@Body request: LeaveBatchCreateRequest): List<LeaveOut>

    @POST("leaves/{leaveId}/cancel")
    suspend fun cancelLeave(@Path("leaveId") leaveId: Int): LeaveOut

    @GET("leave-policies/active")
    suspend fun getActiveLeavePolicies(): List<LeavePolicyOut>

    @GET("leave-balances/me")
    suspend fun getMyLeaveBalances(): List<LeaveBalanceOut>

    // ── Teacher Substitutions ────────────────────────────────────────────────
    @GET("teacher/substitution/my-leaves")
    suspend fun getMySubstitutionLeaves(@Query("include_expired") includeExpired: Boolean = false): List<LeaveOut>

    @GET("teacher/substitution/incoming")
    suspend fun getIncomingSubstitutions(@Query("include_expired") includeExpired: Boolean = false): List<IncomingSubstitutionOut>

    @POST("teacher/substitution/assignments/{assignmentId}/accept")
    suspend fun acceptIncomingSubstitution(@Path("assignmentId") assignmentId: Int): AlterAssignmentOut

    @POST("teacher/substitution/assignments/{assignmentId}/decline")
    suspend fun declineIncomingSubstitution(@Path("assignmentId") assignmentId: Int): Response<Unit>

    @GET("teacher/substitution/leave/{leaveId}/candidates")
    suspend fun getSubstitutionCandidates(
        @Path("leaveId") leaveId: Int,
        @Query("include_cross_department") includeCrossDepartment: Boolean = false,
        @Query("only_handles_class") onlyHandlesClass: Boolean = false,
    ): List<RecommendationOut>

    @POST("teacher/substitution/leave/{leaveId}/assign/{substituteId}")
    suspend fun assignSubstitute(
        @Path("leaveId") leaveId: Int,
        @Path("substituteId") substituteId: Int,
        @Query("include_cross_department") includeCrossDepartment: Boolean = false,
    ): AlterAssignmentOut

    @PUT("teacher/substitution/leave/{leaveId}/override/{substituteId}")
    suspend fun overrideSubstitute(
        @Path("leaveId") leaveId: Int,
        @Path("substituteId") substituteId: Int,
        @Query("include_cross_department") includeCrossDepartment: Boolean = false,
    ): AlterAssignmentOut

    // ── Credits, Duties, Announcements, Notifications, Preferences ───────────
    @GET("teachers/{teacherId}/credits")
    suspend fun getTeacherCredits(@Path("teacherId") teacherId: Int): CreditBalanceOut

    @GET("credits/my/transactions")
    suspend fun getMyCreditTransactions(): List<CreditTransactionOut>

    @GET("campus-duties/my")
    suspend fun getMyDuties(@Query("target_date") targetDate: String? = null): List<CampusDutyOut>

    @GET("announcements")
    suspend fun getAnnouncements(): List<AnnouncementListOut>

    @GET("announcements/{id}")
    suspend fun getAnnouncementDetail(@Path("id") id: Int): AnnouncementDetailOut

    @POST("announcements/{id}/read")
    suspend fun markAnnouncementRead(@Path("id") id: Int): Response<Unit>

    @POST("announcements/{id}/acknowledge")
    suspend fun acknowledgeAnnouncement(@Path("id") id: Int): Response<Unit>

    @GET("announcements/{id}/messages")
    suspend fun getAnnouncementMessages(@Path("id") id: Int): List<AnnouncementMessageOut>

    @POST("announcements/{id}/messages")
    suspend fun postAnnouncementMessage(
        @Path("id") id: Int,
        @Body request: MessageCreateIn,
    ): AnnouncementMessageOut

    @Streaming
    @GET("announcements/attachments/{attachmentId}/file")
    suspend fun downloadAnnouncementAttachment(@Path("attachmentId") attachmentId: Int): ResponseBody

    @GET("notifications/")
    suspend fun getNotifications(@Query("unread_only") unreadOnly: Boolean = false): List<NotificationOut>

    @GET("notifications/unread-count")
    suspend fun getUnreadNotificationCount(): UnreadCountOut

    @PATCH("notifications/{id}/read")
    suspend fun markNotificationRead(@Path("id") id: Int): Response<Unit>

    @PATCH("notifications/read-all")
    suspend fun markAllNotificationsRead(): Response<Unit>

    @GET("campus-operations/preferences/me")
    suspend fun getMyPreferences(): SubstitutionPreferenceOut

    @PUT("campus-operations/preferences/me")
    suspend fun updateMyPreferences(@Body request: SubstitutionPreferenceUpdate): SubstitutionPreferenceOut

    // ── Diagnostics & Public Settings ────────────────────────────────────────
    @GET("health")
    suspend fun getHealth(): HealthOut

    @GET("settings/public")
    suspend fun getPublicSettings(): PublicSettingsOut
}
