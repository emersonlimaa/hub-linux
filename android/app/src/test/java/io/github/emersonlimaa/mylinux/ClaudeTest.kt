package io.github.emersonlimaa.mylinux

import io.github.emersonlimaa.mylinux.alerts.AlertBook
import io.github.emersonlimaa.mylinux.alerts.alertText
import io.github.emersonlimaa.mylinux.alerts.watchingText
import io.github.emersonlimaa.mylinux.net.ClaudeAlerts
import io.github.emersonlimaa.mylinux.net.ClaudeDetail
import io.github.emersonlimaa.mylinux.net.ClaudeItem
import io.github.emersonlimaa.mylinux.net.ClaudeMessage
import io.github.emersonlimaa.mylinux.net.ClaudeSessions
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.net.SystemState
import io.github.emersonlimaa.mylinux.ui.ClaudeEntry
import io.github.emersonlimaa.mylinux.ui.agoText
import io.github.emersonlimaa.mylinux.ui.clockOf
import io.github.emersonlimaa.mylinux.ui.messageState
import io.github.emersonlimaa.mylinux.ui.timeline
import io.github.emersonlimaa.mylinux.ui.usedOfTotal
import io.github.emersonlimaa.mylinux.ui.waitingText
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant
import java.time.ZoneId

class ClaudeTest {
    private val zone = ZoneId.of("America/Sao_Paulo")
    private val now = Instant.parse("2026-11-08T13:10:00Z")

    private val listJson = """
        {"sessions": [
          {"id": "11111111-1111-4111-8111-111111111111", "name": "Arrumar os testes", "folder": "mylinux", "type": "window",
           "state": "working", "state_text": "Trabalhando", "activity": "2026-11-08T10:08:00-03:00",
           "summary": "Rodou: testes", "waiting": 1, "new_field": true},
          {"id": "22222222-2222-4222-8222-222222222222", "name": "Gerar o changelog", "folder": "docs", "type": "run",
           "state": "finished", "state_text": "Rodada sem janela, terminou", "activity": null, "summary": "", "waiting": 0}
        ], "hook": false, "alert": "O gancho do MyLinux no Claude Code está desligado"}
    """.trimIndent()

    private val detailJson = """
        {"session": {"id": "11111111-1111-4111-8111-111111111111", "name": "Arrumar os testes", "folder": "mylinux",
                     "state": "working", "state_text": "Trabalhando"},
         "items": [{"n": 7, "type": "you", "text": "Arrume", "time": "2026-11-08T13:01:00.000Z"},
                   {"n": 8, "type": "step", "text": "Editou app.py", "time": "2026-11-08T13:02:00.000Z"}],
         "generation": "ab12", "partial": false,
         "messages": [{"id": "1", "text": "olha", "created": "2026-11-08T10:05:00-03:00", "source": "phone", "state": "waiting", "delivered": null, "via": null},
                      {"id": "2", "text": "segue", "state": "delivered", "delivered": "2026-11-08T10:06:30-03:00", "via": "resumed"}],
         "delivery": "A mensagem entra no próximo passo do Claude nesta sessão.", "hook": true}
    """.trimIndent()

    @Test
    fun readsTheListFromThePc() {
        val list = MyLinuxClient.JSON.decodeFromString<ClaudeSessions>(listJson)
        assertEquals(2, list.sessions.size)
        assertFalse(list.hook)
        val (open, run) = list.sessions
        assertTrue(open.busy)
        assertFalse(run.busy)
        assertEquals(1, open.waiting)
        assertEquals("há 2 min", agoText(open.activity, now, zone))
        assertEquals("Rodada sem janela, terminou", run.stateText)
        assertEquals("", agoText(run.activity, now, zone))
    }

    @Test
    fun mergesOnlyTheNewItems() {
        val first = MyLinuxClient.JSON.decodeFromString<ClaudeDetail>(detailJson)
        assertEquals(listOf(7L, 8L), first.items.map { it.n })
        val more = first.copy(partial = true, items = listOf(ClaudeItem(9, "claude", "Pronto")))
        assertEquals(listOf(7L, 8L, 9L), more.after(first).items.map { it.n })
        val otherGeneration = more.copy(generation = "cd34")
        assertEquals(listOf(9L), otherGeneration.after(first).items.map { it.n })
        val full = first.copy(items = (1L..40L).map { ClaudeItem(it, "step", "p$it") })
        val next = full.copy(partial = true, items = listOf(ClaudeItem(41, "step", "p41")))
        assertEquals(40, next.after(full).items.size)
        assertEquals(41L, next.after(full).items.last().n)
    }

    @Test
    fun timesAndStates() {
        assertEquals("agora", agoText("2026-11-08T13:09:30Z", now, zone))
        assertEquals("há 3 h", agoText("2026-11-08T07:05:00-03:00", now, zone))
        assertEquals("05/11 09:00", agoText("2026-11-05T12:00:00Z", now, zone))
        assertEquals("", agoText(null, now, zone))
        assertEquals("10:02", clockOf("2026-11-08T13:02:00.000Z", now, zone))
        assertEquals("07/11 21:00", clockOf("2026-11-08T00:00:00Z", now, zone))
        val messages = MyLinuxClient.JSON.decodeFromString<ClaudeDetail>(detailJson).messages
        assertEquals("Esperando a sessão pegar", messageState(messages[0], now))
        assertTrue(messageState(messages[1], now).startsWith("Entregue numa rodada nova às "))
        assertEquals("Entregue ao Claude", messageState(ClaudeMessage("3", "x", state = "delivered"), now))
        assertEquals("1 mensagem esperando", waitingText(1))
        assertEquals("3 mensagens esperando", waitingText(3))
    }

