package io.github.emersonlimaa.mylinux

import android.app.Application
import android.net.Uri
import android.os.Build
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import io.github.emersonlimaa.mylinux.alerts.ClaudeAlertsService
import io.github.emersonlimaa.mylinux.data.Accent
import io.github.emersonlimaa.mylinux.data.CardSize
import io.github.emersonlimaa.mylinux.data.CardSizes
import io.github.emersonlimaa.mylinux.data.Copied
import io.github.emersonlimaa.mylinux.data.PhoneClipboard
import io.github.emersonlimaa.mylinux.data.SavedPc
import io.github.emersonlimaa.mylinux.data.Store
import io.github.emersonlimaa.mylinux.data.Theme
import io.github.emersonlimaa.mylinux.net.ApiException
import io.github.emersonlimaa.mylinux.net.Cable
import io.github.emersonlimaa.mylinux.net.CertificateChanged
import io.github.emersonlimaa.mylinux.net.ClaudeDetail
import io.github.emersonlimaa.mylinux.net.ColorOptions
import io.github.emersonlimaa.mylinux.net.DEFAULT_ROUTINE_ICON
import io.github.emersonlimaa.mylinux.net.Discovery
import io.github.emersonlimaa.mylinux.net.FoundPc
import io.github.emersonlimaa.mylinux.net.Locator
import io.github.emersonlimaa.mylinux.net.Look
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.net.PairStart
import io.github.emersonlimaa.mylinux.net.Pairing
import io.github.emersonlimaa.mylinux.net.PcDownloads
import io.github.emersonlimaa.mylinux.net.PcService
import io.github.emersonlimaa.mylinux.net.PcState
import io.github.emersonlimaa.mylinux.net.Routine
import io.github.emersonlimaa.mylinux.net.RoutineDetail
import io.github.emersonlimaa.mylinux.net.ServerItem
import io.github.emersonlimaa.mylinux.net.Smarthome
import io.github.emersonlimaa.mylinux.net.SmarthomeDevice
import io.github.emersonlimaa.mylinux.net.SmarthomeProvider
import io.github.emersonlimaa.mylinux.net.Task
import io.github.emersonlimaa.mylinux.net.TransferItem
import io.github.emersonlimaa.mylinux.net.Wallpapers
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import java.io.IOException
import javax.net.ssl.SSLHandshakeException

class AppModel(application: Application) : AndroidViewModel(application) {
    private val store = Store(application)
    private val phoneClipboard = PhoneClipboard(application)
    private val discovery = Discovery(application)

    private val _pc = MutableStateFlow(store.load())
    val pc: StateFlow<SavedPc?> = _pc.asStateFlow()

    private val _link = MutableStateFlow<Link>(Link.Connecting)
    val link: StateFlow<Link> = _link.asStateFlow()

    private val _state = MutableStateFlow<PcState?>(null)
    val state: StateFlow<PcState?> = _state.asStateFlow()

    private val _options = MutableStateFlow<ColorOptions?>(null)
    val options: StateFlow<ColorOptions?> = _options.asStateFlow()

    private val _looks = MutableStateFlow<List<Look>?>(null)
    val looks: StateFlow<List<Look>?> = _looks.asStateFlow()

    private val _wallpapers = MutableStateFlow<Wallpapers?>(null)
    val wallpapers: StateFlow<Wallpapers?> = _wallpapers.asStateFlow()

    private val _tasks = MutableStateFlow<List<Task>?>(null)
    val tasks: StateFlow<List<Task>?> = _tasks.asStateFlow()

    private val _servers = MutableStateFlow<ServersView>(ServersView.Loading)
    val servers: StateFlow<ServersView> = _servers.asStateFlow()

    private val _askingPc = MutableStateFlow(false)
    val askingPc: StateFlow<Boolean> = _askingPc.asStateFlow()

    private val _asking = MutableStateFlow<Asking?>(null)
    val asking: StateFlow<Asking?> = _asking.asStateFlow()

    private val _downloads = MutableStateFlow<PcDownloads?>(null)
    val downloads: StateFlow<PcDownloads?> = _downloads.asStateFlow()

