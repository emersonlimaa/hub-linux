package io.github.emersonlimaa.mylinux

import android.Manifest
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import io.github.emersonlimaa.mylinux.alerts.ClaudeAlertsService
import io.github.emersonlimaa.mylinux.data.SavedPc
import io.github.emersonlimaa.mylinux.desk.DeskActivity
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.ui.Actions
import io.github.emersonlimaa.mylinux.ui.Area
import io.github.emersonlimaa.mylinux.ui.AreaSection
import io.github.emersonlimaa.mylinux.ui.ClaudeActions
import io.github.emersonlimaa.mylinux.ui.ClaudeScreen
import io.github.emersonlimaa.mylinux.ui.ConnectScreen
import io.github.emersonlimaa.mylinux.ui.Data
import io.github.emersonlimaa.mylinux.ui.DownloadActions
import io.github.emersonlimaa.mylinux.ui.HomeActions
import io.github.emersonlimaa.mylinux.ui.ImageSource
import io.github.emersonlimaa.mylinux.ui.LocalImages
import io.github.emersonlimaa.mylinux.ui.MyLinuxScreen
import io.github.emersonlimaa.mylinux.ui.RoutineEditor
import io.github.emersonlimaa.mylinux.ui.Route
import io.github.emersonlimaa.mylinux.ui.ServerActions
import io.github.emersonlimaa.mylinux.ui.SmarthomeActions
import io.github.emersonlimaa.mylinux.ui.TaskActions
import io.github.emersonlimaa.mylinux.ui.TransferActions
import io.github.emersonlimaa.mylinux.ui.TransferScreen
import io.github.emersonlimaa.mylinux.ui.VisualActions
import io.github.emersonlimaa.mylinux.ui.WallpaperActions
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.put

private const val DEFAULT_ROTATION_MINUTES = 30

@Composable
internal fun AppScreen(model: AppModel, jumpTo: Route?, onJumped: () -> Unit, version: String) {
    val pc by model.pc.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(Unit) { model.messages.collect { snackbar.showSnackbar(it) } }
    val saved = pc
    if (saved == null) {
        PairingScreen(model)
    } else {
        PairedScreen(model, saved, snackbar, jumpTo, onJumped, version)
    }
}

@Composable
private fun PairingScreen(model: AppModel) {
    val found by model.found.collectAsStateWithLifecycle()
    val pairing by model.pairing.collectAsStateWithLifecycle()
    ConnectScreen(
        found = found,
        pairing = pairing,
        onPick = { model.pair(it.name, it.host, it.port, it.fingerprint) },
        onAddress = { host, port -> model.pair(host, host, port, null) },
        onCode = model::confirmCode,
        onCancel = model::cancelPairing,
    )
}

@Composable
private fun PairedScreen(
    model: AppModel,
    saved: SavedPc,
    snackbar: SnackbarHostState,
    jumpTo: Route?,
    onJumped: () -> Unit,
    version: String,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val editing by model.editing.collectAsStateWithLifecycle()
    val claude by model.claude.collectAsStateWithLifecycle()
    val claudeOpen by model.claudeOpen.collectAsStateWithLifecycle()
    val claudeDetail by model.claudeDetail.collectAsStateWithLifecycle()
    val claudeSending by model.claudeSending.collectAsStateWithLifecycle()
    val transfer by model.transfer.collectAsStateWithLifecycle()
    val transferOpen by model.transferOpen.collectAsStateWithLifecycle()
    val autoSend by model.autoSend.collectAsStateWithLifecycle()
    val wallpapers by model.wallpapers.collectAsStateWithLifecycle()

    val transferActions = remember(model) { transferActions(model, context) }
    val claudeActions = rememberClaudeActions(model, snackbar)
    val downloadActions = remember(model) { downloadActions(model) }
    val photo = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) scope.launch { readPhotoAsJpeg(context.contentResolver, uri)?.let { model.uploadPhoto(it.first, it.second) } }
    }
    val images = remember(saved) { imageSource(saved) }

    val actions = Actions(
        home = homeActions(model, downloadActions, transferActions),
        servers = ServerActions(
            act = { item, action -> model.server(item, action) },
            confirm = { question -> model.server(question.item, question.action, confirmed = true) },
            dismiss = model::dismissQuestion,
            service = { service, action -> model.service(service, action) },
        ),
        claude = claudeActions,
        visual = visualActions(model),
        wallpapers = WallpaperActions(
            use = { name -> model.act("Trocando o papel de parede…") { useWallpaper(name) } },
            next = { model.act("Trocando o papel de parede…") { nextWallpaper() } },
            rotation = { on ->
                model.act {
                    setRotation(on, wallpapers?.interval ?: DEFAULT_ROTATION_MINUTES)
                    model.loadWallpapers()
                }
            },
            upload = { photo.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) },
        ),
        tasks = TaskActions(
            add = { text -> model.task { addTask(text) } },
            toggle = { id -> model.task { toggleTask(id) } },
            remove = { id -> model.task { removeTask(id) } },
        ),
        setSize = model::setSize,
        resetSizes = model::resetSizes,
        theme = model::setTheme,
        accent = model::setAccent,
        route = { route -> watch(model, route) },
        forget = model::forget,
        desk = { context.startActivity(Intent(context, DeskActivity::class.java)) },
    )

    CompositionLocalProvider(LocalImages provides images) {
        MyLinuxScreen(
            data = screenData(model, saved, version),
            actions = actions,
            snackbar = snackbar,
            jumpTo = jumpTo,
            onJumped = onJumped,
        )
        editing?.let { current ->
            RoutineEditor(current, onSave = model::saveRoutine, onDelete = model::deleteRoutine, onClose = model::closeEditor)
        }
        if (transferOpen) TransferScreen(transfer, autoSend, transferActions)
        claudeOpen?.let { id ->
            val listed = (claude as? ClaudeView.Ready)?.sessions?.sessions?.firstOrNull { it.id == id }
            ClaudeScreen(claudeDetail, listed, claudeSending, claudeActions)
        }
    }
}

