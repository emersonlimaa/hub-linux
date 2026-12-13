package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.interaction.DragInteraction
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.net.ClaudeDetail
import io.github.emersonlimaa.mylinux.net.ClaudeItem
import io.github.emersonlimaa.mylinux.net.ClaudeMessage
import io.github.emersonlimaa.mylinux.net.ClaudeSession
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

data class ClaudeActions(
    val open: (ClaudeSession) -> Unit = {},
    val close: () -> Unit = {},
    val reply: (text: String, followUp: Boolean, onDone: (sent: Boolean) -> Unit) -> Unit = { _, _, _ -> },
    val shown: () -> Unit = {},
    val setAlerts: (Boolean) -> Unit = {},
)

private fun instant(iso: String?): Instant? {
    val text = iso?.trim()?.takeIf { it.isNotEmpty() } ?: return null
    return runCatching { OffsetDateTime.parse(text).toInstant() }.getOrNull()
}

internal fun agoText(iso: String?, now: Instant = Instant.now(), zone: ZoneId = ZoneId.systemDefault()): String {
    val at = instant(iso) ?: return ""
    val seconds = now.epochSecond - at.epochSecond
    return when {
        seconds < 60 -> "agora"
        seconds < 3600 -> "há ${seconds / 60} min"
        seconds < 86_400 -> "há ${seconds / 3600} h"
        else -> DateTimeFormatter.ofPattern("dd/MM HH:mm").format(at.atZone(zone))
    }
}

internal fun clockOf(iso: String?, now: Instant = Instant.now(), zone: ZoneId = ZoneId.systemDefault()): String {
    val at = instant(iso)?.atZone(zone) ?: return ""
    val today = now.atZone(zone).toLocalDate()
    return DateTimeFormatter.ofPattern(if (at.toLocalDate() == today) "HH:mm" else "dd/MM HH:mm").format(at)
}

internal fun messageState(message: ClaudeMessage, now: Instant = Instant.now()): String {
    if (!message.isDelivered) return "Esperando a sessão pegar"
    val at = clockOf(message.delivered, now).let { if (it.isEmpty()) "" else " às $it" }
    return if (message.via == "resumed") "Entregue numa rodada nova$at" else "Entregue ao Claude$at"
}

internal fun waitingText(count: Int): String = if (count == 1) "1 mensagem esperando" else "$count mensagens esperando"

internal sealed interface ClaudeEntry {
    val key: String

    data class Said(val item: ClaudeItem) : ClaudeEntry {
        override val key get() = "i${item.n}"
    }

    data class Steps(val steps: List<ClaudeItem>) : ClaudeEntry {
        override val key get() = "p${steps.first().n}"
    }

    data class Sent(val message: ClaudeMessage) : ClaudeEntry {
        override val key get() = "m${message.id}"
    }
}

internal fun timeline(detail: ClaudeDetail): List<ClaudeEntry> = groupSteps(inOrder(detail))

private fun inOrder(detail: ClaudeDetail): List<ClaudeEntry> {
    val sent = detail.messages
    val items = detail.items.filterNot { item -> item.type == FROM_MYLINUX && sent.any { carries(item, it) } }
    val delivered = ArrayDeque(sent.filter { it.isDelivered }.sortedBy { deliveredAt(it) })
    val entries = mutableListOf<ClaudeEntry>()
    for (item in items) {
        val at = instant(item.time)
        while (at != null && delivered.isNotEmpty() && deliveredAt(delivered.first()) <= at) {
            entries += ClaudeEntry.Sent(delivered.removeFirst())
        }
        entries += ClaudeEntry.Said(item)
    }
    delivered.forEach { entries += ClaudeEntry.Sent(it) }
    sent.filterNot { it.isDelivered }.forEach { entries += ClaudeEntry.Sent(it) }
    return entries
}

private fun deliveredAt(message: ClaudeMessage): Instant = instant(message.delivered ?: message.created) ?: Instant.MIN

private fun groupSteps(entries: List<ClaudeEntry>): List<ClaudeEntry> {
    val grouped = mutableListOf<ClaudeEntry>()
    for (entry in entries) {
        val step = (entry as? ClaudeEntry.Said)?.item?.takeIf { it.type == "step" }
        val last = grouped.lastOrNull()
        when {
            step == null -> grouped += entry
            last is ClaudeEntry.Steps -> grouped[grouped.lastIndex] = ClaudeEntry.Steps(last.steps + step)
            else -> grouped += ClaudeEntry.Steps(listOf(step))
        }
    }
    return grouped
}

private fun plain(text: String): String = text.trim().replace(Regex("\\s+"), " ")

