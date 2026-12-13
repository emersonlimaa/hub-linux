package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.Hub
import androidx.compose.material.icons.outlined.LightMode
import androidx.compose.material.icons.outlined.Lightbulb
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.SmarthomeView
import io.github.emersonlimaa.mylinux.data.CardSize
import io.github.emersonlimaa.mylinux.net.Routines
import io.github.emersonlimaa.mylinux.net.Smarthome
import io.github.emersonlimaa.mylinux.net.SmarthomeDevice
import io.github.emersonlimaa.mylinux.net.SmarthomeOption
import io.github.emersonlimaa.mylinux.net.SmarthomeProvider

private const val SCENES_SHOWN = 4
private const val SWATCHES_PER_ROW = 6

internal const val NO_CONNECTIONS = "Nenhum dispositivo conectado"
internal const val NO_CONNECTIONS_HINT = "Conecte o Home Assistant, uma ponte Philips Hue, aparelhos Tuya / Smart Life, " +
    "webhooks ou a conta Alexa. Tudo fica guardado só no PC."
internal const val NO_DEVICES = "Nenhum aparelho nas conexões da casa. O que ligar pelo MyLinux aparece aqui."
internal const val SIGN_IN_AGAIN = "A conta Alexa pediu para entrar de novo"
internal const val SIGN_IN_AGAIN_HOW = "No PC, abra Casa e toque em Entrar de novo. As outras conexões continuam funcionando."
internal const val CONNECTIONS_INFO = "As contas e os aparelhos ligados ao MyLinux. Tudo fica guardado só no PC."

internal data class RemoveQuestion(val title: String, val text: String, val button: String)

internal fun connectionLine(provider: SmarthomeProvider): String? = when {
    provider.needsSignIn -> "Entre de novo pelo MyLinux no PC"
    provider.title.equals(provider.name, ignoreCase = true) -> null
    else -> provider.title
}

internal fun removeQuestion(provider: SmarthomeProvider): RemoveQuestion =
    if (provider.signIn) {
        RemoveQuestion("Sair da conta Alexa?", "O MyLinux esquece o acesso guardado no PC.", "Sair")
    } else {
        RemoveQuestion("Remover ${provider.name}?", "Os dispositivos dela saem da lista do MyLinux.", "Remover")
    }

@Composable
fun SmarthomeArea(data: Data, actions: Actions, go: (Route) -> Unit, open: (Sheet) -> Unit) {
    val state = data.state ?: return
    ScrollingArea {
        when (val view = data.smarthome) {
            SmarthomeView.Loading -> LoadingIndicator()
            is SmarthomeView.Missing -> Block(Modifier.fillMaxWidth()) { Empty(view.reason) }
            is SmarthomeView.Ready -> ReadySmarthome(view.smarthome, actions.home.smarthome, open)
        }
        if (state.routines.list.isNotEmpty()) {
            HomeScenes(state.routines, actions.home, onAll = { go(Route(Area.Pc, AreaSection.PcRoutines)) })
        }
        data.connections.providers?.takeIf { it.isNotEmpty() }?.let { providers ->
            ConnectionsBlock(providers, actions.home.smarthome, onAdd = { open(Sheet.AddDevice) })
        }
    }
}

@Composable
private fun HomeScenes(routines: Routines, actions: HomeActions, onAll: () -> Unit) {
    Block(Modifier.fillMaxWidth()) {
        BlockHeader("Cenas da casa", Icons.Rounded.Bolt, action = "Todas", onAction = onAll)
        TwoColumnGrid(routinesInOrder(routines).take(SCENES_SHOWN)) { routine, modifier ->
            val activeSince = routines.active?.takeIf { it.id == routine.id }?.since
            val active = activeSince != null
            Scene(
                routine.name,
                if (activeSince != null) sinceText(activeSince) else "Parada",
                if (active) Icons.Rounded.Pause else routineIcon(routine.icon),
                active,
                { if (active) actions.stopRoutine() else actions.startRoutine(routine) },
                modifier,
            )
        }
    }
}

