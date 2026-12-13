package io.github.emersonlimaa.mylinux.desk

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.provider.Settings
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.SkipNext
import androidx.compose.material.icons.rounded.SkipPrevious
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import io.github.emersonlimaa.mylinux.ui.MyLinuxTheme
import kotlinx.coroutines.delay
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.random.Random

private val Background = Color(0xFF000000)
private val Clock = Color(0xFFB4B4B4)
private val Faint = Color(0xFF6A6A6A)
private val Border = Color(0xFF2A2A2A)
private val CoverBackground = Color(0xFF111111)
private val ChosenBorder = Color(0xFF5A5A5A)
private val HintColor = Color(0xFF3C3C3C)
private val BRIGHTNESS_LEVELS = floatArrayOf(0.03f, 0.12f, 0.35f)
private const val DRIFT_EVERY_MS = 60_000L
private const val DRIFT_MS = 4_000
private const val HINT_MS = 6_000L

class DeskActivity : ComponentActivity() {
    private val model: DeskModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        keepScreenOnFullscreen()
        val prefs = getSharedPreferences("desk", Context.MODE_PRIVATE)
        var level = prefs.getInt(BRIGHTNESS, 1).coerceIn(0, BRIGHTNESS_LEVELS.lastIndex)
        applyBrightness(level)
        setContent {
            MyLinuxTheme(dark = true) {
                DeskScreen(
                    model,
                    onBrightness = {
                        level = (level + 1) % BRIGHTNESS_LEVELS.size
                        prefs.edit().putInt(BRIGHTNESS, level).apply()
                        applyBrightness(level)
                    },
                    onGrant = { startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) },
                )
            }
        }
    }

    private fun keepScreenOnFullscreen() {
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setShowWhenLocked(true)
        setTurnScreenOn(true)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowInsetsControllerCompat(window, window.decorView).apply {
            hide(WindowInsetsCompat.Type.systemBars())
            systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        }
    }

    private fun applyBrightness(level: Int) {
        window.attributes = window.attributes.apply { screenBrightness = BRIGHTNESS_LEVELS[level] }
    }

    private companion object {
        const val BRIGHTNESS = "brightness"
    }
}

@Composable
private fun DeskScreen(model: DeskModel, onBrightness: () -> Unit, onGrant: () -> Unit) {
    val now by model.now.collectAsStateWithLifecycle()
    var target by remember { mutableStateOf(0 to 0) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(DRIFT_EVERY_MS)
            target = Random.nextInt(-16, 17) to Random.nextInt(-28, 29)
        }
    }
    val dx by animateDpAsState(target.first.dp, tween(DRIFT_MS), label = "dx")
    val dy by animateDpAsState(target.second.dp, tween(DRIFT_MS), label = "dy")
    var hint by remember { mutableFloatStateOf(1f) }
    LaunchedEffect(Unit) { delay(HINT_MS); hint = 0f }

    BoxWithConstraints(Modifier.fillMaxSize().background(Background)) {
        val landscape = maxWidth > maxHeight
        val content = Modifier.align(Alignment.Center).offset(dx, dy).padding(24.dp)
        if (landscape) {
            Row(content, verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(48.dp)) {
                ClockFace(now, onBrightness)
                MediaPanel(model, onGrant, Modifier.widthIn(max = 420.dp))
            }
        } else {
            Column(content, horizontalAlignment = Alignment.CenterHorizontally) {
                ClockFace(now, onBrightness)
                Spacer(Modifier.height(56.dp))
                MediaPanel(model, onGrant, Modifier.widthIn(max = 420.dp).fillMaxWidth())
            }
        }
        if (hint > 0f) {
            Text(
                "toque no relógio para mudar o brilho · voltar sai",
                color = HintColor,
                fontSize = 12.sp,
                modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = 18.dp),
            )
        }
    }
}

@Composable
private fun ClockFace(now: Long, onBrightness: () -> Unit) {
    val time = Instant.ofEpochMilli(now).atZone(ZoneId.systemDefault())
    val clock = remember(now / 60_000) { time.format(DateTimeFormatter.ofPattern("HH:mm")) }
    val date = remember(now / 3_600_000) {
        time.format(DateTimeFormatter.ofPattern("EEEE, d 'de' MMMM", Locale.forLanguageTag("pt-BR")))
    }
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = Modifier.clickable(
            interactionSource = remember { MutableInteractionSource() },
            indication = null,
            onClick = onBrightness,
        ),
    ) {
        Text(clock, color = Clock, fontSize = 104.sp, fontWeight = FontWeight.Light, letterSpacing = (-2).sp)
        Text(date, color = Faint, fontSize = 18.sp)
    }
}