@Composable
private fun screenData(model: AppModel, saved: SavedPc, version: String): Data {
    val state by model.state.collectAsStateWithLifecycle()
    val link by model.link.collectAsStateWithLifecycle()
    val busy by model.busy.collectAsStateWithLifecycle()
    val smarthome by model.smarthome.collectAsStateWithLifecycle()
    val connections by model.connections.collectAsStateWithLifecycle()
    val servers by model.servers.collectAsStateWithLifecycle()
    val asking by model.asking.collectAsStateWithLifecycle()
    val claude by model.claude.collectAsStateWithLifecycle()
    val transfer by model.transfer.collectAsStateWithLifecycle()
    val autoSend by model.autoSend.collectAsStateWithLifecycle()
    val downloads by model.downloads.collectAsStateWithLifecycle()
    val tasks by model.tasks.collectAsStateWithLifecycle()
    val looks by model.looks.collectAsStateWithLifecycle()
    val wallpapers by model.wallpapers.collectAsStateWithLifecycle()
    val options by model.options.collectAsStateWithLifecycle()
    val askingPc by model.askingPc.collectAsStateWithLifecycle()
    val sizes by model.sizes.collectAsStateWithLifecycle()
    val theme by model.theme.collectAsStateWithLifecycle()
    val accent by model.accent.collectAsStateWithLifecycle()
    val phoneAlerts by model.phoneAlerts.collectAsStateWithLifecycle()
    val cpu by model.cpu.collectAsStateWithLifecycle()
    return Data(
        pcName = state?.pc?.name ?: saved.name,
        link = link,
        state = state,
        busy = busy,
        smarthome = smarthome,
        connections = connections,
        servers = servers,
        asking = asking,
        claude = claude,
        transfer = transfer,
        autoSend = autoSend,
        downloads = downloads,
        tasks = tasks,
        looks = looks,
        wallpapers = wallpapers,
        options = options,
        askingPc = askingPc,
        sizes = sizes,
        theme = theme,
        accent = accent,
        phoneAlerts = phoneAlerts,
        pc = saved,
        version = version,
        cpuHistory = cpu,
    )
}

private fun imageSource(saved: SavedPc): ImageSource {
    val client = MyLinuxClient(saved.host, saved.port, saved.fingerprint).withToken(saved.token, saved.fingerprint)
    return ImageSource { key ->
        val (kind, value) = key.split(":", limit = 2)
        when (kind) {
            "cover" -> client.cover()
            "theme" -> client.lookPreview(value)
            "wallpaper" -> client.wallpaperThumb(value)
            "app" -> client.appIcon(value)
            "transfer" -> client.transferThumb(value)
            else -> null
        }
    }
}

