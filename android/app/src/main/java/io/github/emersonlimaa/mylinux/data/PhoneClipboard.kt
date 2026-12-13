package io.github.emersonlimaa.mylinux.data

import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.core.content.FileProvider
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.InputStream
import java.security.MessageDigest

sealed interface Copied {
    data class Text(val text: String) : Copied
    class Image(val bytes: ByteArray, val mime: String) : Copied
}

class PhoneClipboard(private val context: Context) {
    private val clipboard = context.getSystemService(ClipboardManager::class.java)
    private val prefs = context.getSharedPreferences("transfer", Context.MODE_PRIVATE)

    var autoSend: Boolean
        get() = prefs.getBoolean(AUTO, true)
        set(value) = prefs.edit().putBoolean(AUTO, value).apply()

    fun pending(force: Boolean = false): Copied? {
        val description = clipboard?.primaryClipDescription ?: return null
        val stamp = description.timestamp
        if (!force && stamp == prefs.getLong(STAMP, Long.MIN_VALUE)) return null
        prefs.edit().putLong(STAMP, stamp).apply()
        if (isSensitive(description)) return null
        val clip = clipboard.primaryClip ?: return null
        if (clip.itemCount == 0) return null
        val copied = read(clip.getItemAt(0), description) ?: return null
        if (!force && fingerprint(copied) == prefs.getString(HASH, null)) return null
        return copied
    }

    fun markSent(copied: Copied) {
        prefs.edit().putString(HASH, fingerprint(copied)).apply()
    }

    fun putText(text: String) {
        clipboard?.setPrimaryClip(ClipData.newPlainText("Do PC", text))
        remember(Copied.Text(text))
    }

    fun putImage(file: File, mime: String) {
        clipboard?.setPrimaryClip(ClipData.newUri(context.contentResolver, "Imagem do PC", uriFor(file)))
        remember(Copied.Image(file.readBytes(), mime))
    }

    fun uriFor(file: File): Uri = FileProvider.getUriForFile(context, fileAuthority(context), file)

    fun imageFile(id: String, mime: String): File {
        val folder = File(context.cacheDir, CACHE_FOLDER).apply { mkdirs() }
        folder.listFiles()?.forEach { it.delete() }
        return File(folder, "$id.${extensionOf(mime)}")
    }

    private fun extensionOf(mime: String) = when (mime) {
        "image/jpeg" -> "jpg"
        "image/webp" -> "webp"
        else -> "png"
    }

    private fun remember(copied: Copied) {
        val stamp = clipboard?.primaryClipDescription?.timestamp ?: Long.MIN_VALUE
        prefs.edit().putString(HASH, fingerprint(copied)).putLong(STAMP, stamp).apply()
    }

    private fun read(item: ClipData.Item, description: ClipDescription): Copied? {
        val types = (0 until description.mimeTypeCount).map { description.getMimeType(it) }
        val uri = item.uri
        if (item.text == null && uri != null && types.any { it.startsWith("image/") }) return imageFrom(uri)
        val text = item.coerceToText(context)?.toString()?.takeIf { it.isNotBlank() } ?: return null
        return if (text.toByteArray().size <= MAX_TEXT) Copied.Text(text) else null
    }

    fun imageFrom(uri: Uri): Copied.Image? = runCatching {
        val mime = context.contentResolver.getType(uri) ?: "image/png"
        val bytes = context.contentResolver.openInputStream(uri)?.use(::readLimited) ?: return@runCatching null
        if (mime in SENT_AS_IS) Copied.Image(bytes, mime) else asJpeg(bytes)
    }.getOrNull()

    private fun readLimited(input: InputStream): ByteArray? {
        val out = ByteArrayOutputStream()
        val buffer = ByteArray(BUFFER_SIZE)
        while (true) {
            val read = input.read(buffer)
            if (read < 0) break
            out.write(buffer, 0, read)
            if (out.size() > MAX_IMAGE) return null
        }
        return out.toByteArray()
    }

    private fun asJpeg(bytes: ByteArray): Copied.Image? {
        val bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size) ?: return null
        val out = ByteArrayOutputStream()
        bitmap.compress(Bitmap.CompressFormat.JPEG, JPEG_QUALITY, out)
        return Copied.Image(out.toByteArray(), "image/jpeg")
    }

    companion object {
        const val MAX_TEXT = 256 * 1024
        const val MAX_IMAGE = 20 * 1024 * 1024
        const val JPEG_QUALITY = 92
        private const val BUFFER_SIZE = 64 * 1024
        private const val CACHE_FOLDER = "transfer"
        private const val AUTO = "auto"
        private const val STAMP = "stamp"
        private const val HASH = "hash"
        private val SENT_AS_IS = setOf("image/png", "image/jpeg", "image/webp")

        fun fileAuthority(context: Context) = "${context.packageName}.files"

        fun isSensitive(description: ClipDescription): Boolean =
            description.extras?.getBoolean("android.content.extra.IS_SENSITIVE", false) == true

        fun fingerprint(copied: Copied): String {
            val bytes = when (copied) {
                is Copied.Text -> "t:".toByteArray() + copied.text.toByteArray()
                is Copied.Image -> "i:".toByteArray() + copied.bytes
            }
            return MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        }
    }
}
