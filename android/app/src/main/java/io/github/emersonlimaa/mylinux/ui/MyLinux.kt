package io.github.emersonlimaa.mylinux.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.EaseOut
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.Checklist
import androidx.compose.material.icons.outlined.DesktopWindows
import androidx.compose.material.icons.outlined.Dns
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.Event
import androidx.compose.material.icons.outlined.FactCheck
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Lightbulb
import androidx.compose.material.icons.outlined.Memory
import androidx.compose.material.icons.outlined.Palette
import androidx.compose.material.icons.outlined.PhoneAndroid
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material.icons.outlined.Wallpaper
import androidx.compose.material.icons.outlined.WifiTethering
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.Asking
import io.github.emersonlimaa.mylinux.ClaudeView
import io.github.emersonlimaa.mylinux.Connections
import io.github.emersonlimaa.mylinux.Link
import io.github.emersonlimaa.mylinux.ServersView
import io.github.emersonlimaa.mylinux.SmarthomeView
import io.github.emersonlimaa.mylinux.TransferView
import io.github.emersonlimaa.mylinux.data.Accent
import io.github.emersonlimaa.mylinux.data.CardSize
import io.github.emersonlimaa.mylinux.data.CardSizes
import io.github.emersonlimaa.mylinux.data.SavedPc
import io.github.emersonlimaa.mylinux.data.Theme
import io.github.emersonlimaa.mylinux.net.ColorOptions
import io.github.emersonlimaa.mylinux.net.Look
import io.github.emersonlimaa.mylinux.net.PcDownloads
import io.github.emersonlimaa.mylinux.net.PcState
import io.github.emersonlimaa.mylinux.net.Task
import io.github.emersonlimaa.mylinux.net.Wallpapers
import java.time.LocalTime

enum class AreaSection(val label: String, val shortLabel: String, val icon: ImageVector) {
    PcNow("Agora", "Agora", Icons.Outlined.Memory),
    PcRoutines("Rotinas", "Rotinas", Icons.Rounded.Bolt),
    PcFiles("Arquivos", "Arquivos", Icons.Outlined.Folder),
    WorkToday("Hoje", "Hoje", Icons.Outlined.Event),
    WorkSessions("Sessões", "Sessões", Icons.Outlined.ChatBubbleOutline),
    WorkTasks("Tarefas", "Tarefas", Icons.Outlined.Checklist),
    ServersOnline("No ar", "No ar", Icons.Outlined.Dns),
    ServersDownloads("Downloads", "Downloads", Icons.Outlined.Download),
    VisualThemes("Temas", "Temas", Icons.Outlined.Palette),
    VisualWallpapers("Papéis de parede", "Papéis", Icons.Outlined.Wallpaper),
    AccessMethods("Formas de usar", "Formas", Icons.Outlined.WifiTethering),
    AccessDevices("Aparelhos", "Aparelhos", Icons.Outlined.PhoneAndroid),
}

enum class Area(val label: String, val icon: ImageVector, val parts: List<AreaSection> = emptyList()) {
    Home("Início", Icons.Outlined.Home),
    Pc("PC", Icons.Outlined.DesktopWindows, listOf(AreaSection.PcNow, AreaSection.PcRoutines, AreaSection.PcFiles)),
    Smarthome("Casa", Icons.Outlined.Lightbulb),
    Work("Trabalho", Icons.Outlined.FactCheck, listOf(AreaSection.WorkToday, AreaSection.WorkSessions, AreaSection.WorkTasks)),
    Servers("Servidores", Icons.Outlined.Dns, listOf(AreaSection.ServersOnline, AreaSection.ServersDownloads)),
    Visual("Visual", Icons.Outlined.Palette, listOf(AreaSection.VisualThemes, AreaSection.VisualWallpapers)),
    Access("Acesso", Icons.Outlined.WifiTethering, listOf(AreaSection.AccessMethods, AreaSection.AccessDevices)),
    Settings("Ajustes", Icons.Outlined.Tune),
}

data class Route(val area: Area, val section: AreaSection? = area.parts.firstOrNull()) {
    val text: String
        get() = listOfNotNull(area.name, section?.name).joinToString("/")

