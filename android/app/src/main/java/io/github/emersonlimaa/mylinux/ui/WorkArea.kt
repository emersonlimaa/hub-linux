package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.Checklist
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.Event
import androidx.compose.material.icons.outlined.ExpandLess
import androidx.compose.material.icons.outlined.ExpandMore
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.ClaudeView
import io.github.emersonlimaa.mylinux.net.ClaudeSession
import io.github.emersonlimaa.mylinux.net.ClaudeSessions
import io.github.emersonlimaa.mylinux.net.Task
import io.github.emersonlimaa.mylinux.net.Today
import io.github.emersonlimaa.mylinux.net.TodayItem

internal object TodayMark {
    const val DONE = "done"
    const val DISMISSED = "dismissed"
}

private const val RUN_TYPE = "run"
private const val STOPPED_STATE = "stopped"

data class TaskActions(
    val add: (String) -> Unit = {},
    val toggle: (String) -> Unit = {},
    val remove: (String) -> Unit = {},
)

internal fun todaySub(item: TodayItem): String = listOfNotNull(
    item.project.ifBlank { null },
    "esperando outra pessoa".takeIf { item.awaitsSomeone },
    "de outro dia".takeIf { !item.today },
).joinToString(" · ")

internal fun todayKind(item: TodayItem): Pair<String, StatusTone> = when {
    item.needsReply -> "Responder ao Claude" to StatusTone.Warning
    item.awaitsSomeone -> "Esperando outra pessoa" to StatusTone.Warning
    else -> "Fazer" to StatusTone.Neutral
}

internal fun unpushedText(projects: Int): String {
    val noun = if (projects == 1) "projeto" else "projetos"
    return "Commits sem push em $projects $noun."
}

internal fun <T> List<T>.collapsed(expanded: Boolean, limit: Int = 6, preview: Int = 5): List<T> =
    if (expanded || size <= limit) this else take(preview)

internal fun sessionState(session: ClaudeSession): Pair<String, StatusTone> = when {
    session.busy -> "Trabalhando" to StatusTone.Accent
    session.state == STOPPED_STATE -> "Esperando você" to StatusTone.Warning
    session.state == "finished" -> "Terminou" to StatusTone.Neutral
    else -> session.stateText.ifBlank { session.state.replaceFirstChar { it.uppercase() } } to StatusTone.Neutral
}

internal fun sessionsInOrder(sessions: ClaudeSessions): List<ClaudeSession> =
    sessions.sessions.sortedBy { if (it.busy) 0 else if (it.state == STOPPED_STATE) 1 else 2 }

@Composable
fun WorkArea(section: AreaSection?, data: Data, actions: Actions, open: (Sheet) -> Unit) {
    when (section) {
        AreaSection.WorkSessions -> Sessions(data, actions)
        AreaSection.WorkTasks -> Tasks(data.tasks, actions.tasks)
        else -> TodaySection(data.state?.today, actions, open)
    }
}

@Composable
private fun TodaySection(today: Today?, actions: Actions, open: (Sheet) -> Unit) {
    var showAll by rememberSaveable { mutableStateOf(false) }
    ScrollingArea {
        if (today == null) {
            Block(Modifier.fillMaxWidth()) { Empty("Atualize o MyLinux no PC para ver o que fazer hoje.") }
            return@ScrollingArea
        }
        val waiting = today.todo.filter { it.needsReply }
        val rest = today.todo.filterNot { it.needsReply }.sortedBy { if (it.today) 0 else 1 }
        if (waiting.isEmpty() && rest.isEmpty()) {
            Block(Modifier.fillMaxWidth()) { Empty("Nada para hoje. O que as sessões do Claude deixarem aparece aqui.") }
        }
        if (waiting.isNotEmpty()) {
            Block(Modifier.fillMaxWidth()) {
                BlockHeader("Esperando você · ${waiting.size}", Icons.Outlined.Notifications)
                Column { waiting.forEachIndexed { i, item -> TodayRow(item, i == 0, actions, open) } }
            }
        }
        if (rest.isNotEmpty()) {
            Block(Modifier.fillMaxWidth()) {
                BlockHeader("Para fazer · ${rest.size}", Icons.Outlined.Event)
                Column {
                    val shown = rest.collapsed(showAll)
                    shown.forEachIndexed { i, item -> TodayRow(item, i == 0, actions, open) }
                    if (shown.size < rest.size) SeeMore(rest.size - shown.size) { showAll = true }
                }
            }
        }
        if (today.unpushed > 0) SupportingText(unpushedText(today.unpushed))
    }
}

