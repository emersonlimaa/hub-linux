package io.github.emersonlimaa.mylinux

import io.github.emersonlimaa.mylinux.net.Claude
import io.github.emersonlimaa.mylinux.net.ClaudeSession
import io.github.emersonlimaa.mylinux.net.DownloadCounts
import io.github.emersonlimaa.mylinux.net.DownloadSource
import io.github.emersonlimaa.mylinux.net.DownloadsSummary
import io.github.emersonlimaa.mylinux.net.Option
import io.github.emersonlimaa.mylinux.net.PcDownload
import io.github.emersonlimaa.mylinux.net.Request
import io.github.emersonlimaa.mylinux.net.RoutineItem
import io.github.emersonlimaa.mylinux.net.RoutineOptions
import io.github.emersonlimaa.mylinux.net.ServerGroup
import io.github.emersonlimaa.mylinux.net.ServerItem
import io.github.emersonlimaa.mylinux.net.Servers
import io.github.emersonlimaa.mylinux.net.Today
import io.github.emersonlimaa.mylinux.net.TodayItem
import io.github.emersonlimaa.mylinux.net.Usage
import io.github.emersonlimaa.mylinux.ui.ServerKind
import io.github.emersonlimaa.mylinux.ui.StatusTone
import io.github.emersonlimaa.mylinux.ui.claudePanelLink
import io.github.emersonlimaa.mylinux.ui.collapsed
import io.github.emersonlimaa.mylinux.ui.cpuPace
import io.github.emersonlimaa.mylinux.ui.downloadLine
import io.github.emersonlimaa.mylinux.ui.isChromium
import io.github.emersonlimaa.mylinux.ui.itemSupporting
import io.github.emersonlimaa.mylinux.ui.itemTitle
import io.github.emersonlimaa.mylinux.ui.leftHeadline
import io.github.emersonlimaa.mylinux.ui.leftLine
import io.github.emersonlimaa.mylinux.ui.linkState
import io.github.emersonlimaa.mylinux.ui.moveUp
import io.github.emersonlimaa.mylinux.ui.parseSites
import io.github.emersonlimaa.mylinux.ui.requestMeta
import io.github.emersonlimaa.mylinux.ui.requestReply
import io.github.emersonlimaa.mylinux.ui.resetTime
import io.github.emersonlimaa.mylinux.ui.serverFacts
import io.github.emersonlimaa.mylinux.ui.serverState
import io.github.emersonlimaa.mylinux.ui.serversOnlineText
import io.github.emersonlimaa.mylinux.ui.serversSummary
import io.github.emersonlimaa.mylinux.ui.sessionState
import io.github.emersonlimaa.mylinux.ui.sourceLine
import io.github.emersonlimaa.mylinux.ui.todayEntries
import io.github.emersonlimaa.mylinux.ui.todayKind
import io.github.emersonlimaa.mylinux.ui.todaySub
import io.github.emersonlimaa.mylinux.ui.unpushedText
import io.github.emersonlimaa.mylinux.ui.uptimeText
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.ZoneId
import java.time.ZonedDateTime

class AreaLogicTest {
    private val now = ZonedDateTime.of(2026, 11, 8, 14, 40, 0, 0, ZoneId.of("America/Sao_Paulo"))

    @Test
    fun longListsCollapseUntilAskedForAll() {
        val seven = (1..7).toList()
        assertEquals(listOf(1, 2, 3, 4, 5), seven.collapsed(expanded = false))
        assertEquals(seven, seven.collapsed(expanded = true))
        assertEquals((1..6).toList(), (1..6).toList().collapsed(expanded = false))
        assertEquals(8, (1..11).toList().collapsed(expanded = false, limit = 10, preview = 8).size)
    }

    @Test
    fun routineItemsMoveAndSitesParse() {
        assertEquals(listOf("a", "c", "b"), listOf("a", "b", "c").moveUp(2))
        assertEquals(listOf("mail.google.com", "a.com", "b.com", "c.com"), parseSites("mail.google.com\na.com, b.com  c.com\n"))
    }

