package com.haitham.traderintelligence

import android.Manifest
import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.haitham.traderintelligence.ui.AppNav
import com.haitham.traderintelligence.ui.i18n.LocalArabic
import com.haitham.traderintelligence.ui.theme.TraderTheme
import com.haitham.traderintelligence.work.NotificationWorker
import com.haitham.traderintelligence.work.Notifier
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val openProvider=mutableStateOf<String?>(null)
    private val openSignal = mutableStateOf<Long?>(null)
    private val askPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        handleIntent(intent)
        if (Build.VERSION.SDK_INT >= 33 && !Notifier.canPost(this)) askPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        val app = application as TraderApp

        // while the app is visible, sync notifications every 30 s (background uses WorkManager)
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) { NotificationWorker.sync(app); delay(30_000) }
            }
        }

        setContent {
            val prefs by app.container.settings.prefs.collectAsState(initial = null)
            val p = prefs ?: return@setContent
            val dark = when (p.theme) { "light" -> false; "system" -> isSystemInDarkTheme(); else -> true }
            val arabic = p.language == "ar"
            val startOnSettings = remember { !p.configured }
            CompositionLocalProvider(
                LocalArabic provides arabic,
                LocalLayoutDirection provides if (arabic) LayoutDirection.Rtl else LayoutDirection.Ltr,
            ) {
                TraderTheme(dark) {
                    Surface(color = MaterialTheme.colorScheme.background) {
                        com.haitham.traderintelligence.ui.components.UpdatePrompt(app.container.settings)
                        if (!p.configured) com.haitham.traderintelligence.ui.screens.LoginScreen(app.container.settings)
                        else {
                            AppNav(dark, false, openSignal.value, openProviderId=openProvider.value, onSignalOpened = { openSignal.value = null; openProvider.value=null })
                        }
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIntent(intent)
    }

    private fun handleIntent(intent: Intent?) {
        val id = intent?.getLongExtra(Notifier.EXTRA_SIGNAL_ID, -1L) ?: -1L
        val route=com.haitham.traderintelligence.work.notificationDestination(intent?.getStringExtra(Notifier.EXTRA_PROVIDER_ID),id.takeIf {it>0})
        openProvider.value=route.providerId
        openSignal.value=route.signalId
    }

}