private fun carries(item: ClaudeItem, message: ClaudeMessage): Boolean {
    val said = plain(item.text)
    val sent = plain(message.text)
    if (sent.isEmpty() || said.isEmpty()) return false
    return said.contains(sent) || (said.endsWith("…") && sent.startsWith(said.dropLast(1).trimEnd()))
}

private const val FROM_MYLINUX = "mylinux"

private val SPEAKER = mapOf("you" to "Você", FROM_MYLINUX to "Você, pelo MyLinux", "claude" to "Claude")

private val WaitDark = Color(0xFFF2C14E)
private val WaitStripeLight = Color(0xFFD99A1E)
private val WaitTextLight = Color(0xFF7A5300)
private val OnTextLight = Color(0xFF1B7A36)

private class Tone(val label: String, val stripe: Color, val text: Color, val chip: Color, val live: Boolean)

@Composable
private fun toneOf(session: ClaudeSession): Tone {
    val scheme = MaterialTheme.colorScheme
    val dark = scheme.background.luminance() < 0.5f
    return when (session.state) {
        "working", "running" ->
            Tone("Trabalhando", OnColor, if (dark) OnColor else OnTextLight, OnColor.copy(alpha = if (dark) 0.16f else 0.14f), live = true)
        "stopped" -> {
            val stripe = if (dark) WaitDark else WaitStripeLight
            Tone("Esperando você", stripe, if (dark) WaitDark else WaitTextLight, stripe.copy(alpha = if (dark) 0.16f else 0.18f), live = false)
        }
        "finished" -> Tone("Terminou", scheme.outline, scheme.onSurfaceVariant, scheme.surfaceContainerHighest, live = false)
        else -> Tone(session.stateText.ifBlank { session.state }, scheme.outline, scheme.onSurfaceVariant, scheme.surfaceContainerHighest, live = false)
    }
}

