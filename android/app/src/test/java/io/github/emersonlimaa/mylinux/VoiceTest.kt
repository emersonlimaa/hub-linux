package io.github.emersonlimaa.mylinux

import android.speech.SpeechRecognizer
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.net.PcState
import io.github.emersonlimaa.mylinux.net.PcVoice
import io.github.emersonlimaa.mylinux.net.Request
import io.github.emersonlimaa.mylinux.ui.MIC_PERMISSION_MESSAGE
import io.github.emersonlimaa.mylinux.ui.requestMeta
import io.github.emersonlimaa.mylinux.ui.requestReply
import io.github.emersonlimaa.mylinux.ui.pcVoiceLine
import io.github.emersonlimaa.mylinux.ui.speechError
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.time.Instant
import java.time.ZoneId

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class VoiceTest {
    private val now = Instant.parse("2026-11-12T21:40:00Z").atZone(ZoneId.of("America/Sao_Paulo"))

    private fun pcState(voice: String?) = """
        {"pc": {"name": "desktop", "version": "1.0.0"},
         "theme": {"applied": true, "dark": true, "accent": "#3584e4", "tone": "", "intensity": 50},
         "wallpaper": {"auto_rotate": false, "interval": 0},
         "system": {"cpu": 0, "ram": 0},
         "requests": [{"id": "1", "text": "abre o steam", "source": "pc", "created": 0, "state": "open", "voice": true}]
         ${if (voice != null) ", \"voice\": $voice" else ""}}
    """.trimIndent()

    @Test
    fun readsThePcMicrophone() {
        val state = MyLinuxClient.JSON.decodeFromString<PcState>(
            pcState(
                """{"on": true, "prepared": true, "model": "small", "loading": false, "listening": true,
                "speaking": true, "partial": "PC, abre a", "waiting": false, "heard": "", "heardAt": 0, "request": false, "error": ""}""",
            ),
        )
        val voice = state.voice!!
        assertTrue(voice.speaking)
        assertEquals("PC", voice.name)
        assertEquals("PC, abre a", voice.partial)
        assertTrue(state.requests!!.single().voice)
        assertNull(MyLinuxClient.JSON.decodeFromString<PcState>(pcState(null)).voice)
        assertFalse(Request("2", "steam").voice)
    }

    @Test
    fun pcMicrophoneLine() {
        val on = PcVoice(on = true, prepared = true, listening = true)
        assertEquals("Falta preparar a voz no PC: em Pedir ao PC, toque em Preparar.", pcVoiceLine(PcVoice()))
        assertTrue(pcVoiceLine(PcVoice(prepared = true)).startsWith("Desligado."))
        assertEquals("Carregando o Whisper no PC…", pcVoiceLine(on.copy(listening = false, loading = true)))
        assertEquals("Ouvindo: PC, abre a live", pcVoiceLine(on.copy(speaking = true, partial = "PC, abre a live")))
        assertEquals("Ouviu \"PC\". Fale o pedido.", pcVoiceLine(on.copy(waiting = true)))
        assertEquals("Ouviu: \"PC, abre o Steam\"", pcVoiceLine(on.copy(heard = "PC, abre o Steam", request = true)))
        assertEquals("Ouviu: \"abre o Steam\" (sem \"PC\" no começo, não é pedido)", pcVoiceLine(on.copy(heard = "abre o Steam")))
        assertEquals("o microfone parou", pcVoiceLine(on.copy(error = "o microfone parou")))
        assertEquals("Ouvindo. Diga \"PC\" e o pedido.", pcVoiceLine(on))
        val named = on.copy(name = "Computador")
        assertEquals("Ouvindo. Diga \"Computador\" e o pedido.", pcVoiceLine(named))
        assertEquals("Ouviu \"Computador\". Fale o pedido.", pcVoiceLine(named.copy(waiting = true)))
        assertEquals("Ouviu: \"abre o Steam\" (sem \"Computador\" no começo, não é pedido)", pcVoiceLine(named.copy(heard = "abre o Steam")))
        assertTrue(pcVoiceLine(named.copy(on = false)).contains("\"Computador, abre o YouTube\""))
    }

    @Test
    fun spokenRequestsSayItInTheLine() {
        val sent = now.toInstant().toEpochMilli() - 60_000
        val phone = Request("1", "abre o steam", "phone", sent, "open", "Abrindo Steam", voice = true)
        assertTrue(requestMeta(phone, now).startsWith("Celular, falado · "))
        assertTrue(requestMeta(phone.copy(source = "pc"), now).startsWith("No PC, falado · "))
        assertEquals("Abrindo Steam", requestReply(phone.copy(voice = false)))
        assertFalse(requestMeta(phone.copy(voice = false), now).contains("falado"))
    }

    @Test
    fun speechErrorsSayWhatToDo() {
        assertTrue(speechError(SpeechRecognizer.ERROR_NO_MATCH).startsWith("Não ouvi nada"))
        assertEquals(MIC_PERMISSION_MESSAGE, speechError(SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS))
        assertTrue(speechError(SpeechRecognizer.ERROR_NETWORK).contains("internet"))
        assertTrue(speechError(99).contains("99"))
    }
}
