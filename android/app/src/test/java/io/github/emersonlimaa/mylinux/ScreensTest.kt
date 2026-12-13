package io.github.emersonlimaa.mylinux

import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import io.github.emersonlimaa.mylinux.data.Theme
import io.github.emersonlimaa.mylinux.net.BrowserOption
import io.github.emersonlimaa.mylinux.net.ClaudeDetail
import io.github.emersonlimaa.mylinux.net.ClaudeItem
import io.github.emersonlimaa.mylinux.net.ClaudeMessage
import io.github.emersonlimaa.mylinux.net.ClaudeSession
import io.github.emersonlimaa.mylinux.net.DownloadCounts
import io.github.emersonlimaa.mylinux.net.MonitorOption
import io.github.emersonlimaa.mylinux.net.Option
import io.github.emersonlimaa.mylinux.net.DownloadSource
import io.github.emersonlimaa.mylinux.net.PcDownload
import io.github.emersonlimaa.mylinux.net.PcDownloads
import io.github.emersonlimaa.mylinux.net.PlaceOption
import io.github.emersonlimaa.mylinux.net.RoutineDetail
import io.github.emersonlimaa.mylinux.net.RoutineItem
import io.github.emersonlimaa.mylinux.net.RoutineOptions
import io.github.emersonlimaa.mylinux.net.TransferItem
import io.github.emersonlimaa.mylinux.net.TransferList
import io.github.emersonlimaa.mylinux.ui.ClaudeActions
import io.github.emersonlimaa.mylinux.ui.ClaudeScreen
import io.github.emersonlimaa.mylinux.ui.DownloadActions
import io.github.emersonlimaa.mylinux.ui.DownloadsArea
import io.github.emersonlimaa.mylinux.ui.ImageSource
import io.github.emersonlimaa.mylinux.ui.ItemEditor
import io.github.emersonlimaa.mylinux.ui.LocalImages
import io.github.emersonlimaa.mylinux.ui.MyLinuxTheme
import io.github.emersonlimaa.mylinux.ui.RoutineEditor
import io.github.emersonlimaa.mylinux.ui.TransferActions
import io.github.emersonlimaa.mylinux.ui.TransferScreen
import io.github.emersonlimaa.mylinux.ui.hexColor
import org.junit.Test
import org.junit.Rule
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.time.OffsetDateTime

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w411dp-h891dp-night-xxhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ScreensTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()

    private val out = File(System.getProperty("screens.dir") ?: "build/screens").apply { mkdirs() }
    private val previews = File(System.getProperty("mylinux.src") ?: "../../src", "mylinux/looks/previews")
    private val sampleImage = previews.listFiles { file -> file.extension == "jpg" }?.minByOrNull { it.name }

    private companion object {
        val PAUSE = listOf("pause", "remove")
        val REMOVE = listOf("remove")
    }

    private val images = ImageSource { key -> sampleImage?.takeIf { key.startsWith("transfer:") }?.readBytes() }

    private val running = listOf(
        PcDownload("qb:1", "Documentário sobre o fundo do mar", "running", "qb", "qBittorrent", fraction = 0.62,
            downloaded = 812_000_000, total = 1_310_000_000, remaining = 498_000_000, speed = 4_200_000.0, eta = 118, actions = PAUSE),
        PcDownload("qb:2", "Aula 7 — Séries de Fourier", "running", "qb", "qBittorrent", fraction = 0.18,
            downloaded = 61_000_000, total = 340_000_000, remaining = 279_000_000, speed = 1_900_000.0, eta = 147, actions = PAUSE),
        PcDownload("ar:3", "Show ao vivo no parque", "running", "ar", "aria2 do servidor", fraction = 0.4, actions = PAUSE),
    )

    private val queue = listOf(
        PcDownload("qb:4", "Aula 8 — Transformada de Laplace", "queued", "qb", "qBittorrent", total = 355_000_000, remaining = 355_000_000, actions = PAUSE),
        PcDownload("qb:5", "Receita de pão de fermentação natural", "paused", "qb", "qBittorrent", downloaded = 12_000_000,
            total = 80_000_000, actions = listOf("resume", "remove")),
        PcDownload("ar:6", "Aula 9 — Equações diferenciais", "queued", "ar", "aria2 do servidor", total = 362_000_000, remaining = 362_000_000, actions = PAUSE),
    )

    private val finished = listOf(
        PcDownload("qb:7", "Entrevista com a arquiteta", "completed", "qb", "qBittorrent", total = 210_000_000, actions = REMOVE),
        PcDownload("ar:8", "Trilha do filme de domingo", "failed", "ar", "aria2 do servidor", message = "HTTP Error 403: Forbidden", actions = REMOVE),
        PcDownload("ar:9", "Palestra sobre o clima", "canceled", "ar", "aria2 do servidor", actions = REMOVE),
    )

    private val downloads = PcDownloads(
        counts = DownloadCounts(downloading = 3, queue = 1_203, paused = 1, failed = 1, canceled = 1, completed = 38),
        remaining = 2_410_000_000,
        unsized = 36,
        speed = 6_100_000.0,
        sources = listOf(
            DownloadSource("qb", "qBittorrent", "qbittorrent", "http://localhost:8080", online = true, count = 1_210),
            DownloadSource("ar", "aria2 do servidor", "aria2", "http://servidor.local:6800/jsonrpc", online = false,
                error = "Sem resposta de servidor.local:6800."),
        ),
        downloading = running,
        queue = queue,
        finished = finished,
    )

    private val browserProfiles = listOf(Option("Default", "Pessoal"), Option("Profile 1", "Trabalho"), Option("Profile 2", "Estudos"))

    private val editorOptions = RoutineOptions(
        apps = listOf(Option("steam.desktop", "Steam"), Option("code.desktop", "Visual Studio Code"), Option("discord.desktop", "Discord"),
            Option("slack.desktop", "Slack"), Option("org.gnome.Ptyxis.desktop", "Terminal")),
        browsers = listOf(
            BrowserOption("", "Padrão do sistema (Google Chrome)", browserProfiles),
            BrowserOption("google-chrome.desktop", "Google Chrome", browserProfiles),
            BrowserOption("firefox.desktop", "Firefox"),
        ),
        defaultBrowser = "google-chrome.desktop",
        monitors = listOf(
            MonitorOption("DP-1", "DP-1 — 24 polegadas", false, 0, 164, 1920, 1080),
            MonitorOption("DP-2", "DP-2 — 32 polegadas", true, 1920, 0, 2560, 1440),
            MonitorOption("HDMI-1", "HDMI-1 — 24 polegadas", false, 4480, 127, 1920, 1080),
        ),
        places = listOf(PlaceOption("", "Onde ela abrir"), PlaceOption("full", "Tela inteira", listOf(0.0, 0.0, 1.0, 1.0)),
            PlaceOption("left", "Metade esquerda", listOf(0.0, 0.0, 0.5, 1.0)), PlaceOption("right", "Metade direita", listOf(0.5, 0.0, 0.5, 1.0)),
            PlaceOption("top-left", "Quarto de cima à esquerda", listOf(0.0, 0.0, 0.5, 0.5)),
            PlaceOption("top-right", "Quarto de cima à direita", listOf(0.5, 0.0, 0.5, 0.5))),
        power = listOf(Option("", "Não mudar"), Option("performance", "Desempenho")),
        icons = listOf("input-gaming-symbolic", "applications-games-symbolic", "x-office-document-symbolic", "mail-unread-symbolic",
            "accessories-dictionary-symbolic", "applications-science-symbolic", "utilities-terminal-symbolic", "camera-video-symbolic",
            "video-x-generic-symbolic", "audio-headphones-symbolic", "applications-graphics-symbolic", "user-home-symbolic",
            "weather-clear-night-symbolic", "starred-symbolic"),
        colors = listOf("#c01c28", "#e66100", "#f5c211", "#2ec27e", "#1c71d8", "#9141ac", "#c061cb", "#5e5c64"),
    )

    @Test
    fun routineEditor() {
        val claude = "vscode://anthropic.claude-code/open"
        val projects = RoutineDetail(
            "projetos", "Projetos", "x-office-document-symbolic", "#9141ac",
            listOf(
                RoutineItem("app", app = "code.desktop", open = "~/projects/site", then = claude, monitor = "DP-2", place = "top-left"),
                RoutineItem("app", app = "code.desktop", open = "~/projects/app", then = claude, monitor = "DP-2", place = "top-right"),
                RoutineItem("sites", browser = "google-chrome.desktop", profile = "Profile 1", monitor = "DP-1", place = "left"),
                RoutineItem("sites", browser = "google-chrome.desktop", profile = "Profile 2", monitor = "HDMI-1", place = "left"),
                RoutineItem("command", command = "steam steam://rungameid/570"),
            ),
        )
        show { RoutineEditor(Editing(projects, editorOptions), {}, {}, {}, framed = false) }
        shot("routine-editor")
        show { ItemEditor(projects.items[0], editorOptions, hexColor(projects.color), {}, framed = false) {} }
        shot("routine-item-app")
        show { ItemEditor(projects.items[2], editorOptions, hexColor(projects.color), {}, framed = false) {} }
        shot("routine-item-browser")
    }

    @Test
    fun downloads() {
        show { DownloadsArea(downloads, DownloadActions()) }
        shot("downloads")
        show { DownloadsArea(PcDownloads(), DownloadActions()) }
        shot("downloads-without-managers")
    }

    private fun ago(minutes: Long) = OffsetDateTime.now().minusMinutes(minutes).toString()

    private val claudeSessions = listOf(
        ClaudeSession("1", "Ajustar a tela de login", "site", "window", "working", "Trabalhando", ago(0), "Rodou: run all tests", 1),
        ClaudeSession("2", "Relatório da semana", "relatorios", "run", "running", "Rodada sem janela, trabalhando", ago(1), "Leu dados/semana.csv"),
        ClaudeSession("3", "Download em lote", "scripts", "window", "stopped", "Parada, esperando você", ago(14),
            "O script baixa os arquivos em paralelo; quer que eu teste com a pasta inteira?"),
    )

    private val claudeDetail = ClaudeDetail(
        claudeSessions[0],
        listOf(
            ClaudeItem(1, "you", "consegue deixar o login mais rápido?", ago(12)),
            ClaudeItem(2, "claude", "Vou medir o tempo de cada chamada antes de mexer.", ago(11)),
            ClaudeItem(3, "step", "Rodou: measure the login requests", ago(11)),
            ClaudeItem(4, "step", "Editou src/login/session.ts", ago(9)),
            ClaudeItem(5, "step", "Rodou: run the login tests", ago(8)),
            ClaudeItem(6, "claude", "O login caiu de 1,8 s para 0,4 s.\n\n**O que mudou:**\n1. **Sessão:** guardada em cache\n2. Uma chamada a menos\n- o `timeout` passou para *5 s*\n\nPosso abrir o PR?", ago(2)),
            ClaudeItem(7, "step", "Rodou: run all tests", ago(1)),
        ),
        generation = "ab12",
        messages = listOf(
            ClaudeMessage("a", "Depois disso, abre o PR", state = "delivered", delivered = ago(5), via = "hook"),
            ClaudeMessage("b", "Deixe isso e veja o erro do cadastro"),
        ),
        delivery = "A mensagem entra no próximo passo do Claude nesta sessão.",
    )

    @Test
    fun claude() {
        show { ClaudeScreen(claudeDetail, claudeSessions[0], sending = false, actions = ClaudeActions(), framed = false) }
        shot("claude-conversation")
        dark = false
        show { ClaudeScreen(claudeDetail, claudeSessions[0], sending = false, actions = ClaudeActions(), framed = false) }
        shot("claude-conversation-light")
    }

    private fun minutesAgo(minutes: Long) = System.currentTimeMillis() - minutes * 60_000

    private val transferItems = listOf(
        TransferItem("a1", TransferItem.TYPE_TEXT, "phone", minutesAgo(2), 58, "Endereço da reunião: Rua das Palmeiras, 120, sala 4"),
        TransferItem("b1", TransferItem.TYPE_TEXT, "pc", minutesAgo(9), 31, "git switch -c feature/checkout"),
        TransferItem("c1", TransferItem.TYPE_IMAGE, "pc", minutesAgo(40), 1_258_291, mime = "image/png"),
        TransferItem(
            "d1", TransferItem.TYPE_TEXT, "pc", minutesAgo(26 * 60), 2_400,
            "Lista para a semana:\n- revisar o PR\n- gravar o vídeo\n- trocar o filtro do ar\n- ligar para o contador\n- comprar café",
            complete = false,
        ),
    )

    @Test
    fun transfer() {
        show { TransferScreen(TransferView.Ready(TransferList("1", items = transferItems)), autoSend = true, actions = TransferActions(), framed = false) }
        shot("transfer")
        show { TransferScreen(TransferView.Ready(TransferList("2", storing = false)), autoSend = false, actions = TransferActions(), framed = false) }
        shot("transfer-empty")
    }

    private var screen by mutableStateOf<(@Composable () -> Unit)?>(null)
    private var shown by mutableIntStateOf(0)
    private var dark by mutableStateOf(true)

    private fun show(content: @Composable () -> Unit) {
        val first = screen == null
        screen = content
        shown++
        if (first) {
            compose.setContent {
                MyLinuxTheme(theme = if (dark) Theme.Dark else Theme.Light) {
                    CompositionLocalProvider(LocalImages provides images) {
                        Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                            key(shown) { screen?.invoke() }
                        }
                    }
                }
            }
        }
        settle(1_500)
    }

    private fun settle(ms: Long) {
        compose.mainClock.autoAdvance = false
        val end = System.currentTimeMillis() + ms
        while (System.currentTimeMillis() < end) {
            Thread.sleep(50)
            shadowOf(Looper.getMainLooper()).idle()
            compose.mainClock.advanceTimeBy(50)
        }
    }

    private fun shot(name: String) {
        compose.runOnUiThread {
            val view = compose.activity.window.decorView
            val bitmap = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
            view.draw(Canvas(bitmap))
            File(out, "$name.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
    }
}
