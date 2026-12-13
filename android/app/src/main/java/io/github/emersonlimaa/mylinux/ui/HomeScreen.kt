package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.VolumeOff
import androidx.compose.material.icons.automirrored.outlined.VolumeUp
import androidx.compose.material.icons.outlined.AcUnit
import androidx.compose.material.icons.outlined.Bedtime
import androidx.compose.material.icons.outlined.DesktopWindows
import androidx.compose.material.icons.outlined.Dns
import androidx.compose.material.icons.outlined.Event
import androidx.compose.material.icons.outlined.Lightbulb
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Mic
import androidx.compose.material.icons.outlined.PowerSettingsNew
import androidx.compose.material.icons.outlined.RestartAlt
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.MoreHoriz
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Remove
import androidx.compose.material.icons.rounded.SkipNext
import androidx.compose.material.icons.rounded.SkipPrevious
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.ServersView
import io.github.emersonlimaa.mylinux.SmarthomeView
import io.github.emersonlimaa.mylinux.data.CardSize
import io.github.emersonlimaa.mylinux.data.Cards
import io.github.emersonlimaa.mylinux.data.rows
import io.github.emersonlimaa.mylinux.net.Music
import io.github.emersonlimaa.mylinux.net.PcState
import io.github.emersonlimaa.mylinux.net.Routine
import io.github.emersonlimaa.mylinux.net.Routines
import io.github.emersonlimaa.mylinux.net.ServerItem
import io.github.emersonlimaa.mylinux.net.Servers
import io.github.emersonlimaa.mylinux.net.Smarthome
import io.github.emersonlimaa.mylinux.net.SmarthomeDevice
import io.github.emersonlimaa.mylinux.net.SmarthomeMode
import io.github.emersonlimaa.mylinux.net.Today
import io.github.emersonlimaa.mylinux.net.Volume
import kotlinx.coroutines.delay
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import kotlin.math.abs
import kotlin.math.round

internal val AC_TYPES = setOf("AIR_CONDITIONER", "THERMOSTAT")

data class CardEditing(val size: CardSize, val choose: (CardSize) -> Unit)

private class HomeContent(
    val state: PcState,
    val smarthome: Smarthome?,
    val ac: SmarthomeDevice?,
    val devices: List<SmarthomeDevice>,
    val servers: Servers?,
    val serverItems: List<ServerItem>,
    val today: Today?,
) {
    val stoppedServer: ServerItem? = serverItems.firstOrNull { it.isFailed }

    val cardIds: List<String> = buildList {
        add(Cards.PC)
        if (state.music != null) add(Cards.MUSIC)
        if (ac != null) add(Cards.AC)
        devices.forEach { add(Cards.light(it.id)) }
        if (serverItems.isNotEmpty()) add(Cards.SERVERS)
        if (state.routines.list.isNotEmpty()) add(Cards.SCENES)
        if (today != null) add(Cards.TODAY)
    }
}

private fun homeContentOf(data: Data, state: PcState): HomeContent {
    val smarthome = (data.smarthome as? SmarthomeView.Ready)?.smarthome?.takeIf { it.account.linked }
    val servers = (data.servers as? ServersView.Ready)?.servers
    return HomeContent(
        state = state,
        smarthome = smarthome,
        ac = smarthome?.devices?.firstOrNull { it.type in AC_TYPES },
        devices = smarthome?.devices?.filter { it.type !in AC_TYPES }.orEmpty(),
        servers = servers,
        serverItems = servers?.items.orEmpty(),
        today = state.today?.takeIf { it.todo.isNotEmpty() },
    )
}

private class HomeHandlers(
    val actions: Actions,
    val onHold: () -> Unit,
    val goTo: (Route) -> Unit,
    val open: (Sheet) -> Unit,
    val editingOf: (String) -> CardEditing?,
)

@Composable
fun HomeScreen(data: Data, actions: Actions, editing: Boolean, onEdit: (Boolean) -> Unit, goTo: (Route) -> Unit, open: (Sheet) -> Unit) {
    val state = data.state ?: return
    val content = homeContentOf(data, state)
    val handlers = HomeHandlers(actions, onHold = { onEdit(true) }, goTo, open) { id ->
        if (editing) CardEditing(data.sizes.of(id)) { actions.setSize(id, it) } else null
    }
    ScrollingArea {
        if (editing) EditingHeader(data.sizes.changed, actions.resetSizes)
        content.stoppedServer?.let { server ->
            DimmedWhileEditing(editing) { StoppedServerFocus(server, goTo) }
        }
        if (state.requests != null) {
            DimmedWhileEditing(editing) { AskBar(onAsk = { open(Sheet.Ask()) }, onListen = { open(Sheet.Ask(listen = true)) }) }
        }
        rows(content.cardIds) { data.sizes.of(it) }.forEach { row ->
            HomeRow(row, data.sizes.of(row.first()), content, handlers)
        }
    }
}