    @Volatile private var watchingServers = false
    @Volatile private var serversEvery = 0L
    @Volatile private var serversAt = 0L
    @Volatile private var watchingDownloads = false

    private val _sizes = MutableStateFlow(store.sizes)
    val sizes: StateFlow<CardSizes> = _sizes.asStateFlow()

    private val _theme = MutableStateFlow(store.theme)
    val theme: StateFlow<Theme> = _theme.asStateFlow()

    private val _accent = MutableStateFlow(store.accent)
    val accent: StateFlow<Accent> = _accent.asStateFlow()

    private val _cpu = MutableStateFlow<List<Int>>(emptyList())
    val cpu: StateFlow<List<Int>> = _cpu.asStateFlow()

    private val _smarthome = MutableStateFlow<SmarthomeView>(SmarthomeView.Loading)
    val smarthome: StateFlow<SmarthomeView> = _smarthome.asStateFlow()
    @Volatile private var watchingSmarthome = false
    @Volatile private var smarthomeAt = 0L
    private val heldDevices = mutableMapOf<String, Pair<SmarthomeDevice, Long>>()

    private val _connections = MutableStateFlow(Connections())
    val connections: StateFlow<Connections> = _connections.asStateFlow()

    private val _transfer = MutableStateFlow<TransferView>(TransferView.Loading)
    val transfer: StateFlow<TransferView> = _transfer.asStateFlow()

    private val _transferOpen = MutableStateFlow(false)
    val transferOpen: StateFlow<Boolean> = _transferOpen.asStateFlow()

    private val _autoSend = MutableStateFlow(phoneClipboard.autoSend)
    val autoSend: StateFlow<Boolean> = _autoSend.asStateFlow()

    private val _claude = MutableStateFlow<ClaudeView>(ClaudeView.Loading)
    val claude: StateFlow<ClaudeView> = _claude.asStateFlow()

    private val _claudeOpen = MutableStateFlow<String?>(null)
    val claudeOpen: StateFlow<String?> = _claudeOpen.asStateFlow()

    private val _claudeDetail = MutableStateFlow<ClaudeDetail?>(null)
    val claudeDetail: StateFlow<ClaudeDetail?> = _claudeDetail.asStateFlow()

    private val _claudeSending = MutableStateFlow(false)
    val claudeSending: StateFlow<Boolean> = _claudeSending.asStateFlow()

    @Volatile private var watchingClaude = false

    private val _phoneAlerts = MutableStateFlow(store.claudeAlerts)
    val phoneAlerts: StateFlow<Boolean> = _phoneAlerts.asStateFlow()
    @Volatile private var visible = false
    private var claudeJob: Job? = null

    private val _busy = MutableStateFlow<String?>(null)
    val busy: StateFlow<String?> = _busy.asStateFlow()

    private val _messages = MutableSharedFlow<String>(extraBufferCapacity = 8)
    val messages: SharedFlow<String> = _messages.asSharedFlow()

    private val _found = MutableStateFlow<List<FoundPc>>(emptyList())
    val found: StateFlow<List<FoundPc>> = _found.asStateFlow()

    private val _pairing = MutableStateFlow<PairingStep?>(null)
    val pairing: StateFlow<PairingStep?> = _pairing.asStateFlow()

    private val _editing = MutableStateFlow<Editing?>(null)
    val editing: StateFlow<Editing?> = _editing.asStateFlow()

    private var pairingClient: MyLinuxClient? = null
    private var pairingRequest: PairStart? = null
    private var polling: Job? = null
    private var discovering: Job? = null
    private var searchedAt = 0L
    private var lostContact = false
    private var powerNote: Pair<String, Long>? = null

    private fun client(): MyLinuxClient? =
        _pc.value?.let { MyLinuxClient(Cable.host(it.host), it.port, it.fingerprint).withToken(it.token, it.fingerprint) }

    fun setVisible(visible: Boolean) {
        this.visible = visible
        polling?.cancel()
        discovering?.cancel()
        claudeJob?.cancel()
        if (!visible) return
        if (_pc.value == null) {
            startDiscovery()
        } else {
            polling = viewModelScope.launch { poll() }
            followClaude()
        }
    }

