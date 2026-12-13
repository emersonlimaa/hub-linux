package io.github.emersonlimaa.mylinux.share

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.widget.Toast
import androidx.core.content.FileProvider
import io.github.emersonlimaa.mylinux.data.PhoneClipboard
import org.json.JSONObject
import java.io.File

class PostActivity : Activity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val alert = try {
            post(intent.getStringExtra("id").orEmpty())
        } catch (e: Exception) {
            "Não deu para abrir: ${e.message ?: e.javaClass.simpleName}"
        }
        Toast.makeText(this, alert, Toast.LENGTH_LONG).show()
        finish()
    }

    private fun post(id: String): String {
        require(ID.matches(id)) { "pedido sem id" }
        val folder = File(getExternalFilesDir(null), FOLDER)
        val request = JSONObject(File(folder, "$id.json").readText())
        val photos = photosOf(request, folder)
        val video = File(folder, "$id.mp4")
        if (photos.isEmpty()) require(video.isFile) { "o vídeo não chegou ao celular" }
        photos.forEach { require(it.isFile && it.parentFile == folder) { "uma foto do carrossel não chegou ao celular" } }
        val network = request.optString("network")
        val appName = APP_NAMES[network] ?: error("rede desconhecida: $network")
        val packageName = PACKAGES[network].orEmpty().firstOrNull(::isInstalled)
            ?: return "Instale o $appName neste celular e entre na conta"
        val caption = request.optString("caption")
        if (caption.isNotBlank()) {
            getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Legenda", caption))
        }
        val send = (if (photos.isNotEmpty()) sendPhotos(photos) else sendVideo(video)).apply {
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            setPackage(packageName)
            val component = request.optString("component")
            if (component.isNotEmpty() && COMPONENT.matches(component)) setClassName(packageName, component)
        }
        try {
            startActivity(send)
        } catch (_: ActivityNotFoundException) {
            return "O $appName deste celular não recebe vídeo compartilhado"
        }
        return doneMessage(caption, appName, request.optString("account").trim())
    }

    private fun photosOf(request: JSONObject, folder: File): List<File> {
        val names = request.optJSONArray("photos") ?: return emptyList()
        return (0 until names.length()).map { File(folder, names.getString(it)) }
    }

    private fun uriOf(file: File): Uri = FileProvider.getUriForFile(this, PhoneClipboard.fileAuthority(this), file)

    private fun sendPhotos(photos: List<File>): Intent {
        val uris = ArrayList(photos.map(::uriOf))
        return Intent(Intent.ACTION_SEND_MULTIPLE).apply {
            type = "image/*"
            putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris)
            clipData = ClipData.newRawUri("Slides", uris.first()).also { clip -> uris.drop(1).forEach { clip.addItem(ClipData.Item(it)) } }
        }
    }

    private fun sendVideo(video: File): Intent {
        val uri = uriOf(video)
        return Intent(Intent.ACTION_SEND).apply {
            type = "video/mp4"
            putExtra(Intent.EXTRA_STREAM, uri)
            clipData = ClipData.newRawUri("Vídeo", uri)
        }
    }

    private fun doneMessage(caption: String, appName: String, account: String) = buildString {
        append(if (caption.isNotBlank()) "Legenda copiada: cole na descrição" else "Vídeo aberto no $appName")
        if (account.isNotEmpty()) append(". Confira se a conta ativa é $account")
    }

    private fun isInstalled(packageName: String): Boolean = try {
        packageManager.getPackageInfo(packageName, 0)
        true
    } catch (_: PackageManager.NameNotFoundException) {
        false
    }

    companion object {
        const val FOLDER = "share"
        private val ID = Regex("[a-z0-9-]{1,40}")
        private val COMPONENT = Regex("[A-Za-z0-9_.$]{3,200}")
        val PACKAGES = mapOf(
            "instagram" to listOf("com.instagram.android"),
            "tiktok" to listOf("com.zhiliaoapp.musically", "com.ss.android.ugc.trill"),
        )
        private val APP_NAMES = mapOf("instagram" to "Instagram", "tiktok" to "TikTok")
    }
}