@Composable
private fun HomeRow(row: List<String>, size: CardSize, content: HomeContent, handlers: HomeHandlers) {
    if (size == CardSize.Large) {
        HomeCard(row.first(), CardSize.Large, Modifier.fillMaxWidth(), content, handlers)
        return
    }
    Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(BlockSpacing)) {
        row.forEach { HomeCard(it, CardSize.Small, Modifier.weight(1f).fillMaxHeight(), content, handlers) }
        if (row.size == 1) Spacer(Modifier.weight(1f))
    }
}

@Composable
private fun HomeCard(id: String, size: CardSize, modifier: Modifier, content: HomeContent, handlers: HomeHandlers) {
    val editing = handlers.editingOf(id)
    val onHold = handlers.onHold
    val home = handlers.actions.home
    val state = content.state
    when {
        id == Cards.PC -> PcCard(state, size, editing, onHold, modifier, home, handlers.open) { handlers.goTo(Route(Area.Pc, AreaSection.PcNow)) }
        id == Cards.MUSIC -> state.music?.let { MusicCard(it, state.volume, size, editing, onHold, home, modifier) }
        id == Cards.AC -> content.ac?.let { AcCard(it, size, editing, onHold, home.smarthome, modifier) }
        id == Cards.SERVERS -> content.servers?.let { ServersHomeCard(it, size, editing, onHold, modifier) { handlers.goTo(Route(Area.Servers, AreaSection.ServersOnline)) } }
        id == Cards.SCENES -> ScenesCard(state.routines, size, editing, onHold, home, modifier) { handlers.goTo(Route(Area.Pc, AreaSection.PcRoutines)) }
        id == Cards.TODAY -> content.today?.let { TodayHomeCard(it, size, editing, onHold, modifier) { handlers.goTo(Route(Area.Work, AreaSection.WorkToday)) } }
        id.startsWith(Cards.LIGHT) -> LightCard(id, size, editing, modifier, content, handlers)
    }
}

@Composable
private fun LightCard(id: String, size: CardSize, editing: CardEditing?, modifier: Modifier, content: HomeContent, handlers: HomeHandlers) {
    val device = content.devices.firstOrNull { Cards.light(it.id) == id } ?: return
    val smarthome = content.smarthome ?: return
    val actions = handlers.actions.home.smarthome
    DeviceCard(
        device, smarthome, size, editing, handlers.onHold, modifier,
        onToggle = { actions.act(device, if (device.on == true) "turn_off" else "turn_on", null) },
        onAdjust = { handlers.open(Sheet.Device(device.id)) },
    )
}

@Composable
private fun EditingHeader(changed: Boolean, reset: () -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        SupportingText("Escolha o tamanho.", Modifier.weight(1f))
        ActionButton("Voltar ao padrão", reset, type = ButtonType.Text, small = true, enabled = changed)
    }
}

@Composable
private fun StoppedServerFocus(server: ServerItem, goTo: (Route) -> Unit) {
    Focus(
        label = "Precisa de você",
        title = "${server.name} não responde",
        supporting = server.text.ifBlank { null },
        danger = true,
        secondaryAction = "Ver os servidores" to { goTo(Route(Area.Servers, AreaSection.ServersOnline)) },
    )
}

@Composable
private fun DimmedWhileEditing(editing: Boolean, content: @Composable () -> Unit) {
    if (!editing) {
        content()
        return
    }
    Box(Modifier.fillMaxWidth()) {
        Box(Modifier.alpha(0.4f)) { content() }
        Box(Modifier.matchParentSize().blockAllTouches())
    }
}

private fun Modifier.blockAllTouches() = pointerInput(Unit) {
    awaitPointerEventScope {
        while (true) {
            awaitPointerEvent(PointerEventPass.Initial).changes.forEach { it.consume() }
        }
    }
}