@Composable
private fun TodayRow(item: TodayItem, first: Boolean, actions: Actions, open: (Sheet) -> Unit) {
    ListRow(
        item.text,
        sub = todaySub(item),
        stripe = if (item.needsReply || item.awaitsSomeone) StatusTone.Warning else null,
        first = first,
        onClick = { open(Sheet.Task(item.id)) },
        trailing = { ActionIconButton(Icons.Rounded.Check, "Feito: ${item.text}", { actions.home.today(item.id, TodayMark.DONE) }) },
    )
}

@Composable
fun TaskSheet(id: String, data: Data, actions: Actions, close: () -> Unit) {
    val item = data.state?.today?.todo?.firstOrNull { it.id == id }
    if (item == null) {
        BaseSheet("Para hoje", close) { Empty("Este item já saiu da lista.") }
        return
    }
    BaseSheet(
        "Para hoje",
        close,
        footer = {
            ActionButton("Dispensar", { close(); actions.home.today(item.id, TodayMark.DISMISSED) }, Modifier.weight(1f))
            ActionButton("Feito", { close(); actions.home.today(item.id, TodayMark.DONE) }, Modifier.weight(1f), type = ButtonType.Filled)
        },
    ) {
        Text(item.text, style = MaterialTheme.typography.titleMedium.copy(fontSize = 17.sp), color = colors.ink)
        Column {
            ListRow("Projeto", data = item.project.ifBlank { "–" })
            ListRow("O que é", first = false, trailing = {
                val (kind, tone) = todayKind(item)
                StatusTag(kind, tone)
            })
            ListRow("Quando", data = if (item.today) "Hoje" else "De outro dia", first = false)
        }
        item.command?.takeIf { it.isNotBlank() }?.let { CommandBox(it) }
    }
}

@Composable
private fun CommandBox(command: String) {
    val c = colors
    val clipboard = LocalClipboardManager.current
    SheetSubtitle("Comando")
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(c.surface2).padding(start = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            command,
            style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace),
            color = c.ink2,
            modifier = Modifier.weight(1f).padding(vertical = 12.dp),
        )
        ActionIconButton(Icons.Outlined.ContentCopy, "Copiar o comando", { clipboard.setText(AnnotatedString(command)) })
    }
}

@Composable
private fun Sessions(data: Data, actions: Actions) {
    LaunchedEffect(Unit) { actions.claude.shown() }
    ScrollingArea {
        when (val view = data.claude) {
            ClaudeView.Loading -> LoadingIndicator()
            is ClaudeView.Missing -> Block(Modifier.fillMaxWidth()) { Empty(view.reason) }
            is ClaudeView.Ready -> {
                val sessions = view.sessions
                if (!sessions.hook && sessions.alert != null) {
                    Focus("Gancho desligado", "As mensagens ficam esperando", supporting = sessions.alert, labelColor = colors.warning)
                }
                SessionList(sessionsInOrder(sessions), actions.claude)
                Block(Modifier.fillMaxWidth()) {
                    ListRow(
                        "Avisos no celular",
                        sub = "Quando uma sessão espera você",
                        icon = Icons.Outlined.Notifications,
                        trailing = { ToggleSwitch(data.phoneAlerts, actions.claude.setAlerts, "Avisos no celular") },
                    )
                }
            }
        }
    }
}

@Composable
private fun SessionList(ordered: List<ClaudeSession>, actions: ClaudeActions) {
    var showAll by rememberSaveable { mutableStateOf(false) }
    Block(Modifier.fillMaxWidth()) {
        BlockHeader(
            "Sessões do Claude",
            Icons.Outlined.ChatBubbleOutline,
            info = "As sessões do Claude Code no PC: a faixa diz o estado. Abrir mostra a conversa e deixa responder daqui.",
        )
        if (ordered.isEmpty()) {
            Empty("Nenhuma sessão agora. As janelas abertas e as rodadas sem janela aparecem aqui.")
            return@Block
        }
        Column {
            val shown = ordered.collapsed(showAll)
            shown.forEachIndexed { i, session -> SessionRow(session, i == 0, actions) }
            if (shown.size < ordered.size) SeeMore(ordered.size - shown.size) { showAll = true }
        }
    }
}