private fun transferActions(model: AppModel, context: Context) = TransferActions(
    open = model::openTransfer,
    close = model::closeTransfer,
    sendNow = { model.offerClipboard(force = true) },
    setAuto = model::setAutoSend,
    copy = model::copyToPhone,
    share = { item ->
        model.shareImage(item) { uri, mime ->
            val send = Intent(Intent.ACTION_SEND).setType(mime).putExtra(Intent.EXTRA_STREAM, uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            context.startActivity(Intent.createChooser(send, "Compartilhar a imagem do PC"))
        }
    },
    toPc = model::transferToPc,
    delete = model::deleteTransfer,
    clear = model::clearTransfer,
)

@Composable
private fun rememberClaudeActions(model: AppModel, snackbar: SnackbarHostState): ClaudeActions {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val notificationPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) {
            model.setPhoneAlerts(true)
        } else {
            scope.launch { snackbar.showSnackbar("Sem a permissão de notificação os avisos não aparecem. Libere em Ajustes do Android.") }
        }
    }
    return remember(model) {
        ClaudeActions(
            open = { session -> model.openClaude(session.id) },
            close = model::closeClaude,
            reply = { text, follow, done -> model.replyClaude(text, follow, done) },
            shown = { model.watchClaude(true) },
            setAlerts = { on ->
                if (on && needsNotificationPermission(context)) {
                    notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
                } else {
                    model.setPhoneAlerts(on)
                }
            },
        )
    }
}

private fun needsNotificationPermission(context: Context) =
    !ClaudeAlertsService.canNotify(context) && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU

private fun downloadActions(model: AppModel) = DownloadActions(act = { action, id -> model.download(action, id) })

private fun homeActions(model: AppModel, downloads: DownloadActions, transfer: TransferActions) = HomeActions(
    startRoutine = { routine -> model.startRoutine(routine) },
    stopRoutine = { model.stopRoutine() },
    createRoutine = { template -> model.createRoutine(template) },
    editRoutine = { id -> model.editRoutine(id) },
    service = { service, action -> model.service(service, action) },
    music = { action -> model.act { music(action) } },
    dark = { dark -> model.act { setDark(dark) } },
    nextWallpaper = { model.act("Trocando o papel de parede…") { nextWallpaper() } },
    lock = { model.act(done = "PC bloqueado") { lock() } },
    power = { action -> model.power(action) },
    volume = { step -> model.act { volume(step) } },
    mute = { model.act { toggleMute() } },
    downloads = downloads,
    transfer = transfer,
    ask = { text, voice, sent -> model.askPc(text, voice, sent) },
    pcVoice = { on -> model.pcVoice(on) },
    today = { id, state -> model.act(done = if (state == "done") "Feito" else "Dispensado") { markToday(id, state) } },
    smarthome = SmarthomeActions(
        act = { device, action, value -> model.smarthomeAction(device, action, value) },
        refresh = model::refreshSmarthomeNow,
        loadKinds = model::loadKinds,
        add = { kind, values, added -> model.addConnection(kind, values, added) },
        remove = { provider -> model.removeConnection(provider) },
    ),
)

private fun visualActions(model: AppModel): VisualActions {
    fun applyColors(change: JsonObjectBuilder.() -> Unit) =
        model.act("Aplicando as cores…") { setColors(MyLinuxClient.json(change)) }
    return VisualActions(
        dark = { dark -> model.act { setDark(dark) } },
        applyLook = { look -> model.act("Aplicando o tema ${look.name}…", "Tema ${look.name} aplicado") { applyLook(look.id) } },
        palette = { id -> applyColors { put("palette", id) } },
        follow = { on -> applyColors { put("source", if (on) "wallpaper" else "manual") } },
        variant = { id -> applyColors { put("variant", id) } },
        intensity = { value -> applyColors { put("intensity", value) } },
        reset = { model.act("Voltando ao padrão…", "Cores do Ubuntu de volta") { resetColors() } },
    )
}

private fun watch(model: AppModel, route: Route) {
    val area = route.area
    val section = route.section
    model.watchServers(area == Area.Home || (area == Area.Servers && section == AreaSection.ServersOnline), slow = area == Area.Home)
    model.watchClaude(area == Area.Work && section == AreaSection.WorkSessions)
    model.watchSmarthome(area == Area.Home || area == Area.Smarthome)
    model.watchDownloads(area == Area.Servers && section == AreaSection.ServersDownloads)
    if (area == Area.Smarthome) model.loadConnections()
    when (section) {
        AreaSection.VisualThemes -> model.loadLooks()
        AreaSection.VisualWallpapers -> model.loadWallpapers()
        AreaSection.WorkTasks -> model.loadTasks()
        else -> Unit
    }
}