    companion object {
        val HOME = Route(Area.Home)

        fun parse(text: String?): Route {
            val (areaName, sectionName) = (text ?: "").split("/").let { it.getOrNull(0) to it.getOrNull(1) }
            val area = Area.entries.firstOrNull { it.name == areaName } ?: return HOME
            return Route(area, area.parts.firstOrNull { it.name == sectionName } ?: area.parts.firstOrNull())
        }
    }
}

sealed interface Sheet {
    data object Areas : Sheet
    data class Ask(val listen: Boolean = false) : Sheet
    data class Device(val id: String) : Sheet
    data object AddDevice : Sheet
    data class Power(val action: String) : Sheet
    data object Unpair : Sheet
    data class Server(val key: String) : Sheet
    data class Task(val id: String) : Sheet
    data class Theme(val id: String) : Sheet
}

data class Data(
    val pcName: String,
    val link: Link,
    val state: PcState?,
    val busy: String? = null,
    val smarthome: SmarthomeView = SmarthomeView.Loading,
    val connections: Connections = Connections(),
    val servers: ServersView = ServersView.Loading,
    val asking: Asking? = null,
    val claude: ClaudeView = ClaudeView.Loading,
    val transfer: TransferView = TransferView.Loading,
    val autoSend: Boolean = false,
    val downloads: PcDownloads? = null,
    val tasks: List<Task>? = null,
    val looks: List<Look>? = null,
    val wallpapers: Wallpapers? = null,
    val options: ColorOptions? = null,
    val askingPc: Boolean = false,
    val sizes: CardSizes = CardSizes.DEFAULT,
    val theme: Theme = Theme.Dark,
    val accent: Accent = Accent.Blue,
    val phoneAlerts: Boolean = false,
    val pc: SavedPc? = null,
    val version: String = "",
    val cpuHistory: List<Int> = emptyList(),
)

data class Actions(
    val home: HomeActions = HomeActions(),
    val servers: ServerActions = ServerActions(),
    val claude: ClaudeActions = ClaudeActions(),
    val visual: VisualActions = VisualActions(),
    val wallpapers: WallpaperActions = WallpaperActions(),
    val tasks: TaskActions = TaskActions(),
    val setSize: (String, CardSize) -> Unit = { _, _ -> },
    val resetSizes: () -> Unit = {},
    val theme: (Theme) -> Unit = {},
    val accent: (Accent) -> Unit = {},
    val route: (Route) -> Unit = {},
    val forget: () -> Unit = {},
    val desk: () -> Unit = {},
)

private const val ENTER_MS = 220
private const val EXIT_MS = 90

internal fun greeting(hour: Int = LocalTime.now().hour): String = when (hour) {
    in 5..11 -> "Bom dia"
    in 12..17 -> "Boa tarde"
    else -> "Boa noite"
}

@Composable
private fun linkStatus(link: Link): Pair<String, Color?> = when (link) {
    Link.Online -> "Conectado" to colors.good
    Link.Connecting -> "Conectando…" to null
    Link.Searching -> "Procurando…" to null
    is Link.Offline -> "Sem contato" to colors.danger
}