    private fun startDiscovery() {
        discovering?.cancel()
        discovering = viewModelScope.launch {
            val scanned = MutableStateFlow<List<FoundPc>>(emptyList())
            launch {
                while (true) {
                    scanned.value = scanPcs()
                    delay(SCAN_AGAIN_MS)
                }
            }
            runCatching {
                discovery.found().combine(scanned) { mdns, network -> mergeFound(mdns, network) }
                    .collect { _found.value = it }
            }
        }
    }

    private fun mergeFound(mdns: List<FoundPc>, network: List<FoundPc>): List<FoundPc> {
        val onlyScanned = network.filter { scanned -> mdns.none { it.fingerprint.equals(scanned.fingerprint, ignoreCase = true) } }
        return (mdns + onlyScanned).sortedBy { it.name }
    }

    private suspend fun scanPcs(): List<FoundPc> = coroutineScope {
        val permits = Semaphore(SCAN_PERMITS)
        val port = MyLinuxClient.DEFAULT_PORT
        Locator.localNetwork(getApplication()).map { host ->
            async {
                permits.withPermit {
                    if (!Locator.isPortOpen(host, port)) return@withPermit null
                    Locator.hello(host, port, null)?.let { FoundPc(it.name, host, port, it.fp) }
                }
            }
        }.awaitAll().filterNotNull()
    }

    private fun searchDue(): Boolean =
        lostContact && !Cable.active && System.currentTimeMillis() - searchedAt >= SEARCH_GAP_MS

    private suspend fun poll() {
        while (viewModelScope.isActive) {
            _pc.value?.let { Cable.check(it.port) }
            val ok = refreshState()
            if (ok) refreshWatched()
            if (!ok && searchDue()) {
                searchedAt = System.currentTimeMillis()
                if (relocate()) continue
            }
            delay(if (ok) POLL_MS else RETRY_MS)
        }
    }

    private suspend fun refreshWatched() {
        val now = System.currentTimeMillis()
        if (watchingServers && now - serversAt >= serversEvery) refreshServers()
        if (watchingDownloads) refreshDownloads()
        if (watchingClaude && _claudeOpen.value == null) refreshClaude()
        if (_transfer.value !is TransferView.Missing) refreshTransfer()
        if (watchingSmarthome && _smarthome.value !is SmarthomeView.Missing && now - smarthomeAt >= SMARTHOME_MS) refreshSmarthome()
    }

    private suspend fun refreshState(): Boolean {
        val client = client() ?: return false
        return try {
            val fresh = client.state()
            _state.value = fresh
            _cpu.value = (_cpu.value + fresh.system.cpu).takeLast(CPU_POINTS)
            lostContact = false
            if (_link.value is Link.Offline || _link.value is Link.Searching) powerNote = null
            _link.value = Link.Online
            if (_options.value == null) _options.value = client.colorOptions()
            true
        } catch (e: Exception) {
            lostContact = e !is ApiException
            if (!searchDue()) handle(e, quiet = true)
            false
        }
    }

    private inline fun quietly(noinline notFound: ((ApiException) -> Unit)? = null, block: () -> Unit) {
        try {
            block()
        } catch (e: ApiException) {
            if (e.status == NOT_FOUND && notFound != null) notFound(e) else handle(e, quiet = true)
        } catch (e: Exception) {
            handle(e, quiet = true)
        }
    }

    private suspend fun refreshServers() {
        val client = client() ?: return
        serversAt = System.currentTimeMillis()
        quietly({ _servers.value = ServersView.Missing(it.message ?: SERVERS_UNAVAILABLE) }) {
            _servers.value = ServersView.Ready(client.servers())
        }
    }

    private suspend fun refreshDownloads() {
        val client = client() ?: return
        quietly { _downloads.value = client.downloads() }
    }

    private suspend fun refreshClaude() {
        val client = client() ?: return
        quietly({ _claude.value = ClaudeView.Missing(CLAUDE_UNAVAILABLE) }) {
            _claude.value = ClaudeView.Ready(client.claudeSessions())
        }
    }