    @Test
    fun memoryAndDiskUnderTheRings() {
        val json = """{"cpu": 7, "ram": 58, "memory": {"used": 18800000000, "total": 32800000000},
            "disk": {"used": 366000000000, "total": 982000000000}}"""
        val system = MyLinuxClient.JSON.decodeFromString<SystemState>(json)
        val memory = system.memory!!
        val disk = system.disk!!
        assertEquals("18,8 de 32,8 GB", usedOfTotal(memory.inUse, memory.total))
        assertEquals(37, disk.percent)
        assertEquals("366 de 982 GB", usedOfTotal(disk.inUse, disk.total))
        assertEquals("1,2 de 4 TB", usedOfTotal(1_200_000_000_000, 4_000_000_000_000))
        assertEquals("18,8/32,8 GB", usedOfTotal(memory.inUse, memory.total, short = true))
    }

    @Test
    fun readsTheVersionForTheLongWait() {
        val withVersion = detailJson.replace("\"hook\": true}", "\"hook\": true, \"version\": \"ab12cd34\"}")
        assertEquals("ab12cd34", MyLinuxClient.JSON.decodeFromString<ClaudeDetail>(withVersion).version)
    }

    @Test
    fun timelineInterleavesMessagesWithTheTranscript() {
        val base = MyLinuxClient.JSON.decodeFromString<ClaudeDetail>(detailJson)
        val detail = base.copy(
            items = listOf(
                ClaudeItem(1, "you", "Arrume os testes", "2026-11-08T13:00:00.000Z"),
                ClaudeItem(2, "step", "Leu app.py", "2026-11-08T13:01:00.000Z"),
                ClaudeItem(3, "step", "Editou app.py", "2026-11-08T13:02:00.000Z"),
                ClaudeItem(4, "step", "Rodou: testes", "2026-11-08T13:03:00.000Z"),
                ClaudeItem(5, "mylinux", "segue", "2026-11-08T13:06:31.000Z"),
                ClaudeItem(6, "claude", "Feito", "2026-11-08T13:07:00.000Z"),
                ClaudeItem(7, "step", "Rodou: build", "2026-11-08T13:08:00.000Z"),
            ),
            messages = listOf(
                ClaudeMessage("w", "olha", created = "2026-11-08T10:05:00-03:00"),
                ClaudeMessage("a", "segue", created = "2026-11-08T10:06:00-03:00", state = "delivered",
                    delivered = "2026-11-08T10:06:30-03:00", via = "resumed"),
                ClaudeMessage("b", "e mais isto", created = "2026-11-08T10:02:20-03:00", state = "delivered",
                    delivered = "2026-11-08T10:02:30-03:00", via = "hook"),
            ),
        )
        val entries = timeline(detail)
        assertEquals(listOf("i1", "p2", "mb", "p4", "ma", "i6", "p7", "mw"), entries.map { it.key })
        assertEquals(listOf(2L, 3L), (entries[1] as ClaudeEntry.Steps).steps.map { it.n })
        assertFalse(entries.any { it is ClaudeEntry.Said && it.item.type == "mylinux" })
        assertEquals("w", (entries.last() as ClaudeEntry.Sent).message.id)
    }

    private val alertsJson = """
        {"version": 1794191817, "alerts": [
          {"session": "11111111-1111-4111-8111-111111111111", "reason": "permission", "title": "O Claude pede permissão",
           "text": "Quer usar Bash: Roda os testes", "folder": "mylinux", "name": "Arrumar os testes",
           "since": "2026-11-20T10:00:00-03:00", "open": true},
          {"session": "22222222-2222-4222-8222-222222222222", "reason": "question", "title": "Uma sessão do Claude espera você",
           "text": "", "folder": "", "name": "", "open": false}
        ]}
    """.trimIndent()

    @Test
    fun readsTheAlertsAndTheirText() {
        val alerts = MyLinuxClient.JSON.decodeFromString<ClaudeAlerts>(alertsJson)
        assertEquals(1794191817L, alerts.version)
        val (permission, hidden) = alerts.alerts
        assertTrue(permission.open)
        assertEquals("mylinux · Quer usar Bash: Roda os testes", alertText(permission))
        assertEquals("Responda no PC", alertText(hidden))
        assertEquals("Sem contato com o PC: tentando de novo", watchingText("PC", online = false))
    }

    @Test
    fun theBookPostsOnlyWhatChanged() {
        val alerts = MyLinuxClient.JSON.decodeFromString<ClaudeAlerts>(alertsJson).alerts
        val book = AlertBook()
        assertEquals(alerts, book.update(alerts).post)
        val same = book.update(alerts)
        assertTrue(same.post.isEmpty() && same.cancel.isEmpty())
        val changed = book.update(listOf(alerts[0].copy(text = "Quer usar Edit")))
        assertEquals(listOf("Quer usar Edit"), changed.post.map { it.text })
        assertEquals(listOf(alerts[1].session), changed.cancel)
        assertEquals(listOf(alerts[0].session), book.clear())
    }
}
