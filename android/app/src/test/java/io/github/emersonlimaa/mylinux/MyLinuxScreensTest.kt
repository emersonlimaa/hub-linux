package io.github.emersonlimaa.mylinux

import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTouchInput
import io.github.emersonlimaa.mylinux.data.Accent
import io.github.emersonlimaa.mylinux.data.CardSize
import io.github.emersonlimaa.mylinux.data.CardSizes
import io.github.emersonlimaa.mylinux.data.Cards
import io.github.emersonlimaa.mylinux.data.SavedPc
import io.github.emersonlimaa.mylinux.data.Theme
import io.github.emersonlimaa.mylinux.net.ActiveRoutine
import io.github.emersonlimaa.mylinux.net.Claude
import io.github.emersonlimaa.mylinux.net.ClaudeSession
import io.github.emersonlimaa.mylinux.net.ClaudeSessions
import io.github.emersonlimaa.mylinux.net.ColorOptions
import io.github.emersonlimaa.mylinux.net.DownloadCounts
import io.github.emersonlimaa.mylinux.net.DownloadSource
import io.github.emersonlimaa.mylinux.net.FieldChoice
import io.github.emersonlimaa.mylinux.net.FoundPc
import io.github.emersonlimaa.mylinux.net.Look
import io.github.emersonlimaa.mylinux.net.Lyrics
import io.github.emersonlimaa.mylinux.net.Music
import io.github.emersonlimaa.mylinux.net.Palette
import io.github.emersonlimaa.mylinux.net.PcDownload
import io.github.emersonlimaa.mylinux.net.PcDownloads
import io.github.emersonlimaa.mylinux.net.PcInfo
import io.github.emersonlimaa.mylinux.net.PcState
import io.github.emersonlimaa.mylinux.net.PcVoice
import io.github.emersonlimaa.mylinux.net.ProviderField
import io.github.emersonlimaa.mylinux.net.ProviderKind
import io.github.emersonlimaa.mylinux.net.Request
import io.github.emersonlimaa.mylinux.net.Routine
import io.github.emersonlimaa.mylinux.net.Routines
import io.github.emersonlimaa.mylinux.net.ServerContainer
import io.github.emersonlimaa.mylinux.net.ServerGroup
import io.github.emersonlimaa.mylinux.net.ServerItem
import io.github.emersonlimaa.mylinux.net.Servers
import io.github.emersonlimaa.mylinux.net.Smarthome
import io.github.emersonlimaa.mylinux.net.SmarthomeAccount
import io.github.emersonlimaa.mylinux.net.SmarthomeCapabilities
import io.github.emersonlimaa.mylinux.net.SmarthomeDevice
import io.github.emersonlimaa.mylinux.net.SmarthomeMode
import io.github.emersonlimaa.mylinux.net.SmarthomeModeOption
import io.github.emersonlimaa.mylinux.net.SmarthomeOption
import io.github.emersonlimaa.mylinux.net.SmarthomeProvider
import io.github.emersonlimaa.mylinux.net.SmarthomeTemperature
import io.github.emersonlimaa.mylinux.net.SystemState
import io.github.emersonlimaa.mylinux.net.Task
import io.github.emersonlimaa.mylinux.net.ThemeState
import io.github.emersonlimaa.mylinux.net.Today
import io.github.emersonlimaa.mylinux.net.TodayItem
import io.github.emersonlimaa.mylinux.net.TransferItem
import io.github.emersonlimaa.mylinux.net.TransferList
import io.github.emersonlimaa.mylinux.net.Usage
import io.github.emersonlimaa.mylinux.net.Variant
import io.github.emersonlimaa.mylinux.net.Volume
import io.github.emersonlimaa.mylinux.net.WallpaperState
import io.github.emersonlimaa.mylinux.net.Wallpapers
import io.github.emersonlimaa.mylinux.ui.Actions
import io.github.emersonlimaa.mylinux.ui.Area
import io.github.emersonlimaa.mylinux.ui.AreaSection
import io.github.emersonlimaa.mylinux.ui.ConnectScreen
import io.github.emersonlimaa.mylinux.ui.Data
import io.github.emersonlimaa.mylinux.ui.HomeActions
import io.github.emersonlimaa.mylinux.ui.ImageSource
import io.github.emersonlimaa.mylinux.ui.LocalImages
import io.github.emersonlimaa.mylinux.ui.MyLinuxScreen
import io.github.emersonlimaa.mylinux.ui.MyLinuxTheme
import io.github.emersonlimaa.mylinux.ui.Route
import io.github.emersonlimaa.mylinux.ui.Sheet
import io.github.emersonlimaa.mylinux.ui.colors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.time.OffsetDateTime

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w390dp-h844dp-xxhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class MyLinuxScreensTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()

    private val out = File(System.getProperty("screens.dir") ?: "build/screens").parentFile!!.resolve("mylinux-screens").apply { mkdirs() }
    private val previews = File(System.getProperty("mylinux.src") ?: "../../src", "mylinux/looks/previews")
    private val anyPreview: File? get() = previews.listFiles()?.filter { it.extension == "jpg" }?.minByOrNull { it.name }

    private val images = ImageSource { key ->
        val (kind, name) = key.split(":", limit = 2).let { it[0] to it.getOrElse(1) { "" } }
        val file = when (kind) {
            "cover" -> anyPreview
            "theme" -> File(previews, "$name.jpg").takeIf { it.isFile } ?: anyPreview
            "wallpaper" -> File(previews, name).takeIf { it.isFile } ?: anyPreview
            else -> null
        }
        file?.readBytes()
    }

    private val now = System.currentTimeMillis()

    private val routines = Routines(
        list = listOf(
            Routine("work", "Trabalho", "x-office-document-symbolic", "#1c71d8", "Editor, terminal e o calendário"),
            Routine("gamer", "Modo gamer", "input-gaming-symbolic", "#c01c28", "Steam, Discord · não perturbe"),
            Routine("movies", "Cinema", "video-x-generic-symbolic", "#9141ac", "Player de vídeo em tela cheia"),
            Routine("study", "Estudo", "accessories-dictionary-symbolic", "#2ec27e", "Leitor de PDF e dois sites"),
            Routine("terminal", "Terminal", "utilities-terminal-symbolic", "#5e5c64", "Terminal e navegador"),
        ),
        active = ActiveRoutine("work", "Trabalho", (now / 1000) - 3 * 3600),
    )

    private val state = PcState(
        pc = PcInfo("meu-pc", "1.0.0"),
        theme = ThemeState(applied = true, dark = true, accent = "#88c0d0", tone = "#5e81ac", intensity = 32, palette = "nord"),
        music = Music("spotify", "Awake", "Tycho", playing = true, position = 68_000, duration = 254_000, cover = "abc",
            lyrics = Lyrics("A linha que passou", "A linha que está tocando agora", "A próxima linha")),
        volume = Volume(0.45, false),
        wallpaper = WallpaperState(false, 30, "ocean.jpg"),
        system = SystemState(23, 35, 54, Claude(4_503_071, OffsetDateTime.now().plusHours(3).toString(), 2),
            memory = Usage(used = 11_480_000_000, total = 32_790_000_000),
            disk = Usage(used = 366_000_000_000, total = 982_000_000_000)),
        routines = routines,
        power = listOf("turn_off", "restart", "suspend"),
        requests = listOf(
            Request("3", "Que horas é a reunião?", "phone", now - 60_000, "open", "A reunião é às 15h, no calendário.", agent = true),
            Request("2", "Abre o calendário", "pc", now - 3_600_000, "open", "Abri o calendário no navegador do PC.", listOf("Firefox: Calendário"), agent = true, voice = true),
            Request("1", "Abre a previsão do tempo", "phone", now - 7_200_000, "open", "Abrindo a previsão do tempo.", agent = true),
        ),
        voice = PcVoice(on = false, prepared = true, name = "PC"),
        today = Today(
            todo = listOf(
                TodayItem("a1", "mylinux", "Escolher o visual da tela de Acesso", type = TodayItem.REPLY, today = true),
                TodayItem("a2", "site", "Testar a barra de áreas no celular", today = true),
                TodayItem("a3", "docs", "Revisar o guia de instalação", today = false),
                TodayItem("a4", "site", "Receber as fotos do cliente", type = TodayItem.AWAITING, today = false),
            ),
            total = 7,
        ),
    )

    private fun pc(name: String, state: String = "on", text: String = "Ligado há 3 h · CPU 9% · memória 31%") = ServerItem(
        "pc:$name", name, "mylinux", state, text, "$name.local:47380", canControl = state == "on",
        actions = if (state == "on") listOf("lock", "suspend", "restart", "turn_off") else emptyList(),
        cpu = 9, memory = Usage(5_100_000_000, 16_400_000_000), disk = Usage(310_000_000_000, 982_000_000_000), uptime = 10_800,
    )

    private fun ssh(name: String, state: String = "on", text: String = "Ligado há 6 dias · carga 0,31 · 4 contêineres") = ServerItem(
        "ssh:$name", name, "ssh", state, text, "$name.local:22", load = 0.31, uptime = 518_400,
        memory = Usage(3_200_000_000, 8_000_000_000), disk = Usage(1_200_000_000_000, 3_900_000_000_000),
        containers = listOf(
            ServerContainer("home-assistant", "ghcr.io/home-assistant/home-assistant:stable", "Up 6 days"),
            ServerContainer("syncthing", "syncthing/syncthing:latest", "Up 6 days"),
        ),
    )

    private fun site(name: String, state: String = "on", text: String = "HTTP 200 · 84 ms") = ServerItem(
        "http:$name", name, "http", state, text, "https://$name", url = "https://$name", httpStatus = 200, responseMs = 84,
    )

    private val servers = Servers(
        groups = listOf(
            ServerGroup("mylinux", "PCs com MyLinux", listOf(pc("escritorio"), pc("notebook"))),
            ServerGroup("ssh", "Servidores SSH", listOf(ssh("nas"), ssh("backup", "failed", "Conexão recusada"))),
            ServerGroup("http", "Sites e serviços web", listOf(site("blog.example.org"), site("status.example.org"))),
        ),
    )

    private fun ago(minutes: Long) = OffsetDateTime.now().minusMinutes(minutes).toString()

    private val sessions = ClaudeSessions(listOf(
        ClaudeSession("s1", "Montando a tela de Acesso", "mylinux", "window", "working", "Trabalhando", ago(0), "Escrevendo as telas de Acesso"),
        ClaudeSession("s2", "Qual layout usar na página?", "site", "window", "stopped", "Parada, esperando você", ago(4), "Há dois layouts"),
        ClaudeSession("s3", "Gerar o changelog", "docs", "run", "running", "Rodada sem janela, trabalhando", ago(12)),
        ClaudeSession("s4", "Terminou o filtro de datas", "relatorios", "window", "finished", "Terminou", ago(120)),
    ))

    private val tasks = listOf(Task("1", "Comprar café", false), Task("2", "Ligar para o contador", false), Task("3", "Trocar o filtro do ar", true))

    private val looks = listOf("ubuntu", "ocean", "material", "midnight").map { Look(it, it.replaceFirstChar(Char::uppercase), "Tema pronto do MyLinux", true) }

    private val palettes = ColorOptions(
        palettes = listOf(Palette("ubuntu", "Ubuntu", "#e95420", "#e95420"), Palette("grape", "Uva", "#7764d8", "#7764d8"),
            Palette("ocean", "Oceano", "#3584e4", "#1c71d8"), Palette("nord", "Nord", "#88c0d0", "#5e81ac"),
            Palette("dracula", "Dracula", "#bd93f9", "#6272a4"), Palette("gruvbox", "Gruvbox", "#fe8019", "#d65d0e")),
        variants = listOf(Variant("auto", "Automático"), Variant("tonal", "Tonal"), Variant("vibrante", "Vibrante"), Variant("neutro", "Neutro")),
    )

    private val wallpapers = Wallpapers("Imagens/Papéis", listOf("ocean.jpg", "material.jpg", "retro.jpg", "forest.jpg", "studio.jpg", "ubuntu.jpg"), false, 30)

    private val allCapabilities = SmarthomeCapabilities(brightness = true, color = true, white = true)

    private val airConditioner = SmarthomeDevice(
        "ac", "Ar condicionado da sala", "AIR_CONDITIONER", "Ar-condicionado", "SmartThings",
        SmarthomeCapabilities(temperature = true, modes = true), on = true,
        temperature = SmarthomeTemperature(target = 24.0, ambient = 26.0),
        modes = listOf(
            SmarthomeMode("AC.ACMode", "Modo", "ACMode.cool", listOf(SmarthomeModeOption("ACMode.cool", "Frio"),
                SmarthomeModeOption("ACMode.dry", "Seco"), SmarthomeModeOption("ACMode.wind", "Purificar"))),
        ),
    )

    private val smarthome = Smarthome(
        account = SmarthomeAccount(linked = true, name = "Casa", domain = "amazon.com.br"),
        devices = listOf(
            airConditioner,
            SmarthomeDevice("l1", "Luz do quarto", "LIGHT", "Lâmpada", "Genérica", allCapabilities, on = true, brightness = 80, kelvin = 2700),
            SmarthomeDevice("l2", "Luz da sala", "LIGHT", "Lâmpada", "Genérica", allCapabilities, on = true, brightness = 45, color = "#1e88e5"),
            SmarthomeDevice("l3", "Luz da cozinha", "LIGHT", "Lâmpada", "Genérica", allCapabilities, on = false, brightness = 100),
            SmarthomeDevice("p1", "Abajur", "SMARTPLUG", "Tomada", "Genérica", on = false, reachable = false),
        ),
        colors = listOf(SmarthomeOption("red", "Vermelho", "#e53935"), SmarthomeOption("blue", "Azul", "#1e88e5")),
        whites = listOf(SmarthomeOption("warm_white", "Quente", "#ffb46b", 2200), SmarthomeOption("cool_white", "Fria", "#e6eeff", 7000)),
    )

    private val homeAssistant = ProviderKind(
        "home_assistant", "Home Assistant",
        fields = listOf(
            ProviderField("url", "Endereço", placeholder = "http://homeassistant.local:8123"),
            ProviderField("token", "Token de acesso", placeholder = "Token de longa duração, criado no seu perfil", secret = true),
        ),
    )

    private val kinds = listOf(
        ProviderKind("alexa", "Conta Alexa", signIn = true),
        homeAssistant,
        ProviderKind("hue", "Philips Hue", fields = listOf(ProviderField("host", "IP da ponte"))),
        ProviderKind("webhook", "Webhook", fields = listOf(
            ProviderField("name", "Nome", placeholder = "Luz da varanda"),
            ProviderField("kind", "Tipo", ProviderField.CHOICE, choices = listOf(FieldChoice("light", "Lâmpada"), FieldChoice("plug", "Tomada"))),
        )),
    )

    private val connections = Connections(
        providers = listOf(
            SmarthomeProvider("alexa-1", "alexa", "Casa", "Conta Alexa", signIn = true),
            SmarthomeProvider("home_assistant-1", "home_assistant", "Home Assistant", "Home Assistant"),
        ),
        kinds = kinds,
    )

    private val downloads = PcDownloads(
        counts = DownloadCounts(downloading = 2, queue = 14, paused = 1, completed = 12),
        remaining = 3_400_000_000,
        speed = 5_200_000.0,
        sources = listOf(DownloadSource("qb", "qBittorrent", "qbittorrent", "http://localhost:8080", online = true, count = 29)),
        downloading = listOf(
            PcDownload("qb:1", "Ubuntu 26.04 desktop amd64", "running", "qb", "qBittorrent", 0.42, 2_600_000_000, 6_200_000_000,
                speed = 4_100_000.0, eta = 880, actions = listOf("pause", "remove")),
            PcDownload("qb:2", "Curso de fotografia — aula 3", "running", "qb", "qBittorrent", 0.8, 400_000_000, 500_000_000,
                speed = 1_100_000.0, eta = 91, actions = listOf("pause", "remove")),
        ),
        queue = listOf(PcDownload("qb:3", "Debian 13 netinst", "paused", "qb", "qBittorrent", downloaded = 120_000_000,
            total = 700_000_000, actions = listOf("resume", "remove"))),
    )

    private val transferList = TransferList("1", items = listOf(
        TransferItem("a1b2c3d4e5f6", "text", "pc", now - 180_000, 40, "systemctl --user restart syncthing"),
        TransferItem("b1b2c3d4e5f6", "text", "phone", now - 1_200_000, 30, "Lista: pão, leite, café"),
        TransferItem("c1b2c3d4e5f6", "text", "pc", now - 3_600_000, 20, "git log --oneline -5"),
    ))

    private fun data(
        sizes: CardSizes = CardSizes.DEFAULT,
        theme: Theme = Theme.Dark,
        accent: Accent = Accent.Blue,
        link: Link = Link.Online,
        state: PcState? = this.state,
    ) = Data(
        pcName = "meu-pc",
        link = link,
        state = state,
        smarthome = SmarthomeView.Ready(smarthome),
        connections = connections,
        downloads = downloads,
        servers = ServersView.Ready(servers),
        claude = ClaudeView.Ready(sessions),
        tasks = tasks,
        looks = looks,
        options = palettes,
        wallpapers = wallpapers,
        transfer = TransferView.Ready(transferList),
        autoSend = true,
        sizes = sizes,
        theme = theme,
        accent = accent,
        phoneAlerts = true,
        pc = SavedPc("0123456789abcdef", "meu-pc", "meu-pc.local", 47380, "token"),
        version = "1.0.0",
        cpuHistory = listOf(18, 22, 19, 25, 31, 28, 24, 21, 26, 23, 20, 24, 29, 27, 22, 23),
    )

    @Test
    fun home() {
        screen(data())
        snapshot("mylinux-01-home")
    }

    @Test
    @Config(qualifiers = "w390dp-h2000dp-xxhdpi")
    fun wholeHome() {
        screen(data())
        snapshot("mylinux-02-home-whole")
        screen(data(), editing = true)
        snapshot("mylinux-03-home-editing")
        val changed = CardSizes.DEFAULT
            .with(Cards.PC, CardSize.Small).with(Cards.MUSIC, CardSize.Small)
            .with(Cards.light("l2"), CardSize.Large).with(Cards.SCENES, CardSize.Small).with(Cards.TODAY, CardSize.Small)
            .with(Cards.AC, CardSize.Large)
        screen(data(sizes = changed))
        snapshot("mylinux-04-home-sizes-changed")
        screen(data(theme = Theme.Light))
        snapshot("mylinux-05-home-light-whole")
    }

    @Test
    @Config(qualifiers = "w360dp-h2000dp-xxhdpi")
    fun homeAt360() {
        screen(data())
        snapshot("mylinux-06-home-360")
        screen(data(), editing = true)
        snapshot("mylinux-06b-home-360-editing")
    }

    @Test
    fun connect() {
        currentTheme = Theme.Dark
        show {
            ConnectScreen(
                found = listOf(FoundPc("MyLinux em meu-pc", "meu-pc.local", 47380, "f441")),
                pairing = null,
                onPick = {}, onAddress = { _, _ -> }, onCode = {}, onCancel = {},
            )
        }
        snapshot("mylinux-00-connect")
    }

    @Test
    fun lightThemeAndAccent() {
        screen(data(theme = Theme.Light))
        snapshot("mylinux-07-home-light")
        screen(data(accent = Accent.Green))
        snapshot("mylinux-08-home-accent-green")
    }

    @Test
    fun sheets() {
        screen(data(), sheet = Sheet.Areas)
        snapshot("mylinux-09-areas")
        screen(data(), sheet = Sheet.Ask())
        snapshot("mylinux-10-ask")
        screen(data(), Route(Area.Smarthome), sheet = Sheet.Device("l1"))
        snapshot("mylinux-11-smarthome-light")
        screen(data(), Route(Area.Pc, AreaSection.PcNow), sheet = Sheet.Power("turn_off"))
        snapshot("mylinux-12-pc-turn-off")
    }

    @Test
    @Config(qualifiers = "w390dp-h1500dp-xxhdpi")
    fun areas() {
        screen(data(), Route(Area.Pc, AreaSection.PcNow))
        snapshot("mylinux-13-pc-now")
        screen(data(), Route(Area.Pc, AreaSection.PcRoutines))
        snapshot("mylinux-14-pc-routines")
        screen(data(), Route(Area.Pc, AreaSection.PcFiles))
        snapshot("mylinux-15-pc-files")
        screen(data(), Route(Area.Smarthome))
        snapshot("mylinux-16-smarthome")
        screen(data(), Route(Area.Settings))
        snapshot("mylinux-17-settings")
        screen(data(), Route(Area.Access, AreaSection.AccessMethods))
        snapshot("mylinux-18-access-methods")
        screen(data(), Route(Area.Access, AreaSection.AccessDevices))
        snapshot("mylinux-19-access-devices")
        screen(data(link = Link.Offline("Não achei o PC na rede. Ele está ligado, com o MyLinux aberto e no mesmo Wi-Fi?"), state = null))
        snapshot("mylinux-20-offline")
    }

    @Test
    @Config(qualifiers = "w390dp-h1500dp-xxhdpi")
    fun moreAreas() {
        screen(data(), Route(Area.Servers, AreaSection.ServersOnline))
        snapshot("mylinux-21-servers")
        screen(data(), Route(Area.Servers, AreaSection.ServersDownloads))
        snapshot("mylinux-22-servers-downloads")
        screen(data(), Route(Area.Work, AreaSection.WorkToday))
        snapshot("mylinux-23-work-today")
        screen(data(), Route(Area.Work, AreaSection.WorkSessions))
        snapshot("mylinux-24-work-sessions")
        screen(data(), Route(Area.Work, AreaSection.WorkTasks))
        snapshot("mylinux-25-work-tasks")
        screen(data(), Route(Area.Visual, AreaSection.VisualThemes))
        snapshot("mylinux-26-visual-themes")
        screen(data(), Route(Area.Visual, AreaSection.VisualWallpapers))
        snapshot("mylinux-27-visual-wallpapers")
        screen(data(theme = Theme.Light), Route(Area.Servers, AreaSection.ServersOnline))
        snapshot("mylinux-28-servers-light")
    }

    @Test
    fun moreSheets() {
        screen(data(), Route(Area.Servers, AreaSection.ServersOnline), sheet = Sheet.Server("ssh:backup"))
        snapshot("mylinux-29-server-stopped")
        screen(data(), Route(Area.Servers, AreaSection.ServersOnline), sheet = Sheet.Server("pc:escritorio"))
        snapshot("mylinux-29b-server-pc")
        screen(data(), Route(Area.Work, AreaSection.WorkToday), sheet = Sheet.Task("a1"))
        snapshot("mylinux-30-today-task")
        screen(data(), Route(Area.Visual, AreaSection.VisualThemes), sheet = Sheet.Theme("ocean"))
        snapshot("mylinux-31-apply-theme")
        screen(data(), Route(Area.Smarthome), sheet = Sheet.AddDevice)
        snapshot("mylinux-32-add-device")
        screen(data().copy(connections = connections.copy(kinds = listOf(homeAssistant))), Route(Area.Smarthome), sheet = Sheet.AddDevice)
        snapshot("mylinux-33-add-device-form")
    }

    @Test
    fun routeTextRoundTrips() {
        val route = Route(Area.Work, AreaSection.WorkSessions)
        assertEquals(route, Route.parse(route.text))
        assertEquals(Route(Area.Pc, AreaSection.PcNow), Route.parse("Pc"))
        assertEquals(Route.HOME, Route.parse("NoSuchArea/Whatever"))
        assertEquals(Route.HOME, Route.parse(null))
    }

    @Test
    fun editingChangesTheSizeAndDoneLeaves() {
        var sizes by mutableStateOf(CardSizes.DEFAULT)
        val requests = mutableListOf<Pair<String, CardSize>>()
        var resets = 0
        val actions = Actions(
            setSize = { id, size -> requests += id to size; sizes = sizes.with(id, size) },
            resetSizes = { resets++; sizes = CardSizes.DEFAULT },
        )
        compose.setContent {
            MyLinuxTheme(Theme.Dark, Accent.Blue) {
                CompositionLocalProvider(LocalImages provides images) {
                    MyLinuxScreen(data(sizes = sizes), actions, SnackbarHostState())
                }
            }
        }
        compose.onNodeWithContentDescription("Editar os cartões").performClick()
        compose.onNodeWithText("Pronto").assertIsDisplayed()
        compose.onNodeWithText("Editar a Início").assertIsDisplayed()
        compose.onNodeWithContentDescription("Tamanho de Luz da sala").assertExists()
        compose.onAllNodesWithText("Grande")[0].assertExists()
        chooseSize("Luz da sala", "Grande")
        assertEquals(listOf(Cards.light("l2") to CardSize.Large), requests)
        assertEquals(CardSize.Large, sizes.of(Cards.light("l2")))
        compose.onNodeWithText("Voltar ao padrão").performScrollTo().performClick()
        assertEquals(1, resets)
        assertEquals(CardSizes.DEFAULT, sizes)
        compose.onNodeWithText("Pronto").performClick()
        compose.onNodeWithContentDescription("Editar os cartões").assertIsDisplayed()
    }

    @Test
    fun holdingACardStartsEditing() {
        compose.setContent {
            MyLinuxTheme(Theme.Dark, Accent.Blue) {
                MyLinuxScreen(data(), Actions(home = HomeActions()), SnackbarHostState())
            }
        }
        compose.onNodeWithText("Processador").performTouchInput { longClick() }
        compose.onNodeWithText("Pronto").assertIsDisplayed()
        assertTrue(compose.onAllNodesWithText("Pequeno").fetchSemanticsNodes().isNotEmpty())
    }

    private fun chooseSize(card: String, size: String) {
        compose.onNode(hasText(size) and hasAnyAncestor(hasContentDescription("Tamanho de $card"))).performScrollTo().performClick()
    }

    private var content by mutableStateOf<(@Composable () -> Unit)?>(null)
    private var turn by mutableIntStateOf(0)
    private var currentTheme by mutableStateOf(Theme.Dark)
    private var currentAccent by mutableStateOf(Accent.Blue)

    private fun screen(d: Data, route: Route = Route.HOME, sheet: Sheet? = null, editing: Boolean = false) {
        currentTheme = d.theme
        currentAccent = d.accent
        show { MyLinuxScreen(d, Actions(), SnackbarHostState(), initial = route, initialSheet = sheet, initialEditing = editing) }
    }

    private fun show(next: @Composable () -> Unit) {
        val first = content == null
        content = next
        turn++
        if (first) {
            compose.setContent {
                MyLinuxTheme(currentTheme, currentAccent) {
                    CompositionLocalProvider(LocalImages provides images) {
                        Box(Modifier.fillMaxSize().background(colors.background)) { key(turn) { content?.invoke() } }
                    }
                }
            }
        }
        settle(1_500)
    }

    private fun settle(ms: Long) {
        compose.mainClock.autoAdvance = false
        val deadline = System.currentTimeMillis() + ms
        while (System.currentTimeMillis() < deadline) {
            Thread.sleep(50)
            shadowOf(Looper.getMainLooper()).idle()
            compose.mainClock.advanceTimeBy(50)
        }
    }

    private fun snapshot(name: String) {
        compose.runOnUiThread {
            val view = compose.activity.window.decorView
            val bitmap = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
            view.draw(Canvas(bitmap))
            File(out, "$name.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
    }
}
