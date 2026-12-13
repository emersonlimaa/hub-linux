package io.github.emersonlimaa.mylinux.ui

import android.content.Context
import android.content.Intent
import android.provider.Settings
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AccessTime
import androidx.compose.material.icons.outlined.ContentPaste
import androidx.compose.material.icons.outlined.Fingerprint
import androidx.compose.material.icons.outlined.IosShare
import androidx.compose.material.icons.outlined.LinkOff
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material.icons.outlined.Palette
import androidx.compose.material.icons.outlined.PanTool
import androidx.compose.material.icons.outlined.PhoneAndroid
import androidx.compose.material.icons.outlined.Router
import androidx.compose.material.icons.outlined.SpaceDashboard
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import io.github.emersonlimaa.mylinux.Link
import io.github.emersonlimaa.mylinux.data.Accent
import io.github.emersonlimaa.mylinux.data.SavedPc
import io.github.emersonlimaa.mylinux.data.Theme
import io.github.emersonlimaa.mylinux.net.Cable
import io.github.emersonlimaa.mylinux.net.Pairing

internal fun linkState(link: Link): Pair<String, StatusTone> = when (link) {
    Link.Online -> "Conectado" to StatusTone.Good
    Link.Connecting -> "Conectando" to StatusTone.Neutral
    Link.Searching -> "Procurando" to StatusTone.Warning
    is Link.Offline -> "Sem contato" to StatusTone.Danger
}

private fun openAccessibilitySettings(context: Context) {
    runCatching { context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
}

@Composable
fun AccessArea(section: AreaSection?, data: Data, actions: Actions, open: (Sheet) -> Unit) {
    if (section == AreaSection.AccessDevices) AccessDevices(data, open) else AccessMethods(data, actions)
}

@Composable
private fun AccessMethods(data: Data, actions: Actions) {
    val context = LocalContext.current
    ScrollingArea {
        Block(Modifier.fillMaxWidth()) {
            BlockHeader("Pelo celular", Icons.Outlined.PhoneAndroid)
            Column {
                ListRow(
                    "Avisos do Claude",
                    sub = "Quando uma sessão espera você",
                    icon = Icons.Outlined.Notifications,
                    trailing = { ToggleSwitch(data.phoneAlerts, actions.claude.setAlerts, "Avisos do Claude") },
                )
                ListRow("Mandar ao PC", sub = "Pelo Compartilhar de qualquer app", icon = Icons.Outlined.IosShare, first = false)
                ListRow(
                    "Mandar sozinho o que eu copiar",
                    sub = "Ao abrir o MyLinux",
                    icon = Icons.Outlined.ContentPaste,
                    first = false,
                    trailing = { ToggleSwitch(data.autoSend, actions.home.transfer.setAuto, "Mandar sozinho o que eu copiar") },
                )
                ListRow(
                    "Mesa",
                    sub = "Relógio e música com a tela acesa",
                    icon = Icons.Outlined.AccessTime,
                    first = false,
                    trailing = { ActionButton("Abrir", actions.desk, small = true) },
                )
                ListRow(
                    "Mãos do MyLinux",
                    sub = "O PC toca e digita no celular pelo cabo",
                    icon = Icons.Outlined.PanTool,
                    first = false,
                    trailing = { ActionButton("Ligar", { openAccessibilitySettings(context) }, small = true) },
                )
            }
        }
    }
}

@Composable
private fun AccessDevices(data: Data, open: (Sheet) -> Unit) {
    val pc = data.pc
    ScrollingArea {
        Block(Modifier.fillMaxWidth()) {
            BlockHeader("Este celular com o PC", Icons.Outlined.Router)
            if (pc == null) Empty("Nenhum PC pareado.") else PairedPc(pc, data)
        }
        if (pc != null) {
            Row(Modifier.fillMaxWidth()) {
                ActionButton("Desparear este PC", { open(Sheet.Unpair) }, type = ButtonType.Danger, icon = Icons.Outlined.LinkOff)
            }
        }
        SupportingText("Para parear outro celular, abra o MyLinux nele: o PC aparece sozinho na rede de casa.")
    }
}

@Composable
private fun PairedPc(pc: SavedPc, data: Data) {
    val (label, tone) = linkState(data.link)
    Column {
        ListRow(
            data.state?.pc?.name ?: pc.name,
            sub = data.state?.pc?.version?.let { "MyLinux $it" },
            icon = Icons.Outlined.SpaceDashboard,
            trailing = { StatusTag(label, tone) },
        )
        ListRow("Endereço", data = if (Cable.active) "pelo cabo" else "${pc.host}:${pc.port}", first = false)
        ListRow("Impressão digital", data = Pairing.shortFingerprint(pc.fingerprint), first = false)
    }
}

@Composable
fun UnpairSheet(data: Data, actions: Actions, close: () -> Unit) {
    BaseSheet(
        "Desparear o ${data.pcName}?",
        close,
        footer = {
            ActionButton("Agora não", close, Modifier.weight(1f))
            ActionButton("Desparear", { close(); actions.forget() }, Modifier.weight(1f), type = ButtonType.Danger)
        },
    ) {
        Text(
            "O celular esquece este PC. Para usar de novo, pareie com o código que aparece na tela do PC.",
            style = MaterialTheme.typography.bodyLarge,
            color = colors.ink2,
        )
    }
}

@Composable
fun SettingsArea(data: Data, actions: Actions) {
    ScrollingArea {
        Block(Modifier.fillMaxWidth()) {
            BlockHeader("Aparência", Icons.Outlined.Palette)
            Column {
                ListRow("Tema", trailing = { SegmentedControl(Theme.entries.map { it to it.label }, data.theme, actions.theme) })
                ListRow("Cor de destaque", first = false, trailing = { AccentPicker(data.accent, data.theme, actions.accent) })
            }
        }
        Block(Modifier.fillMaxWidth()) {
            BlockHeader("Início", Icons.Outlined.SpaceDashboard)
            ListRow(
                "Tamanho dos cartões",
                sub = if (data.sizes.changed) "Do seu jeito" else "O padrão",
                trailing = {
                    ActionButton("Voltar ao padrão", actions.resetSizes, type = ButtonType.Text, small = true, enabled = data.sizes.changed)
                },
            )
        }
        Block(Modifier.fillMaxWidth()) {
            BlockHeader("Sobre", Icons.Outlined.Fingerprint)
            Column {
                ListRow("MyLinux", data = data.version.ifBlank { null })
                data.state?.pc?.let { ListRow("MyLinux do PC", data = "${it.name} · ${it.version}", first = false) }
            }
        }
    }
}

@Composable
private fun AccentPicker(current: Accent, theme: Theme, onPick: (Accent) -> Unit) {
    val c = colors
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Accent.entries.forEach { accent ->
            val color = accentColor(accent, theme)
            val chosen = accent == current
            Box(
                Modifier
                    .size(36.dp)
                    .let { if (chosen) it.border(2.dp, color, CircleShape) else it }
                    .padding(if (chosen) 5.dp else 4.dp)
                    .clip(CircleShape)
                    .background(color)
                    .border(1.dp, c.border2, CircleShape)
                    .clickable(role = Role.RadioButton) { onPick(accent) }
                    .semantics { contentDescription = accent.label },
            )
        }
    }
}
