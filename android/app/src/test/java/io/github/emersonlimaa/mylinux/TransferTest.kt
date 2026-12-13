package io.github.emersonlimaa.mylinux

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.os.PersistableBundle
import io.github.emersonlimaa.mylinux.data.Copied
import io.github.emersonlimaa.mylinux.data.PhoneClipboard
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.net.TransferItem
import io.github.emersonlimaa.mylinux.net.TransferList
import io.github.emersonlimaa.mylinux.net.TransferSent
import io.github.emersonlimaa.mylinux.ui.transferHeadline
import io.github.emersonlimaa.mylinux.ui.transferLine
import io.github.emersonlimaa.mylinux.ui.transferWhen
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import java.time.Instant
import java.time.ZoneId

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class TransferTest {
    private val now = Instant.parse("2026-11-08T17:40:00Z").atZone(ZoneId.of("America/Sao_Paulo"))
    private val context: Context = RuntimeEnvironment.getApplication()
    private val system = context.getSystemService(ClipboardManager::class.java)

    @Test
    fun readsTheListFromThePc() {
        val list = MyLinuxClient.JSON.decodeFromString<TransferList>(
            """{"version": "17-ab", "changed": true, "storing": false, "fresh": 1, "items": [
                 {"id": "a1b2c3d4e5f6", "type": "text", "source": "pc", "created": 1762623000000, "size": 12,
                  "text": "git status", "complete": true},
                 {"id": "0f0f0f0f0f0f", "type": "image", "source": "phone", "created": 1762536600000,
                  "size": 1258291, "mime": "image/png"}]}""",
        )
        assertFalse(list.storing)
        assertEquals(listOf("text", "image"), list.items.map { it.type })
        assertEquals(listOf(true, false), list.items.map { it.isText })
        val unchanged = MyLinuxClient.JSON.decodeFromString<TransferList>("""{"version": "17-ab", "changed": false}""")
        assertFalse(unchanged.changed)
        assertTrue(unchanged.items.isEmpty())
        val sent = MyLinuxClient.JSON.decodeFromString<TransferSent>("""{"id": "x", "on_pc": true, "message": "Na área de transferência do PC"}""")
        assertTrue(sent.onPc)
    }

    @Test
    fun textsOfTheScreen() {
        val today = now.withHour(14).withMinute(32).toInstant().toEpochMilli()
        val yesterday = now.minusDays(1).withHour(9).withMinute(5).toInstant().toEpochMilli()
        val older = now.minusDays(3).withHour(20).withMinute(0).toInstant().toEpochMilli()
        assertEquals("14:32", transferWhen(today, now))
        assertEquals("ontem 09:05", transferWhen(yesterday, now))
        assertEquals("05/11 20:00", transferWhen(older, now))
        val text = TransferItem("a", "text", "pc", today, 30, "  linha um\n\n  linha   dois ")
        assertEquals("PC · 14:32", transferLine(text, now))
        assertEquals("linha um linha dois", transferHeadline(text))
        val image = TransferItem("b", "image", "phone", yesterday, 1_258_291, mime = "image/png")
        assertEquals("Celular · ontem 09:05 · 1,3 MB", transferLine(image, now))
        assertEquals("Imagem", transferHeadline(image))
    }

    @Test
    fun sentMessageQuotesTheStartOrSaysWhy() {
        val ok = TransferSent("x", onPc = true)
        assertEquals("“um texto bem curto” foi para o PC: é só colar", sentMessage(Copied.Text(" um texto\nbem curto "), ok))
        assertEquals("A imagem foi para o PC: é só colar", sentMessage(Copied.Image(byteArrayOf(1), "image/png"), ok))
        val old = TransferSent("x", onPc = false, message = "Saia e entre na sessão do PC")
        assertEquals("Saia e entre na sessão do PC", sentMessage(Copied.Text("oi"), old))
    }

    @Test
    fun phoneCopiesGoOnceAndWhatCameFromThePcStays() {
        val clipboard = PhoneClipboard(context)
        system.setPrimaryClip(ClipData.newPlainText("nota", "copiado no celular"))
        val first = clipboard.pending()
        assertEquals(Copied.Text("copiado no celular"), first)
        clipboard.markSent(first!!)
        assertNull(clipboard.pending())
        assertEquals(Copied.Text("copiado no celular"), clipboard.pending(force = true))

        clipboard.putText("veio do PC")
        assertNull(clipboard.pending())
        assertEquals("veio do PC", system.primaryClip!!.getItemAt(0).text)
    }

    @Test
    fun passwordsNeverGo() {
        val clipboard = PhoneClipboard(context)
        val clip = ClipData.newPlainText("senha", "hunter2")
        clip.description.extras = PersistableBundle().apply { putBoolean("android.content.extra.IS_SENSITIVE", true) }
        system.setPrimaryClip(clip)
        assertNull(clipboard.pending())
        assertNull(clipboard.pending(force = true))
    }

    @Test
    fun sharedTextGoesAsItCame() {
        val clipboard = PhoneClipboard(context)
        val share = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, "Um link\nhttps://exemplo.com")
        assertEquals(Copied.Text("Um link\nhttps://exemplo.com"), ShareActivity.shared(share, clipboard))
        assertNull(ShareActivity.shared(Intent(Intent.ACTION_SEND).setType("text/plain"), clipboard))
        assertNull(ShareActivity.shared(Intent(Intent.ACTION_VIEW).setType("text/plain").putExtra(Intent.EXTRA_TEXT, "x"), clipboard))
    }

    @Test
    fun autoSendCanBeTurnedOff() {
        val clipboard = PhoneClipboard(context)
        assertTrue(clipboard.autoSend)
        clipboard.autoSend = false
        assertFalse(PhoneClipboard(context).autoSend)
    }
}
