package com.faflow.teacher

import com.faflow.teacher.data.remote.AnnouncementDetailOut
import com.faflow.teacher.data.remote.AnnouncementListOut
import com.faflow.teacher.data.remote.ApiErrorParser
import com.faflow.teacher.data.remote.CampusDutyOut
import com.faflow.teacher.data.remote.HealthOut
import com.faflow.teacher.data.remote.LeaveBalanceOut
import com.faflow.teacher.data.remote.NetworkClient
import com.faflow.teacher.data.remote.NetworkLogBuffer
import com.faflow.teacher.data.remote.TeacherTodayAttendanceOut
import com.faflow.teacher.data.remote.TeacherTodaySummary
import com.faflow.teacher.data.remote.TodaySubstitutionsOut
import com.faflow.teacher.data.remote.TokenResponse
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import retrofit2.HttpException
import retrofit2.Response

class ApiModelsTest {

    @Test
    fun `token response decodes backend login payload`() {
        val raw = """
            {
              "access_token": "abc.def.ghi",
              "token_type": "bearer",
              "user": {
                "id": 7,
                "name": "Dr. Priya Nair",
                "email": "priya@college.edu",
                "role": "teacher",
                "department": "CSE",
                "department_id": 2,
                "must_change_credentials": false,
                "policy_version_accepted": "1.0",
                "onboarding_completed": true,
                "is_active": true
              },
              "active_role": "TEACHER",
              "roles": ["TEACHER"],
              "expires_in": 900
            }
        """.trimIndent()

        val decoded = NetworkClient.json.decodeFromString(TokenResponse.serializer(), raw)
        assertEquals("abc.def.ghi", decoded.accessToken)
        assertEquals(7, decoded.user.id)
        assertEquals("Dr. Priya Nair", decoded.user.name)
        assertEquals(2, decoded.user.departmentId)
        assertEquals("TEACHER", decoded.activeRole)
    }

    @Test
    fun `today attendance decodes scheduled and substitution slots`() {
        val raw = """
            {
              "date": "2026-12-07",
              "day_order": 3,
              "is_blocked_date": false,
              "current_period": 2,
              "scheduled_classes": [
                {
                  "timetable_slot_id": 12,
                  "period_number": 2,
                  "period_time": "09:45 - 10:35",
                  "class_id": 4,
                  "class_name": "II B.Sc CS",
                  "section": "A",
                  "subject_name": "Data Structures",
                  "room_number": "CS-201",
                  "is_substitution": false,
                  "can_take_attendance": true
                }
              ],
              "substitutions": []
            }
        """.trimIndent()

        val decoded = NetworkClient.json.decodeFromString(TeacherTodayAttendanceOut.serializer(), raw)
        assertEquals(3, decoded.dayOrder)
        assertEquals(1, decoded.scheduledClasses.size)
        assertEquals("Data Structures", decoded.scheduledClasses.first().subjectName)
    }

    @Test
    fun `teacher today summary and leave balances match backend schemas`() {
        val summaryRaw = """
            {
              "date": "2026-12-08",
              "day_type": "working",
              "day_order": 4,
              "blocks_operations": false,
              "is_on_leave_today": false,
              "periods_today": 3
            }
        """.trimIndent()
        val summary = NetworkClient.json.decodeFromString(TeacherTodaySummary.serializer(), summaryRaw)
        assertEquals(4, summary.dayOrder)
        assertFalse(summary.blocksOperations)
        assertEquals(3, summary.periodsToday)

        val balanceRaw = """
            {
              "policy_id": 1,
              "code": "CL",
              "policy_code": "CL",
              "name": "Casual Leave",
              "policy_name": "Casual Leave",
              "entitlement": 12.0,
              "consumed": 2.0,
              "pending": 1.0,
              "remaining": 9.0
            }
        """.trimIndent()
        val bal = NetworkClient.json.decodeFromString(LeaveBalanceOut.serializer(), balanceRaw)
        assertEquals(9.0, bal.remaining, 0.01)
        assertEquals(2.0, bal.consumed, 0.01)
        assertEquals(12.0, bal.entitlement, 0.01)
    }

