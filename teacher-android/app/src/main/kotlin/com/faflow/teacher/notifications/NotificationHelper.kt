package com.faflow.teacher.notifications

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.faflow.teacher.MainActivity
import com.faflow.teacher.R
import com.faflow.teacher.data.remote.NotificationOut

data class NotificationDeepLink(
    val notificationId: Int = 0,
    val eventType: String = "",
    val title: String = "",
    val relatedLeaveId: Int? = null,
)

object NotificationHelper {
    const val CHANNEL_ID = "faflow_notifications"
    const val EXTRA_NOTIFICATION_ID = "extra_notification_id"
    const val EXTRA_EVENT_TYPE = "extra_event_type"
    const val EXTRA_TITLE = "extra_title"
    const val EXTRA_LEAVE_ID = "extra_leave_id"

    fun ensureChannel(context: Context) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            val existing = manager.getNotificationChannel(CHANNEL_ID)
            if (existing == null) {
                val channel = NotificationChannel(
                    CHANNEL_ID,
                    "FAFLOW Alerts",
                    NotificationManager.IMPORTANCE_HIGH,
                ).apply {
                    description = "Announcements, substitutions, leaves, and campus duty updates"
                }
                manager.createNotificationChannel(channel)
            }
        }
    }

    fun showSystemNotification(context: Context, note: NotificationOut) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val granted = ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.POST_NOTIFICATIONS,
            ) == PackageManager.PERMISSION_GRANTED
            if (!granted) return
        }

        ensureChannel(context)

        val intent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra(EXTRA_NOTIFICATION_ID, note.id)
            putExtra(EXTRA_EVENT_TYPE, note.eventType)
            putExtra(EXTRA_TITLE, note.title)
            note.relatedLeaveId?.let { putExtra(EXTRA_LEAVE_ID, it) }
        }

        val pendingIntent = PendingIntent.getActivity(
            context,
            note.id,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        val notification = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle(note.title)
            .setContentText(note.body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(note.body))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .setContentIntent(pendingIntent)
            .build()

        NotificationManagerCompat.from(context).notify(note.id, notification)
    }

    fun extractDeepLink(intent: Intent?): NotificationDeepLink? {
        if (intent == null) return null
        val eventType = intent.getStringExtra(EXTRA_EVENT_TYPE)
        val title = intent.getStringExtra(EXTRA_TITLE)
        val notifId = intent.getIntExtra(EXTRA_NOTIFICATION_ID, 0)
        if (eventType.isNullOrBlank() && title.isNullOrBlank() && notifId == 0) return null
        val leaveId = if (intent.hasExtra(EXTRA_LEAVE_ID)) intent.getIntExtra(EXTRA_LEAVE_ID, -1).takeIf { it > 0 } else null
        return NotificationDeepLink(
            notificationId = notifId,
            eventType = eventType.orEmpty(),
            title = title.orEmpty(),
            relatedLeaveId = leaveId,
        )
    }
}
