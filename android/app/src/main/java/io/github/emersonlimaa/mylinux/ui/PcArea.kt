package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Send
import androidx.compose.material.icons.automirrored.outlined.VolumeUp
import androidx.compose.material.icons.outlined.Bedtime
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.ContentPaste
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Memory
import androidx.compose.material.icons.outlined.PhoneAndroid
import androidx.compose.material.icons.outlined.PowerSettingsNew
import androidx.compose.material.icons.outlined.RestartAlt
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.emersonlimaa.mylinux.TransferView
import io.github.emersonlimaa.mylinux.net.ActiveRoutine
import io.github.emersonlimaa.mylinux.net.Claude
import io.github.emersonlimaa.mylinux.net.PcState
import io.github.emersonlimaa.mylinux.net.Routines
import io.github.emersonlimaa.mylinux.net.TransferItem
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

private const val LOCK = "lock"
private const val RECENT_TRANSFERS = 5
private val CHART_GRID = listOf(0.25f, 0.5f, 0.75f)
private val HOUR_MINUTE = DateTimeFormatter.ofPattern("HH:mm")

private class PowerTile(val action: String, val name: String, val sub: String, val icon: ImageVector)

private fun powerTiles(available: List<String>): List<PowerTile> = buildList {
    add(PowerTile(LOCK, "Bloquear", "a tela", Icons.Outlined.Lock))
    if ("suspend" in available) add(PowerTile("suspend", "Suspender", "acorda no teclado", Icons.Outlined.Bedtime))
    if ("restart" in available) add(PowerTile("restart", "Reiniciar", "", Icons.Outlined.RestartAlt))
    if ("turn_off" in available) add(PowerTile("turn_off", "Desligar", "", Icons.Outlined.PowerSettingsNew))
}

internal fun cpuPace(cpu: Int): String = when {
    cpu < 35 -> "tranquilo"
    cpu < 75 -> "trabalhando"
    else -> "puxado"
}

internal fun resetTime(claude: Claude, zone: ZoneId = ZoneId.systemDefault()): String? =
    claude.resetsAt?.let { runCatching { OffsetDateTime.parse(it).atZoneSameInstant(zone).format(HOUR_MINUTE) }.getOrNull() }

@Composable
fun PcNow(state: PcState, history: List<Int>, actions: HomeActions, open: (Sheet) -> Unit) {
    ScrollingArea {
        CpuBlock(state, history)
        NowBlock(state)
        val music = state.music
        val volume = state.volume
        if (music != null) {
            PublicMusicCard(music, state, actions)
        } else if (volume != null) {
            Block(Modifier.fillMaxWidth()) {
                BlockHeader("Som do PC", Icons.AutoMirrored.Outlined.VolumeUp)
                SupportingText("Nada tocando. Spotify, YouTube no navegador e Rhythmbox aparecem aqui.")
                VolumeControl(volume, actions)
            }
        }
        PowerBlock(state.power, actions, open)
    }
}

@Composable
private fun CpuBlock(state: PcState, history: List<Int>) {
    val system = state.system
    val active = state.routines.active
    Block(Modifier.fillMaxWidth()) {
        BlockHeader("Processador", Icons.Outlined.Memory)
        Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            BigNumber("${system.cpu}%")
            SupportingText(
                listOfNotNull(cpuPace(system.cpu), system.temperature?.let { "$it°" }).joinToString(" · "),
                Modifier.padding(bottom = 4.dp),
                lines = 1,
            )
        }
        CpuChart(history.ifEmpty { listOf(system.cpu) }, Modifier.fillMaxWidth().height(150.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            SupportingText("${state.pc.name} · MyLinux ${state.pc.version}" + if (active != null) " · rotina " else "", lines = 1)
            if (active != null) ActiveRoutineName(active)
        }
    }
}

@Composable
private fun ActiveRoutineName(active: ActiveRoutine) {
    Text(
        active.name,
        style = MaterialTheme.typography.bodySmall.copy(fontWeight = FontWeight.SemiBold),
        color = colors.ink,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
    )
}