@Composable
private fun HomeBlock(
    name: String,
    editing: CardEditing?,
    onHold: (() -> Unit)?,
    modifier: Modifier,
    onClick: (() -> Unit)? = null,
    border: Color = colors.border,
    background: (DrawScope.() -> Unit)? = null,
    minHeight: Dp = 0.dp,
    content: @Composable ColumnScope.() -> Unit,
) {
    if (editing == null) {
        Block(modifier.defaultMinSize(minHeight = minHeight), onClick = onClick, onLongClick = onHold, border = border, background = background, content = content)
        return
    }
    Block(modifier, border = colors.accent.copy(alpha = 0.55f), background = background, inset = 8.dp, spacing = 10.dp) {
        SegmentedControl(
            listOf(CardSize.Small to CardSize.Small.label, CardSize.Large to CardSize.Large.label),
            editing.size,
            editing.choose,
            Modifier.fillMaxWidth().semantics { contentDescription = "Tamanho de $name" },
            fill = true,
            accented = true,
        )
        Box(Modifier.fillMaxWidth()) {
            Column(
                Modifier.alpha(0.45f).padding(horizontal = 8.dp, vertical = 4.dp).defaultMinSize(minHeight = minHeight),
                verticalArrangement = Arrangement.spacedBy(12.dp),
                content = content,
            )
            Box(Modifier.matchParentSize().blockAllTouches())
        }
    }
}

@Composable
private fun AskBar(onAsk: () -> Unit, onListen: () -> Unit) {
    val c = colors
    val shape = RoundedCornerShape(18.dp)
    Row(
        Modifier
            .fillMaxWidth()
            .height(56.dp)
            .clip(shape)
            .background(c.surface)
            .border(1.dp, c.border, shape)
            .clickable(role = Role.Button, onClick = onAsk)
            .padding(start = 18.dp, end = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Icon(Icons.Outlined.Search, contentDescription = null, tint = c.ink2, modifier = Modifier.size(20.dp))
        Text("Peça ao PC…", style = MaterialTheme.typography.bodyLarge.copy(fontSize = 15.5.sp), color = c.ink3, maxLines = 1, modifier = Modifier.weight(1f))
        ActionIconButton(Icons.Outlined.Mic, "Falar o pedido", onListen)
    }
}

@Composable
private fun PcCard(
    state: PcState,
    size: CardSize,
    editing: CardEditing?,
    onHold: (() -> Unit)?,
    modifier: Modifier,
    actions: HomeActions,
    openSheet: (Sheet) -> Unit,
    onOpen: () -> Unit,
) {
    val large = size == CardSize.Large
    HomeBlock("PC", editing, onHold, modifier, onClick = onOpen) {
        BlockHeader("PC", Icons.Outlined.DesktopWindows, trailing = if (large) {
            { PowerButtons(state.power, actions, openSheet) }
        } else null)
        if (large) {
            PcRings(state)
            PcStatusLine(state)
        } else {
            PcCompact(state)
            PowerButtons(state.power, actions, openSheet)
        }
    }
}

@Composable
private fun PcRings(state: PcState) {
    val system = state.system
    val disk = system.disk?.takeIf { it.total > 0 }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Top) {
        Ring("Processador", system.cpu, Modifier.weight(1f), detail = system.temperature?.let { "$it °C" })
        Ring("Memória", system.ram, Modifier.weight(1f), detail = system.memory?.let { usedOfTotal(it.inUse, it.total) })
        disk?.let { Ring("Armazenamento", it.percent, Modifier.weight(1f), detail = usedOfTotal(it.inUse, it.total)) }
        if (disk == null) system.temperature?.let { Ring("Temperatura", it, Modifier.weight(1f), text = "$it°") }
    }
}

