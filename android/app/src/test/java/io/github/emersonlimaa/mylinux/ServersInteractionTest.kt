package io.github.emersonlimaa.mylinux

import androidx.activity.ComponentActivity
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import io.github.emersonlimaa.mylinux.data.Theme
import io.github.emersonlimaa.mylinux.net.DownloadCounts
import io.github.emersonlimaa.mylinux.net.DownloadSource
import io.github.emersonlimaa.mylinux.net.PcDownload
import io.github.emersonlimaa.mylinux.net.PcDownloads
import io.github.emersonlimaa.mylinux.net.Question
import io.github.emersonlimaa.mylinux.net.ServerContainer
import io.github.emersonlimaa.mylinux.net.ServerItem
import io.github.emersonlimaa.mylinux.net.Usage
import io.github.emersonlimaa.mylinux.ui.DownloadActions
import io.github.emersonlimaa.mylinux.ui.DownloadsArea
import io.github.emersonlimaa.mylinux.ui.MyLinuxTheme
import io.github.emersonlimaa.mylinux.ui.NO_SOURCES
import io.github.emersonlimaa.mylinux.ui.QuestionDialog
import io.github.emersonlimaa.mylinux.ui.ServerActions
import io.github.emersonlimaa.mylinux.ui.ServerDetail
import io.github.emersonlimaa.mylinux.ui.ServerKind
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class ServersInteractionTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()

    private val pc = ServerItem(
        "s1", "pc-sala", ServerKind.MYLINUX, "on", "Ligado há 3 h · CPU 12%", "pc-sala.local:47380", canControl = true,
        actions = listOf("lock", "suspend", "restart", "turn_off"), cpu = 12, memory = Usage(4_000_000_000, 16_000_000_000),
    )
    private val storage = ServerItem(
        "s2", "nas", ServerKind.SSH, "on", "Ligado há 2 dias", "nas.local:22", load = 0.4,
        containers = listOf(ServerContainer("web", "nginx:latest", "Up 2 days")),
    )
    private val source = DownloadSource("qb", "qBittorrent", "qbittorrent", "http://localhost:8080", online = true, count = 3)

    private fun show(content: @Composable () -> Unit) {
        compose.setContent { MyLinuxTheme(theme = Theme.Dark) { content() } }
    }

    @Test
    fun aMyLinuxPcLocksRightAwayAndAsksBeforeTurningOff() {
        val calls = mutableListOf<String>()
        var asking: Asking? by mutableStateOf(null)
        var sheetOpen by mutableStateOf(true)
        val actions = ServerActions(
            act = { item, action -> calls += "${item.key} $action" },
            confirm = { calls += "confirmed ${it.item.key} ${it.action}" },
            dismiss = { asking = null },
        )
        show {
            if (sheetOpen) ServerDetail(pc, actions, close = { sheetOpen = false })
            asking?.let { QuestionDialog(it, actions) }
        }
        compose.onNodeWithText("pc-sala.local:47380").assertExists()
        compose.onNodeWithText("Suspender").assertExists()
        compose.onNodeWithText("Bloquear").performScrollTo().performClick()
        asking = Asking(pc, "turn_off", Question("Desligar pc-sala?", "Desligar"))
        compose.waitForIdle()
        compose.onNodeWithText("Desligar pc-sala?").assertExists()
        compose.onNodeWithText("O outro PC desliga em 1 minuto. Dá para cancelar na tela dele.").assertExists()
        compose.onNodeWithText("Desligar").performClick()
        assertEquals(listOf("s1 lock", "confirmed s1 turn_off"), calls)
    }

    @Test
    fun anSshServerOnlyShowsItsStateAndContainers() {
        show { ServerDetail(storage, ServerActions(), close = {}) }
        compose.onNodeWithText("Carga").assertExists()
        compose.onNodeWithText("0,40").assertExists()
        compose.onNodeWithText("Contêineres · 1").assertExists()
        compose.onNodeWithText("nginx:latest").assertExists()
        compose.onNodeWithText("Bloquear").assertDoesNotExist()
        compose.onNodeWithText("Abrir no navegador").assertDoesNotExist()
    }

    @Test
    fun eachDownloadOffersTheActionsThePcSends() {
        val calls = mutableListOf<String>()
        val downloads = PcDownloads(
            counts = DownloadCounts(downloading = 1, paused = 1, failed = 1),
            sources = listOf(source),
            downloading = listOf(PcDownload("qb:1", "Aula 1", "running", actions = listOf("pause", "remove"))),
            queue = listOf(PcDownload("qb:2", "Aula 2", "paused", actions = listOf("resume", "remove"))),
            finished = listOf(PcDownload("qb:3", "Aula 3", "failed", actions = listOf("remove"))),
        )
        show { DownloadsArea(downloads, DownloadActions(act = { action, id -> calls += "$action $id" })) }
        compose.onNodeWithContentDescription("Pausar Aula 1").performClick()
        compose.onNodeWithContentDescription("Retomar Aula 2").performClick()
        compose.onNodeWithText("Terminados · 1").performScrollTo().performClick()
        compose.onNodeWithContentDescription("Tirar da lista Aula 3").performScrollTo().performClick()
        assertEquals(listOf("pause qb:1", "resume qb:2", "remove qb:3"), calls)
        compose.onNodeWithText("Gerenciadores de downloads").performScrollTo().assertExists()
        compose.onNodeWithText("http://localhost:8080 · 3 downloads").assertExists()
    }

    @Test
    fun withoutManagersThePhonePointsToThePc() {
        show { DownloadsArea(PcDownloads(), DownloadActions()) }
        compose.onNodeWithText(NO_SOURCES).assertExists()
    }
}