    @Test
    fun theClaudePanelOpensOnlyInCodeEditors() {
        assertEquals("cursor://anthropic.claude-code/open", claudePanelLink("cursor.desktop"))
        assertEquals("vscode://anthropic.claude-code/open", claudePanelLink("code.desktop"))
        assertNull(claudePanelLink("org.gnome.Ptyxis.desktop"))
        assertTrue(isChromium("google-chrome.desktop"))
        assertFalse(isChromium("firefox_firefox.desktop"))
    }

    @Test
    fun routineItemsDescribeThemselves() {
        val options = RoutineOptions(apps = listOf(Option("cursor.desktop", "Cursor")))
        val app = RoutineItem("app", app = "cursor.desktop", open = "~/projects/site/", then = "cursor://anthropic.claude-code/open")
        assertEquals("Cursor (site)", itemTitle(app, options))
        assertEquals("Onde ela abrir · Claude junto", itemSupporting(app, options))
        assertEquals("Página inicial", itemTitle(RoutineItem("sites"), options))
        assertEquals("youtube.com", itemTitle(RoutineItem("sites", sites = listOf("https://youtube.com/feed")), options))
        assertEquals("Comando", itemSupporting(RoutineItem("command", command = "steam"), options))
    }

    @Test
    fun todayAndSessionsReadInPortuguese() {
        assertEquals("Commits sem push em 1 projeto.", unpushedText(1))
        assertEquals("Commits sem push em 3 projetos.", unpushedText(3))
        assertEquals("Trabalhando" to StatusTone.Accent, sessionState(ClaudeSession("1", "a", state = "working")))
        assertEquals("Esperando você" to StatusTone.Warning, sessionState(ClaudeSession("1", "a", state = "stopped")))
        assertEquals("Terminou" to StatusTone.Neutral, sessionState(ClaudeSession("1", "a", state = "finished")))
        val reply = TodayItem("r", "site", "Qual layout?", type = TodayItem.REPLY, today = true)
        val awaiting = TodayItem("a", "site", "Esperar o design", type = TodayItem.AWAITING, today = false)
        val task = TodayItem("t", "", "Revisar o guia", today = true)
        assertEquals("site · esperando outra pessoa · de outro dia", todaySub(awaiting))
        assertEquals("", todaySub(task))
        assertEquals("Responder ao Claude" to StatusTone.Warning, todayKind(reply))
        assertEquals("Esperando outra pessoa" to StatusTone.Warning, todayKind(awaiting))
        assertEquals("Fazer" to StatusTone.Neutral, todayKind(task))
        val entries = todayEntries(Today(listOf(awaiting, task, reply)))
        assertEquals(listOf("Qual layout?", "Revisar o guia", "Esperar o design"), entries.map { it.text })
        assertEquals(listOf(true, false, false), entries.map { it.needsReply })
    }

    @Test
    fun serversSayWhatIsGoingOn() {
        val pc = ServerItem("s1", "pc-sala", ServerKind.MYLINUX, "on", text = "Ligado há 3 h", detail = "pc-sala.local:47380",
            cpu = 12, memory = Usage(4_294_967_296, 17_179_869_184), uptime = 10_800)
        val site = ServerItem("s2", "Blog", ServerKind.HTTP, "failed", text = "Conexão recusada", httpStatus = 502, responseMs = 80)
        assertEquals("No ar" to StatusTone.Good, serverState(pc))
        assertEquals("Fora do ar" to StatusTone.Danger, serverState(site))
        assertEquals(
            listOf("Endereço" to "pc-sala.local:47380", "Processador" to "12%",
                "Memória" to "4,0 GB de 16,0 GB (25%)", "Ligado há" to "3 h"),
            serverFacts(pc),
        )
        assertEquals(listOf("Status HTTP", "Resposta"), serverFacts(site).map { it.first })
        assertEquals("80 ms", serverFacts(site).last().second)
        assertEquals("1 min", uptimeText(20))
        assertEquals("3 dias", uptimeText(3 * 86_400))
        val servers = Servers(listOf(ServerGroup("mylinux", "PCs com MyLinux", listOf(pc)), ServerGroup("http", "Sites", listOf(site))))
        assertEquals("1 de 2 no ar · 1 fora do ar", serversOnlineText(servers))
        assertEquals("Fora do ar: Blog", serversSummary(servers))
        assertEquals("1 de 1 no ar", serversSummary(Servers(listOf(ServerGroup("mylinux", "PCs", listOf(pc))))))
    }

