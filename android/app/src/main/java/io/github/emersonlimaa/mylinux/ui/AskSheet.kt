package io.github.emersonlimaa.mylinux.ui

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Send
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.Mic
import androidx.compose.material.icons.outlined.MicOff
import androidx.compose.material.icons.outlined.PhoneAndroid
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalInspectionMode
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import io.github.emersonlimaa.mylinux.net.PcVoice
import io.github.emersonlimaa.mylinux.net.Request
import java.time.ZonedDateTime

internal object RequestState {
    const val THINKING = "thinking"
    const val OPEN = "open"
    const val ERROR = "error"
}

private const val RECENT_REQUESTS = 3
private val BUBBLE_WIDTH = 290.dp

internal val Request.fromPhone: Boolean
    get() = source == FROM_PHONE

internal val Request.isThinking: Boolean
    get() = state == RequestState.THINKING

internal fun requestMeta(request: Request, now: ZonedDateTime = ZonedDateTime.now()): String {
    val who = when {
        request.fromPhone -> if (request.voice) "Celular, falado" else "Celular"
        request.voice -> "No PC, falado"
        else -> "No PC"
    }
    return "$who · ${transferWhen(request.created, now)}"
}

internal fun requestReply(request: Request): String = when {
    request.isThinking -> if (request.agent) "Pensando no que abrir…" else "Abrindo…"
    else -> request.reply.ifBlank {
        request.opened.joinToString(", ").ifBlank { if (request.state == RequestState.OPEN) "Aberto no PC." else "Não abriu." }
    }
}

internal fun pcVoiceLine(voice: PcVoice): String = when {
    !voice.prepared && !voice.on -> "Falta preparar a voz no PC: em Pedir ao PC, toque em Preparar."
    !voice.on -> "Desligado. Ligado, o PC ouve: diga \"${voice.name}, abre o YouTube\" perto dele."
    voice.error.isNotBlank() -> voice.error
    voice.loading -> "Carregando o Whisper no PC…"
    voice.speaking -> "Ouvindo: " + voice.partial.ifBlank { "…" }
    voice.waiting -> "Ouviu \"${voice.name}\". Fale o pedido."
    voice.listening && voice.heard.isNotBlank() ->
        "Ouviu: \"${voice.heard}\"" + if (voice.request) "" else " (sem \"${voice.name}\" no começo, não é pedido)"
    voice.listening -> "Ouvindo. Diga \"${voice.name}\" e o pedido."
    else -> "Começando a escuta…"
}

@Stable
internal class PhoneVoice(private val speech: Speech, noteState: MutableState<String>, private val onHeard: (String) -> Unit) {
    var note by noteState
        private set
    internal var hasPermission: () -> Boolean = { false }
    internal var requestPermission: () -> Unit = {}

    val listening: Boolean
        get() = speech.listening

    val partial: String
        get() = speech.partial

    fun toggle() {
        when {
            listening -> speech.stop()
            hasPermission() -> listen()
            else -> requestPermission()
        }
    }

    fun onPermission(granted: Boolean) {
        if (granted) listen() else note = MIC_PERMISSION_MESSAGE
    }

    private fun listen() {
        note = ""
        if (speech.available()) speech.start(onFinal = onHeard, onError = { note = it }) else note = NO_SPEECH_MESSAGE
    }
}

@Composable
internal fun rememberPhoneVoice(onHeard: (String) -> Unit): PhoneVoice {
    val context = LocalContext.current
    val preview = LocalInspectionMode.current
    val heard by rememberUpdatedState(onHeard)
    val speech = remember { Speech(context.applicationContext) }
    DisposableEffect(speech) { onDispose { speech.destroy() } }
    val note = rememberSaveable { mutableStateOf("") }
    val voice = remember(speech) { PhoneVoice(speech, note) { heard(it) } }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { voice.onPermission(it) }
    voice.hasPermission = {
        preview || ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
    }
    voice.requestPermission = { permission.launch(Manifest.permission.RECORD_AUDIO) }
    return voice
}

@Composable
fun AskSheet(data: Data, actions: HomeActions, listenOnOpen: Boolean, close: () -> Unit) {
    val state = data.state
    val requests = state?.requests.orEmpty()
    var text by rememberSaveable { mutableStateOf("") }
    val voice = rememberPhoneVoice { said ->
        text = said
        actions.ask(said, true) { text = "" }
    }
    val preview = LocalInspectionMode.current
    val sending = data.askingPc
    val send = { if (text.isNotBlank() && !sending) actions.ask(text, false) { text = "" } }
    LaunchedEffect(Unit) { if (listenOnOpen && !preview) voice.toggle() }

    BaseSheet("Pedir", close, footer = {
        AskField(
            text = if (voice.listening) voice.partial else text,
            onText = { if (!voice.listening) text = it },
            listening = voice.listening,
            sending = sending,
            onMicrophone = voice::toggle,
            onSend = send,
        )
    }) {
        if (requests.isEmpty()) SupportingText("Um site, uma live, um app: o PC entende o pedido e abre lá, numa janela na frente.")
        requests.take(RECENT_REQUESTS).reversed().forEach { request -> Conversation(request) }
        when {
            voice.listening -> SupportingText("Ouvindo. O pedido vai sozinho quando você parar de falar.")
            voice.note.isNotBlank() -> SupportingText(voice.note)
        }
        state?.voice?.let { PcMicrophone(it, actions.pcVoice) }
    }
}