@Composable
private fun PcStatusLine(state: PcState) {
    val c = colors
    val active = state.routines.active
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Dot(c.good)
        Text(
            state.pc.name + if (active != null) " · rotina " else "",
            style = MaterialTheme.typography.bodySmall,
            color = c.ink2,
            maxLines = 1,
        )
        if (active != null) {
            Text(active.name, style = MaterialTheme.typography.bodySmall.copy(fontWeight = FontWeight.SemiBold), color = c.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun PcCompact(state: PcState) {
    val system = state.system
    val disk = system.disk?.takeIf { it.total > 0 }
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        BigNumber("${system.cpu}%")
        SupportingText(listOfNotNull("processador", system.temperature?.let { "$it°" }).joinToString(" · "), lines = 1)
    }
    UsageMeter(system.ram, warnAt = 80, system.memory?.let { "Memória " + usedOfTotal(it.inUse, it.total, short = true) } ?: "Memória ${system.ram}%")
    if (disk != null) UsageMeter(disk.percent, warnAt = 90, "Disco " + usedOfTotal(disk.inUse, disk.total, short = true))
}

@Composable
private fun UsageMeter(percent: Int, warnAt: Int, label: String) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        LevelMeter(percent / 100f, color = if (percent >= warnAt) colors.warning else colors.accent)
        SupportingText(label, lines = 1)
    }
}

private class PowerButton(val action: String, val icon: ImageVector, val description: String)

private val POWER_BUTTONS = listOf(
    PowerButton("suspend", Icons.Outlined.Bedtime, "Suspender o PC"),
    PowerButton("restart", Icons.Outlined.RestartAlt, "Reiniciar o PC"),
    PowerButton("turn_off", Icons.Outlined.PowerSettingsNew, "Desligar o PC"),
)

@Composable
private fun PowerButtons(allowed: List<String>, actions: HomeActions, openSheet: (Sheet) -> Unit) {
    Row(horizontalArrangement = Arrangement.spacedBy(2.dp), verticalAlignment = Alignment.CenterVertically) {
        ActionIconButton(Icons.Outlined.Lock, "Bloquear a tela do PC", actions.lock, size = 34.dp, iconSize = 18.dp)
        POWER_BUTTONS.filter { it.action in allowed }.forEach { button ->
            ActionIconButton(button.icon, button.description, { openSheet(Sheet.Power(button.action)) }, size = 34.dp, iconSize = 18.dp)
        }
    }
}

private val COVER_GRADIENT = Brush.sweepGradient(
    listOf(Color(0xFFF6A75C), Color(0xFFE8547A), Color(0xFF7D6BFF), Color(0xFF3FC4D6), Color(0xFFF6A75C)),
)

@Composable
private fun CoverArt(music: Music, size: Dp, corner: Dp) {
    Box(Modifier.size(size).clip(RoundedCornerShape(corner)).background(COVER_GRADIENT)) {
        if (music.cover.isNotEmpty()) RemoteImage("cover:${music.cover}", Modifier.size(size), placeholder = false)
    }
}

@Composable
private fun MusicCard(
    music: Music,
    volume: Volume?,
    size: CardSize,
    editing: CardEditing?,
    onHold: (() -> Unit)?,
    actions: HomeActions,
    modifier: Modifier,
    full: Boolean = false,
) {
    HomeBlock("Tocando no PC", editing, onHold, modifier) {
        if (size == CardSize.Large) {
            BlockHeader("Tocando no PC", Icons.AutoMirrored.Outlined.VolumeUp)
            LargeMusic(music, volume, actions)
            if (full) ProgressAndLyrics(music)
        } else {
            BlockHeader("Tocando", Icons.AutoMirrored.Outlined.VolumeUp)
            SmallMusic(music, actions)
        }
    }
}

@Composable
private fun LargeMusic(music: Music, volume: Volume?, actions: HomeActions) {
    val c = colors
    val who = listOf(music.artist, music.player.replaceFirstChar { it.uppercase() }).filter { it.isNotBlank() }.joinToString(" · ")
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
        CoverArt(music, 64.dp, 16.dp)
        Column(Modifier.weight(1f)) {
            Text(music.title, style = MaterialTheme.typography.titleMedium.copy(fontSize = 17.sp, fontWeight = FontWeight.Bold), color = c.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (who.isNotEmpty()) SupportingText(who, lines = 1)
        }
    }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        ActionIconButton(Icons.Rounded.SkipPrevious, "Anterior", { actions.music("previous") }, enabled = music.canPrevious)
        PlayButton(music.playing, 48.dp) { actions.music("play") }
        ActionIconButton(Icons.Rounded.SkipNext, "Próxima", { actions.music("next") }, enabled = music.canNext)
        if (volume != null) {
            Spacer(Modifier.width(4.dp))
            VolumeControl(volume, actions, Modifier.weight(1f))
        }
    }
}