@Composable
fun MyLinuxScreen(
    data: Data,
    actions: Actions,
    snackbar: SnackbarHostState,
    initial: Route = Route.HOME,
    jumpTo: Route? = null,
    onJumped: () -> Unit = {},
    initialSheet: Sheet? = null,
    initialEditing: Boolean = false,
) {
    var routeText by rememberSaveable { mutableStateOf(initial.text) }
    val route = Route.parse(routeText)
    val lastSection = remember { mutableStateMapOf<Area, AreaSection>() }
    var sheet by remember { mutableStateOf(initialSheet) }
    var editing by rememberSaveable { mutableStateOf(initialEditing) }
    val goTo = { next: Route ->
        next.section?.let { lastSection[next.area] = it }
        if (next.area != Area.Home) editing = false
        routeText = next.text
    }
    val goToArea = { area: Area -> goTo(Route(area, lastSection[area] ?: area.parts.firstOrNull())) }
    LaunchedEffect(routeText) { actions.route(route) }
    LaunchedEffect(jumpTo) {
        if (jumpTo != null) {
            sheet = null
            goTo(jumpTo)
            onJumped()
        }
    }
    BackHandler(enabled = editing || (sheet == null && route.area != Area.Home)) {
        if (editing) editing = false else goTo(Route.HOME)
    }

    Box(Modifier.fillMaxSize().background(colors.background)) {
        Column(Modifier.fillMaxSize().statusBarsPadding()) {
            AreaHeader(
                data, route, editing,
                onEdit = { editing = it },
                onAsk = { sheet = Sheet.Ask() },
                onStatus = { goTo(Route(Area.Access, AreaSection.AccessDevices)) },
            )
            BusyLine(data.busy != null)
            AnimatedArea(routeText, Modifier.weight(1f)) { shown ->
                Column(Modifier.fillMaxSize()) {
                    if (shown.area != Area.Home && data.link is Link.Offline) OfflineBanner(data.link.reason)
                    Box(Modifier.weight(1f)) {
                        AreaContent(shown, data, actions, editing, onEdit = { editing = it }, goTo = goTo, open = { sheet = it })
                    }
                }
            }
        }
        if (!editing) {
            AreaBar(
                route,
                onAreas = { sheet = Sheet.Areas },
                onSection = { goTo(Route(route.area, it)) },
                modifier = Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(12.dp),
            )
        }
        MyLinuxSnackbar(snackbar, Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(bottom = if (editing) 16.dp else 84.dp))
        SheetLayer(sheet, onClose = { sheet = null }) { shownSheet ->
            SheetContent(shownSheet, data, actions, route, goToArea = { sheet = null; goToArea(it) }, close = { sheet = null })
        }
        data.asking?.let { QuestionDialog(it, actions.servers) }
    }
}

@Composable
private fun BusyLine(busy: Boolean) {
    if (busy) {
        LinearProgressIndicator(Modifier.fillMaxWidth().height(2.dp), color = colors.accent, trackColor = Color.Transparent)
    } else {
        Spacer(Modifier.height(2.dp))
    }
}

@Composable
private fun AnimatedArea(routeText: String, modifier: Modifier, content: @Composable (Route) -> Unit) {
    val rise = with(LocalDensity.current) { 6.dp.roundToPx() }
    AnimatedContent(
        targetState = routeText,
        transitionSpec = {
            (fadeIn(tween(ENTER_MS, easing = EaseOut)) + slideInVertically(tween(ENTER_MS, easing = EaseOut)) { rise })
                .togetherWith(fadeOut(tween(EXIT_MS)))
        },
        label = "area",
        modifier = modifier,
    ) { shown -> content(Route.parse(shown)) }
}

@Composable
private fun MyLinuxSnackbar(state: SnackbarHostState, modifier: Modifier) {
    val c = colors
    SnackbarHost(state, modifier = modifier) { message ->
        Snackbar(
            message,
            shape = RoundedCornerShape(14.dp),
            containerColor = c.ink,
            contentColor = c.background,
            actionColor = c.background.copy(alpha = 0.75f),
            modifier = Modifier.padding(horizontal = 16.dp),
        )
    }
}

