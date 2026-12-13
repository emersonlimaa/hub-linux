package io.github.emersonlimaa.mylinux

import io.github.emersonlimaa.mylinux.net.ClaudeDetail
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.net.PcDownloads
import io.github.emersonlimaa.mylinux.net.PcState
import io.github.emersonlimaa.mylinux.net.ProviderKinds
import io.github.emersonlimaa.mylinux.net.RoutineDetail
import io.github.emersonlimaa.mylinux.net.RoutineItem
import io.github.emersonlimaa.mylinux.net.Servers
import io.github.emersonlimaa.mylinux.net.Smarthome
import io.github.emersonlimaa.mylinux.net.SmarthomeProviders
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelsTest {
    private inline fun <reified T> decode(json: String): T = MyLinuxClient.JSON.decodeFromString(json)

    @Test
    fun readsTheStateOfThePc() {
        val state = decode<PcState>(
            """{"pc": {"name": "desktop", "version": "1.0.0"},
                "theme": {"applied": true, "dark": false, "accent": "#3584e4", "tone": "#1c71d8", "intensity": 60,
                          "palette": "nord", "source": "wallpaper", "variant": "vibrant"},
                "music": {"player": "Spotify", "title": "Song", "playing": true, "fetching_lyrics": true,
                          "can_previous": false, "lyrics": {"previous": "a", "current": "b", "next": "c"}},
                "volume": {"level": 0.5, "muted": true},
                "wallpaper": {"auto_rotate": true, "interval": 30, "current": "beach.jpg"},
                "system": {"cpu": 12, "ram": 40, "temperature": 55,
                           "claude": {"tokens": 1200, "resetsAt": "18:00", "sessions": 2},
                           "memory": {"used": 8000, "total": 16000}, "disk": {"used": 250, "total": 1000}},
                "power": ["turn_off", "restart"],
                "today": {"todo": [{"id": "t1", "project": "site", "text": "Revisar", "command": null, "type": "reply", "today": true},
                                   {"id": "t2", "project": "site", "text": "Esperar o design", "type": "awaiting", "today": false}],
                          "unpushed": 2, "total": 3}}""",
        )
        assertEquals("vibrant", state.theme.variant)
        assertEquals("wallpaper", state.theme.source)
        assertTrue(state.music!!.fetchingLyrics)
        assertFalse(state.music!!.canPrevious)
        assertEquals("b", state.music!!.lyrics!!.current)
        assertTrue(state.volume!!.muted)
        assertTrue(state.wallpaper.autoRotate)
        assertEquals("18:00", state.system.claude!!.resetsAt)
        assertEquals(50, state.system.memory!!.percent)
        assertEquals(250L, state.system.disk!!.inUse)
        assertEquals(listOf("turn_off", "restart"), state.power)
        val (reply, awaiting) = state.today!!.todo
        assertTrue(reply.needsReply && reply.today && reply.command == null)
        assertTrue(awaiting.awaitsSomeone && !awaiting.needsReply)
        assertEquals(2, state.today!!.unpushed)
        assertNull(state.requests)
    }

    @Test
    fun readsTheSmarthome() {
        val smarthome = decode<Smarthome>(
            """{"account": {"linked": true, "needsSignIn": false, "name": "Casa", "domain": "amazon.com.br"},
                "devices": [{"id": "ac", "name": "Ar", "type": "AIR_CONDITIONER", "typeName": "Ar-condicionado",
                             "manufacturer": "LG", "capabilities": {"temperature": true, "modes": true}, "on": true,
                             "reachable": false, "temperature": {"target": 23.0, "ambient": 26.5},
                             "modes": [{"id": "fan", "name": "Ventilação", "current": "low",
                                        "options": [{"id": "low", "name": "Baixa"}]}]}],
                "colors": [{"id": "red", "name": "Vermelho", "hex": "#ff0000"}],
                "whites": [{"id": "warm_white", "name": "Quente", "hex": "#ffd8a8", "kelvin": 2700}]}""",
        )
        val ac = smarthome.devices.single()
        assertTrue(smarthome.account.linked)
        assertEquals("amazon.com.br", smarthome.account.domain)
        assertFalse(ac.reachable)
        assertTrue(ac.capabilities.modes)
        assertEquals(26.5, ac.temperature!!.ambient)
        assertEquals("low", ac.modes.single().current)
        assertEquals(2700, smarthome.whites.single().kelvin)
    }

    @Test
    fun guessesTheDeviceBeforeThePcConfirms() {
        val smarthome = decode<Smarthome>(
            """{"devices": [{"id": "l1", "name": "Sala", "on": true, "brightness": 80, "color": "#ffffff"},
                            {"id": "ac", "name": "Ar", "temperature": {"target": 24.0},
                             "modes": [{"id": "fan", "name": "Ventilação", "current": "high",
                                        "options": [{"id": "low", "name": "Baixa"}, {"id": "high", "name": "Alta"}]}]}],
                "colors": [{"id": "red", "name": "Vermelho", "hex": "#ff0000"}],
                "whites": [{"id": "warm_white", "name": "Quente", "hex": "#ffd8a8", "kelvin": 2700}]}""",
        )
        val (lamp, ac) = smarthome.devices
        assertEquals(false, guessSmarthome(lamp, "turn_off", null, smarthome).on)
        assertEquals(35, guessSmarthome(lamp.copy(on = false), "brightness", "35", smarthome).brightness)
        val red = guessSmarthome(lamp.copy(on = false), "color", "red", smarthome)
        assertEquals(true to "#ff0000", red.on to red.color)
        val warm = guessSmarthome(lamp, "white", "warm_white", smarthome)
        assertEquals(null to 2700, warm.color to warm.kelvin)
        assertEquals(22.0, guessSmarthome(ac, "temperature", "22", smarthome).temperature!!.target)
        assertEquals("low", guessSmarthome(ac, "mode", "low", smarthome).modes.single().current)
        assertEquals(lamp, guessSmarthome(lamp, "unknown", null, smarthome))
    }

    @Test
    fun readsClaudeDownloadsAndServers() {
        val detail = decode<ClaudeDetail>(
            """{"session": {"id": "s1", "name": "Site", "folder": "site", "type": "run", "state": "working",
                            "state_text": "Trabalhando", "waiting": 1},
                "items": [{"n": 1, "type": "you", "text": "oi", "time": "10:00"}], "generation": "g1", "partial": true,
                "messages": [{"id": "m1", "text": "oi", "state": "delivered", "delivered": "10:01", "via": "hook"}],
                "delivery": "hook", "hook": true, "version": "v2"}""",
        )
        assertTrue(detail.session.busy)
        assertEquals("Trabalhando", detail.session.stateText)
        assertTrue(detail.messages.single().isDelivered)
        assertEquals("10:01", detail.messages.single().delivered)

        val downloads = decode<PcDownloads>(
            """{"counts": {"downloading": 1, "queue": 2, "paused": 1, "failed": 0, "canceled": 0, "completed": 4},
                "remaining": 300, "unsized": 1, "speed": null, "downloading_now": [],
                "sources": [{"id": "qb", "name": "qBittorrent", "kind": "qbittorrent", "url": "http://localhost:8080",
                             "online": false, "error": "Sem resposta de localhost:8080.", "count": 0}],
                "downloading": [{"id": "qb:abc", "title": "Aula", "source": "qb", "source_name": "qBittorrent",
                                 "state": "running", "fraction": 0.5, "downloaded": 150, "total": 300, "remaining": 150,
                                 "speed": 20, "eta": 7, "message": null, "actions": ["pause", "remove"]}],
                "queue": [], "finished": []}""",
        )
        val running = downloads.downloading.single()
        assertEquals("qBittorrent", running.sourceName)
        assertEquals(listOf("pause", "remove"), running.actions)
        assertEquals(listOf("qb:abc"), downloads.summary.downloadingNow.map { it.id })
        assertEquals(1, downloads.summary.counts.paused)
        assertEquals("Sem resposta de localhost:8080.", downloads.summary.sources.single().error)

        val servers = decode<Servers>(
            """{"groups": [{"type": "mylinux", "title": "PCs com MyLinux", "items": [{"key": "s1", "name": "pc-sala",
                            "type": "mylinux", "state": "on", "text": "Ligado há 3 h · CPU 12%", "detail": "pc-sala.local:47380",
                            "url": null, "canControl": true, "actions": ["lock", "suspend", "restart", "turn_off"],
                            "cpu": 12, "memory": {"used": 4000, "total": 16000}, "disk": null, "uptime": 10800,
                            "load": null, "responseMs": null, "httpStatus": null, "containers": []}]},
                           {"type": "ssh", "title": "Servidores SSH", "items": [{"key": "s2", "name": "nas",
                            "type": "ssh", "state": "failed", "text": "Conexão recusada", "detail": "storage.local:22",
                            "canControl": false, "actions": [], "load": 0.42,
                            "containers": [{"name": "web", "image": "nginx:latest", "status": "Up 2 days"}]}]}]}""",
        )
        val (pc, storage) = servers.items
        assertTrue(pc.isOn && pc.canControl)
        assertEquals(listOf("lock", "suspend", "restart", "turn_off"), pc.actions)
        assertEquals(25, pc.memory!!.percent)
        assertTrue(storage.isFailed)
        assertEquals("nginx:latest", storage.containers.single().image)
        assertEquals(0.42, storage.load)
    }

    @Test
    fun readsTheSmarthomeConnections() {
        val kinds = decode<ProviderKinds>(
            """{"kinds": [{"kind": "alexa", "title": "Conta Alexa", "signIn": true, "fields": []},
                          {"kind": "tuya", "title": "Tuya / Smart Life", "signIn": false, "fields": [
                            {"name": "local_key", "label": "Chave local", "kind": "text", "required": true, "choices": [],
                             "placeholder": "", "secret": true},
                            {"name": "version", "label": "Versão do protocolo", "kind": "choice", "required": true,
                             "choices": [{"value": "3.3", "label": "3.3"}, {"value": "3.4", "label": "3.4"}],
                             "placeholder": "", "secret": false}]}]}""",
        )
        val (alexa, tuya) = kinds.kinds
        assertTrue(alexa.signIn && alexa.fields.isEmpty())
        assertTrue(tuya.fields[0].secret && !tuya.fields[0].isChoice)
        assertEquals(listOf("3.3", "3.4"), tuya.fields[1].choices.map { it.value })
        assertTrue(tuya.fields[1].isChoice)

        val providers = decode<SmarthomeProviders>(
            """{"added": {"id": "hue-1", "kind": "hue", "name": "Philips Hue", "title": "Philips Hue", "signIn": false,
                          "needsSignIn": false},
                "providers": [{"id": "alexa-1", "kind": "alexa", "name": "Casa", "title": "Conta Alexa", "signIn": true,
                               "needsSignIn": true},
                              {"id": "hue-1", "kind": "hue", "name": "Philips Hue", "title": "Philips Hue", "signIn": false,
                               "needsSignIn": false}]}""",
        )
        assertEquals("hue-1", providers.added!!.id)
        assertTrue(providers.providers.first().needsSignIn && providers.providers.first().signIn)
    }

    @Test
    fun writesRoutinesWithTheWireNames() {
        val routine = RoutineDetail(
            name = "Jogar",
            items = listOf(RoutineItem("sites", asApp = true, place = "right")),
            dnd = true,
        )
        val json = MyLinuxClient.JSON.encodeToJsonElement(RoutineDetail.serializer(), routine).jsonObject
        assertEquals("Jogar", json["name"]!!.jsonPrimitive.content)
        assertEquals("true", json["dnd"]!!.jsonPrimitive.content)
        val item = json["items"].toString()
        assertTrue(item.contains("\"as_app\":true") && item.contains("\"place\":\"right\""))
    }
}
