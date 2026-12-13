package io.github.emersonlimaa.mylinux

import android.content.ContentResolver
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream

private const val MAX_SIDE = 4096
private const val JPEG_QUALITY = 92
private const val MAX_NAME = 40

suspend fun readPhotoAsJpeg(resolver: ContentResolver, uri: Uri): Pair<String, ByteArray>? = withContext(Dispatchers.IO) {
    runCatching {
        val out = ByteArrayOutputStream()
        decode(resolver, uri).compress(Bitmap.CompressFormat.JPEG, JPEG_QUALITY, out)
        val name = uri.lastPathSegment?.substringAfterLast('/')?.substringBeforeLast('.')?.take(MAX_NAME) ?: "foto"
        "$name.jpg" to out.toByteArray()
    }.getOrNull()
}

private fun decode(resolver: ContentResolver, uri: Uri): Bitmap =
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
        ImageDecoder.decodeBitmap(ImageDecoder.createSource(resolver, uri)) { decoder, info, _ ->
            val longest = maxOf(info.size.width, info.size.height)
            if (longest > MAX_SIDE) {
                val scale = MAX_SIDE.toFloat() / longest
                decoder.setTargetSize((info.size.width * scale).toInt(), (info.size.height * scale).toInt())
            }
            decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
        }
    } else {
        @Suppress("DEPRECATION")
        MediaStore.Images.Media.getBitmap(resolver, uri)
    }
