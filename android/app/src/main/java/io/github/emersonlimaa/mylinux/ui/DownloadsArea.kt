package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.ExpandLess
import androidx.compose.material.icons.outlined.ExpandMore
import androidx.compose.material.icons.outlined.Storage
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.net.DownloadCounts
import io.github.emersonlimaa.mylinux.net.DownloadSource
import io.github.emersonlimaa.mylinux.net.DownloadsSummary
import io.github.emersonlimaa.mylinux.net.PcDownload
import io.github.emersonlimaa.mylinux.net.PcDownloads

internal object DownloadState {
    const val RUNNING = "running"
    const val QUEUED = "queued"
    const val PAUSED = "paused"
    const val COMPLETED = "completed"
    const val FAILED = "failed"
}

internal object DownloadAction {
    const val PAUSE = "pause"
    const val RESUME = "resume"
    const val REMOVE = "remove"
}

internal const val NO_SOURCES = "Nenhum gerenciador de downloads no PC. Conecte o qBittorrent, o Transmission ou o aria2 " +
    "na página Downloads do MyLinux no PC."
internal const val SOURCES_INFO = "Os gerenciadores de downloads que o MyLinux do PC acompanha. Para pôr ou tirar um, " +
    "use a página Downloads no PC."
private const val QUEUE_SHOWN = 5

private val SOURCE_KINDS = mapOf("qbittorrent" to "qBittorrent", "transmission" to "Transmission", "aria2" to "aria2")

private class ButtonLook(val icon: ImageVector, val verb: String)

private val ACTION_BUTTONS = mapOf(
    DownloadAction.PAUSE to ButtonLook(Icons.Rounded.Pause, "Pausar"),
    DownloadAction.RESUME to ButtonLook(Icons.Rounded.PlayArrow, "Retomar"),
    DownloadAction.REMOVE to ButtonLook(Icons.Rounded.Close, "Tirar da lista"),
)

data class DownloadActions(val act: (String, String) -> Unit = { _, _ -> })

internal val DownloadCounts.waiting: Int
    get() = queue + paused

internal fun leftHeadline(summary: DownloadsSummary): String {
    if (summary.counts.downloading + summary.counts.waiting == 0) return "Nada baixando agora"
    if (summary.remaining <= 0 && summary.unsized > 0) return "Tamanho ainda desconhecido"
    return "Faltam ${sizeText(summary.remaining)}"
}

internal fun leftLine(summary: DownloadsSummary): String {
    val counts = summary.counts
    val parts = mutableListOf<String>()
    if (counts.downloading > 0) parts += "${countText(counts.downloading)} baixando"
    if (counts.queue > 0) parts += "${countText(counts.queue)} na fila"
    if (counts.paused > 0) parts += plural(counts.paused, "pausado", "pausados")
    if (summary.unsized > 0 && summary.remaining > 0) parts += "${countText(summary.unsized)} ainda sem tamanho"
    val speed = summary.speed ?: 0.0
    if (speed > 0) {
        parts += speedText(speed)
        if (summary.unsized == 0 && summary.remaining > 0) parts += "uns ${durationText((summary.remaining / speed).toLong())}"
    }
    if (parts.isEmpty()) {
        if (counts.completed > 0) parts += plural(counts.completed, "concluído", "concluídos")
        if (counts.failed > 0) parts += "${countText(counts.failed)} com erro"
    }
    return parts.joinToString(" · ")
}

private fun amountText(download: PcDownload): String? {
    val done = download.downloaded
    val total = download.total
    return when {
        done != null && total != null && total > 0 -> "${sizeText(done)} de ${sizeText(total)}"
        done != null -> sizeText(done)
        download.fraction != null -> "${Math.round(download.fraction * 100)}%"
        else -> null
    }
}

private fun runningParts(download: PcDownload): List<String?> {
    val moving = (download.speed ?: 0.0) > 0
    return listOf(
        amountText(download) ?: "Começando…",
        speedText(download.speed),
        download.eta?.takeIf { moving }?.let { "falta ${clockText(it)}" },
        download.message,
    )
}

internal fun downloadLine(download: PcDownload, withSource: Boolean = true): String {
    val parts = when (download.state) {
        DownloadState.RUNNING -> runningParts(download)
        DownloadState.QUEUED -> listOf("Na fila", download.total?.let(::sizeText))
        DownloadState.PAUSED -> listOf("Pausado", amountText(download))
        DownloadState.COMPLETED -> listOf(download.message ?: "Concluído", download.total?.let(::sizeText))
        DownloadState.FAILED -> listOf(download.message ?: "Deu erro")
        else -> listOf("Cancelado")
    }
    return (listOf(download.sourceName.takeIf { withSource }) + parts).filterNot { it.isNullOrBlank() }.joinToString(" · ")
}

internal fun fraction(download: PcDownload): Float? {
    val done = download.downloaded
    val total = download.total
    return when {
        done != null && total != null && total > 0 -> done.toFloat() / total
        download.fraction != null -> download.fraction.toFloat()
        else -> null
    }
}

internal fun sourceLine(source: DownloadSource): String {
    val kind = (SOURCE_KINDS[source.kind] ?: source.kind).takeUnless { it.equals(source.name, ignoreCase = true) }.orEmpty()
    val status = when {
        !source.online -> source.error ?: "sem resposta"
        source.count == 0 -> "nenhum download"
        else -> plural(source.count, "download", "downloads")
    }
    return listOf(kind, source.url, status).filter { it.isNotBlank() }.joinToString(" · ")
}

