package io.github.emersonlimaa.mylinux

import io.github.emersonlimaa.mylinux.net.ApiException
import io.github.emersonlimaa.mylinux.net.CertificateChanged
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.net.Pairing
import io.github.emersonlimaa.mylinux.net.RoutineDetail
import io.github.emersonlimaa.mylinux.net.RoutineItem
import io.github.emersonlimaa.mylinux.ui.ConnectionForm
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.AfterClass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.BeforeClass
import org.junit.Test
import java.awt.image.BufferedImage
import java.io.ByteArrayOutputStream
import java.io.File
import javax.imageio.ImageIO

class EndToEndTest {
    companion object {
        private lateinit var server: PcServer

        @BeforeClass
        @JvmStatic
        fun start() {
            server = PcServer.start("mylinux-remote")
        }

        @AfterClass
        @JvmStatic
        fun stop() {
            if (::server.isInitialized) server.stop()
        }
    }

    private val home get() = server.home
    private val port get() = server.port

    private fun pendingCode(): String {
        val text = File(home, "cache/mylinux/remote-pairing.json").readText()
        return Json.parseToJsonElement(text).jsonObject["code"]!!.jsonPrimitive.content.filter(Char::isDigit)
    }

    private suspend fun pair(): MyLinuxClient {
        val first = MyLinuxClient("127.0.0.1", port, fingerprint = null)
        val hello = first.hello()
        val seen = first.seenFingerprint!!
        assertEquals(hello.fp, seen)
        val request = first.startPairing("JVM test")
        val proof = Pairing.proof(pendingCode(), seen, request.request, request.iterations)
        val paired = first.confirmPairing(request.request, proof)
        return first.withToken(paired.token, seen)
    }

    private inline fun expectStatus(status: Int, what: String, block: () -> Unit) {
        try {
            block()
            fail(what)
        } catch (e: ApiException) {
            assertEquals(status, e.status)
        }
    }

    private fun writeTranscript(id: String, project: File) {
        val folder = File(home, ".claude/projects/" + project.path.replace(Regex("[^A-Za-z0-9]"), "-")).apply { mkdirs() }
        val cwd = project.path
        File(folder, "$id.jsonl").writeText(
            listOf(
                """{"type":"custom-title","customTitle":"Vídeo #4","sessionId":"$id"}""",
                """{"type":"user","message":{"role":"user","content":"/make-video 4"},"cwd":"$cwd","entrypoint":"sdk-cli","timestamp":"2026-11-08T10:00:00.000Z"}""",
                """{"type":"assistant","message":{"content":[{"type":"text","text":"Montando o vídeo"}]},"cwd":"$cwd","entrypoint":"sdk-cli","timestamp":"2026-11-08T10:00:05.000Z"}""",
            ).joinToString("\n", postfix = "\n"),
        )
    }

    @Test
    fun claudeSessionsAndReplies() = runBlocking {
        val client = pair()
        assertEquals(emptyList<Any>(), client.claudeSessions().sessions)
        val project = File(home, "projects/video-maker").apply { mkdirs() }
        val id = "33333333-3333-4333-8333-333333333333"
        writeTranscript(id, project)
        val listed = client.claudeSessions()
        val round = listed.sessions.single()
        assertEquals("Vídeo #4", round.name)
        assertEquals("~/projects/video-maker", round.folder)
        assertEquals("running", round.state)
        assertEquals(false, listed.hook)

        val detail = client.claudeSession(id)
        assertEquals(listOf("you", "claude"), detail.items.map { it.type })
        val again = client.claudeSession(id, detail.items.last().n, detail.generation)
        assertTrue(again.partial && again.items.isEmpty())

        val replied = client.claudeReply(id, "Use a música mais calma", follow = true)
        val sent = replied.messages.single()
        assertTrue(sent.text.endsWith("Use a música mais calma") && sent.text.startsWith("Deixe o que está fazendo"))
        assertEquals("waiting", sent.state)
        assertEquals(1, File(home, "data/mylinux/claude-inbox/$id").listFiles { f -> f.name.endsWith(".json") }!!.size)
        expectStatus(404, "replied to a session that does not exist") {
            client.claudeReply("44444444-4444-4444-8444-444444444444", "oi")
        }
    }

