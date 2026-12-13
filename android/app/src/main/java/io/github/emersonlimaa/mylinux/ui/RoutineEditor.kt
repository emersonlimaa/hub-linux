package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.ArrowDropDown
import androidx.compose.material.icons.rounded.ArrowUpward
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Public
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Terminal
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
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
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.Editing
import io.github.emersonlimaa.mylinux.net.MonitorOption
import io.github.emersonlimaa.mylinux.net.Option
import io.github.emersonlimaa.mylinux.net.Routine
import io.github.emersonlimaa.mylinux.net.RoutineDetail
import io.github.emersonlimaa.mylinux.net.RoutineItem
import io.github.emersonlimaa.mylinux.net.RoutineOptions

internal object RoutineItemType {
    const val APP = "app"
    const val SITES = "sites"
    const val COMMAND = "command"
}

private val CHROMIUM_BROWSERS = listOf("chrome", "chromium", "brave", "edge", "vivaldi", "opera")
private val CODE_EDITORS = listOf("cursor", "code")

internal fun isChromium(browser: String): Boolean = CHROMIUM_BROWSERS.any { browser.contains(it, ignoreCase = true) }

internal fun claudePanelLink(app: String): String? {
    val editor = app.lowercase()
    if (CODE_EDITORS.none { it in editor }) return null
    val scheme = if ("cursor" in editor) "cursor" else "vscode"
    return "$scheme://anthropic.claude-code/open"
}

internal fun parseSites(text: String): List<String> = text.split('\n', ' ', ',').map { it.trim() }.filter { it.isNotEmpty() }

internal fun <T> List<T>.moveUp(index: Int): List<T> = toMutableList().apply { add(index - 1, removeAt(index)) }

private fun <T> List<T>.withoutIndex(index: Int): List<T> = filterIndexed { i, _ -> i != index }

private fun <T> List<T>.replacedOrAdded(index: Int?, value: T): List<T> =
    toMutableList().apply { if (index == null) add(value) else set(index, value) }