@Composable
private fun AreaHeader(data: Data, route: Route, editing: Boolean, onEdit: (Boolean) -> Unit, onAsk: () -> Unit, onStatus: () -> Unit) {
    val title = when {
        route.area != Area.Home -> route.area.label
        editing -> "Editar a Início"
        data.link == Link.Online -> greeting()
        else -> "MyLinux"
    }
    Row(
        Modifier.fillMaxWidth().padding(start = 16.dp, end = 12.dp, top = 14.dp, bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Text(
            title,
            style = MaterialTheme.typography.headlineMedium,
            color = colors.ink,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
        )
        if (editing) {
            ActionButton("Pronto", { onEdit(false) }, type = ButtonType.Filled, small = true)
        } else {
            val (text, dot) = linkStatus(data.link)
            val busy = data.busy
            StatusChip(busy ?: text, if (busy != null) null else dot, onStatus, Modifier.widthIn(max = 172.dp))
            if (route.area == Area.Home && data.state != null) {
                ActionIconButton(Icons.Outlined.Edit, "Editar os cartões", { onEdit(true) })
            }
            ActionIconButton(Icons.Outlined.Search, "Pedir", onAsk)
        }
    }
}

@Composable
private fun OfflineBanner(reason: String) {
    val c = colors
    val shape = RoundedCornerShape(14.dp)
    Row(
        Modifier
            .fillMaxWidth()
            .padding(start = 16.dp, end = 16.dp, top = 6.dp)
            .clip(shape)
            .background(mix(c.danger, c.surface, 0.12f))
            .border(1.dp, mix(c.danger, c.border, 0.26f), shape)
            .padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Dot(c.danger)
        Text(reason, style = MaterialTheme.typography.bodySmall, color = c.ink, maxLines = 3, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun AreaBar(route: Route, onAreas: () -> Unit, onSection: (AreaSection) -> Unit, modifier: Modifier = Modifier) {
    val c = colors
    val shape = RoundedCornerShape(22.dp)
    Row(
        modifier
            .fillMaxWidth()
            .height(64.dp)
            .shadow(18.dp, shape, ambientColor = Color.Black, spotColor = Color.Black)
            .clip(shape)
            .background(c.glass)
            .border(1.dp, c.border2, shape)
            .padding(6.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            Modifier
                .size(52.dp)
                .clip(RoundedCornerShape(17.dp))
                .background(c.accent)
                .clickable(role = Role.Button, onClick = onAreas)
                .semantics { contentDescription = "Áreas: ${route.area.label}" },
            contentAlignment = Alignment.Center,
        ) {
            Icon(route.area.icon, contentDescription = null, tint = c.accentInk, modifier = Modifier.size(22.dp))
        }
        Row(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            val parts = route.area.parts
            if (parts.isEmpty()) {
                SectionTab(route.area.icon, route.area.label, chosen = true, onClick = {}, modifier = Modifier.weight(1f))
            } else {
                parts.forEach { section ->
                    SectionTab(section.icon, section.shortLabel, chosen = section == route.section, onClick = { onSection(section) }, modifier = Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
private fun SectionTab(icon: ImageVector, label: String, chosen: Boolean, onClick: () -> Unit, modifier: Modifier) {
    val c = colors
    val ink = if (chosen) c.ink else c.ink2
    Column(
        modifier
            .height(52.dp)
            .clip(RoundedCornerShape(15.dp))
            .background(if (chosen) c.surface3 else Color.Transparent)
            .selectable(selected = chosen, role = Role.Tab, onClick = { if (!chosen) onClick() })
            .padding(horizontal = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(3.dp, Alignment.CenterVertically),
    ) {
        Icon(icon, contentDescription = null, tint = ink, modifier = Modifier.size(20.dp))
        Text(label, style = MaterialTheme.typography.labelSmall, color = ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun SheetLayer(sheet: Sheet?, onClose: () -> Unit, content: @Composable (Sheet) -> Unit) {
    var last by remember { mutableStateOf(sheet) }
    if (sheet != null) last = sheet
    BackHandler(enabled = sheet != null, onBack = onClose)
    AnimatedVisibility(sheet != null, enter = fadeIn(tween(200)), exit = fadeOut(tween(200))) {
        Box(
            Modifier
                .fillMaxSize()
                .background(Color.Black.copy(alpha = 0.42f))
                .clickable(interactionSource = remember { MutableInteractionSource() }, indication = null, onClick = onClose),
        )
    }
    AnimatedVisibility(
        sheet != null,
        enter = slideInVertically(tween(260, easing = EaseOut)) { it },
        exit = slideOutVertically(tween(200)) { it },
        modifier = Modifier.fillMaxSize(),
    ) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.BottomCenter) {
            last?.let { content(it) }
        }
    }
}

@Composable
fun BaseSheet(
    title: String,
    onClose: () -> Unit,
    footer: (@Composable RowScope.() -> Unit)? = null,
    scroll: Boolean = true,
    content: @Composable ColumnScope.() -> Unit,
) {
    val c = colors
    val shape = RoundedCornerShape(topStart = 26.dp, topEnd = 26.dp)
    BoxWithConstraints(Modifier.fillMaxSize(), contentAlignment = Alignment.BottomCenter) {
        Column(
            Modifier
                .fillMaxWidth()
                .heightIn(max = maxHeight * 0.88f)
                .shadow(24.dp, shape)
                .clip(shape)
                .background(c.surface)
                .border(1.dp, c.border, shape)
                .pointerInput(Unit) { detectTapGestures { } }
                .navigationBarsPadding()
                .imePadding(),
        ) {
            Box(Modifier.padding(top = 10.dp).size(width = 38.dp, height = 4.dp).clip(RoundedCornerShape(2.dp)).background(c.surface3).align(Alignment.CenterHorizontally))
            Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 12.dp, top = 12.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(title, style = MaterialTheme.typography.titleLarge, color = c.ink, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                ActionIconButton(Icons.Rounded.Close, "Fechar", onClose)
            }
            Column(
                Modifier
                    .weight(1f, fill = false)
                    .let { if (scroll) it.verticalScroll(rememberScrollState()) else it }
                    .padding(start = 20.dp, end = 20.dp, top = 8.dp, bottom = if (footer == null) 20.dp else 12.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
                content = content,
            )
            if (footer != null) {
                Box(Modifier.fillMaxWidth().height(1.dp).background(c.border))
                Row(
                    Modifier.fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 14.dp, bottom = 20.dp),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    content = footer,
                )
            }
        }
    }
}

@Composable
private fun SheetContent(sheet: Sheet, data: Data, actions: Actions, route: Route, goToArea: (Area) -> Unit, close: () -> Unit) {
    when (sheet) {
        Sheet.Areas -> BaseSheet("Áreas", close) { AreaGrid(route.area, goToArea) }
        is Sheet.Ask -> AskSheet(data, actions.home, sheet.listen, close)
        is Sheet.Device -> DeviceSheet(sheet.id, data, actions, close)
        Sheet.AddDevice -> AddDeviceSheet(data.connections, actions.home.smarthome, close)
        is Sheet.Power -> PowerSheet(sheet.action, data, actions, close)
        Sheet.Unpair -> UnpairSheet(data, actions, close)
        is Sheet.Server -> ServerDetailSheet(sheet.key, data, actions, close)
        is Sheet.Task -> TaskSheet(sheet.id, data, actions, close)
        is Sheet.Theme -> ThemeSheet(sheet.id, data, actions, close)
    }
}

@Composable
private fun AreaGrid(current: Area, onArea: (Area) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Area.entries.chunked(4).forEach { row ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                row.forEach { area -> AreaButton(area, area == current, Modifier.weight(1f)) { onArea(area) } }
            }
        }
    }
}

@Composable
private fun AreaButton(area: Area, here: Boolean, modifier: Modifier, onClick: () -> Unit) {
    val c = colors
    val ink = if (here) c.accent else c.ink2
    Column(
        modifier
            .clip(RoundedCornerShape(16.dp))
            .background(if (here) c.accentSoft else Color.Transparent)
            .clickable(role = Role.Button, onClick = onClick)
            .padding(vertical = 14.dp, horizontal = 4.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Icon(area.icon, contentDescription = null, tint = ink, modifier = Modifier.size(24.dp))
        Text(area.label, style = MaterialTheme.typography.labelMedium.copy(fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold), color = ink, maxLines = 1)
    }
}

@Composable
private fun AreaContent(route: Route, data: Data, actions: Actions, editing: Boolean, onEdit: (Boolean) -> Unit, goTo: (Route) -> Unit, open: (Sheet) -> Unit) {
    val state = data.state
    if (state == null && route.area != Area.Settings && route.area != Area.Access) {
        if (data.link is Link.Offline && route.area == Area.Home) {
            ScrollingArea { NoContact(data.link.reason) }
        } else {
            Loading(Modifier.fillMaxSize())
        }
        return
    }
    when (route.area) {
        Area.Home -> HomeScreen(data, actions, editing, onEdit, goTo, open)
        Area.Pc -> when (route.section) {
            AreaSection.PcRoutines -> PcRoutines(state!!, actions.home)
            AreaSection.PcFiles -> PcFiles(data, actions.home.transfer)
            else -> PcNow(state!!, data.cpuHistory, actions.home, open)
        }
        Area.Smarthome -> SmarthomeArea(data, actions, goTo, open)
        Area.Work -> WorkArea(route.section, data, actions, open)
        Area.Servers -> ServersArea(route.section, data, actions, open)
        Area.Visual -> VisualArea(route.section, data, actions, open)
        Area.Access -> AccessArea(route.section, data, actions, open)
        Area.Settings -> SettingsArea(data, actions)
    }
}

@Composable
fun ScrollingArea(modifier: Modifier = Modifier, spacing: Dp = BlockSpacing, content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(AreaInset),
        verticalArrangement = Arrangement.spacedBy(spacing),
        content = content,
    )
}

@Composable
private fun NoContact(reason: String) {
    Focus(label = "Sem contato", title = "O PC não respondeu", supporting = reason, danger = true)
}