@Composable
private fun SmallMusic(music: Music, actions: HomeActions) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        CoverArt(music, 44.dp, 12.dp)
        Column(Modifier.weight(1f)) {
            Text(music.title, style = MaterialTheme.typography.titleMedium, color = colors.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (music.artist.isNotBlank()) SupportingText(music.artist, lines = 1)
        }
    }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        PlayButton(music.playing, 40.dp) { actions.music("play") }
        ActionIconButton(Icons.Rounded.SkipNext, "Próxima", { actions.music("next") }, enabled = music.canNext)
    }
}

@Composable
internal fun PublicMusicCard(music: Music, state: PcState, actions: HomeActions) =
    MusicCard(music, state.volume, CardSize.Large, null, null, actions, Modifier.fillMaxWidth(), full = true)

@Composable
private fun ProgressAndLyrics(music: Music) {
    val c = colors
    var elapsed by remember(music.position, music.playing) { mutableLongStateOf(music.position) }
    LaunchedEffect(music.position, music.playing) {
        val start = System.currentTimeMillis()
        while (music.playing) {
            delay(500)
            elapsed = music.position + (System.currentTimeMillis() - start)
        }
    }
    if (music.duration > 0) {
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            LevelMeter((elapsed.toFloat() / music.duration).coerceIn(0f, 1f), height = 4.dp)
            Row {
                Text(minutes(elapsed), style = MaterialTheme.typography.labelMedium.copy(fontFeatureSettings = "tnum"), color = c.ink3, modifier = Modifier.weight(1f))
                Text(minutes(music.duration), style = MaterialTheme.typography.labelMedium.copy(fontFeatureSettings = "tnum"), color = c.ink3)
            }
        }
    }
    val lyrics = music.lyrics
    if (lyrics != null) {
        Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (lyrics.previous.isNotBlank()) SupportingText(lyrics.previous, lines = 1, center = true)
            Text(lyrics.current, style = MaterialTheme.typography.titleMedium, color = c.ink, textAlign = TextAlign.Center)
            if (lyrics.next.isNotBlank()) SupportingText(lyrics.next, lines = 1, center = true)
        }
    } else if (music.fetchingLyrics) {
        SupportingText("Procurando a letra…", Modifier.fillMaxWidth(), center = true)
    }
}

@Composable
private fun PlayButton(playing: Boolean, size: Dp, onClick: () -> Unit) {
    val c = colors
    ActionIconButton(
        if (playing) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
        if (playing) "Pausar" else "Tocar",
        onClick,
        size = size,
        background = c.ink,
        ink = c.background,
        shape = CircleShape,
        iconSize = size * 0.5f,
    )
}

@Composable
internal fun VolumeControl(volume: Volume, actions: HomeActions, modifier: Modifier = Modifier) {
    val level = (volume.level * 100).toInt()
    var sliderLevel by remember(level) { mutableFloatStateOf(level.toFloat()) }
    Row(modifier, verticalAlignment = Alignment.CenterVertically) {
        ActionIconButton(
            if (volume.muted) Icons.AutoMirrored.Outlined.VolumeOff else Icons.AutoMirrored.Outlined.VolumeUp,
            if (volume.muted) "Tirar do mudo" else "Deixar mudo",
            actions.mute,
            size = 36.dp,
        )
        AdjustSlider(
            sliderLevel,
            { sliderLevel = it },
            { (sliderLevel.toInt() - level).takeIf { it != 0 }?.let { actions.volume(it.coerceIn(-50, 50)) } },
            0f..100f,
            "Volume do PC",
            Modifier.weight(1f),
        )
    }
}

private fun DrawScope.acGlow() {
    drawRect(Brush.radialGradient(listOf(Color(0x2E60C4FF), Color.Transparent), center = Offset.Zero, radius = size.maxDimension * 0.8f))
}

private fun acStatus(device: SmarthomeDevice, mode: SmarthomeMode?): String = when {
    !device.reachable -> "Não responde"
    device.on != true -> "Desligado"
    else -> listOfNotNull(
        mode?.options?.firstOrNull { it.id == mode.current }?.name ?: "Ligado",
        device.temperature?.ambient?.let { "sala ${degrees(it)}" },
    ).joinToString(" · ")
}

