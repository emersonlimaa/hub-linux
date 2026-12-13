package io.github.emersonlimaa.mylinux.ui

import android.graphics.BitmapFactory
import android.util.LruCache
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

fun interface ImageSource {
    suspend fun load(key: String): ByteArray?
}

val LocalImages = compositionLocalOf { ImageSource { null } }

private val cache = LruCache<String, ImageBitmap>(80)

@Composable
fun RemoteImage(key: String, modifier: Modifier = Modifier, scale: ContentScale = ContentScale.Crop, placeholder: Boolean = true) {
    val source = LocalImages.current
    var image by remember(key) { mutableStateOf(cache.get(key)) }
    LaunchedEffect(key) {
        if (image != null || key.isEmpty()) return@LaunchedEffect
        val bytes = runCatching { source.load(key) }.getOrNull() ?: return@LaunchedEffect
        val decoded = withContext(Dispatchers.Default) {
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
        } ?: return@LaunchedEffect
        cache.put(key, decoded)
        image = decoded
    }
    Box(if (placeholder) modifier.background(MaterialTheme.colorScheme.surfaceContainerHighest) else modifier) {
        image?.let { Image(it, contentDescription = null, contentScale = scale, modifier = Modifier.matchParentSize()) }
    }
}