    private suspend fun refreshClaudeDetail(id: String, wait: Boolean = false): Boolean {
        val client = client() ?: return false
        val previous = _claudeDetail.value?.takeIf { it.session.id == id }
        try {
            val version = previous?.version?.takeIf { wait && it.isNotEmpty() }
            val fresh = client.claudeSession(
                id,
                since = previous?.let { it.items.lastOrNull()?.n ?: 0L },
                generation = previous?.generation,
                version = version,
                waitSeconds = if (version != null) CLAUDE_WAIT_S else 0,
            )
            if (_claudeOpen.value == id) _claudeDetail.value = fresh.after(_claudeDetail.value?.takeIf { it.session.id == id })
            return fresh.version.isNotEmpty()
        } catch (e: ApiException) {
            if (e.status == NOT_FOUND) {
                _messages.tryEmit(e.message ?: "Essa sessão não está mais aberta")
                closeClaude()
            } else {
                handle(e, quiet = true)
            }
        } catch (e: Exception) {
            handle(e, quiet = true)
        }
        return false
    }

    private suspend fun refreshTransfer() {
        val client = client() ?: return
        val current = (_transfer.value as? TransferView.Ready)?.list
        quietly({ _transfer.value = TransferView.Missing(TRANSFER_UNAVAILABLE) }) {
            val fresh = client.transfer(current?.version?.ifEmpty { null })
            if (fresh.changed || current == null) _transfer.value = TransferView.Ready(fresh)
        }
    }

    private suspend fun refreshSmarthome(fresh: Boolean = false) {
        val client = client() ?: return
        smarthomeAt = System.currentTimeMillis()
        quietly({ _smarthome.value = SmarthomeView.Missing(SMARTHOME_UNAVAILABLE) }) {
            _smarthome.value = SmarthomeView.Ready(withHeldDevices(client.smarthome(fresh)))
        }
    }

    private fun withHeldDevices(smarthome: Smarthome): Smarthome {
        val now = System.currentTimeMillis()
        synchronized(heldDevices) {
            heldDevices.entries.removeAll { now - it.value.second > SMARTHOME_HOLD_MS }
            if (heldDevices.isEmpty()) return smarthome
            return smarthome.copy(devices = smarthome.devices.map { heldDevices[it.id]?.first ?: it })
        }
    }

    private suspend fun relocate(): Boolean {
        val saved = _pc.value ?: return false
        val before = _link.value
        _link.value = Link.Searching
        val found = Locator.rediscover(getApplication(), store)
        if (found == null || _pc.value?.fingerprint != saved.fingerprint) {
            if (_link.value is Link.Searching) {
                _link.value = (before as? Link.Offline) ?: Link.Offline(recentPowerNote() ?: NOT_FOUND_ON_NETWORK)
            }
            return false
        }
        if (found.host == saved.host && found.port == saved.port) return true
        _pc.value = found
        _messages.tryEmit("O PC mudou de endereço (${found.host}): já achei")
        return true
    }

    private fun handle(error: Throwable, quiet: Boolean = false) {
        val cause = generateSequence(error) { it.cause }.firstOrNull { it is CertificateChanged } ?: error
        when {
            cause is CertificateChanged -> _link.value = Link.Offline(cause.message ?: "certificado diferente")
            cause is ApiException && cause.status == UNAUTHORIZED -> {
                forget()
                _messages.tryEmit("O PC não reconhece mais este celular. Pareie de novo.")
            }
            cause is ApiException -> if (!quiet) _messages.tryEmit(cause.message ?: "erro no PC")
            cause is SSLHandshakeException || cause is IOException ->
                if (_link.value !is Link.Searching) _link.value = Link.Offline(recentPowerNote() ?: NO_CONTACT)
            else -> if (!quiet) _messages.tryEmit(cause.message ?: "algo deu errado")
        }
    }

    fun act(label: String? = null, done: String? = null, block: suspend MyLinuxClient.() -> Unit) {
        val client = client() ?: return
        viewModelScope.launch {
            _busy.value = label
            try {
                client.block()
                done?.let { _messages.tryEmit(it) }
                refreshState()
            } catch (e: Exception) {
                handle(e)
            } finally {
                _busy.value = null
            }
        }
    }

    private fun say(message: String?) {
        message?.takeIf { it.isNotBlank() }?.let { _messages.tryEmit(it) }
    }

