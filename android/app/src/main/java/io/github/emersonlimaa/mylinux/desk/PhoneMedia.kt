package io.github.emersonlimaa.mylinux.desk

import android.content.ComponentName
import android.content.Context
import android.graphics.Bitmap
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import androidx.core.app.NotificationManagerCompat

data class PhonePlayback(
    val title: String,
    val artist: String,
    val app: String,
    val playing: Boolean,
    val cover: Bitmap?,
    val key: String,
)

class PhoneMedia(private val context: Context) {
    private val sessions = context.getSystemService(MediaSessionManager::class.java)
    private val listener = ComponentName(context, MediaListener::class.java)

    fun granted(): Boolean = context.packageName in NotificationManagerCompat.getEnabledListenerPackages(context)

    private fun current(): MediaController? {
        if (!granted()) return null
        val controllers = runCatching { sessions.getActiveSessions(listener) }.getOrNull().orEmpty()
        return controllers.firstOrNull { it.isPlaying() } ?: controllers.firstOrNull()
    }

    fun now(): PhonePlayback? {
        val controller = current() ?: return null
        val metadata = controller.metadata ?: return null
        val title = metadata.getString(MediaMetadata.METADATA_KEY_TITLE).orEmpty()
        if (title.isBlank()) return null
        val artist = metadata.getString(MediaMetadata.METADATA_KEY_ARTIST)
            ?: metadata.getString(MediaMetadata.METADATA_KEY_ALBUM_ARTIST).orEmpty()
        val cover = metadata.getBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART) ?: metadata.getBitmap(MediaMetadata.METADATA_KEY_ART)
        return PhonePlayback(title, artist, appName(controller.packageName), controller.isPlaying(), cover,
            "${controller.packageName}|$title|$artist")
    }

    private fun appName(packageName: String): String = runCatching {
        val pm = context.packageManager
        pm.getApplicationLabel(pm.getApplicationInfo(packageName, 0)).toString()
    }.getOrDefault(packageName)

    fun playPause() {
        val controller = current() ?: return
        if (controller.isPlaying()) controller.transportControls.pause() else controller.transportControls.play()
    }

    fun next() {
        current()?.transportControls?.skipToNext()
    }

    fun previous() {
        current()?.transportControls?.skipToPrevious()
    }

    private fun MediaController.isPlaying() = playbackState?.state == PlaybackState.STATE_PLAYING
}
