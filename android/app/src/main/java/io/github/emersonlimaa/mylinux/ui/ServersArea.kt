package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.OpenInNew
import androidx.compose.material.icons.outlined.Dns
import androidx.compose.material.icons.outlined.ViewInAr
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.Asking
import io.github.emersonlimaa.mylinux.ServersView
import io.github.emersonlimaa.mylinux.net.PcService
import io.github.emersonlimaa.mylinux.net.ServerItem
import io.github.emersonlimaa.mylinux.net.Servers
import io.github.emersonlimaa.mylinux.net.Usage
import java.util.Locale

internal object ServerAction {
    const val LOCK = "lock"
    const val SUSPEND = "suspend"
    const val RESTART = "restart"
    const val TURN_OFF = "turn_off"
}

internal object ServerKind {
    const val MYLINUX = "mylinux"
    const val SSH = "ssh"
    const val HTTP = "http"
}

internal const val NO_SERVERS = "Nenhum servidor ainda. Adicione um PC com MyLinux, um servidor por SSH ou um site na " +
    "página Servidores do MyLinux no PC."

internal val SERVER_ACTION_LABELS = mapOf(
    ServerAction.LOCK to "Bloquear",
    ServerAction.SUSPEND to "Suspender",
    ServerAction.RESTART to "Reiniciar",
    ServerAction.TURN_OFF to "Desligar",
)

internal val SERVER_CONFIRM_TEXTS = mapOf(
    ServerAction.SUSPEND to "O outro PC vai suspender agora.",
    ServerAction.RESTART to "O outro PC reinicia em 1 minuto. Dá para cancelar na tela dele.",
    ServerAction.TURN_OFF to "O outro PC desliga em 1 minuto. Dá para cancelar na tela dele.",
)

private val KIND_LABELS = mapOf(ServerKind.MYLINUX to "MyLinux", ServerKind.SSH to "SSH", ServerKind.HTTP to "web")

data class ServerActions(
    val act: (ServerItem, String) -> Unit = { _, _ -> },
    val confirm: (Asking) -> Unit = {},
    val dismiss: () -> Unit = {},
    val service: (PcService, String) -> Unit = { _, _ -> },
)

internal fun serverState(item: ServerItem): Pair<String, StatusTone> = when {
    item.isOn -> "No ar" to StatusTone.Good
    item.isFailed -> "Fora do ar" to StatusTone.Danger
    else -> item.state.replaceFirstChar { it.uppercase() } to StatusTone.Neutral
}

internal fun serverKindText(item: ServerItem): String = KIND_LABELS[item.type] ?: item.type

internal fun serversOnlineText(servers: Servers): String {
    val items = servers.items
    val failed = items.count { it.isFailed }
    val text = "${items.count { it.isOn }} de ${items.size} no ar"
    return if (failed > 0) "$text · $failed fora do ar" else text
}

internal fun uptimeText(seconds: Long): String {
    val minutes = seconds / 60
    return when {
        minutes < 60 -> "${maxOf(minutes, 1)} min"
        minutes / 60 < 48 -> "${minutes / 60} h"
        else -> "${minutes / 60 / 24} dias"
    }
}

internal fun usageText(usage: Usage): String = "${memoryText(usage.used)} de ${memoryText(usage.total)} (${usage.percent}%)"

internal fun serverFacts(item: ServerItem): List<Pair<String, String>> = listOfNotNull(
    item.detail.takeIf { it.isNotBlank() }?.let { "Endereço" to it },
    item.cpu?.let { "Processador" to "$it%" },
    item.memory?.let { "Memória" to usageText(it) },
    item.disk?.let { "Disco" to usageText(it) },
    item.uptime?.let { "Ligado há" to uptimeText(it) },
    item.load?.let { "Carga" to String.format(Locale.ROOT, "%.2f", it).replace('.', ',') },
    item.httpStatus?.let { "Status HTTP" to "$it" },
    item.responseMs?.let { "Resposta" to "$it ms" },
)

@Composable
fun ServersArea(section: AreaSection?, data: Data, actions: Actions, open: (Sheet) -> Unit) {
    if (section == AreaSection.ServersDownloads) DownloadsArea(data.downloads, actions.home.downloads) else OnlineServers(data, actions, open)
}

@Composable
private fun OnlineServers(data: Data, actions: Actions, open: (Sheet) -> Unit) {
    val state = data.state ?: return
    ScrollingArea {
        when (val view = data.servers) {
            ServersView.Loading -> LoadingIndicator()
            is ServersView.Missing -> {
                Block(Modifier.fillMaxWidth()) {
                    BlockHeader("Servidores", Icons.Outlined.Dns)
                    SupportingText(view.reason)
                }
                if (state.services.isNotEmpty()) ServicesCard(state.services, actions.servers.service)
            }
            is ServersView.Ready -> ReadyServers(view.servers, open)
        }
    }
}