    fun startRoutine(routine: Routine) = act("Começando ${routine.name}…") {
        val result = startRoutine(routine.id)
        say(result.alerts.firstOrNull()?.let { "${routine.name}: $it" } ?: "${routine.name} começou no PC")
    }

    fun createRoutine(template: Routine) = act("Criando ${template.name}…", "${template.name} criada no PC") {
        createRoutine(template.id)
    }

    fun editRoutine(id: String?) = act("Abrindo a rotina…") {
        val options = routineOptions()
        val draft = if (id == null) RoutineDetail(icon = options.icons.lastOrNull() ?: DEFAULT_ROUTINE_ICON) else routine(id)
        _editing.value = Editing(draft, options)
    }

    fun saveRoutine(routine: RoutineDetail) = act("Salvando ${routine.name}…", "${routine.name} salva no PC") {
        saveRoutine(routine)
        _editing.value = null
    }

    fun deleteRoutine(routine: RoutineDetail) = act("Apagando ${routine.name}…", "${routine.name} apagada") {
        deleteRoutine(routine.id)
        _editing.value = null
    }

    fun closeEditor() {
        _editing.value = null
    }

    fun stopRoutine() = act {
        say(stopRoutine().name?.let { "$it parou" })
    }

    private fun recentPowerNote(): String? =
        powerNote?.takeIf { System.currentTimeMillis() - it.second < POWER_NOTE_MS }?.first

    fun power(action: String) {
        val text = POWER_TEXT[action] ?: return
        act(text.asking) {
            val result = this.power(action)
            powerNote = text.afterwards to System.currentTimeMillis()
            _messages.tryEmit(result.message.ifBlank { "Pedido enviado ao PC" })
        }
    }

    fun service(service: PcService, action: String) {
        val done = SERVICE_DONE[action] ?: return
        act("${service.name}…", "${service.name} $done") { serviceAction(service.unit, action) }
    }

    fun watchServers(on: Boolean, slow: Boolean = false) {
        val was = watchingServers
        watchingServers = on
        serversEvery = if (slow) SERVERS_HOME_MS else 0L
        if (on && (!was || !slow || _servers.value is ServersView.Loading)) viewModelScope.launch { refreshServers() }
    }

    fun watchDownloads(on: Boolean) {
        watchingDownloads = on
        if (on) viewModelScope.launch { refreshDownloads() }
    }

    fun setSize(id: String, size: CardSize) {
        val sizes = _sizes.value.with(id, size)
        _sizes.value = sizes
        store.sizes = sizes
    }

    fun resetSizes() {
        _sizes.value = CardSizes.DEFAULT
        store.sizes = CardSizes.DEFAULT
    }

    fun setTheme(theme: Theme) {
        _theme.value = theme
        store.theme = theme
    }

    fun setAccent(accent: Accent) {
        _accent.value = accent
        store.accent = accent
    }

    fun server(item: ServerItem, action: String, confirmed: Boolean = false) {
        _asking.value = null
        val doing = SERVER_DOING[action] ?: return
        act("$doing ${item.name}…") {
            val result = serverAction(item.key, action, confirmed)
            val question = result.question
            if (question != null) _asking.value = Asking(item, action, question) else say(result.message)
            refreshServers()
        }
    }

    fun dismissQuestion() {
        _asking.value = null
    }

    fun watchSmarthome(on: Boolean) {
        watchingSmarthome = on
        if (on) viewModelScope.launch { refreshSmarthome() }
    }

    fun refreshSmarthomeNow() {
        viewModelScope.launch { refreshSmarthome(fresh = true) }
    }

    fun smarthomeAction(device: SmarthomeDevice, action: String, value: String? = null) {
        val client = client() ?: return
        hold(guessSmarthome(device, action, value, (_smarthome.value as? SmarthomeView.Ready)?.smarthome))
        viewModelScope.launch {
            try {
                hold(client.smarthomeAction(device.id, action, value))
            } catch (e: Exception) {
                synchronized(heldDevices) { heldDevices.remove(device.id) }
                handle(e)
                refreshSmarthome()
            }
        }
    }

    fun loadConnections() {
        val client = client() ?: return
        viewModelScope.launch {
            quietly { _connections.update { it.copy(providers = client.smarthomeProviders().providers) } }
        }
    }