    @Test
    fun claudeAlertsWaitForTheNextChange() = runBlocking {
        val client = pair()
        val first = client.claudeAlerts()
        assertTrue(first.alerts.isEmpty() && first.version > 0)
        val started = System.nanoTime()
        val again = client.claudeAlerts(first.version, 1)
        val waited = (System.nanoTime() - started) / 1_000_000
        assertEquals(first.version, again.version)
        assertTrue("waited $waited ms", waited in 900..5_000)
        val old = System.nanoTime()
        client.claudeAlerts(first.version - 1, 20)
        assertTrue((System.nanoTime() - old) / 1_000_000 < 3_000)
    }

    @Test
    fun clipboardBothWays() = runBlocking {
        val client = pair()
        assertTrue(client.transfer().items.isEmpty())
        val sent = client.sendText("copiado no celular ç")
        assertFalse(sent.onPc)
        assertTrue(sent.message.contains("Saia e entre"))
        val listed = client.transfer()
        val item = listed.items.single()
        assertEquals("phone", item.source)
        assertEquals("copiado no celular ç", item.text)
        assertFalse(client.transfer(listed.version).changed)

        val long = "x".repeat(600)
        client.sendText(long)
        val longItem = client.transfer().items.first()
        assertFalse(longItem.complete)
        assertEquals(long, client.transferText(longItem.id).text)

        val png = ByteArrayOutputStream().also { ImageIO.write(BufferedImage(40, 30, BufferedImage.TYPE_INT_RGB), "png", it) }.toByteArray()
        client.sendImage(png, "image/png")
        val image = client.transfer().items.first()
        assertEquals("image", image.type)
        assertTrue(client.transferImage(image.id).contentEquals(png))
        assertTrue(client.transferThumb(image.id).isNotEmpty())
        assertFalse(client.transferToPc(image.id).onPc)
        expectStatus(400, "accepted something that is not an image") {
            client.sendImage("não é imagem".toByteArray(), "image/png")
        }
        client.transferDelete(image.id)
        assertEquals(2, client.transfer().items.size)
        client.transferClear()
        assertTrue(client.transfer().items.isEmpty())
    }

    @Test
    fun pairsAndControls() = runBlocking {
        val client = pair()
        val state = client.state()
        assertTrue(state.pc.name.isNotBlank())
        assertEquals(null, state.music)

        val added = client.addTask("Comprar café")
        val id = added.single { it.text == "Comprar café" }.id
        assertTrue(client.toggleTask(id).single { it.id == id }.done)
        assertTrue(client.removeTask(id).none { it.id == id })

        assertTrue(client.setDark(true).dark)
        assertTrue(client.colorOptions().palettes.any { it.id == "nord" })
        assertTrue(client.looks().any { it.id == "material" })
        assertTrue(client.lookPreview("material").size > 1000)
    }

    @Test
    fun routinesFromThePhone() = runBlocking {
        val client = pair()
        val marker = File(home, "routine-ran")
        File(home, "config/mylinux").mkdirs()
        File(home, "config/mylinux/routines.json").writeText(
            """{"version": 1, "routines": [{"id": "teste", "name": "Teste", "items": [{"kind": "command", "command": "touch ${marker.path}"}]}]}""",
        )
        val listed = client.state().routines
        assertEquals(listOf("teste"), listed.list.map { it.id })
        assertEquals(null, listed.active)

        val started = client.startRoutine("teste")
        assertEquals("teste", started.routines.active?.id)
        val deadline = System.currentTimeMillis() + 5_000
        while (!marker.exists() && System.currentTimeMillis() < deadline) Thread.sleep(100)
        assertTrue("the routine command did not run", marker.exists())

        assertEquals("Teste", client.stopRoutine().name)
        assertEquals(null, client.state().routines.active)

        assertTrue(client.state().routines.templates.any { it.id == "gamer" })
        val created = client.createRoutine("gamer")
        assertEquals("modo-gamer", created.created)
        assertTrue(created.routines.list.any { it.id == "modo-gamer" && it.name == "Modo gamer" })
        assertTrue(File(home, "data/applications/mylinux-routine-modo-gamer.desktop").isFile)
        expectStatus(404, "accepted a service outside the Status list") {
            client.serviceAction("sshd.service", "turn_off")
        }
    }