private data class NowPlaying(val title: String, val subtitle: String, val playing: Boolean, val cover: ImageBitmap?)

@Composable
private fun MediaPanel(model: DeskModel, onGrant: () -> Unit, modifier: Modifier) {
    val source by model.source.collectAsStateWithLifecycle()
    val pc by model.pc.collectAsStateWithLifecycle()
    val pcCover by model.pcCover.collectAsStateWithLifecycle()
    val pcOnline by model.pcOnline.collectAsStateWithLifecycle()
    val phone by model.phone.collectAsStateWithLifecycle()
    val granted by model.phoneGranted.collectAsStateWithLifecycle()
    val paired by model.paired.collectAsStateWithLifecycle()

    Column(modifier.border(1.dp, Border, RoundedCornerShape(20.dp)).padding(18.dp)) {
        if (paired) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                SourceChoice("PC", source == Source.PC) { model.choose(Source.PC) }
                SourceChoice("Celular", source == Source.PHONE) { model.choose(Source.PHONE) }
            }
            Spacer(Modifier.height(16.dp))
        }
        val pcMusic = pc
        val phoneMusic = phone
        val playing = when {
            source == Source.PC && pcMusic != null -> NowPlaying(
                pcMusic.title,
                listOf(pcMusic.artist, pcMusic.player).filter { it.isNotBlank() }.joinToString(" · "),
                pcMusic.playing,
                pcCover,
            )
            source == Source.PHONE && phoneMusic != null -> NowPlaying(
                phoneMusic.title,
                listOf(phoneMusic.artist, phoneMusic.app).filter { it.isNotBlank() }.joinToString(" · "),
                phoneMusic.playing,
                remember(phoneMusic.key) { phoneMusic.cover?.asImageBitmap() },
            )
            else -> null
        }
        if (playing == null) {
            NothingPlaying(source, granted, pcOnline, onGrant)
        } else {
            PlayingControls(playing, model)
        }
    }
}

@Composable
private fun NothingPlaying(source: Source, granted: Boolean, pcOnline: Boolean, onGrant: () -> Unit) {
    if (source == Source.PHONE && !granted) {
        Text("Para controlar o que toca no celular, o Android pede o acesso às notificações do MyLinux.", color = Faint, fontSize = 14.sp)
        Spacer(Modifier.height(12.dp))
        OutlinedButton(onClick = onGrant, border = BorderStroke(1.dp, Border)) { Text("Permitir", color = Clock) }
        return
    }
    val message = when {
        source == Source.PC && !pcOnline -> "O PC não respondeu agora. Toque em Celular para a música daqui."
        source == Source.PC -> "Nada tocando no PC."
        else -> "Nada tocando no celular. Abra um app de música pelo espelho, no PC."
    }
    Text(message, color = Faint, fontSize = 14.sp)
}

@Composable
private fun PlayingControls(playing: NowPlaying, model: DeskModel) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(
            Modifier.size(64.dp).clip(RoundedCornerShape(12.dp)).background(CoverBackground),
            contentAlignment = Alignment.Center,
        ) {
            if (playing.cover != null) {
                Image(playing.cover, null, Modifier.size(64.dp), contentScale = ContentScale.Crop)
            } else {
                Icon(Icons.Rounded.MusicNote, null, tint = Faint)
            }
        }
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(playing.title, color = Clock, fontSize = 18.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(playing.subtitle, color = Faint, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
    Spacer(Modifier.height(14.dp))
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.CenterVertically) {
        IconButton(onClick = model::previous) { Icon(Icons.Rounded.SkipPrevious, "Anterior", tint = Clock) }
        IconButton(onClick = model::playPause, modifier = Modifier.size(60.dp).border(1.dp, Border, CircleShape)) {
            Icon(
                if (playing.playing) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
                if (playing.playing) "Pausar" else "Tocar",
                tint = Clock,
                modifier = Modifier.size(30.dp),
            )
        }
        IconButton(onClick = model::next) { Icon(Icons.Rounded.SkipNext, "Próxima", tint = Clock) }
    }
}

@Composable
private fun SourceChoice(text: String, active: Boolean, onClick: () -> Unit) {
    Text(
        text,
        color = if (active) Clock else Faint,
        fontSize = 13.sp,
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .border(1.dp, if (active) ChosenBorder else Border, RoundedCornerShape(999.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 6.dp),
    )
}