@Composable
private fun ReadySmarthome(home: Smarthome, actions: SmarthomeActions, open: (Sheet) -> Unit) {
    val account = home.account
    if (account.needsSignIn) {
        Focus("Conta Alexa", SIGN_IN_AGAIN, supporting = SIGN_IN_AGAIN_HOW, danger = true)
    }
    when {
        account.linked && home.devices.isEmpty() -> Block(Modifier.fillMaxWidth()) { Empty(home.error ?: NO_DEVICES) }
        account.linked -> DeviceList(home, actions, open)
        !account.needsSignIn -> Focus(
            "Casa",
            NO_CONNECTIONS,
            supporting = NO_CONNECTIONS_HINT,
            labelColor = colors.ink3,
            action = ADD_DEVICE to { open(Sheet.AddDevice) },
        )
    }
}

@Composable
private fun ConnectionsBlock(providers: List<SmarthomeProvider>, actions: SmarthomeActions, onAdd: () -> Unit) {
    var removing by remember { mutableStateOf<SmarthomeProvider?>(null) }
    Block(Modifier.fillMaxWidth()) {
        BlockHeader("Conexões", Icons.Outlined.Hub, info = CONNECTIONS_INFO, action = "Adicionar", onAction = onAdd)
        Column {
            providers.forEachIndexed { i, provider ->
                ListRow(
                    provider.name,
                    sub = connectionLine(provider),
                    stripe = StatusTone.Warning.takeIf { provider.needsSignIn },
                    first = i == 0,
                    trailing = { ActionIconButton(Icons.Outlined.Delete, "Remover ${provider.name}", { removing = provider }) },
                )
            }
        }
    }
    removing?.let { provider ->
        RemoveConnectionDialog(provider, onConfirm = { removing = null; actions.remove(provider) }, onDismiss = { removing = null })
    }
}

@Composable
private fun RemoveConnectionDialog(provider: SmarthomeProvider, onConfirm: () -> Unit, onDismiss: () -> Unit) {
    val c = colors
    val question = removeQuestion(provider)
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(question.title, style = MaterialTheme.typography.titleLarge) },
        text = { Text(question.text, style = MaterialTheme.typography.bodyLarge, color = c.ink2) },
        confirmButton = { ActionButton(question.button, onConfirm, type = ButtonType.Danger) },
        dismissButton = { ActionButton("Cancelar", onDismiss, type = ButtonType.Text) },
        containerColor = c.surface,
    )
}

@Composable
private fun DeviceList(home: Smarthome, actions: SmarthomeActions, open: (Sheet) -> Unit) {
    val (airConditioners, lights) = home.devices.partition { it.type in AC_TYPES }
    home.error?.let { SupportingText(it) }
    if (lights.isNotEmpty()) LightGrid(lights, home, actions, open)
    airConditioners.forEach { AcCard(it, CardSize.Large, null, null, actions, Modifier.fillMaxWidth()) }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center) {
        ActionButton("Procurar aparelhos de novo", actions.refresh, type = ButtonType.Text, small = true, icon = Icons.Rounded.Refresh)
    }
}

@Composable
private fun LightGrid(lights: List<SmarthomeDevice>, home: Smarthome, actions: SmarthomeActions, open: (Sheet) -> Unit) {
    val lit = lights.filter { it.on == true && it.reachable }
    Row(Modifier.fillMaxWidth().padding(start = 2.dp), verticalAlignment = Alignment.CenterVertically) {
        BlockHeader(
            "Luzes",
            Icons.Outlined.Lightbulb,
            action = if (lit.isNotEmpty()) "Apagar todas" else "Acender todas",
            onAction = {
                if (lit.isNotEmpty()) lit.forEach { actions.setOn(it, false) } else lights.filter { it.reachable }.forEach { actions.setOn(it, true) }
            },
        )
    }
    lights.chunked(2).forEach { pair ->
        Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(BlockSpacing)) {
            pair.forEach { device ->
                DeviceCard(
                    device, home, CardSize.Small, null, null, Modifier.weight(1f).fillMaxHeight(),
                    onToggle = { actions.toggle(device) },
                    onAdjust = { open(Sheet.Device(device.id)) },
                )
            }
            if (pair.size == 1) Spacer(Modifier.weight(1f))
        }
    }
}