@Composable
private fun SessionRow(session: ClaudeSession, first: Boolean, actions: ClaudeActions) {
    val (label, tone) = sessionState(session)
    ListRow(
        session.name,
        sub = listOf(session.folder, if (session.type == RUN_TYPE) "sem janela" else "", agoText(session.activity)).filter { it.isNotBlank() }.joinToString(" · "),
        stripe = tone.takeIf { it != StatusTone.Neutral },
        first = first,
        onClick = { actions.open(session) },
        trailing = { StatusTag(label, tone) },
    )
}

@Composable
private fun Tasks(tasks: List<Task>?, actions: TaskActions) {
    var text by rememberSaveable { mutableStateOf("") }
    val add = {
        if (text.isNotBlank()) {
            actions.add(text.trim())
            text = ""
        }
    }
    ScrollingArea {
        NewTaskField(text, onText = { text = it }, onAdd = add)
        when {
            tasks == null -> LoadingIndicator()
            tasks.isEmpty() -> Block(Modifier.fillMaxWidth()) { Empty("Nenhuma tarefa. As daqui aparecem no widget Tarefas da área de trabalho do PC.") }
            else -> TaskLists(tasks, actions)
        }
    }
}

@Composable
private fun NewTaskField(text: String, onText: (String) -> Unit, onAdd: () -> Unit) {
    val c = colors
    val shape = RoundedCornerShape(16.dp)
    Row(
        Modifier.fillMaxWidth().clip(shape).background(c.surface).border(1.dp, c.border, shape).padding(start = 16.dp, top = 6.dp, end = 6.dp, bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Box(Modifier.weight(1f).heightIn(min = 40.dp), contentAlignment = Alignment.CenterStart) {
            if (text.isEmpty()) Text("Nova tarefa", style = MaterialTheme.typography.bodyLarge, color = c.ink3)
            BasicTextField(
                value = text,
                onValueChange = onText,
                singleLine = true,
                textStyle = MaterialTheme.typography.bodyLarge.copy(color = c.ink),
                cursorBrush = SolidColor(c.accent),
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Done),
                keyboardActions = KeyboardActions(onDone = { onAdd() }),
                modifier = Modifier.fillMaxWidth(),
            )
        }
        ActionIconButton(Icons.Rounded.Add, "Adicionar a tarefa", onAdd, background = c.accent, ink = c.accentInk, enabled = text.isNotBlank())
    }
}

@Composable
private fun TaskLists(tasks: List<Task>, actions: TaskActions) {
    var showDone by rememberSaveable { mutableStateOf(false) }
    val (done, pending) = tasks.partition { it.done }
    Block(Modifier.fillMaxWidth()) {
        BlockHeader("Tarefas · ${pending.size}", Icons.Outlined.Checklist, info = "As tarefas do widget da área de trabalho do PC.")
        if (pending.isEmpty()) SupportingText("Tudo feito.")
        Column { pending.forEachIndexed { i, task -> TaskRow(task, i == 0, actions) } }
    }
    if (done.isNotEmpty()) {
        Block(Modifier.fillMaxWidth()) {
            ListRow(
                "Feitas · ${done.size}",
                onClick = { showDone = !showDone },
                trailing = {
                    Icon(
                        if (showDone) Icons.Outlined.ExpandLess else Icons.Outlined.ExpandMore,
                        contentDescription = if (showDone) "Dobrar" else "Abrir",
                        tint = colors.ink2,
                    )
                },
            )
            if (showDone) Column { done.forEachIndexed { i, task -> TaskRow(task, i == 0, actions) } }
        }
    }
}

@Composable
private fun TaskCheck(task: Task, onToggle: () -> Unit) {
    val c = colors
    Box(
        Modifier
            .size(44.dp)
            .clip(CircleShape)
            .clickable(role = Role.Checkbox, onClick = onToggle)
            .semantics { contentDescription = if (task.done) "Desmarcar ${task.text}" else "Marcar ${task.text}" },
        contentAlignment = Alignment.Center,
    ) {
        Box(
            Modifier
                .size(24.dp)
                .clip(CircleShape)
                .background(if (task.done) c.accent else Color.Transparent)
                .border(2.dp, if (task.done) c.accent else c.ink3, CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            if (task.done) Icon(Icons.Rounded.Check, contentDescription = null, tint = c.accentInk, modifier = Modifier.size(16.dp))
        }
    }
}

@Composable
private fun TaskRow(task: Task, first: Boolean, actions: TaskActions) {
    ListRow(
        task.text,
        first = first,
        leading = { TaskCheck(task) { actions.toggle(task.id) } },
        trailing = { ActionIconButton(Icons.Rounded.Close, "Apagar ${task.text}", { actions.remove(task.id) }, ink = colors.ink3) },
    )
}