@Composable
internal fun AcCard(device: SmarthomeDevice, size: CardSize, editing: CardEditing?, onHold: (() -> Unit)?, actions: SmarthomeActions, modifier: Modifier) {
    val on = device.on == true
    val temperature = device.temperature
    val sent = temperature?.target?.let { round(it).toInt() }
    var target by remember(device.id, sent) { mutableIntStateOf(sent ?: 24) }
    LaunchedEffect(device.id, target) {
        if (sent == null || target == sent) return@LaunchedEffect
        delay(700)
        actions.act(device, "temperature", target.toString())
    }
    val mode = device.modes.firstOrNull()
    HomeBlock(device.name, editing, onHold, modifier, background = if (on) { { acGlow() } } else null) {
        BlockHeader(if (size == CardSize.Large) device.name else "Ar", Icons.Outlined.AcUnit, trailing = {
            ToggleSwitch(on, { actions.act(device, if (it) "turn_on" else "turn_off", null) }, "Ligar o ar", enabled = device.reachable)
        })
        TargetStepper(
            target = target,
            known = sent != null,
            enabled = device.reachable && sent != null,
            min = temperature?.min ?: 16,
            max = temperature?.max ?: 30,
            onChange = { target = it },
        )
        SupportingText(acStatus(device, mode), Modifier.fillMaxWidth(), lines = 1, center = true)
        if (size == CardSize.Large && mode != null && mode.options.isNotEmpty()) {
            ModePills(mode.options.map { it.id to it.name }, mode.current, enabled = device.reachable) { actions.act(device, "mode", it) }
        }
    }
}

@Composable
private fun TargetStepper(target: Int, known: Boolean, enabled: Boolean, min: Int, max: Int, onChange: (Int) -> Unit) {
    val c = colors
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
        ActionIconButton(Icons.Rounded.Remove, "1 °C a menos", { onChange((target - 1).coerceAtLeast(min)) }, size = 44.dp,
            background = c.surface2, shape = RoundedCornerShape(14.dp), enabled = enabled && target > min)
        Row(verticalAlignment = Alignment.Top) {
            Text(if (known) "$target" else "–", style = MaterialTheme.typography.displaySmall.copy(fontFeatureSettings = "tnum"), color = c.ink)
            Text("°", style = MaterialTheme.typography.titleMedium.copy(fontSize = 18.sp), color = c.ink2)
        }
        ActionIconButton(Icons.Rounded.Add, "1 °C a mais", { onChange((target + 1).coerceAtMost(max)) }, size = 44.dp,
            background = c.surface2, shape = RoundedCornerShape(14.dp), enabled = enabled && target < max)
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun ModePills(options: List<Pair<String, String>>, current: String?, enabled: Boolean = true, onChoose: (String) -> Unit) {
    val c = colors
    FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        options.forEach { (id, name) ->
            val selected = id == current
            Text(
                name,
                style = MaterialTheme.typography.labelMedium.copy(fontSize = 13.sp, fontWeight = FontWeight.SemiBold),
                color = if (selected) c.accent else c.ink2,
                modifier = Modifier
                    .clip(RoundedCornerShape(10.dp))
                    .background(if (selected) c.accentSoft else c.surface2)
                    .clickable(enabled = enabled && !selected, role = Role.RadioButton) { onChoose(id) }
                    .padding(horizontal = 12.dp, vertical = 8.dp),
            )
        }
    }
}

private fun bulbColor(device: SmarthomeDevice, accent: Color): Color? {
    if (device.on != true || !device.reachable) return null
    smarthomeColor(device.color)?.let { return it }
    val kelvin = device.kelvin
    return when {
        kelvin != null && kelvin < 3500 -> Color(0xFFFFCF8A)
        kelvin != null && kelvin < 5000 -> Color(0xFFFFF1D6)
        kelvin != null -> Color(0xFFDFE9FF)
        device.type == "LIGHT" -> Color(0xFFFFCF8A)
        else -> accent
    }
}

internal fun shortStatus(device: SmarthomeDevice, smarthome: Smarthome?): String {
    val light = device.type == "LIGHT"
    if (!device.reachable) return "Não responde"
    val on = device.on ?: return "Sem estado"
    if (!on) return if (light) "Apagada" else "Desligado"
    val parts = mutableListOf<String>()
    if (device.capabilities.brightness && device.brightness != null) parts += "${device.brightness}%"
    val color = device.color
    val kelvin = device.kelvin
    if (color != null) {
        parts += (smarthome?.colors?.firstOrNull { it.hex.equals(color, ignoreCase = true) }?.name ?: "colorida").lowercase()
    } else if (kelvin != null) {
        val tone = smarthome?.whites?.minByOrNull { abs((it.kelvin ?: 0) - kelvin) }?.name
        parts += listOfNotNull("branco", tone?.lowercase()).joinToString(" ")
    }
    return parts.joinToString(" · ").ifEmpty { if (light) "Acesa" else "Ligado" }
}

