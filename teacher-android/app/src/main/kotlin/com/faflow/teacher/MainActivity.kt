package com.faflow.teacher

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import com.faflow.teacher.notifications.NotificationDeepLink
import com.faflow.teacher.notifications.NotificationHelper
import com.faflow.teacher.ui.theme.FAFLOWTeacherTheme
import com.faflow.teacher.ui.theme.FaflowColors

class MainActivity : ComponentActivity() {
    private var pendingDeepLink by mutableStateOf<NotificationDeepLink?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        NotificationHelper.ensureChannel(this)
        pendingDeepLink = NotificationHelper.extractDeepLink(intent)

        val container = (application as FaflowApp).container
        setContent {
            FAFLOWTeacherTheme {
                Surface(
                    modifier = Modifier.fillMaxSize(),
                    color = FaflowColors.Background,
                ) {
                    FaflowRootApp(
                        container = container,
                        pendingDeepLink = pendingDeepLink,
                        onConsumeDeepLink = { pendingDeepLink = null },
                    )
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        NotificationHelper.extractDeepLink(intent)?.let {
            pendingDeepLink = it
        }
    }
}