    @Test
    fun `substitutions duties and announcements match backend schemas`() {
        val subsRaw = """
            {
              "date": "2026-12-08",
              "day_order": "DO4",
              "day_type": "working",
              "substitutions": [
                {
                  "leave_id": 19,
                  "period_number": 3,
                  "class_name": "III B.Sc CS - A",
                  "original_teacher": {"id": 5, "name": "Prof. Rao", "department": "CSE"},
                  "substitute_teacher": {"id": 8, "name": "Dr. Meena"},
                  "is_locked": false
                }
              ]
            }
        """.trimIndent()
        val subs = NetworkClient.json.decodeFromString(TodaySubstitutionsOut.serializer(), subsRaw)
        assertEquals("DO4", subs.dayOrder)
        assertEquals("Dr. Meena", subs.substitutions.first().substituteTeacher?.name)

        val dutyRaw = """
            {
              "id": 4,
              "duty_type": "discipline",
              "title": "Morning Gate Duty",
              "duty_date": "2026-12-08",
              "start_time": "08:30:00",
              "end_time": "09:00:00",
              "area_name": "Main Block",
              "status": "assigned"
            }
        """.trimIndent()
        val duty = NetworkClient.json.decodeFromString(CampusDutyOut.serializer(), dutyRaw)
        assertEquals("2026-12-08", duty.dutyDate)
        assertEquals("Main Block", duty.areaName)

        val annListRaw = """
            {
              "id": 11,
              "title": "Exam Timetable Published",
              "body_snippet": "Please verify invigilation slots.",
              "type": "academic",
              "priority": "important",
              "status": "published",
              "author_name": "Principal",
              "is_read": false
            }
        """.trimIndent()
        val ann = NetworkClient.json.decodeFromString(AnnouncementListOut.serializer(), annListRaw)
        assertEquals("Please verify invigilation slots.", ann.bodySnippet)

        val annDetailRaw = """
            {
              "id": 11,
              "title": "Exam Timetable Published",
              "body": "Full circular text here.",
              "priority": "important",
              "author_name": "Principal",
              "allow_replies": true
            }
        """.trimIndent()
        val detail = NetworkClient.json.decodeFromString(AnnouncementDetailOut.serializer(), annDetailRaw)
        assertEquals("Full circular text here.", detail.body)
    }

    @Test
    fun `health out and network log buffer work for developer options`() {
        val healthRaw = """
            {
              "status": "ok",
              "service": "FAFLOW API",
              "database": "connected",
              "db_latency_ms": 2.45,
              "uptime_seconds": 3600,
              "version": "3.1.0-ENTERPRISE"
            }
        """.trimIndent()
        val health = NetworkClient.json.decodeFromString(HealthOut.serializer(), healthRaw)
        assertEquals("ok", health.status)
        assertEquals("connected", health.database)
        assertEquals("3.1.0-ENTERPRISE", health.version)

        NetworkLogBuffer.clear()
        NetworkLogBuffer.record("GET", "/api/health", 200, 14)
        assertEquals(1, NetworkLogBuffer.entries.value.size)
        assertEquals("/api/health", NetworkLogBuffer.entries.value.first().path)
        NetworkLogBuffer.clear()
        assertTrue(NetworkLogBuffer.entries.value.isEmpty())
    }

    @Test
    fun `api error parser extracts FastAPI detail field`() {
        val body = """{"detail":"Invalid institutional credentials"}"""
            .toResponseBody("application/json".toMediaType())
        val ex = HttpException(Response.error<String>(401, body))
        val msg = ApiErrorParser.messageFor(ex)
        assertTrue(msg.contains("Invalid institutional credentials"))
    }
}