    fun loadKinds() {
        val client = client() ?: return
        _connections.update { it.copy(error = null) }
        viewModelScope.launch {
            quietly { _connections.update { it.copy(kinds = client.smarthomeKinds().kinds) } }
        }
    }

    fun addConnection(kind: String, values: Map<String, String>, added: () -> Unit) {
        val client = client() ?: return
        if (_connections.value.adding) return
        _connections.update { it.copy(adding = true, error = null) }
        viewModelScope.launch {
            try {
                val result = client.addSmarthomeProvider(kind, values)
                _connections.update { it.copy(providers = result.providers, adding = false) }
                say(result.added?.let { "${it.name} conectado" })
                added()
                refreshSmarthome(fresh = true)
            } catch (e: Exception) {
                _connections.update { it.copy(adding = false, error = (e as? ApiException)?.message ?: NO_CONTACT) }
                handle(e, quiet = true)
            }
        }
    }

    fun removeConnection(provider: SmarthomeProvider) = act("Removendo ${provider.name}…", "Conexão removida") {
        val result = removeSmarthomeProvider(provider.id)
        _connections.update { it.copy(providers = result.providers) }
        refreshSmarthome(fresh = true)
    }

    private fun hold(device: SmarthomeDevice) {
        synchronized(heldDevices) { heldDevices[device.id] = device to System.currentTimeMillis() }
        val current = (_smarthome.value as? SmarthomeView.Ready)?.smarthome ?: return
        _smarthome.value = SmarthomeView.Ready(current.copy(devices = current.devices.map { if (it.id == device.id) device else it }))
    }

    fun watchClaude(on: Boolean) {
        watchingClaude = on
        if (on) viewModelScope.launch { refreshClaude() }
    }

    fun openClaude(id: String) {
        _claudeDetail.value = null
        _claudeOpen.value = id
        followClaude()
    }

    fun closeClaude() {
        claudeJob?.cancel()
        _claudeOpen.value = null
        _claudeDetail.value = null
        if (watchingClaude) viewModelScope.launch { refreshClaude() }
    }

    private fun followClaude() {
        claudeJob?.cancel()
        val id = _claudeOpen.value ?: return
        if (!visible) return
        claudeJob = viewModelScope.launch {
            var first = true
            while (isActive && _claudeOpen.value == id) {
                val started = System.currentTimeMillis()
                val live = refreshClaudeDetail(id, wait = !first)
                first = false
                val quick = System.currentTimeMillis() - started < QUICK_REPLY_MS
                delay(
                    when {
                        live && !quick -> LIVE_AGAIN_MS
                        live -> LIVE_QUICK_AGAIN_MS
                        else -> CLAUDE_MS
                    },
                )
            }
        }
    }

    fun replyClaude(text: String, follow: Boolean, done: (Boolean) -> Unit = {}) {
        val id = _claudeOpen.value ?: return
        val client = client() ?: return
        viewModelScope.launch {
            _claudeSending.value = true
            _busy.value = if (follow) "Mandando seguir para outra coisa…" else "Mandando a resposta…"
            try {
                val result = client.claudeReply(id, text, follow)
                _claudeDetail.value = _claudeDetail.value?.let { if (it.session.id == id) it.copy(messages = result.messages) else it }
                say(result.message)
                done(true)
                refreshClaudeDetail(id)
            } catch (e: Exception) {
                handle(e)
                done(false)
            } finally {
                _busy.value = null
                _claudeSending.value = false
            }
        }
    }

    fun askPc(text: String, voice: Boolean = false, sent: () -> Unit) {
        val client = client() ?: return
        if (_askingPc.value || text.isBlank()) return
        viewModelScope.launch {
            _askingPc.value = true
            try {
                client.ask(text.trim(), voice)
                sent()
                refreshState()
            } catch (e: ApiException) {
                if (e.status == NOT_FOUND) _messages.tryEmit(ASK_UNAVAILABLE) else handle(e)
            } catch (e: Exception) {
                handle(e)
            } finally {
                _askingPc.value = false
            }
        }
    }