@Composable
fun DeviceSheet(id: String, data: Data, actions: Actions, close: () -> Unit) {
    val home = (data.smarthome as? SmarthomeView.Ready)?.smarthome
    val device = home?.devices?.firstOrNull { it.id == id }
    if (home == null || device == null) {
        BaseSheet("Aparelho", close) { Empty("Este aparelho não está mais na casa.") }
        return
    }
    BaseSheet(if (device.isLight) "Luz: ${device.name}" else device.name, close) { DeviceContent(device, home, actions.home.smarthome) }
}

private fun onOffLabel(device: SmarthomeDevice): String = when {
    device.on == true -> if (device.isLight) "Acesa" else "Ligado"
    else -> if (device.isLight) "Apagada" else "Desligado"
}

@Composable
internal fun DeviceContent(device: SmarthomeDevice, home: Smarthome, actions: SmarthomeActions) {
    ListRow(
        onOffLabel(device),
        sub = shortStatus(device, home).takeIf { device.on == true },
        icon = Icons.Outlined.Lightbulb,
        trailing = { ToggleSwitch(device.on == true, { actions.setOn(device, it) }, "Ligar ${device.name}", enabled = device.reachable) },
    )
    if (device.capabilities.brightness) BrightnessRow(device, actions)
    if (device.capabilities.color && home.colors.isNotEmpty()) {
        SheetSubtitle("Cor")
        ColorSwatches(home.colors, selectedColorId(device, home.colors), device.reachable) { actions.act(device, SmarthomeAction.COLOR, it.id) }
    }
    if (device.capabilities.white && home.whites.isNotEmpty()) {
        SheetSubtitle("Branco")
        ColorSwatches(home.whites, selectedWhiteId(device, home.whites), device.reachable) { actions.act(device, SmarthomeAction.WHITE, it.id) }
    }
    if (device.type in AC_TYPES) {
        AcCard(device, CardSize.Large, null, null, actions, Modifier.fillMaxWidth())
        device.modes.drop(1).forEach { mode ->
            SheetSubtitle(mode.name)
            ModePills(mode.options.map { it.id to it.name }, mode.current, device.reachable) { actions.act(device, SmarthomeAction.MODE, it) }
        }
    }
}

@Composable
private fun BrightnessRow(device: SmarthomeDevice, actions: SmarthomeActions) {
    val c = colors
    SheetSubtitle("Brilho")
    var level by remember(device.id, device.brightness) { mutableFloatStateOf((device.brightness ?: 100).toFloat()) }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Icon(Icons.Outlined.LightMode, contentDescription = null, tint = c.ink2, modifier = Modifier.size(20.dp))
        AdjustSlider(level, { level = it }, { actions.setBrightness(device, level) }, 1f..100f, "Brilho", Modifier.weight(1f), enabled = device.reachable)
        Text(
            "${level.toInt()}%",
            style = MaterialTheme.typography.labelLarge.copy(fontFeatureSettings = "tnum"),
            color = c.ink,
            modifier = Modifier.width(44.dp),
        )
    }
}

@Composable
fun SheetSubtitle(text: String) {
    Text(text, style = MaterialTheme.typography.titleSmall.copy(fontSize = 13.sp), color = colors.ink2)
}

@Composable
private fun ColorSwatches(options: List<SmarthomeOption>, selected: String?, enabled: Boolean, onPick: (SmarthomeOption) -> Unit) {
    val c = colors
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        options.chunked(SWATCHES_PER_ROW).forEach { row ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                row.forEach { option ->
                    val chosen = option.id == selected
                    val color = smarthomeColor(option.hex) ?: c.surface3
                    Box(
                        Modifier
                            .weight(1f)
                            .aspectRatio(1f)
                            .let { if (chosen) it.border(2.dp, color, CircleShape).padding(4.dp) else it }
                            .clip(CircleShape)
                            .background(color)
                            .border(1.dp, Color.White.copy(alpha = 0.15f), CircleShape)
                            .clickable(enabled = enabled, role = Role.RadioButton) { onPick(option) }
                            .semantics { contentDescription = option.name },
                    )
                }
                repeat(SWATCHES_PER_ROW - row.size) { Spacer(Modifier.weight(1f)) }
            }
        }
    }
}