private fun downloadTag(download: PcDownload): Pair<String, StatusTone> = when (download.state) {
    DownloadState.RUNNING -> (fraction(download)?.let { "${Math.round(it * 100)}%" } ?: "Baixando") to StatusTone.Accent
    DownloadState.QUEUED -> "Na fila" to StatusTone.Neutral
    DownloadState.PAUSED -> "Pausado" to StatusTone.Warning
    DownloadState.COMPLETED -> "Pronto" to StatusTone.Good
    DownloadState.FAILED -> "Erro" to StatusTone.Danger
    else -> "Cancelado" to StatusTone.Neutral
}

private fun downloadStripe(download: PcDownload): StatusTone? = when (download.state) {
    DownloadState.RUNNING -> StatusTone.Accent
    DownloadState.COMPLETED -> StatusTone.Good
    DownloadState.FAILED -> StatusTone.Danger
    else -> null
}

@Composable
fun DownloadsArea(downloads: PcDownloads?, actions: DownloadActions) {
    ScrollingArea {
        when {
            downloads == null -> LoadingIndicator()
            downloads.sources.isEmpty() -> Block(Modifier.fillMaxWidth()) { Empty(NO_SOURCES) }
            else -> DownloadLists(downloads, actions)
        }
    }
}

@Composable
private fun DownloadLists(downloads: PcDownloads, actions: DownloadActions) {
    val rows = DownloadRows(actions, withSource = downloads.sources.size > 1)
    val waiting = downloads.queue.take(QUEUE_SHOWN)
    QueueSummary(downloads.summary)
    DownloadGroup("Baixando · ${countText(downloads.counts.downloading)}", downloads.downloading, rows)
    DownloadGroup("Na fila · ${countText(downloads.counts.waiting)}", waiting, rows) {
        val more = downloads.counts.waiting - waiting.size
        if (more > 0) SupportingText("E mais ${countText(more)}, na ordem em que vão baixar.")
    }
    if (downloads.finished.isNotEmpty()) FinishedDownloads(downloads.finished, rows)
    SourcesBlock(downloads.sources)
}

private class DownloadRows(val actions: DownloadActions, val withSource: Boolean)

@Composable
private fun QueueSummary(summary: DownloadsSummary) {
    Block(Modifier.fillMaxWidth()) {
        BlockHeader("Downloads do PC", Icons.Outlined.Download)
        Text(leftHeadline(summary), style = MaterialTheme.typography.titleLarge.copy(fontSize = 21.sp), color = colors.ink)
        leftLine(summary).takeIf { it.isNotEmpty() }?.let { SupportingText(it) }
    }
}

@Composable
private fun DownloadGroup(title: String, items: List<PcDownload>, rows: DownloadRows, footer: @Composable () -> Unit = {}) {
    if (items.isEmpty()) return
    Block(Modifier.fillMaxWidth()) {
        BlockHeader(title)
        Column { items.forEachIndexed { i, download -> DownloadRow(download, rows, i == 0) } }
        footer()
    }
}

@Composable
private fun FinishedDownloads(finished: List<PcDownload>, rows: DownloadRows) {
    var expanded by rememberSaveable { mutableStateOf(false) }
    Block(Modifier.fillMaxWidth()) {
        ListRow("Terminados · ${finished.size}", onClick = { expanded = !expanded }, trailing = { FoldIcon(expanded) })
        if (expanded) Column { finished.forEachIndexed { i, download -> DownloadRow(download, rows, i == 0) } }
    }
}

@Composable
internal fun FoldIcon(expanded: Boolean) {
    Icon(
        if (expanded) Icons.Outlined.ExpandLess else Icons.Outlined.ExpandMore,
        contentDescription = if (expanded) "Dobrar" else "Abrir",
        tint = colors.ink2,
    )
}

@Composable
private fun DownloadRow(download: PcDownload, rows: DownloadRows, first: Boolean) {
    val buttons = download.actions.mapNotNull { action -> ACTION_BUTTONS[action]?.let { action to it } }
    ListRow(
        download.title,
        sub = downloadLine(download, rows.withSource),
        stripe = downloadStripe(download),
        first = first,
        extra = { fraction(download)?.takeIf { download.state == DownloadState.RUNNING }?.let { LevelMeter(it, Modifier.padding(top = 6.dp)) } },
        trailing = {
            if (buttons.isEmpty()) {
                val (text, tone) = downloadTag(download)
                StatusTag(text, tone)
            } else {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    buttons.forEach { (action, look) ->
                        ActionIconButton(look.icon, "${look.verb} ${download.title}", { rows.actions.act(action, download.id) })
                    }
                }
            }
        },
    )
}

@Composable
private fun SourcesBlock(sources: List<DownloadSource>) {
    Block(Modifier.fillMaxWidth()) {
        BlockHeader("Gerenciadores de downloads", Icons.Outlined.Storage, info = SOURCES_INFO)
        Column {
            sources.forEachIndexed { i, source ->
                ListRow(
                    source.name,
                    sub = sourceLine(source),
                    stripe = StatusTone.Danger.takeIf { !source.online },
                    first = i == 0,
                    trailing = { StatusTag(if (source.online) "No ar" else "Sem resposta", if (source.online) StatusTone.Good else StatusTone.Danger) },
                )
            }
        }
    }
}
