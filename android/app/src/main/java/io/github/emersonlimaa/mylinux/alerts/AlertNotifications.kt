package io.github.emersonlimaa.mylinux.alerts

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.app.NotificationCompat
import io.github.emersonlimaa.mylinux.MainActivity
import io.github.emersonlimaa.mylinux.R
import io.github.emersonlimaa.mylinux.net.ClaudeAlert

object AlertNotifications {
    const val CHANNEL_ALERTS = "claude-alerts"
    const val CHANNEL_WATCH = "claude-watch"
    const val WATCH_ID = 4100
    private const val FIRST_ALERT_ID = 5000
    private const val ALERT_ID_MASK = 0x7FFF

    fun idFor(session: String): Int = FIRST_ALERT_ID + (session.hashCode() and ALERT_ID_MASK)

    fun createChannels(context: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL_ALERTS, "Claude esperando você", NotificationManager.IMPORTANCE_HIGH).apply {
                description = "Quando uma sessão do Claude no PC pede permissão ou termina perguntando"
            },
        )
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL_WATCH, "Esperando os avisos", NotificationManager.IMPORTANCE_MIN).apply {
                description = "A notificação fixa que o Android exige para o app esperar o PC em segundo plano"
                setShowBadge(false)
            },
        )
    }

    fun alert(context: Context, alert: ClaudeAlert): Notification =
        NotificationCompat.Builder(context, CHANNEL_ALERTS)
            .setSmallIcon(R.drawable.ic_alert)
            .setContentTitle(alert.title)
            .setContentText(alertText(alert))
            .setStyle(NotificationCompat.BigTextStyle().bigText(alertText(alert)))
            .setCategory(NotificationCompat.CATEGORY_REMINDER)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setGroup(CHANNEL_ALERTS)
            .setOnlyAlertOnce(true)
            .setAutoCancel(false)
            .setContentIntent(openApp(context, alert.session.takeIf { alert.open }, idFor(alert.session)))
            .build()

    fun watching(context: Context, name: String, online: Boolean?, problem: String? = null): Notification =
        NotificationCompat.Builder(context, CHANNEL_WATCH)
            .setSmallIcon(R.drawable.ic_alert)
            .setContentTitle("Avisos do Claude")
            .setContentText(watchingText(name, online, problem))
            .setPriority(NotificationCompat.PRIORITY_MIN)
            .setOngoing(true)
            .setSilent(true)
            .setContentIntent(openApp(context, null, WATCH_ID))
            .build()

    private fun openApp(context: Context, session: String?, code: Int): PendingIntent {
        val intent = Intent(context, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP)
        if (session != null) intent.putExtra(ClaudeAlertsService.EXTRA_SESSION, session)
        return PendingIntent.getActivity(context, code, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }
}

fun alertText(alert: ClaudeAlert): String =
    listOf(alert.folder, alert.text.ifBlank { alert.name }).filter { it.isNotBlank() }.joinToString(" · ")
        .ifBlank { "Responda no PC" }

fun watchingText(name: String, online: Boolean?, problem: String? = null): String = when {
    problem != null -> problem
    online == false -> "Sem contato com o $name: tentando de novo"
    else -> "Esperando o $name avisar quando o Claude precisar de você"
}