    fun pcVoice(on: Boolean) {
        val client = client() ?: return
        viewModelScope.launch {
            try {
                client.pcVoice(on)
                _messages.tryEmit(if (on) "O PC está ouvindo: diga \"PC\" e o pedido" else "O PC parou de ouvir")
                refreshState()
            } catch (e: ApiException) {
                if (e.status == NOT_FOUND) _messages.tryEmit(VOICE_UNAVAILABLE) else handle(e)
            } catch (e: Exception) {
                handle(e)
            }
        }
    }

    fun openTransfer() {
        _transferOpen.value = true
        viewModelScope.launch { refreshTransfer() }
    }

    fun closeTransfer() {
        _transferOpen.value = false
    }

    fun setAutoSend(on: Boolean) {
        phoneClipboard.autoSend = on
        _autoSend.value = on
    }

    fun offerClipboard(force: Boolean = false) {
        if (!force && (!phoneClipboard.autoSend || _transfer.value is TransferView.Missing)) return
        if (client() == null) return
        val copied = runCatching { phoneClipboard.pending(force) }.getOrNull()
        if (copied == null) {
            if (force) _messages.tryEmit("Nada copiado no celular agora (ou é uma senha)")
            return
        }
        send(copied)
    }

    fun send(copied: Copied) {
        val client = client() ?: return
        viewModelScope.launch {
            _busy.value = "Mandando ao PC…"
            try {
                val sent = when (copied) {
                    is Copied.Text -> client.sendText(copied.text)
                    is Copied.Image -> client.sendImage(copied.bytes, copied.mime)
                }
                phoneClipboard.markSent(copied)
                _messages.tryEmit(sentMessage(copied, sent))
                refreshTransfer()
            } catch (e: ApiException) {
                if (e.status == NOT_FOUND) {
                    _transfer.value = TransferView.Missing(TRANSFER_UNAVAILABLE)
                    _messages.tryEmit(TRANSFER_UNAVAILABLE)
                } else {
                    handle(e)
                }
            } catch (e: Exception) {
                handle(e)
            } finally {
                _busy.value = null
            }
        }
    }