    @Test
    fun downloadsSummaryAndLines() {
        val idle = DownloadsSummary(DownloadCounts(completed = 38, failed = 1))
        assertEquals("Nada baixando agora", leftHeadline(idle))
        assertEquals("38 concluídos · 1 com erro", leftLine(idle))
        val unknown = DownloadsSummary(DownloadCounts(downloading = 1), remaining = 0, unsized = 2)
        assertEquals("Tamanho ainda desconhecido", leftHeadline(unknown))
        val waiting = DownloadsSummary(DownloadCounts(queue = 2, paused = 1), remaining = 3_000_000)
        assertEquals("Faltam 3,0 MB", leftHeadline(waiting))
        assertEquals("2 na fila · 1 pausado", leftLine(waiting))
        val queued = PcDownload("qb:x", "Show", "queued", source = "qb", sourceName = "qBittorrent", total = 2_000_000)
        assertEquals("qBittorrent · Na fila · 2,0 MB", downloadLine(queued))
        assertEquals("Na fila · 2,0 MB", downloadLine(queued, withSource = false))
        assertEquals("Pausado · 1,0 MB de 2,0 MB", downloadLine(queued.copy(state = "paused", sourceName = "", downloaded = 1_000_000)))
        assertEquals("Deu erro", downloadLine(PcDownload("y", "Aula", "failed")))
        val running = PcDownload("a:1", "Aula", "running", downloaded = 500, total = 1_000, speed = 100.0, eta = 5)
        assertEquals("500 B de 1 KB · 100 B/s · falta 0:05", downloadLine(running))
    }

    @Test
    fun downloadSourcesTellWhetherTheyAnswer() {
        val qb = DownloadSource("qb", "Casa", "qbittorrent", "http://localhost:8080", online = true, count = 3)
        assertEquals("qBittorrent · http://localhost:8080 · 3 downloads", sourceLine(qb))
        assertEquals("qBittorrent · http://localhost:8080 · nenhum download", sourceLine(qb.copy(count = 0)))
        assertEquals("http://localhost:8080 · 1 download", sourceLine(qb.copy(name = "qBittorrent", count = 1)))
        assertEquals("aria2 · http://nas:6800/jsonrpc · Sem resposta de nas:6800.",
            sourceLine(DownloadSource("a", "NAS", "aria2", "http://nas:6800/jsonrpc", error = "Sem resposta de nas:6800.")))
    }

    @Test
    fun requestsShowWhoAskedAndWhatHappened() {
        val created = now.minusMinutes(8).toInstant().toEpochMilli()
        val spoken = Request("1", "abre o YouTube", source = "phone", created = created, state = "thinking", agent = true, voice = true)
        assertEquals("Celular, falado · 14:32", requestMeta(spoken, now))
        assertEquals("Pensando no que abrir…", requestReply(spoken))
        assertEquals("No PC · 14:32", requestMeta(spoken.copy(source = "pc", voice = false), now))
        assertEquals("Aberto no PC.", requestReply(spoken.copy(state = "open")))
        assertEquals("youtube.com", requestReply(spoken.copy(state = "open", opened = listOf("youtube.com"))))
        assertEquals("Não abriu.", requestReply(spoken.copy(state = "error")))
    }

    @Test
    fun pcNowTexts() {
        assertEquals("tranquilo", cpuPace(12))
        assertEquals("trabalhando", cpuPace(50))
        assertEquals("puxado", cpuPace(90))
        assertEquals("18:00", resetTime(Claude(1, "2026-10-23T18:00:00+00:00"), ZoneId.of("UTC")))
        assertNull(resetTime(Claude(1, null)))
        assertEquals("Procurando" to StatusTone.Warning, linkState(Link.Searching))
        assertEquals("Sem contato" to StatusTone.Danger, linkState(Link.Offline("x")))
    }
}
