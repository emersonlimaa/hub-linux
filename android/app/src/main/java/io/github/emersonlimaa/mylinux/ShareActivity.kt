package io.github.emersonlimaa.mylinux

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.core.content.IntentCompat
import androidx.lifecycle.lifecycleScope
import io.github.emersonlimaa.mylinux.data.Copied
import io.github.emersonlimaa.mylinux.data.PhoneClipboard
import io.github.emersonlimaa.mylinux.data.SavedPc
import io.github.emersonlimaa.mylinux.data.Store
import io.github.emersonlimaa.mylinux.net.ApiException
import io.github.emersonlimaa.mylinux.net.Locator
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.net.TransferSent
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class ShareActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val saved = Store(this).load()
        if (saved == null) {
            done("Pareie o MyLinux com o PC primeiro")
            return
        }
        val clipboard = PhoneClipboard(this)
        lifecycleScope.launch {
            val copied = withContext(Dispatchers.IO) { shared(intent, clipboard) }
            done(if (copied == null) "Só texto e imagem vão para o PC" else deliver(copied, saved))
        }
    }

    private suspend fun deliver(copied: Copied, saved: SavedPc): String = try {
        sentMessage(copied, sendFindingPc(copied, saved))
    } catch (e: ApiException) {
        if (e.status == 404) TRANSFER_UNAVAILABLE else e.message ?: "O PC recusou"
    } catch (e: Exception) {
        NO_CONTACT
    }

    private suspend fun sendFindingPc(copied: Copied, saved: SavedPc): TransferSent = try {
        send(copied, saved)
    } catch (e: ApiException) {
        throw e
    } catch (e: Exception) {
        val found = Locator.rediscover(this, Store(this)) ?: throw e
        send(copied, found)
    }

    private suspend fun send(copied: Copied, pc: SavedPc): TransferSent {
        val client = MyLinuxClient(pc.host, pc.port, pc.fingerprint).withToken(pc.token, pc.fingerprint)
        return when (copied) {
            is Copied.Text -> client.sendText(copied.text)
            is Copied.Image -> client.sendImage(copied.bytes, copied.mime)
        }
    }

    private fun done(message: String) {
        Toast.makeText(applicationContext, message, Toast.LENGTH_LONG).show()
        finish()
    }

    companion object {
        fun shared(intent: Intent, clipboard: PhoneClipboard): Copied? {
            if (intent.action != Intent.ACTION_SEND) return null
            val type = intent.type ?: return null
            if (type.startsWith("image/")) {
                val uri = IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java) ?: return null
                return clipboard.imageFrom(uri)
            }
            val text = intent.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString()?.takeIf { it.isNotBlank() } ?: return null
            return Copied.Text(text)
        }
    }
}
