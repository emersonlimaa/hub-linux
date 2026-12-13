package io.github.emersonlimaa.mylinux

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import io.github.emersonlimaa.mylinux.alerts.ClaudeAlertsService
import io.github.emersonlimaa.mylinux.data.Theme
import io.github.emersonlimaa.mylinux.ui.Area
import io.github.emersonlimaa.mylinux.ui.AreaSection
import io.github.emersonlimaa.mylinux.ui.MyLinuxTheme
import io.github.emersonlimaa.mylinux.ui.Route
import io.github.emersonlimaa.mylinux.ui.colors
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val model: AppModel by viewModels()
    private val jumpTo = mutableStateOf<Route?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) openFromAlert(intent)
        runCatching { ClaudeAlertsService.sync(this) }
        talkToPcWhileStarted()
        val version = appVersion()
        setContent {
            val theme by model.theme.collectAsStateWithLifecycle()
            val accent by model.accent.collectAsStateWithLifecycle()
            LaunchedEffect(theme) { matchSystemBars(theme) }
            MyLinuxTheme(theme, accent) {
                Box(Modifier.fillMaxSize().background(colors.background)) {
                    AppScreen(model, jumpTo.value, onJumped = { jumpTo.value = null }, version = version)
                }
            }
        }
    }

    private fun talkToPcWhileStarted() {
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                model.setVisible(true)
                try {
                    awaitCancellation()
                } finally {
                    model.setVisible(false)
                }
            }
        }
    }

    private fun matchSystemBars(theme: Theme) {
        val transparent = Color.TRANSPARENT
        val style = if (theme == Theme.Light) SystemBarStyle.light(transparent, transparent) else SystemBarStyle.dark(transparent)
        enableEdgeToEdge(statusBarStyle = style, navigationBarStyle = style)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        openFromAlert(intent)
    }

    private fun openFromAlert(intent: Intent?) {
        val session = intent?.getStringExtra(ClaudeAlertsService.EXTRA_SESSION) ?: return
        intent.removeExtra(ClaudeAlertsService.EXTRA_SESSION)
        model.openClaude(session)
        jumpTo.value = Route(Area.Work, AreaSection.WorkSessions)
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) model.offerClipboard()
    }

    private fun appVersion(): String =
        runCatching { packageManager.getPackageInfo(packageName, 0).versionName }.getOrNull().orEmpty()
}