private fun DrawScope.lightGlow(color: Color) {
    drawRect(Brush.radialGradient(listOf(color.copy(alpha = 0.30f), Color.Transparent), center = Offset.Zero, radius = size.maxDimension * 0.75f))
}

@Composable
internal fun DeviceCard(
    device: SmarthomeDevice,
    smarthome: Smarthome,
    size: CardSize,
    editing: CardEditing?,
    onHold: (() -> Unit)?,
    modifier: Modifier,
    onToggle: () -> Unit,
    onAdjust: () -> Unit,
) {
    val c = colors
    val color = bulbColor(device, c.accent)
    val adjustable = device.capabilities.brightness || device.capabilities.color || device.capabilities.white
    HomeBlock(
        device.name,
        editing,
        onHold,
        modifier,
        onClick = if (device.reachable) onToggle else null,
        border = if (color != null) mix(color, c.border, 0.34f) else c.border,
        background = if (color != null) { { lightGlow(color) } } else null,
        minHeight = if (size == CardSize.Small) 128.dp else 0.dp,
    ) {
        val adjust = @Composable {
            if (adjustable) ActionIconButton(Icons.Rounded.MoreHoriz, "Brilho e cor: ${device.name}", onAdjust, size = 36.dp, enabled = device.reachable)
        }
        if (size == CardSize.Small) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Top) {
                DeviceIcon(device, color)
                Spacer(Modifier.weight(1f))
                adjust()
            }
            Spacer(Modifier.weight(1f))
            DeviceNameAndStatus(device, smarthome, Modifier)
        } else {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                DeviceIcon(device, color)
                DeviceNameAndStatus(device, smarthome, Modifier.weight(1f))
                adjust()
            }
        }
        if (device.capabilities.brightness) {
            LevelMeter(if (device.on == true) (device.brightness ?: 100) / 100f else 0f, color = color ?: c.ink3, height = 4.dp)
        }
    }
}

@Composable
private fun DeviceIcon(device: SmarthomeDevice, color: Color?) {
    Box(
        Modifier
            .size(44.dp)
            .drawBehind {
                if (color != null) {
                    drawCircle(Brush.radialGradient(listOf(color.copy(alpha = 0.55f), Color.Transparent), radius = size.minDimension), radius = size.minDimension)
                }
            }
            .clip(RoundedCornerShape(14.dp))
            .background(color ?: colors.surface2),
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            if (device.type == "LIGHT") Icons.Outlined.Lightbulb else Icons.Outlined.PowerSettingsNew,
            contentDescription = null,
            tint = if (color != null) Color(0xFF16130C) else colors.ink2,
            modifier = Modifier.size(22.dp),
        )
    }
}