    @Test
    fun editsRoutinesFromThePhone() = runBlocking {
        val client = pair()
        val options = client.routineOptions()
        assertTrue(options.places.any { it.id == "right" && it.rect != null })
        assertTrue(options.icons.isNotEmpty() && options.colors.isNotEmpty())

        val saved = client.saveRoutine(
            RoutineDetail(
                name = "Jogar",
                icon = "applications-games-symbolic",
                color = "#2ec27e",
                items = listOf(RoutineItem("command", command = "true"), RoutineItem("sites", sites = listOf("twitch.tv"), place = "right")),
                dnd = true,
            ),
        )
        assertEquals("jogar", saved.routine.id)
        val opened = client.routine("jogar")
        assertEquals(listOf("https://twitch.tv"), opened.items[1].sites)
        assertEquals("right", opened.items[1].place)

        client.saveRoutine(opened.copy(name = "Jogar à noite", color = "#9141ac"))
        assertEquals("Jogar à noite", client.routine("jogar").name)
        assertTrue(File(home, "data/applications/mylinux-routine-jogar.desktop").readText().contains("Name=Jogar à noite"))

        expectStatus(400, "accepted an app item without the app") {
            client.saveRoutine(RoutineDetail(name = "Sem app", items = listOf(RoutineItem("app"))))
        }
        client.saveRoutine(
            client.routine("jogar").copy(
                items = listOf(
                    RoutineItem("app", app = "cursor.desktop", open = "/tmp", then = "cursor://anthropic.claude-code/open"),
                    RoutineItem("sites", browser = "google-chrome.desktop", profile = "Profile 1"),
                ),
            ),
        )
        val project = client.routine("jogar")
        assertEquals("/tmp", project.items[0].open)
        assertEquals("cursor://anthropic.claude-code/open", project.items[0].then)
        assertEquals("Profile 1", project.items[1].profile)
        assertEquals(emptyList<String>(), project.items[1].sites)
        assertTrue(client.deleteRoutine("jogar").routines.list.none { it.id == "jogar" })
        assertTrue(!File(home, "data/applications/mylinux-routine-jogar.desktop").exists())
    }

    @Test
    fun smarthomeConnectionsFromThePhone() = runBlocking {
        val client = pair()
        assertEquals(emptyList<Any>(), client.smarthomeProviders().providers)
        assertFalse(client.smarthome().account.linked)
        val kinds = client.smarthomeKinds().kinds
        assertTrue(kinds.single { it.kind == "alexa" }.signIn)
        val webhook = kinds.single { it.kind == "webhook" }
        val form = ConnectionForm(webhook)
        form.set("name", "Luz da varanda")
        form.set("on_url", "http://127.0.0.1:9/on")
        form.set("off_url", "http://127.0.0.1:9/off")
        val values = form.submit()!!
        assertEquals("light", values["kind"])

        val added = client.addSmarthomeProvider("webhook", values)
        val provider = added.added!!
        assertEquals("Luz da varanda", provider.name)
        assertEquals(listOf(provider), client.smarthomeProviders().providers)
        val home = client.smarthome()
        assertTrue(home.account.linked)
        assertEquals(listOf("Luz da varanda"), home.devices.map { it.name })

        expectStatus(400, "accepted an Alexa account from the phone") { client.addSmarthomeProvider("alexa", emptyMap()) }
        expectStatus(400, "accepted a webhook without addresses") {
            client.addSmarthomeProvider("webhook", values + ("on_url" to ""))
        }
        assertEquals(emptyList<Any>(), client.removeSmarthomeProvider(provider.id).providers)
        expectStatus(404, "removed a connection twice") { client.removeSmarthomeProvider(provider.id) }
    }

    @Test
    fun powerNeedsTheGnomeSession() = runBlocking {
        val client = pair()
        assertEquals(emptyList<String>(), client.state().power)
        for (action in listOf("turn_off", "restart", "suspend")) {
            expectStatus(503, "the PC accepted $action without a GNOME session") { client.power(action) }
        }
    }

    @Test
    fun wrongCodeIsCounted() = runBlocking {
        val first = MyLinuxClient("127.0.0.1", port, fingerprint = null)
        first.hello()
        val request = first.startPairing("Other")
        try {
            first.confirmPairing(request.request, "00")
            fail("accepted a wrong proof")
        } catch (e: ApiException) {
            assertEquals(403, e.status)
            assertEquals(4, e.remaining)
        }
    }

    @Test
    fun refusesAnotherCertificateAndUnknownTokens() = runBlocking {
        val impostor = MyLinuxClient("127.0.0.1", port, fingerprint = "00".repeat(32))
        try {
            impostor.hello()
            fail("accepted another certificate")
        } catch (e: Exception) {
            assertTrue(generateSequence(e as Throwable) { it.cause }.any { it is CertificateChanged })
        }
        val pinned = MyLinuxClient("127.0.0.1", port, fingerprint = null).also { it.hello() }
        val stranger = pinned.withToken("made-up", pinned.seenFingerprint!!)
        expectStatus(401, "accepted a made-up token") { stranger.state() }
    }
}
