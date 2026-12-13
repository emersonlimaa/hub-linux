package io.github.emersonlimaa.mylinux.alerts

import android.Manifest
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import io.github.emersonlimaa.mylinux.data.SavedPc
import io.github.emersonlimaa.mylinux.data.Store
import io.github.emersonlimaa.mylinux.net.ApiException
import io.github.emersonlimaa.mylinux.net.ClaudeAlert
import io.github.emersonlimaa.mylinux.net.Locator
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

class ClaudeAlertsService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var loop: Job? = null
    private val book = AlertBook()

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val store = Store(this)
        val pc = store.load()
        if (!store.claudeAlerts || pc == null) {
            stopSelf()
            return START_NOT_STICKY
        }
        AlertNotifications.createChannels(this)
        val watching = AlertNotifications.watching(this, pc.name, online = null)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(AlertNotifications.WATCH_ID, watching, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(AlertNotifications.WATCH_ID, watching)
        }
        if (loop?.isActive != true) loop = scope.launch { follow() }
        return START_STICKY
    }

    override fun onDestroy() {
        scope.cancel()
        val manager = NotificationManagerCompat.from(this)
        for (session in book.clear()) manager.cancel(AlertNotifications.idFor(session))
        super.onDestroy()
    }

    private suspend fun follow() {
        val follower = Follower()
        while (currentCoroutineContext().isActive) {
            val store = Store(this)
            val saved = store.load()
            if (saved == null || !store.claudeAlerts) {
                stopSelf()
                return
            }
            follower.round(saved)
        }
    }

    private inner class Follower {
        private var version: Long? = null
        private var online: Boolean? = null
        private var pause = FIRST_PAUSE_MS
        private var pc: SavedPc? = null
        private var client: MyLinuxClient? = null
        private var searchedAt = 0L

        suspend fun round(saved: SavedPc) {
            val current = clientFor(saved)
            try {
                val got = current.claudeAlerts(version, WAIT_S)
                setOnline(saved.name, true)
                pause = FIRST_PAUSE_MS
                version = got.version
                show(got.alerts)
            } catch (e: CancellationException) {
                throw e
            } catch (e: ApiException) {
                online = false
                updateWatching(saved.name, false, if (e.status == 404) UNAVAILABLE else e.message)
                version = null
                delay(LONG_PAUSE_MS)
            } catch (e: Exception) {
                setOnline(saved.name, false)
                version = null
                if (rediscovered(saved)) return
                delay(pause)
                pause = (pause * 2).coerceAtMost(MAX_PAUSE_MS)
            }
        }

        private fun clientFor(saved: SavedPc): MyLinuxClient {
            val existing = client
            if (saved == pc && existing != null) return existing
            pc = saved
            version = null
            return MyLinuxClient(saved.host, saved.port, saved.fingerprint).withToken(saved.token, saved.fingerprint)
                .also { client = it }
        }

        private fun setOnline(name: String, now: Boolean) {
            if (online == now) return
            online = now
            updateWatching(name, now)
        }

        private suspend fun rediscovered(saved: SavedPc): Boolean {
            if (System.currentTimeMillis() - searchedAt < SEARCH_GAP_MS) return false
            searchedAt = System.currentTimeMillis()
            val found = runCatching { Locator.rediscover(this@ClaudeAlertsService, Store(this@ClaudeAlertsService), mdns = false) }
                .getOrNull()
            return found != null && (found.host != saved.host || found.port != saved.port)
        }
    }

    private fun show(alerts: List<ClaudeAlert>) {
        val changes = book.update(alerts)
        val manager = NotificationManagerCompat.from(this)
        for (session in changes.cancel) manager.cancel(AlertNotifications.idFor(session))
        if (!canNotify(this)) return
        for (alert in changes.post) {
            try {
                manager.notify(AlertNotifications.idFor(alert.session), AlertNotifications.alert(this, alert))
            } catch (e: SecurityException) {
                return
            }
        }
    }

    private fun updateWatching(name: String, online: Boolean?, problem: String? = null) {
        if (!canNotify(this)) return
        try {
            NotificationManagerCompat.from(this)
                .notify(AlertNotifications.WATCH_ID, AlertNotifications.watching(this, name, online, problem))
        } catch (e: SecurityException) {
            return
        }
    }

    companion object {
        const val SEARCH_GAP_MS = 60_000L
        const val EXTRA_SESSION = "claude_session"
        const val WAIT_S = 25
        private const val FIRST_PAUSE_MS = 5_000L
        private const val MAX_PAUSE_MS = 60_000L
        private const val LONG_PAUSE_MS = 10 * 60_000L
        private const val UNAVAILABLE = "O MyLinux do PC não mandou os avisos: atualize o MyLinux no PC"

        fun sync(context: Context) {
            val store = Store(context)
            val intent = Intent(context, ClaudeAlertsService::class.java)
            if (store.claudeAlerts && store.load() != null) {
                ContextCompat.startForegroundService(context, intent)
            } else {
                context.stopService(intent)
            }
        }

        fun canNotify(context: Context): Boolean =
            Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
                ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
    }
}

class ClaudeAlertsBoot : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED || intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) {
            runCatching { ClaudeAlertsService.sync(context) }
        }
    }
}