@Composable
private fun Tag(text: String, color: Color, background: Color, dot: Color? = null, strong: Boolean = false) {
    Row(
        Modifier.clip(CircleShape).background(background).padding(horizontal = 10.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (dot != null) {
            StatusDot(dot, size = 6.dp)
            Spacer(Modifier.width(6.dp))
        }
        Text(
            text,
            style = MaterialTheme.typography.labelMedium.copy(fontWeight = if (strong) FontWeight.SemiBold else FontWeight.Medium),
            color = color,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun SessionTags(session: ClaudeSession, tone: Tone, modifier: Modifier = Modifier) {
    val scheme = MaterialTheme.colorScheme
    FlowRow(modifier, horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Tag(tone.label, tone.text, tone.chip, dot = tone.stripe.takeIf { tone.live }, strong = true)
        if (session.folder.isNotBlank()) Tag(session.folder, scheme.onSurface, scheme.surfaceContainerHighest)
        if (session.type == "run") Tag("sem janela", scheme.onSurfaceVariant, scheme.surfaceContainerHighest)
        if (session.waiting > 0) Tag(waitingText(session.waiting), scheme.onSurfaceVariant, scheme.surfaceContainerHighest)
    }
}

private val Mono = FontFamily.Monospace

@Composable
private fun timeStyle() = MaterialTheme.typography.labelMedium.copy(fontFeatureSettings = "tnum")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ClaudeScreen(
    detail: ClaudeDetail?,
    opened: ClaudeSession?,
    sending: Boolean,
    actions: ClaudeActions,
    framed: Boolean = true,
) {
    val session = detail?.session ?: opened
    val scheme = MaterialTheme.colorScheme
    FullScreen(actions.close, framed, true) {
        Scaffold(
            containerColor = scheme.background,
            topBar = { Header(session, actions.close) },
            bottomBar = { ReplyBox(detail?.delivery.orEmpty(), sending, actions) },
        ) { padding ->
            if (detail == null) {
                Box(Modifier.padding(padding).fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(Modifier.size(28.dp), strokeWidth = 2.dp, color = scheme.onSurface)
                }
            } else {
                Conversation(detail, sending, padding)
            }
        }
    }
}

@Composable
private fun Conversation(detail: ClaudeDetail, sending: Boolean, padding: PaddingValues) {
    val list = rememberLazyListState()
    val scope = rememberCoroutineScope()
    val entries = remember(detail) { timeline(detail) }
    val working = detail.session.busy
    val count = entries.size + 1 + (if (working) 1 else 0)
    val stepsInLastGroup = (entries.lastOrNull() as? ClaudeEntry.Steps)?.steps?.size ?: 0
    var follow by remember { mutableStateOf(true) }
    var unseen by remember { mutableStateOf(false) }
    FollowOnlyAfterDrag(list) { atEnd ->
        follow = atEnd
        if (atEnd) unseen = false
    }
    LaunchedEffect(count, stepsInLastGroup, sending) {
        if (sending) follow = true
        if (follow) {
            unseen = false
            list.scrollToItem(count - 1)
        } else {
            unseen = true
        }
    }
    Box(Modifier.padding(padding).fillMaxSize()) {
        LazyColumn(
            Modifier.fillMaxSize(),
            state = list,
            contentPadding = ScreenPadding,
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            if (entries.isEmpty()) item(key = "empty") { Note("Nada para mostrar ainda.") }
            items(entries, key = { it.key }) { entry ->
                when (entry) {
                    is ClaudeEntry.Said -> ClaudeItemRow(entry.item)
                    is ClaudeEntry.Steps -> StepsRow(entry.steps)
                    is ClaudeEntry.Sent -> MessageRow(entry.message)
                }
            }
            if (working) item(key = "working") { WorkingRow() }
            item(key = "end") { Spacer(Modifier.height(4.dp)) }
        }
        if (unseen && !follow) {
            SoftButton(
                "Novo",
                {
                    follow = true
                    unseen = false
                    scope.launch { list.animateScrollToItem(count - 1) }
                },
                Modifier.align(Alignment.BottomCenter).padding(bottom = 12.dp),
                icon = Icons.Rounded.KeyboardArrowDown,
            )
        }
    }
}

@Composable
private fun FollowOnlyAfterDrag(list: LazyListState, onSettled: (atEnd: Boolean) -> Unit) {
    val settled by rememberUpdatedState(onSettled)
    val atEnd by remember {
        derivedStateOf {
            val info = list.layoutInfo
            val last = info.visibleItemsInfo.lastOrNull()?.index ?: -1
            last < 0 || last >= info.totalItemsCount - 2
        }
    }
    LaunchedEffect(list) {
        var dragged = false
        launch { list.interactionSource.interactions.collect { if (it is DragInteraction.Start) dragged = true } }
        snapshotFlow { list.isScrollInProgress }.collect { scrolling ->
            if (!scrolling && dragged) {
                dragged = false
                withFrameNanos { }
                settled(atEnd)
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun Header(session: ClaudeSession?, close: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Column(Modifier.fillMaxWidth().background(scheme.background)) {
        Row(
            Modifier.fillMaxWidth().windowInsetsPadding(TopAppBarDefaults.windowInsets)
                .padding(start = 4.dp, end = 16.dp, top = 6.dp, bottom = 12.dp),
            verticalAlignment = Alignment.Top,
        ) {
            IconButton(onClick = close) { Icon(Icons.Rounded.Close, contentDescription = "Fechar") }
            Column(Modifier.weight(1f).padding(start = 4.dp, top = 8.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = Alignment.Top) {
                    Text(session?.name ?: "Claude", style = MaterialTheme.typography.titleLarge, maxLines = 2, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f))
                    val ago = agoText(session?.activity)
                    if (ago.isNotEmpty()) {
                        Spacer(Modifier.width(12.dp))
                        Text(ago, style = timeStyle(), color = scheme.onSurfaceVariant, maxLines = 1, modifier = Modifier.padding(top = 6.dp))
                    }
                }
                if (session != null) SessionTags(session, toneOf(session))
            }
        }
        HorizontalDivider(color = scheme.outlineVariant)
    }
}

@Composable
private fun Bubble(label: String, time: String, mine: Boolean, content: @Composable ColumnScope.() -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Surface(
        shape = MaterialTheme.shapes.medium,
        color = if (mine) scheme.surfaceContainerHighest else scheme.surfaceContainer,
        border = if (mine) null else BorderStroke(1.dp, scheme.outline),
        modifier = Modifier.fillMaxWidth().padding(start = if (mine) 40.dp else 0.dp, end = if (mine) 0.dp else 40.dp, top = 4.dp, bottom = 4.dp),
    ) {
        Column(Modifier.padding(start = 14.dp, end = 14.dp, top = 10.dp, bottom = 12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(label.uppercase(), style = MaterialTheme.typography.labelSmall.copy(letterSpacing = 1.sp), color = scheme.onSurfaceVariant,
                    modifier = Modifier.weight(1f))
                if (time.isNotEmpty()) Text(time, style = MaterialTheme.typography.labelSmall.copy(fontFeatureSettings = "tnum"), color = scheme.onSurfaceVariant)
            }
            Spacer(Modifier.height(6.dp))
            content()
        }
    }
}

@Composable
private fun ClaudeItemRow(item: ClaudeItem) {
    if (item.type == "step") {
        StepLine(item)
        return
    }
    Bubble(SPEAKER[item.type] ?: "", clockOf(item.time), mine = item.type != "claude") {
        if (item.type == "claude") MarkdownText(item.text) else Text(item.text, style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
private fun MarkdownText(text: String) {
    val scheme = MaterialTheme.colorScheme
    val styles = remember(scheme) {
        MarkdownStyles(
            code = SpanStyle(fontFamily = Mono, background = scheme.surfaceContainerHighest),
            link = SpanStyle(color = scheme.primary, textDecoration = TextDecoration.Underline),
        )
    }
    Text(remember(text, styles) { markdown(text, styles) }, style = MaterialTheme.typography.bodyMedium)
}

@Composable
private fun WorkingRow() {
    val scheme = MaterialTheme.colorScheme
    Row(Modifier.fillMaxWidth().padding(start = 6.dp, top = 6.dp, bottom = 2.dp), verticalAlignment = Alignment.CenterVertically) {
        CircularProgressIndicator(Modifier.size(12.dp), strokeWidth = 1.5.dp, color = scheme.onSurfaceVariant)
        Spacer(Modifier.width(10.dp))
        Text("Claude trabalhando…", style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
    }
}

@Composable
private fun StepLine(item: ClaudeItem) {
    val scheme = MaterialTheme.colorScheme
    Row(Modifier.fillMaxWidth().padding(start = 4.dp, end = 4.dp, top = 2.dp, bottom = 2.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, contentDescription = null, tint = scheme.onSurfaceVariant, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(6.dp))
        Text(item.text, style = MaterialTheme.typography.bodySmall.copy(fontFamily = Mono), color = scheme.onSurfaceVariant, maxLines = 1,
            overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        Spacer(Modifier.width(8.dp))
        Text(clockOf(item.time), style = MaterialTheme.typography.labelSmall.copy(fontFeatureSettings = "tnum"), color = scheme.onSurfaceVariant)
    }
}

@Composable
private fun StepsRow(steps: List<ClaudeItem>) {
    val scheme = MaterialTheme.colorScheme
    var expanded by rememberSaveable(steps.first().n) { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth()) {
        if (steps.size > 2) {
            Text(
                if (expanded) "Esconder os passos" else "Mais ${steps.size - 1} passos antes",
                style = MaterialTheme.typography.labelMedium,
                color = scheme.onSurfaceVariant,
                modifier = Modifier.clip(MaterialTheme.shapes.small)
                    .toggleable(value = expanded, role = Role.Button, onValueChange = { expanded = it })
                    .padding(start = 26.dp, end = 10.dp, top = 6.dp, bottom = 6.dp),
            )
        }
        (if (expanded || steps.size <= 2) steps else steps.takeLast(1)).forEach { StepLine(it) }
    }
}

@Composable
private fun MessageRow(message: ClaudeMessage) {
    val scheme = MaterialTheme.colorScheme
    Bubble("Você, pelo MyLinux", clockOf(message.created), mine = true) {
        Text(message.text, style = MaterialTheme.typography.bodyMedium)
        Spacer(Modifier.height(6.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            StatusDot(if (message.isDelivered) scheme.onSurfaceVariant else scheme.onSurface, size = 6.dp)
            Spacer(Modifier.width(8.dp))
            Text(messageState(message), style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun ReplyBox(note: String, sending: Boolean, actions: ClaudeActions) {
    var text by rememberSaveable { mutableStateOf("") }
    var writing by remember { mutableStateOf(false) }
    val scheme = MaterialTheme.colorScheme
    val canSend = text.isNotBlank() && !sending
    val send = { followUp: Boolean ->
        val typed = text.trim()
        if (typed.isNotEmpty() && !sending) actions.reply(typed, followUp) { sent -> if (sent) text = "" }
    }
    Column(Modifier.fillMaxWidth().background(scheme.background).imePadding().navigationBarsPadding()) {
        HorizontalDivider(color = scheme.outlineVariant)
        Column(Modifier.padding(start = 16.dp, end = 16.dp, top = 10.dp, bottom = 10.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(
                value = text,
                onValueChange = { text = it },
                placeholder = { Text("Escreva para o Claude") },
                minLines = 1,
                maxLines = 4,
                shape = MaterialTheme.shapes.medium,
                colors = OutlinedTextFieldDefaults.colors(
                    unfocusedContainerColor = scheme.surfaceContainer,
                    focusedContainerColor = scheme.surfaceContainer,
                    unfocusedBorderColor = scheme.outline,
                    focusedBorderColor = scheme.onSurfaceVariant,
                ),
                modifier = Modifier.fillMaxWidth().onFocusChanged { writing = it.isFocused },
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                SoftButton("Seguir para outra coisa", { send(true) }, Modifier.weight(1f), enabled = canSend)
                PrimaryButton("Responder", { send(false) }, enabled = canSend)
            }
            if (note.isNotBlank() && !writing) Text(note, style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
        }
    }
}