@Composable
private fun NowBlock(state: PcState) {
    val system = state.system
    Block(Modifier.fillMaxWidth()) {
        BlockHeader("Agora", Icons.Outlined.Visibility)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly) {
            Ring("Memória", system.ram)
            system.temperature?.let { Ring("Temperatura", it, text = "$it°") }
        }
        system.claude?.let { claude ->
            val reset = resetTime(claude)
            Column {
                ListRow("Claude Code", data = "${compact(claude.tokens)} tokens")
                if (reset != null) ListRow("Zera às", data = reset, first = false)
            }
        }
    }
}

@Composable
private fun PowerBlock(available: List<String>, actions: HomeActions, open: (Sheet) -> Unit) {
    Block(Modifier.fillMaxWidth()) {
        BlockHeader(
            "Energia",
            Icons.Outlined.PowerSettingsNew,
            info = "Suspender, reiniciar e desligar pedem confirmação. Pelo celular não dá para ligar o PC de novo.",
        )
        TwoColumnGrid(powerTiles(available)) { tile, modifier ->
            Scene(
                tile.name,
                tile.sub,
                tile.icon,
                active = false,
                onClick = { if (tile.action == LOCK) actions.lock() else open(Sheet.Power(tile.action)) },
                modifier = modifier,
                minHeight = 76.dp,
            )
        }
    }
}