@Composable
private fun ReadyServers(servers: Servers, open: (Sheet) -> Unit) {
    if (servers.items.isEmpty()) {
        Block(Modifier.fillMaxWidth()) { Empty(NO_SERVERS) }
        return
    }
    ServersFocus(servers, servers.items.firstOrNull { it.isFailed }, open)
    servers.groups.filter { it.items.isNotEmpty() }.forEach { group ->
        BlockHeader("${group.title} · ${group.items.size}")
        TwoColumnGrid(group.items, spacing = BlockSpacing) { item, modifier -> ServerBlock(item, modifier) { open(Sheet.Server(item.key)) } }
    }
}

@Composable
private fun ServersFocus(servers: Servers, failed: ServerItem?, open: (Sheet) -> Unit) {
    if (failed != null) {
        Focus(
            label = "Fora do ar",
            title = "${failed.name} não responde",
            supporting = failed.text.ifBlank { null },
            danger = true,
            secondaryAction = "Ver detalhes" to { open(Sheet.Server(failed.key)) },
        )
    } else {
        Focus(label = "Tudo no ar", title = serversOnlineText(servers), labelColor = colors.good)
    }
}

@Composable
private fun ServerBlock(item: ServerItem, modifier: Modifier, onClick: () -> Unit) {
    val c = colors
    val (label, tone) = serverState(item)
    Block(
        modifier,
        onClick = onClick,
        border = if (item.isFailed) mix(c.danger, c.border, 0.4f) else c.border,
        spacing = 8.dp,
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Dot(toneColor(tone))
            Text(
                serverKindText(item),
                style = MaterialTheme.typography.labelMedium,
                color = c.ink3,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        Text(item.name, style = MaterialTheme.typography.titleMedium.copy(fontSize = 15.sp), color = c.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
        SupportingText(item.text, lines = 2)
        Spacer(Modifier.weight(1f))
        StatusTag(label, tone)
    }
}

@Composable
fun ServerDetailSheet(key: String, data: Data, actions: Actions, close: () -> Unit) {
    val item = (data.servers as? ServersView.Ready)?.servers?.items?.firstOrNull { it.key == key }
    if (item == null) {
        BaseSheet("Servidor", close) { Empty("Este servidor não está mais na lista.") }
        return
    }
    ServerDetail(item, actions.servers, close)
}

@Composable
internal fun ServerDetail(item: ServerItem, actions: ServerActions, close: () -> Unit) {
    val uri = LocalUriHandler.current
    val url = item.url?.takeIf { item.type == ServerKind.HTTP }
    BaseSheet(
        item.name,
        close,
        footer = if (url == null) null else {
            { ActionButton("Abrir no navegador", { uri.openUri(url) }, Modifier.weight(1f), type = ButtonType.Filled, icon = Icons.AutoMirrored.Outlined.OpenInNew) }
        },
    ) {
        ServerFacts(item)
        if (item.containers.isNotEmpty()) ServerContainers(item)
        if (item.canControl) ServerButtons(item, actions, close)
    }
}

@Composable
private fun ServerFacts(item: ServerItem) {
    val (label, tone) = serverState(item)
    Column {
        ListRow("Estado", sub = item.text.ifBlank { null }, trailing = { StatusTag(label, tone) })
        serverFacts(item).forEach { (name, value) -> ListRow(name, data = value, first = false) }
    }
}

@Composable
private fun ServerContainers(item: ServerItem) {
    SheetSubtitle("Contêineres · ${item.containers.size}")
    Column {
        item.containers.forEachIndexed { i, container ->
            ListRow(container.name, sub = container.image, data = container.status, icon = Icons.Outlined.ViewInAr, first = i == 0)
        }
    }
}

@Composable
private fun ServerButtons(item: ServerItem, actions: ServerActions, close: () -> Unit) {
    val buttons = item.actions.mapNotNull { action -> SERVER_ACTION_LABELS[action]?.let { action to it } }
    buttons.chunked(2).forEach { pair ->
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            pair.forEach { (action, label) ->
                val type = if (action == ServerAction.TURN_OFF) ButtonType.Danger else ButtonType.Soft
                ActionButton(label, { close(); actions.act(item, action) }, Modifier.weight(1f), type = type)
            }
            if (pair.size == 1) Spacer(Modifier.weight(1f))
        }
    }
}

@Composable
fun QuestionDialog(asking: Asking, actions: ServerActions) {
    val c = colors
    val body = SERVER_CONFIRM_TEXTS[asking.action]
    AlertDialog(
        onDismissRequest = actions.dismiss,
        title = { Text(asking.question.text, style = MaterialTheme.typography.titleLarge) },
        text = if (body == null) null else { { Text(body, style = MaterialTheme.typography.bodyLarge, color = c.ink2) } },
        confirmButton = { ActionButton(asking.question.button, { actions.confirm(asking) }, type = ButtonType.Danger) },
        dismissButton = { ActionButton("Agora não", actions.dismiss, type = ButtonType.Text) },
        containerColor = c.surface,
    )
}
