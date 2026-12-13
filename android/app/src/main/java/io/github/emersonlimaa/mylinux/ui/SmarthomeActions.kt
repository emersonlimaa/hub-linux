package io.github.emersonlimaa.mylinux.ui

import androidx.compose.ui.graphics.Color
import io.github.emersonlimaa.mylinux.net.SmarthomeDevice
import io.github.emersonlimaa.mylinux.net.SmarthomeOption
import io.github.emersonlimaa.mylinux.net.SmarthomeProvider
import java.util.Locale
import kotlin.math.abs

internal object SmarthomeAction {
    const val TURN_ON = "turn_on"
    const val TURN_OFF = "turn_off"
    const val BRIGHTNESS = "brightness"
    const val COLOR = "color"
    const val WHITE = "white"
    const val TEMPERATURE = "temperature"
    const val MODE = "mode"
}

internal const val LIGHT_TYPE = "LIGHT"

data class SmarthomeActions(
    val act: (SmarthomeDevice, String, String?) -> Unit = { _, _, _ -> },
    val refresh: () -> Unit = {},
    val loadKinds: () -> Unit = {},
    val add: (String, Map<String, String>, () -> Unit) -> Unit = { _, _, _ -> },
    val remove: (SmarthomeProvider) -> Unit = {},
)

internal fun SmarthomeActions.setOn(device: SmarthomeDevice, on: Boolean) =
    act(device, if (on) SmarthomeAction.TURN_ON else SmarthomeAction.TURN_OFF, null)

internal fun SmarthomeActions.toggle(device: SmarthomeDevice) = setOn(device, device.on != true)

internal fun SmarthomeActions.setBrightness(device: SmarthomeDevice, level: Float) =
    act(device, SmarthomeAction.BRIGHTNESS, level.toInt().coerceIn(1, 100).toString())

internal val SmarthomeDevice.isLight: Boolean
    get() = type == LIGHT_TYPE

internal fun degrees(value: Double): String =
    if (value % 1.0 == 0.0) "${value.toInt()} °C" else String.format(Locale.ROOT, "%.1f °C", value).replace('.', ',')

internal fun nearestWhite(device: SmarthomeDevice, whites: List<SmarthomeOption>): SmarthomeOption? {
    val kelvin = device.kelvin ?: return null
    return whites.minByOrNull { abs((it.kelvin ?: 0) - kelvin) }
}

internal fun selectedColorId(device: SmarthomeDevice, colors: List<SmarthomeOption>): String? =
    device.color?.let { color -> colors.firstOrNull { it.hex.equals(color, ignoreCase = true) }?.id }

internal fun selectedWhiteId(device: SmarthomeDevice, whites: List<SmarthomeOption>): String? =
    if (device.color == null) nearestWhite(device, whites)?.id else null

internal fun smarthomeColor(hex: String?): Color? =
    hex?.removePrefix("#")?.toLongOrNull(16)?.takeIf { hex.length == 7 }?.let { Color(0xFF000000 or it) }
