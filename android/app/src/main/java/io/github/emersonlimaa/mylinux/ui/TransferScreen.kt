package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Send
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Computer
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.DeleteSweep
import androidx.compose.material.icons.rounded.PhoneAndroid
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.emersonlimaa.mylinux.TransferView
import io.github.emersonlimaa.mylinux.net.TransferItem
import java.time.Instant
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter

internal const val FROM_PHONE = "phone"
internal const val TRANSFER_IMAGE_KEY = "transfer"

data class TransferActions(
    val open: () -> Unit = {},
    val close: () -> Unit = {},
    val sendNow: () -> Unit = {},
    val setAuto: (Boolean) -> Unit = {},
    val copy: (TransferItem) -> Unit = {},
    val share: (TransferItem) -> Unit = {},
    val toPc: (TransferItem) -> Unit = {},
    val delete: (TransferItem) -> Unit = {},
    val clear: () -> Unit = {},
)

private val CLOCK = DateTimeFormatter.ofPattern("HH:mm")
private val DAY = DateTimeFormatter.ofPattern("dd/MM")

internal val TransferItem.isImage: Boolean
    get() = type == TransferItem.TYPE_IMAGE

internal val TransferItem.fromPhone: Boolean
    get() = source == FROM_PHONE

internal fun transferWhen(ms: Long, now: ZonedDateTime = ZonedDateTime.now()): String {
    val moment = Instant.ofEpochMilli(ms).atZone(now.zone)
    val day = moment.toLocalDate()
    val today = now.toLocalDate()
    return when (day) {
        today -> moment.format(CLOCK)
        today.minusDays(1) -> "ontem ${moment.format(CLOCK)}"
        else -> "${moment.format(DAY)} ${moment.format(CLOCK)}"
    }
}

internal fun transferLine(item: TransferItem, now: ZonedDateTime = ZonedDateTime.now()): String {
    val parts = mutableListOf(if (item.fromPhone) "Celular" else "PC", transferWhen(item.created, now))
    if (item.isImage) parts += sizeText(item.size)
    return parts.joinToString(" · ")
}

internal fun transferHeadline(item: TransferItem): String =
    if (item.isImage) "Imagem" else item.text.trim().replace(Regex("\\s+"), " ").ifEmpty { "(texto em branco)" }

internal fun transferImageKey(item: TransferItem) = "$TRANSFER_IMAGE_KEY:${item.id}"

private fun originIcon(item: TransferItem) = if (item.fromPhone) Icons.Rounded.PhoneAndroid else Icons.Rounded.Computer

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TransferScreen(
    view: TransferView,
    autoSend: Boolean,
    actions: TransferActions,
    framed: Boolean = true,
    now: ZonedDateTime = ZonedDateTime.now(),
) {
    var askClear by remember { mutableStateOf(false) }
    val list = (view as? TransferView.Ready)?.list
    FullScreen(actions.close, framed) {
        Scaffold(
            containerColor = MaterialTheme.colorScheme.background,
            topBar = {
                TopAppBar(
                    title = { Text("Área de transferência") },
                    navigationIcon = { IconButton(onClick = actions.close) { Icon(Icons.Rounded.Close, contentDescription = "Fechar") } },
                    actions = {
                        if (list != null && list.items.isNotEmpty()) {
                            IconButton(onClick = { askClear = true }) { Icon(Icons.Rounded.DeleteSweep, contentDescription = "Limpar tudo") }
                        }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
                )
            },
        ) { padding ->
            when (view) {
                TransferView.Loading -> Box(Modifier.padding(padding).fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(Modifier.size(28.dp), strokeWidth = 2.dp)
                }
                is TransferView.Missing -> Column(Modifier.padding(padding).padding(ScreenPadding)) { Note(view.reason) }
                is TransferView.Ready -> LazyColumn(
                    Modifier.padding(padding).fillMaxSize(),
                    contentPadding = ScreenPadding,
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    item(key = "send") { AutoSendSection(autoSend, actions) }
                    if (!view.list.storing) {
                        item(key = "paused") { Note("O PC não está guardando o que é copiado nele. Para guardar, ligue \"Guardar o que eu copio no PC\" em PC › Transferência, no MyLinux do PC.") }
                    }
                    if (view.list.items.isEmpty()) {
                        item(key = "empty") {
                            Note("Nada copiado ainda. O que você copiar no PC aparece aqui; daqui, toque em Copiar para colar no celular.")
                        }
                    }
                    items(view.list.items, key = { it.id }) { item -> TransferRow(item, actions, now) }
                }
            }
        }
    }
    if (askClear) {
        AlertDialog(
            onDismissRequest = { askClear = false },
            title = { Text("Limpar a área de transferência?") },
            text = { Text("Tudo o que está na lista sai do PC e do celular. O que está copiado agora continua copiado.") },
            confirmButton = { TextButton(onClick = { askClear = false; actions.clear() }) { Text("Limpar") } },
            dismissButton = { TextButton(onClick = { askClear = false }) { Text("Cancelar") } },
        )
    }
}

@Composable
private fun AutoSendSection(autoSend: Boolean, actions: TransferActions) {
    Section {
        Line(
            "Mandar ao PC ao abrir o app",
            "Vai sozinho o que você copiar aqui. Senha nunca vai.",
            trailing = { Switch(checked = autoSend, onCheckedChange = actions.setAuto) },
        )
        Row(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
            PrimaryButton("Mandar o que copiei", actions.sendNow, icon = Icons.AutoMirrored.Rounded.Send)
        }
    }
}

@Composable
private fun TransferRow(item: TransferItem, actions: TransferActions, now: ZonedDateTime) {
    Surface(shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.surfaceContainer, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(start = 16.dp, end = 8.dp, top = 14.dp, bottom = 6.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(originIcon(item), contentDescription = null, modifier = Modifier.size(16.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
                Spacer(Modifier.width(6.dp))
                Text(transferLine(item, now), style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Spacer(Modifier.size(8.dp))
            if (item.isImage) {
                RemoteImage(
                    transferImageKey(item),
                    Modifier.padding(end = 8.dp).fillMaxWidth().height(180.dp).clip(RoundedCornerShape(12.dp)),
                    scale = ContentScale.Fit,
                )
            } else {
                Text(
                    item.text.trimEnd() + if (item.complete) "" else "…",
                    style = MaterialTheme.typography.bodyMedium,
                    maxLines = 6,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.padding(end = 8.dp),
                )
            }
            TransferRowActions(item, actions)
        }
    }
}

@Composable
private fun TransferRowActions(item: TransferItem, actions: TransferActions) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        TextButton(onClick = { actions.copy(item) }) {
            Icon(Icons.Rounded.ContentCopy, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(6.dp))
            Text("Copiar")
        }
        if (item.isImage) {
            IconButton(onClick = { actions.share(item) }) { Icon(Icons.Rounded.Share, contentDescription = "Compartilhar") }
        }
        IconButton(onClick = { actions.toPc(item) }) { Icon(Icons.Rounded.Computer, contentDescription = "Pôr na área de transferência do PC") }
        Spacer(Modifier.weight(1f))
        IconButton(onClick = { actions.delete(item) }) { Icon(Icons.Rounded.DeleteOutline, contentDescription = "Apagar") }
    }
}