@Composable
private fun Conversation(request: Request) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Column(Modifier.align(Alignment.End), horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(4.dp)) {
            AskedBubble(request)
            RequestMeta(request)
        }
        ReplyBubble(request)
    }
}

@Composable
private fun AskedBubble(request: Request) {
    val c = colors
    Text(
        request.text,
        style = MaterialTheme.typography.bodyLarge,
        color = c.accentInk,
        modifier = Modifier
            .widthIn(max = BUBBLE_WIDTH)
            .clip(RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp, bottomStart = 16.dp, bottomEnd = 6.dp))
            .background(c.accent)
            .padding(horizontal = 14.dp, vertical = 10.dp),
    )
}

@Composable
private fun RequestMeta(request: Request) {
    val c = colors
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
        Icon(
            if (request.fromPhone) Icons.Outlined.PhoneAndroid else Icons.Outlined.Computer,
            contentDescription = null,
            tint = c.ink3,
            modifier = Modifier.size(13.dp),
        )
        Text(requestMeta(request), style = MaterialTheme.typography.labelSmall.copy(fontWeight = FontWeight.Normal), color = c.ink3)
    }
}

@Composable
private fun ReplyBubble(request: Request) {
    val c = colors
    Box(
        Modifier
            .widthIn(max = BUBBLE_WIDTH)
            .clip(RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp, bottomStart = 6.dp, bottomEnd = 16.dp))
            .background(c.surface2)
            .padding(horizontal = 14.dp, vertical = 10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (request.isThinking) Spinner()
            Text(
                requestReply(request),
                style = MaterialTheme.typography.bodyLarge,
                color = if (request.state == RequestState.ERROR) c.danger else c.ink,
            )
        }
    }
}

@Composable
private fun PcMicrophone(voice: PcVoice, onSwitch: (Boolean) -> Unit) {
    Block(Modifier.fillMaxWidth(), inset = 12.dp) {
        ListRow(
            "Microfone do PC",
            sub = pcVoiceLine(voice),
            icon = if (voice.on) Icons.Outlined.Mic else Icons.Outlined.MicOff,
            trailing = { ToggleSwitch(voice.on, onSwitch, "Microfone do PC", enabled = voice.prepared || voice.on) },
        )
    }
}

@Composable
private fun RowScope.AskField(
    text: String,
    onText: (String) -> Unit,
    listening: Boolean,
    sending: Boolean,
    onMicrophone: () -> Unit,
    onSend: () -> Unit,
) {
    val c = colors
    val shape = RoundedCornerShape(16.dp)
    Row(
        Modifier
            .weight(1f)
            .clip(shape)
            .background(c.surface2)
            .border(1.dp, c.border, shape)
            .padding(start = 14.dp, top = 6.dp, end = 6.dp, bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Box(Modifier.weight(1f).heightIn(min = 40.dp), contentAlignment = Alignment.CenterStart) {
            if (text.isEmpty()) {
                Text(if (listening) "Pode falar…" else "Peça ao PC…", style = MaterialTheme.typography.bodyLarge, color = c.ink3, maxLines = 1)
            }
            BasicTextField(
                value = text,
                onValueChange = onText,
                readOnly = listening,
                textStyle = MaterialTheme.typography.bodyLarge.copy(color = c.ink),
                cursorBrush = SolidColor(c.accent),
                maxLines = 3,
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Send),
                keyboardActions = KeyboardActions(onSend = { onSend() }),
                modifier = Modifier.fillMaxWidth(),
            )
        }
        ActionIconButton(
            if (listening) Icons.Rounded.Stop else Icons.Outlined.Mic,
            if (listening) "Parar e pedir" else "Falar o pedido",
            onMicrophone,
            background = if (listening) c.accentSoft else Color.Transparent,
            ink = if (listening) c.accent else c.ink2,
        )
        if (sending) {
            Box(Modifier.size(40.dp), contentAlignment = Alignment.Center) { Spinner(18.dp) }
        } else {
            ActionIconButton(Icons.AutoMirrored.Rounded.Send, "Pedir", onSend, background = c.accent, ink = c.accentInk, enabled = text.isNotBlank() && !listening)
        }
    }
}
