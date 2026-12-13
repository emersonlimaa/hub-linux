package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.MenuBook
import androidx.compose.material.icons.automirrored.rounded.OpenInNew
import androidx.compose.material.icons.rounded.Bedtime
import androidx.compose.material.icons.rounded.Brush
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.Headphones
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.Mail
import androidx.compose.material.icons.rounded.Movie
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.RestartAlt
import androidx.compose.material.icons.rounded.Science
import androidx.compose.material.icons.rounded.SportsEsports
import androidx.compose.material.icons.rounded.Star
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.material.icons.rounded.Terminal
import androidx.compose.material.icons.rounded.Videocam
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import io.github.emersonlimaa.mylinux.net.PcService
import io.github.emersonlimaa.mylinux.net.Routine
import java.net.URI

@Composable
internal fun RoutineTile(routine: Routine, size: Dp = 40.dp) {
    Box(
        Modifier.size(size).background(routineColor(routine.color), RoundedCornerShape(size * 0.3f)),
        contentAlignment = Alignment.Center,
    ) {
        Icon(routineIcon(routine.icon), contentDescription = null, tint = Color.White, modifier = Modifier.size(size * 0.55f))
    }
}

@Composable
internal fun ServicesCard(services: List<PcService>, onAction: (PcService, String) -> Unit) {
    Section("Serviços") {
        services.forEachIndexed { index, service ->
            if (index > 0) LineDivider()
            Line(
                service.name,
                serviceLine(service),
                leading = { StatusDot(serviceStateColor(service.state)) },
                trailing = { ServiceButtons(service, onAction) },
            )
        }
        LineDivider()
        Note("Os do sistema pedem senha: mexa neles pelo PC, em Status.")
    }
}

@Composable
private fun ServiceButtons(service: PcService, onAction: (PcService, String) -> Unit) {
    val uri = LocalUriHandler.current
    val running = service.state == "on" || service.state == "starting"
    Row(verticalAlignment = Alignment.CenterVertically) {
        if (running && reachableFromPhone(service.url)) {
            IconButton(onClick = { uri.openUri(service.url) }) {
                Icon(Icons.AutoMirrored.Rounded.OpenInNew, contentDescription = "Abrir ${service.url}")
            }
        }
        if (service.canControl) {
            IconButton(onClick = { onAction(service, "restart") }) {
                Icon(Icons.Rounded.RestartAlt, contentDescription = "Reiniciar")
            }
            IconButton(onClick = { onAction(service, if (running) "turn_off" else "turn_on") }) {
                Icon(
                    if (running) Icons.Rounded.Stop else Icons.Rounded.PlayArrow,
                    contentDescription = if (running) "Desligar" else "Ligar",
                )
            }
        }
    }
}

private fun serviceLine(service: PcService): String {
    val state = when (service.state) {
        "on" -> listOf("Ligado", service.time).filter { it.isNotEmpty() }.joinToString(" ")
        "stopped" -> "Parado"
        "failed" -> "Falhou"
        "starting" -> "Ligando…"
        "stopping" -> "Desligando…"
        else -> "Não existe mais no PC"
    }
    val where = if (service.system) "do sistema" else null
    return listOfNotNull(state, service.detail.ifEmpty { null }, where).joinToString(" · ")
}

private fun reachableFromPhone(url: String): Boolean {
    if (url.isEmpty()) return false
    val host = runCatching { URI(url).host }.getOrNull() ?: return false
    return host != "localhost" && !host.startsWith("127.") && host != "::1"
}

@Composable
private fun serviceStateColor(state: String): Color = when (state) {
    "on" -> OnColor
    "failed", "missing" -> MaterialTheme.colorScheme.error
    "starting", "stopping" -> Color(0xFFE5A50A)
    else -> MaterialTheme.colorScheme.outline
}

private fun routineColor(hex: String): Color =
    runCatching { Color(android.graphics.Color.parseColor(hex)) }.getOrDefault(Color(0xFF1C71D8))

internal fun routineIcon(name: String): ImageVector = when (name.removeSuffix("-symbolic")) {
    "input-gaming", "applications-games" -> Icons.Rounded.SportsEsports
    "x-office-document" -> Icons.Rounded.Description
    "mail-unread" -> Icons.Rounded.Mail
    "accessories-dictionary" -> Icons.AutoMirrored.Rounded.MenuBook
    "applications-science" -> Icons.Rounded.Science
    "utilities-terminal" -> Icons.Rounded.Terminal
    "camera-video" -> Icons.Rounded.Videocam
    "video-x-generic" -> Icons.Rounded.Movie
    "audio-headphones" -> Icons.Rounded.Headphones
    "applications-graphics" -> Icons.Rounded.Brush
    "user-home" -> Icons.Rounded.Home
    "weather-clear-night" -> Icons.Rounded.Bedtime
    else -> Icons.Rounded.Star
}