    fun copyToPhone(item: TransferItem) {
        val client = client() ?: return
        viewModelScope.launch {
            try {
                if (item.isText) {
                    phoneClipboard.putText(if (item.complete) item.text else client.transferText(item.id).text)
                } else {
                    val file = phoneClipboard.imageFile(item.id, item.mime)
                    file.writeBytes(client.transferImage(item.id))
                    phoneClipboard.putImage(file, item.mime)
                }
                if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) _messages.tryEmit("Copiado no celular")
            } catch (e: Exception) {
                handle(e)
            }
        }
    }

    fun shareImage(item: TransferItem, open: (Uri, String) -> Unit) {
        val client = client() ?: return
        viewModelScope.launch {
            try {
                val file = phoneClipboard.imageFile(item.id, item.mime)
                file.writeBytes(client.transferImage(item.id))
                open(phoneClipboard.uriFor(file), item.mime.ifEmpty { "image/png" })
            } catch (e: Exception) {
                handle(e)
            }
        }
    }

    fun transferToPc(item: TransferItem) = act("Pondo no PC…") {
        val sent = transferToPc(item.id)
        _messages.tryEmit(if (sent.onPc) "No PC: é só colar" else sent.message)
    }

    fun deleteTransfer(item: TransferItem) = act {
        transferDelete(item.id)
        refreshTransfer()
    }

    fun clearTransfer() = act("Limpando…", "Área de transferência limpa") {
        transferClear()
        refreshTransfer()
    }

    fun download(action: String, id: String) = act(DOWNLOAD_DOING[action]) {
        say(downloadAction(action, id).message)
        refreshDownloads()
    }

    fun loadLooks() = act { _looks.value = looks() }

    fun loadWallpapers() = act { _wallpapers.value = wallpapers() }

    fun loadTasks() = act { _tasks.value = tasks() }

    fun task(change: suspend MyLinuxClient.() -> List<Task>) = act { _tasks.value = change() }

    fun uploadPhoto(name: String, jpeg: ByteArray) = act("Enviando a foto…", "A foto virou o papel de parede") {
        uploadWallpaper(name, jpeg)
        _wallpapers.value = wallpapers()
    }

    fun pair(name: String, host: String, port: Int, fingerprint: String?) {
        _pairing.value = PairingStep.Contacting(name)
        viewModelScope.launch {
            try {
                val client = MyLinuxClient(host, port, fingerprint)
                val hello = client.hello()
                val request = client.startPairing(deviceName())
                pairingClient = client
                pairingRequest = request
                val seen = client.seenFingerprint ?: request.fp
                _pairing.value = PairingStep.AskingCode(hello.name, Pairing.shortFingerprint(seen))
            } catch (e: Exception) {
                _pairing.value = null
                val reason = (e as? ApiException)?.message
                    ?: (e as? CertificateChanged)?.message
                    ?: "Não achei o MyLinux em $host:$port. Confira o endereço, o Wi-Fi e o firewall do PC."
                _messages.tryEmit(reason)
            }
        }
    }

    fun confirmCode(code: String) {
        val step = _pairing.value as? PairingStep.AskingCode ?: return
        val client = pairingClient ?: return
        val request = pairingRequest ?: return
        val fingerprint = client.seenFingerprint ?: request.fp
        _pairing.value = step.copy(checking = true, error = null)
        viewModelScope.launch {
            try {
                val proof = withContext(Dispatchers.Default) {
                    Pairing.proof(code.filter(Char::isDigit), fingerprint, request.request, request.iterations)
                }
                val paired = client.confirmPairing(request.request, proof)
                savePaired(SavedPc(fingerprint, paired.name, client.host, client.port, paired.token))
            } catch (e: ApiException) {
                if (e.remaining == null || e.remaining > 0) {
                    _pairing.value = step.copy(error = e.message + (e.remaining?.let { " (restam $it)" } ?: ""))
                } else {
                    _pairing.value = null
                    _messages.tryEmit(e.message ?: "pedido cancelado")
                }
            } catch (e: Exception) {
                _pairing.value = step.copy(error = "Sem contato com o PC")
            }
        }
    }

    private fun savePaired(saved: SavedPc) {
        store.save(saved)
        _pc.value = saved
        _pairing.value = null
        _messages.tryEmit("Pareado com ${saved.name}")
        discovering?.cancel()
        polling?.cancel()
        polling = viewModelScope.launch { poll() }
    }

    fun cancelPairing() {
        _pairing.value = null
        pairingClient = null
        pairingRequest = null
    }

    fun setPhoneAlerts(on: Boolean) {
        store.claudeAlerts = on
        _phoneAlerts.value = on
        ClaudeAlertsService.sync(getApplication())
    }

    fun forget() {
        store.clear()
        ClaudeAlertsService.sync(getApplication())
        powerNote = null
        _pc.value = null
        _state.value = null
        _options.value = null
        _looks.value = null
        _wallpapers.value = null
        _tasks.value = null
        _servers.value = ServersView.Loading
        _downloads.value = null
        _connections.value = Connections()
        _asking.value = null
        claudeJob?.cancel()
        _claude.value = ClaudeView.Loading
        _claudeOpen.value = null
        _claudeDetail.value = null
        _cpu.value = emptyList()
        polling?.cancel()
        startDiscovery()
    }

    private fun deviceName(): String =
        listOf(Build.MANUFACTURER, Build.MODEL).filter { !it.isNullOrBlank() }.joinToString(" ")
            .replaceFirstChar { it.uppercase() }.ifBlank { "Celular" }

    private companion object {
        const val NOT_FOUND = 404
        const val UNAUTHORIZED = 401
        const val POLL_MS = 2_000L
        const val RETRY_MS = 4_000L
        const val SEARCH_GAP_MS = 15_000L
        const val SCAN_AGAIN_MS = 20_000L
        const val SCAN_PERMITS = 48
        const val POWER_NOTE_MS = 15 * 60_000L
        const val CLAUDE_MS = 1_500L
        const val CLAUDE_WAIT_S = 20
        const val QUICK_REPLY_MS = 300L
        const val LIVE_AGAIN_MS = 50L
        const val LIVE_QUICK_AGAIN_MS = 400L
        const val SMARTHOME_MS = 5_000L
        const val SMARTHOME_HOLD_MS = 6_000L
        const val SERVERS_HOME_MS = 10_000L
        const val CPU_POINTS = 40
    }
}