@Composable
private fun DeviceNameAndStatus(device: SmarthomeDevice, smarthome: Smarthome, modifier: Modifier) {
    val c = colors
    Column(modifier) {
        Text(device.name, style = MaterialTheme.typography.titleMedium, color = c.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(shortStatus(device, smarthome), style = MaterialTheme.typography.bodySmall, color = if (device.reachable) c.ink2 else c.danger, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun serverDotColor(item: ServerItem): Color = when {
    item.isOn -> colors.good.copy(alpha = 0.85f)
    item.isFailed -> colors.danger
    else -> colors.surface3
}

internal fun serversSummary(servers: Servers): String {
    val failed = servers.items.filter { it.isFailed }
    return if (failed.isEmpty()) serversOnlineText(servers) else "Fora do ar: " + failed.joinToString(", ") { it.name }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ServersHomeCard(servers: Servers, size: CardSize, editing: CardEditing?, onHold: (() -> Unit)?, modifier: Modifier, onOpen: () -> Unit) {
    val items = servers.items
    val online = items.count { it.isOn }
    HomeBlock("Servidores", editing, onHold, modifier, onClick = onOpen) {
        BlockHeader("Servidores", Icons.Outlined.Dns)
        BigNumber("$online", "de ${items.size}")
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            items.forEach { item ->
                Box(Modifier.size(14.dp).clip(RoundedCornerShape(5.dp)).background(serverDotColor(item)).semantics { contentDescription = item.name })
            }
        }
        if (size == CardSize.Large) SupportingText(serversSummary(servers), lines = 2)
    }
}

internal fun sinceText(since: Long, zone: ZoneId = ZoneId.systemDefault()): String {
    if (since <= 0) return "Rodando"
    val instant = if (since > 100_000_000_000L) Instant.ofEpochMilli(since) else Instant.ofEpochSecond(since)
    return "Desde " + DateTimeFormatter.ofPattern("HH:mm").format(instant.atZone(zone))
}

internal fun routinesInOrder(routines: Routines): List<Routine> =
    routines.list.sortedBy { if (it.id == routines.active?.id) 0 else 1 }

@Composable
private fun ScenesCard(routines: Routines, size: CardSize, editing: CardEditing?, onHold: (() -> Unit)?, actions: HomeActions, modifier: Modifier, onAll: () -> Unit) {
    val list = routinesInOrder(routines)
    val activeId = routines.active?.id
    val toggle = { routine: Routine -> if (activeId == routine.id) actions.stopRoutine() else actions.startRoutine(routine) }
    HomeBlock("Cenas", editing, onHold, modifier) {
        if (size == CardSize.Large) {
            BlockHeader(
                "Cenas", Icons.Rounded.Bolt,
                info = "Um toque começa a rotina no PC: abre os apps e os sites dela. Na que está rodando, o toque para.",
                action = "Todas", onAction = onAll,
            )
            TwoColumnGrid(list.take(4)) { routine, cellModifier ->
                val active = activeId == routine.id
                Scene(
                    routine.name,
                    if (active) sinceText(routines.active?.since ?: 0) else "Parada",
                    if (active) Icons.Rounded.Pause else routineIcon(routine.icon),
                    active,
                    { toggle(routine) },
                    cellModifier,
                )
            }
        } else {
            BlockHeader("Cenas", Icons.Rounded.Bolt, action = "Todas", onAction = onAll)
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                list.take(3).forEach { routine -> SceneRow(routine, activeId == routine.id) { toggle(routine) } }
            }
        }
    }
}

@Composable
private fun SceneRow(routine: Routine, active: Boolean, onClick: () -> Unit) {
    val c = colors
    Row(
        Modifier
            .fillMaxWidth()
            .height(40.dp)
            .clip(RoundedCornerShape(12.dp))
            .background(if (active) c.accentSoft else c.surface2)
            .clickable(role = Role.Button, onClick = onClick)
            .padding(horizontal = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Icon(if (active) Icons.Rounded.Pause else routineIcon(routine.icon), contentDescription = null, tint = if (active) c.accent else c.ink2, modifier = Modifier.size(18.dp))
        Text(routine.name, style = MaterialTheme.typography.titleSmall, color = c.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

internal data class TodayEntry(val text: String, val sub: String, val needsReply: Boolean)

internal fun todayEntries(today: Today): List<TodayEntry> =
    today.todo.sortedBy { if (it.needsReply) 0 else if (it.today) 1 else 2 }.map { TodayEntry(it.text, todaySub(it), it.needsReply) }

@Composable
private fun TodayHomeCard(today: Today, size: CardSize, editing: CardEditing?, onHold: (() -> Unit)?, modifier: Modifier, onOpen: () -> Unit) {
    val entries = todayEntries(today)
    val total = maxOf(today.total, entries.size)
    HomeBlock("Para hoje", editing, onHold, modifier, onClick = if (size == CardSize.Small) onOpen else null) {
        if (size == CardSize.Large) {
            BlockHeader("Para hoje", Icons.Outlined.Event, action = "Ver as $total", onAction = onOpen)
            Column {
                entries.take(2).forEachIndexed { index, entry ->
                    ListRow(
                        entry.text,
                        sub = entry.sub,
                        stripe = if (entry.needsReply) StatusTone.Warning else null,
                        first = index == 0,
                        onClick = onOpen,
                        trailing = { if (entry.needsReply) StatusTag("Responder", StatusTone.Warning) },
                    )
                }
            }
        } else {
            BlockHeader("Para hoje", Icons.Outlined.Event)
            BigNumber("$total", if (total == 1) "item" else "itens")
            entries.firstOrNull()?.let {
                Text(it.text, style = MaterialTheme.typography.bodySmall, color = colors.ink2, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}
