package io.github.emersonlimaa.mylinux

import io.github.emersonlimaa.mylinux.data.Copied
import io.github.emersonlimaa.mylinux.net.Smarthome
import io.github.emersonlimaa.mylinux.net.SmarthomeDevice
import io.github.emersonlimaa.mylinux.net.TransferSent

internal const val VOICE_UNAVAILABLE = "Atualize o MyLinux no PC para ligar o microfone dele."
internal const val ASK_UNAVAILABLE = "Atualize o MyLinux no PC para pedir que ele abra sites e apps."
internal const val SMARTHOME_UNAVAILABLE = "Atualize o MyLinux no PC para controlar a casa."
internal const val TRANSFER_UNAVAILABLE = "Atualize o MyLinux no PC para usar a área de transferência."
internal const val CLAUDE_UNAVAILABLE = "Atualize o MyLinux no PC para ver as sessões do Claude."
internal const val SERVERS_UNAVAILABLE = "Os servidores não responderam."
internal const val NO_CONTACT = "Sem contato com o PC. Ele está ligado e no mesmo Wi-Fi?"
internal const val NOT_FOUND_ON_NETWORK = "Não achei o PC na rede. Ele está ligado, com o MyLinux aberto e no mesmo Wi-Fi?"

private const val QUOTE_LENGTH = 40

internal fun sentMessage(copied: Copied, sent: TransferSent): String {
    if (!sent.onPc) return sent.message
    return when (copied) {
        is Copied.Text -> "“${copied.text.trim().replace(Regex("\\s+"), " ").take(QUOTE_LENGTH)}” foi para o PC: é só colar"
        is Copied.Image -> "A imagem foi para o PC: é só colar"
    }
}

internal fun guessSmarthome(device: SmarthomeDevice, action: String, value: String?, smarthome: Smarthome?): SmarthomeDevice =
    when (action) {
        "turn_on" -> device.copy(on = true)
        "turn_off" -> device.copy(on = false)
        "brightness" -> device.copy(on = true, brightness = value?.toIntOrNull() ?: device.brightness)
        "color" -> device.copy(
            on = true,
            color = smarthome?.colors?.firstOrNull { it.id == value }?.hex ?: device.color,
            kelvin = null,
        )
        "white" -> device.copy(
            on = true,
            color = null,
            kelvin = smarthome?.whites?.firstOrNull { it.id == value }?.kelvin ?: device.kelvin,
        )
        "temperature" -> device.copy(
            temperature = device.temperature?.copy(target = value?.toDoubleOrNull() ?: device.temperature.target),
        )
        "mode" -> device.copy(
            modes = device.modes.map { mode -> if (mode.options.any { it.id == value }) mode.copy(current = value) else mode },
        )
        else -> device
    }

internal class PowerText(val asking: String, val afterwards: String)

internal val POWER_TEXT = mapOf(
    "turn_off" to PowerText(
        "Pedindo para desligar…",
        "O PC foi desligado pelo celular. Para ligar de novo, só no botão dele.",
    ),
    "restart" to PowerText(
        "Pedindo para reiniciar…",
        "O PC está reiniciando. O celular reconecta sozinho quando ele voltar.",
    ),
    "suspend" to PowerText(
        "Pedindo para suspender…",
        "O PC está suspenso. Acorde no teclado ou no botão dele.",
    ),
)

internal val SERVICE_DONE = mapOf("turn_on" to "ligado", "turn_off" to "desligado", "restart" to "reiniciado")

internal val SERVER_DOING = mapOf(
    "lock" to "Bloqueando",
    "suspend" to "Suspendendo",
    "restart" to "Reiniciando",
    "turn_off" to "Desligando",
)

internal val DOWNLOAD_DOING = mapOf(
    "pause" to "Pausando…",
    "resume" to "Retomando…",
    "remove" to "Tirando da lista…",
)