@Composable
private fun CpuChart(values: List<Int>, modifier: Modifier = Modifier) {
    val c = colors
    Canvas(modifier) {
        val w = size.width
        val h = size.height
        CHART_GRID.forEach { f -> drawLine(c.border, Offset(0f, h * f), Offset(w, h * f), strokeWidth = 1.dp.toPx()) }
        val points = if (values.size == 1) listOf(values[0], values[0]) else values
        val step = w / (points.size - 1).coerceAtLeast(1)
        val line = Path()
        points.forEachIndexed { i, v ->
            val x = i * step
            val y = h - (v.coerceIn(0, 100) / 100f) * h * 0.9f - 2f
            if (i == 0) line.moveTo(x, y) else line.lineTo(x, y)
        }
        val area = Path().apply {
            addPath(line)
            lineTo(w, h)
            lineTo(0f, h)
            close()
        }
        drawPath(area, Brush.verticalGradient(listOf(c.accent.copy(alpha = 0.32f), c.accent.copy(alpha = 0f))))
        drawPath(line, c.accent, style = Stroke(2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
    }
}

@Composable
fun PcRoutines(state: PcState, actions: HomeActions) {
    val routines = state.routines
    val active = routines.active
    val activeRoutine = active?.let { a -> routines.list.firstOrNull { it.id == a.id } }
    ScrollingArea {
        if (active != null && activeRoutine != null) {
            Focus(
                label = sinceText(active.since).let { if (it == "Rodando") it else "Rodando · " + it.lowercase() },
                title = activeRoutine.name,
                supporting = activeRoutine.summary.ifBlank { null },
                labelColor = colors.good,
                action = "Parar a rotina" to actions.stopRoutine,
                secondaryAction = "Editar" to { actions.editRoutine(activeRoutine.id) },
            )
        } else if (routines.list.isNotEmpty()) {
            Focus(
                label = "Nenhuma rodando",
                title = "Comece uma rotina",
                supporting = "Abre os apps e os sites dela no PC, onde cada um fica.",
                labelColor = colors.ink3,
            )
        }
        RoutineList(routines, actions)
    }
}

@Composable
private fun RoutineList(routines: Routines, actions: HomeActions) {
    Block(Modifier.fillMaxWidth()) {
        BlockHeader("Rotinas", Icons.Rounded.Bolt, action = "Nova rotina", onAction = { actions.editRoutine(null) })
        if (routines.list.isEmpty()) {
            RoutineTemplates(routines, actions)
            return@Block
        }
        val others = routines.list.filter { it.id != routines.active?.id }
        if (others.isEmpty()) SupportingText("Só a que está rodando. Crie outra em Nova rotina.")
        Column {
            others.forEachIndexed { i, routine ->
                ListRow(
                    routine.name,
                    sub = routine.summary,
                    first = i == 0,
                    leading = { RoutineTile(routine, 36.dp) },
                    onClick = { actions.editRoutine(routine.id) },
                    trailing = { ActionIconButton(Icons.Rounded.PlayArrow, "Começar ${routine.name}", { actions.startRoutine(routine) }) },
                )
            }
        }
    }
}

@Composable
private fun RoutineTemplates(routines: Routines, actions: HomeActions) {
    SupportingText("Nenhuma rotina no PC ainda. Crie de um modelo: ele já vem com os apps que o PC tem.")
    Column {
        routines.templates.forEachIndexed { i, template ->
            ListRow(
                template.name,
                sub = template.summary,
                first = i == 0,
                leading = { RoutineTile(template, 36.dp) },
                trailing = { ActionButton("Criar", { actions.createRoutine(template) }, small = true) },
            )
        }
    }
}

@Composable
fun PcFiles(data: Data, actions: TransferActions, autoSend: (Boolean) -> Unit = actions.setAuto) {
    ScrollingArea {
        Row(Modifier.fillMaxWidth()) {
            ActionButton("Mandar o que copiei", actions.sendNow, type = ButtonType.Filled, icon = Icons.AutoMirrored.Outlined.Send)
        }
        Block(Modifier.fillMaxWidth()) {
            BlockHeader(
                "Área de transferência",
                Icons.Outlined.ContentPaste,
                info = "O que você copia no PC aparece aqui, e o que copia no celular vai para lá. Senhas não entram.",
                action = "Ver tudo",
                onAction = actions.open,
            )
            when (val view = data.transfer) {
                TransferView.Loading -> LoadingIndicator()
                is TransferView.Missing -> SupportingText(view.reason)
                is TransferView.Ready -> RecentTransfers(view.list.items, actions)
            }
        }
        if (data.transfer !is TransferView.Missing) {
            Block(Modifier.fillMaxWidth()) {
                ListRow(
                    "Mandar sozinho o que eu copiar",
                    sub = "Ao abrir o MyLinux",
                    trailing = { ToggleSwitch(data.autoSend, autoSend, "Mandar sozinho o que eu copiar") },
                )
            }
        }
    }
}

@Composable
private fun RecentTransfers(items: List<TransferItem>, actions: TransferActions) {
    if (items.isEmpty()) {
        Empty("Nada copiado ainda. Copie algo no PC ou toque em Mandar o que copiei.")
        return
    }
    Column {
        items.take(RECENT_TRANSFERS).forEachIndexed { i, item ->
            ListRow(
                transferHeadline(item),
                sub = transferLine(item),
                icon = if (item.fromPhone) Icons.Outlined.PhoneAndroid else Icons.Outlined.Computer,
                first = i == 0,
                trailing = { ActionButton("Copiar", { actions.copy(item) }, small = true, icon = Icons.Outlined.ContentCopy) },
            )
        }
        if (items.size > RECENT_TRANSFERS) SeeMore(items.size - RECENT_TRANSFERS, actions.open)
    }
}

@Composable
fun PowerSheet(action: String, data: Data, actions: Actions, close: () -> Unit) {
    val option = POWER_OPTIONS.firstOrNull { it.id == action } ?: run { close(); return }
    BaseSheet(
        "${option.verb} o ${data.pcName}?",
        close,
        footer = {
            ActionButton("Agora não", close, Modifier.weight(1f))
            ActionButton(
                option.verb,
                { close(); actions.home.power(option.id) },
                Modifier.weight(1f),
                type = if (option.destructive) ButtonType.Danger else ButtonType.Filled,
            )
        },
    ) {
        Text(option.detail, style = MaterialTheme.typography.bodyLarge, color = colors.ink2)
    }
}