@Composable
fun RoutineEditor(
    editing: Editing,
    onSave: (RoutineDetail) -> Unit,
    onDelete: (RoutineDetail) -> Unit,
    onClose: () -> Unit,
    framed: Boolean = true,
) {
    val options = editing.options
    var draft by remember(editing) { mutableStateOf(editing.routine) }
    var item by remember(editing) { mutableStateOf<Pair<Int?, RoutineItem>?>(null) }
    var askDelete by remember(editing) { mutableStateOf(false) }
    val isNew = editing.routine.id.isEmpty()

    EditorScaffold(
        title = if (isNew) "Nova rotina" else "Editar rotina",
        doneLabel = "Salvar",
        doneEnabled = draft.name.isNotBlank(),
        onDone = { onSave(draft.copy(name = draft.name.trim())) },
        onClose = onClose,
        framed = framed,
    ) {
        NameSection(draft) { draft = it }
        IconAndColorSection(draft, options) { draft = it }
        ItemsSection(draft, options, onEdit = { index, entry -> item = index to entry }) { draft = it }
        StartSection(draft, options) { draft = it }
        Section {
            Line(
                "Atalho na grade do PC",
                "Fixe na dock: um clique começa a rotina",
                trailing = { Switch(checked = draft.shortcut, onCheckedChange = { draft = draft.copy(shortcut = it) }) },
            )
        }
        if (!isNew) StopButton("Apagar rotina", { askDelete = true }, Modifier.fillMaxWidth())
    }

    item?.let { (index, entry) ->
        ItemEditor(entry, options, hexColor(draft.color), onClose = { item = null }) { changed ->
            draft = draft.copy(items = draft.items.replacedOrAdded(index, changed))
            item = null
        }
    }

    if (askDelete) {
        AlertDialog(
            onDismissRequest = { askDelete = false },
            title = { Text("Apagar ${draft.name}?") },
            text = { Text("A rotina e o atalho dela somem do PC. Os apps não são desinstalados.") },
            confirmButton = { Button(onClick = { askDelete = false; onDelete(editing.routine) }) { Text("Apagar") } },
            dismissButton = { TextButton(onClick = { askDelete = false }) { Text("Cancelar") } },
            containerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun EditorScaffold(
    title: String,
    doneLabel: String,
    doneEnabled: Boolean,
    onDone: () -> Unit,
    onClose: () -> Unit,
    framed: Boolean,
    content: @Composable ColumnScope.() -> Unit,
) {
    FullScreen(onClose, framed) {
        Scaffold(
            containerColor = MaterialTheme.colorScheme.background,
            topBar = {
                TopAppBar(
                    title = { Text(title) },
                    navigationIcon = { IconButton(onClick = onClose) { Icon(Icons.Rounded.Close, contentDescription = "Fechar") } },
                    actions = { PrimaryButton(doneLabel, onDone, Modifier.padding(end = 12.dp), enabled = doneEnabled) },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
                )
            },
        ) { padding ->
            Column(
                Modifier.padding(padding).fillMaxSize().verticalScroll(rememberScrollState()).padding(ScreenPadding),
                verticalArrangement = Arrangement.spacedBy(24.dp),
                content = content,
            )
        }
    }
}

@Composable
private fun NameSection(draft: RoutineDetail, onChange: (RoutineDetail) -> Unit) {
    Section {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            RoutineTile(Routine(draft.id, draft.name, draft.icon, draft.color), 56.dp)
            Spacer(Modifier.width(14.dp))
            OutlinedTextField(
                value = draft.name,
                onValueChange = { onChange(draft.copy(name = it)) },
                placeholder = { Text("Nome (ex.: Modo gamer)") },
                singleLine = true,
                shape = MaterialTheme.shapes.medium,
                modifier = Modifier.weight(1f),
            )
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun IconAndColorSection(draft: RoutineDetail, options: RoutineOptions, onChange: (RoutineDetail) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Section("Ícone e cor") {
        FlowRow(Modifier.padding(start = 12.dp, end = 12.dp, top = 12.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            options.icons.forEach { name ->
                val selected = draft.icon == name
                Box(
                    Modifier.size(44.dp).clip(CircleShape)
                        .background(if (selected) scheme.primary else Color.Transparent)
                        .clickable { onChange(draft.copy(icon = name)) },
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(routineIcon(name), contentDescription = name, tint = if (selected) scheme.onPrimary else scheme.onSurface)
                }
            }
        }
        FlowRow(Modifier.padding(16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            options.colors.forEach { hex ->
                val selected = draft.color.equals(hex, ignoreCase = true)
                Box(
                    Modifier.size(32.dp).clip(CircleShape).background(hexColor(hex))
                        .let { if (selected) it.border(3.dp, scheme.onSurface, CircleShape) else it }
                        .clickable { onChange(draft.copy(color = hex)) },
                )
            }
        }
    }
}

@Composable
private fun ItemsSection(
    draft: RoutineDetail,
    options: RoutineOptions,
    onEdit: (Int?, RoutineItem) -> Unit,
    onChange: (RoutineDetail) -> Unit,
) {
    Section("O que abre") {
        if (draft.items.isEmpty()) Note("Nada ainda. Acrescente apps, janelas do navegador com sites ou comandos.")
        draft.items.forEachIndexed { index, entry ->
            if (index > 0) LineDivider()
            ItemLine(entry, options, onClick = { onEdit(index, entry) }) {
                if (index > 0) {
                    IconButton(onClick = { onChange(draft.copy(items = draft.items.moveUp(index))) }) {
                        Icon(Icons.Rounded.ArrowUpward, contentDescription = "Subir")
                    }
                }
                IconButton(onClick = { onChange(draft.copy(items = draft.items.withoutIndex(index))) }) {
                    Icon(Icons.Rounded.Close, contentDescription = "Tirar")
                }
            }
        }
        LineDivider()
        Row(Modifier.fillMaxWidth().padding(12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            SoftButton("App", { onEdit(null, RoutineItem(RoutineItemType.APP)) }, Modifier.weight(1f), icon = Icons.Rounded.Add)
            SoftButton("Sites", { onEdit(null, RoutineItem(RoutineItemType.SITES)) }, Modifier.weight(1f), icon = Icons.Rounded.Add)
            SoftButton("Comando", { onEdit(null, RoutineItem(RoutineItemType.COMMAND)) }, Modifier.weight(1.2f), icon = Icons.Rounded.Add)
        }
    }
}

@Composable
private fun StartSection(draft: RoutineDetail, options: RoutineOptions, onChange: (RoutineDetail) -> Unit) {
    Section("Ao começar") {
        Line(
            "Não perturbe",
            "Os avisos não aparecem no PC até a rotina parar",
            trailing = { Switch(checked = draft.dnd, onCheckedChange = { onChange(draft.copy(dnd = it)) }) },
        )
        LineDivider()
        ChoiceLine(
            "Perfil de energia",
            if (options.powerAvailable) "Volta ao que era quando a rotina parar" else "Este PC não tem perfis de energia",
            draft.power,
            options.power,
            enabled = options.powerAvailable,
        ) { onChange(draft.copy(power = it)) }
    }
}

private fun appName(item: RoutineItem, options: RoutineOptions): String {
    val name = options.apps.firstOrNull { it.id == item.app }?.name ?: item.app.removeSuffix(".desktop")
    val folder = item.open.trimEnd('/').substringAfterLast('/').takeIf { it.isNotEmpty() }
    return name + (folder?.let { " ($it)" } ?: "")
}

private fun sitesTitle(item: RoutineItem, options: RoutineOptions): String =
    if (item.sites.isEmpty()) {
        "Página inicial" + (profileName(item, options)?.let { " · $it" } ?: "")
    } else {
        item.sites.joinToString(", ") { it.removePrefix("https://").removePrefix("http://").substringBefore('/') }
    }

internal fun itemTitle(item: RoutineItem, options: RoutineOptions): String = when (item.type) {
    RoutineItemType.APP -> appName(item, options)
    RoutineItemType.SITES -> sitesTitle(item, options)
    else -> item.command
}

internal fun itemSupporting(item: RoutineItem, options: RoutineOptions): String = when (item.type) {
    RoutineItemType.COMMAND -> "Comando"
    RoutineItemType.SITES -> listOf(
        browserName(item.browser, options),
        if (item.asApp) "cada site como app" else "janela nova",
        placeText(item, options),
    ).joinToString(" · ")
    else -> placeText(item, options) + if (item.then.isNotEmpty()) " · Claude junto" else ""
}

@Composable
private fun ItemLine(item: RoutineItem, options: RoutineOptions, onClick: () -> Unit, actions: @Composable () -> Unit) {
    Line(
        itemTitle(item, options).ifEmpty { "—" },
        itemSupporting(item, options),
        leading = {
            when (item.type) {
                RoutineItemType.APP -> RemoteImage(appImageKey(item.app), Modifier.size(32.dp), placeholder = false)
                RoutineItemType.SITES -> Icon(Icons.Rounded.Public, contentDescription = null)
                else -> Icon(Icons.Rounded.Terminal, contentDescription = null)
            }
        },
        trailing = { Row(verticalAlignment = Alignment.CenterVertically) { actions() } },
        onClick = onClick,
    )
}

internal fun appImageKey(app: String) = "app:$app"

private fun browserFor(id: String, options: RoutineOptions) =
    options.browsers.firstOrNull { it.id == id } ?: options.browsers.firstOrNull()

private fun profileName(item: RoutineItem, options: RoutineOptions): String? {
    if (item.profile.isEmpty()) return null
    return browserFor(item.browser, options)?.profiles?.firstOrNull { it.id == item.profile }?.name?.substringBefore(" (") ?: item.profile
}

private fun browserName(id: String, options: RoutineOptions): String =
    options.browsers.firstOrNull { it.id == id }?.name?.substringBefore(" (") ?: id.removeSuffix(".desktop")

private fun placeText(item: RoutineItem, options: RoutineOptions): String {
    val place = options.places.firstOrNull { it.id == item.place }
    if (place?.rect == null) return place?.name ?: "Onde ela abrir"
    val monitor = options.monitors.firstOrNull { it.id == item.monitor }
    val where = monitor?.name ?: options.monitors.firstOrNull { it.primary }?.let { "Principal (${it.id})" } ?: "Principal"
    return "$where · ${place.name}"
}

private fun finished(draft: RoutineItem, sites: List<String>): RoutineItem =
    if (draft.type == RoutineItemType.SITES) {
        draft.copy(sites = sites, asApp = draft.asApp && sites.isNotEmpty())
    } else {
        draft.copy(command = draft.command.trim(), open = draft.open.trim())
    }

private fun isValid(draft: RoutineItem): Boolean = when (draft.type) {
    RoutineItemType.APP -> draft.app.isNotEmpty()
    RoutineItemType.SITES -> true
    else -> draft.command.isNotBlank()
}

private val ITEM_TITLES = mapOf(
    RoutineItemType.APP to "App",
    RoutineItemType.SITES to "Sites no navegador",
    RoutineItemType.COMMAND to "Comando",
)

@Composable
internal fun ItemEditor(
    item: RoutineItem,
    options: RoutineOptions,
    color: Color,
    onClose: () -> Unit,
    framed: Boolean = true,
    onDone: (RoutineItem) -> Unit,
) {
    var draft by remember(item) { mutableStateOf(item) }
    var urls by remember(item) { mutableStateOf(item.sites.joinToString("\n")) }
    var picking by remember(item) { mutableStateOf(item.type == RoutineItemType.APP && item.app.isEmpty()) }

    EditorScaffold(
        title = ITEM_TITLES[draft.type].orEmpty(),
        doneLabel = "Pronto",
        doneEnabled = isValid(draft),
        onDone = { onDone(finished(draft, parseSites(urls))) },
        onClose = onClose,
        framed = framed,
    ) {
        when (draft.type) {
            RoutineItemType.APP -> AppSection(draft, options, picking, onPicking = { picking = it }) { draft = it }
            RoutineItemType.SITES -> SitesSection(draft, options, urls, onUrls = { urls = it }) { draft = it }
            else -> CommandSection(draft) { draft = it }
        }
        if (draft.type == RoutineItemType.APP && !picking) OpenWithSection(draft) { draft = it }
        if (draft.type != RoutineItemType.COMMAND) PlacementSection(draft, options, color) { draft = it }
    }
}

@Composable
private fun AppSection(
    draft: RoutineItem,
    options: RoutineOptions,
    picking: Boolean,
    onPicking: (Boolean) -> Unit,
    onChange: (RoutineItem) -> Unit,
) {
    var search by remember { mutableStateOf("") }
    Section("Qual app") {
        if (!picking) {
            Line(
                options.apps.firstOrNull { it.id == draft.app }?.name ?: draft.app,
                leading = { RemoteImage(appImageKey(draft.app), Modifier.size(36.dp), placeholder = false) },
                trailing = { SoftButton("Trocar", { onPicking(true) }) },
            )
            return@Section
        }
        OutlinedTextField(
            value = search,
            onValueChange = { search = it },
            placeholder = { Text("Procurar app do PC") },
            leadingIcon = { Icon(Icons.Rounded.Search, contentDescription = null) },
            singleLine = true,
            shape = CircleShape,
            modifier = Modifier.fillMaxWidth().padding(12.dp),
        )
        val shown = options.apps.filter { search.isBlank() || it.name.contains(search.trim(), ignoreCase = true) }
        LazyColumn(Modifier.heightIn(max = 420.dp)) {
            items(shown, key = { it.id }) { app ->
                Line(
                    app.name,
                    leading = { RemoteImage(appImageKey(app.id), Modifier.size(32.dp), placeholder = false) },
                    trailing = if (app.id == draft.app) ({ Icon(Icons.Rounded.Check, contentDescription = "Escolhido") }) else null,
                    onClick = { onChange(draft.copy(app = app.id)); onPicking(false) },
                )
            }
        }
    }
}

@Composable
private fun SitesSection(
    draft: RoutineItem,
    options: RoutineOptions,
    urls: String,
    onUrls: (String) -> Unit,
    onChange: (RoutineItem) -> Unit,
) {
    Section("Quais sites") {
        ChoiceLine("Navegador", null, draft.browser, options.browsers.map { Option(it.id, it.name) }) {
            onChange(draft.copy(browser = it, profile = ""))
        }
        val profiles = browserFor(draft.browser, options)?.profiles.orEmpty()
        if (profiles.isNotEmpty()) {
            LineDivider()
            ChoiceLine("Perfil", "A conta do navegador", draft.profile, listOf(Option("", "O de sempre")) + profiles) {
                onChange(draft.copy(profile = it))
            }
        }
        LineDivider()
        val chromium = isChromium(draft.browser.ifEmpty { options.defaultBrowser })
        Line(
            "Cada site como app",
            if (chromium) "Uma janela por site, sem a barra do navegador" else "Só no Chrome, Chromium, Brave, Edge e Vivaldi",
            trailing = { Switch(checked = draft.asApp && chromium, onCheckedChange = { onChange(draft.copy(asApp = it)) }, enabled = chromium) },
        )
        LineDivider()
        OutlinedTextField(
            value = urls,
            onValueChange = onUrls,
            placeholder = { Text("Um por linha, ex.: mail.google.com (sem nenhum, abre a página inicial)") },
            minLines = 4,
            shape = MaterialTheme.shapes.medium,
            modifier = Modifier.fillMaxWidth().padding(12.dp),
        )
    }
}

@Composable
private fun CommandSection(draft: RoutineItem, onChange: (RoutineItem) -> Unit) {
    Section("Comando") {
        OutlinedTextField(
            value = draft.command,
            onValueChange = { onChange(draft.copy(command = it)) },
            placeholder = { Text("ex.: steam steam://rungameid/570") },
            singleLine = true,
            shape = MaterialTheme.shapes.medium,
            modifier = Modifier.fillMaxWidth().padding(12.dp),
        )
        Note("Roda no PC sem janela. Outros exemplos: nautilus ~/Projetos · pactl set-sink-volume @DEFAULT_SINK@ 40%")
    }
}

@Composable
private fun OpenWithSection(draft: RoutineItem, onChange: (RoutineItem) -> Unit) {
    Section("Abrir junto") {
        OutlinedTextField(
            value = draft.open,
            onValueChange = { onChange(draft.copy(open = it)) },
            placeholder = { Text("Pasta ou arquivo no PC (opcional)") },
            singleLine = true,
            shape = MaterialTheme.shapes.medium,
            modifier = Modifier.fillMaxWidth().padding(12.dp),
        )
        claudePanelLink(draft.app)?.let { link ->
            LineDivider()
            Line(
                "Abrir o Claude junto",
                "O painel do Claude Code abre na janela da pasta, logo que ela aparece",
                trailing = {
                    Switch(checked = draft.then.isNotEmpty(), onCheckedChange = { on -> onChange(draft.copy(then = if (on) link else "")) })
                },
            )
        }
        Note("Pastas do mesmo app abrem uma de cada vez, na ordem da lista.")
    }
}

@Composable
private fun PlacementSection(draft: RoutineItem, options: RoutineOptions, color: Color, onChange: (RoutineItem) -> Unit) {
    Section("Onde a janela fica") {
        ChoiceLine("Pedaço da tela", null, draft.place, options.places.map { Option(it.id, it.name) }) { onChange(draft.copy(place = it)) }
        val rect = options.places.firstOrNull { it.id == draft.place }?.rect
        if (rect != null) {
            LineDivider()
            val primary = options.monitors.firstOrNull { it.primary }
            val monitors = listOf(Option("", "Principal" + (primary?.let { " (${it.name})" } ?: ""))) +
                options.monitors.map { Option(it.id, it.name) }
            ChoiceLine("Monitor", null, draft.monitor, monitors) { onChange(draft.copy(monitor = it)) }
            if (options.monitors.isNotEmpty()) MonitorPreview(options.monitors, draft.monitor, rect, color)
        }
        Note("A janela que demora a abrir é esperada até um minuto. Precisa da extensão do MyLinux no PC.")
    }
}

@Composable
private fun ChoiceLine(
    title: String,
    supporting: String?,
    selected: String,
    choices: List<Option>,
    enabled: Boolean = true,
    onPick: (String) -> Unit,
) {
    var open by remember { mutableStateOf(false) }
    val scheme = MaterialTheme.colorScheme
    Box {
        Line(
            title,
            supporting,
            trailing = {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        choices.firstOrNull { it.id == selected }?.name ?: choices.firstOrNull()?.name.orEmpty(),
                        style = MaterialTheme.typography.bodyMedium,
                        color = if (enabled) scheme.onSurface else scheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.widthIn(max = 160.dp),
                    )
                    Icon(Icons.Rounded.ArrowDropDown, contentDescription = null)
                }
            },
            onClick = if (enabled) ({ open = true }) else null,
        )
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            choices.forEach { choice ->
                DropdownMenuItem(
                    text = { Text(choice.name) },
                    trailingIcon = if (choice.id == selected) ({ Icon(Icons.Rounded.Check, contentDescription = null) }) else null,
                    onClick = { open = false; onPick(choice.id) },
                )
            }
        }
    }
}

@Composable
private fun MonitorPreview(monitors: List<MonitorOption>, selected: String, rect: List<Double>, color: Color) {
    val measurer = rememberTextMeasurer()
    val line = MaterialTheme.colorScheme.onSurface
    val label = TextStyle(color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 10.sp)
    Canvas(Modifier.fillMaxWidth().height(130.dp).padding(16.dp)) {
        val left = monitors.minOf { it.x }
        val top = monitors.minOf { it.y }
        val right = monitors.maxOf { it.x + it.width }
        val bottom = monitors.maxOf { it.y + it.height }
        val scale = minOf(size.width / (right - left), size.height / (bottom - top))
        val dx = (size.width - (right - left) * scale) / 2
        val dy = (size.height - (bottom - top) * scale) / 2
        val target = monitors.firstOrNull { it.id == selected } ?: monitors.firstOrNull { it.primary } ?: monitors.first()
        monitors.forEach { m ->
            val origin = Offset(dx + (m.x - left) * scale + 2, dy + (m.y - top) * scale + 2)
            val area = Size(m.width * scale - 4, m.height * scale - 4)
            drawRoundRect(line.copy(alpha = if (m == target) 0.12f else 0.05f), origin, area, CornerRadius(10f))
            drawRoundRect(line.copy(alpha = 0.3f), origin, area, CornerRadius(10f), style = Stroke(1.5f))
            if (m == target) {
                val inner = Offset(origin.x + 6 + rect[0].toFloat() * (area.width - 12), origin.y + 6 + rect[1].toFloat() * (area.height - 12))
                drawRoundRect(color.copy(alpha = 0.9f), inner, Size(rect[2].toFloat() * (area.width - 12) - 2, rect[3].toFloat() * (area.height - 12) - 2), CornerRadius(6f))
            }
            val text = measurer.measure((if (m.primary) "★ " else "") + m.id, label)
            drawText(text, topLeft = Offset(origin.x + (area.width - text.size.width) / 2, origin.y + area.height - text.size.height - 4))
        }
    }
}
