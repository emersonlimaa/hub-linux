package io.github.emersonlimaa.mylinux.ui

import io.github.emersonlimaa.mylinux.net.PcService
import io.github.emersonlimaa.mylinux.net.Routine

data class HomeActions(
    val startRoutine: (Routine) -> Unit = {},
    val stopRoutine: () -> Unit = {},
    val createRoutine: (Routine) -> Unit = {},
    val editRoutine: (String?) -> Unit = {},
    val service: (PcService, String) -> Unit = { _, _ -> },
    val music: (String) -> Unit = {},
    val dark: (Boolean) -> Unit = {},
    val nextWallpaper: () -> Unit = {},
    val lock: () -> Unit = {},
    val volume: (Int) -> Unit = {},
    val mute: () -> Unit = {},
    val power: (String) -> Unit = {},
    val downloads: DownloadActions = DownloadActions(),
    val transfer: TransferActions = TransferActions(),
    val ask: (text: String, spoken: Boolean, onReceived: () -> Unit) -> Unit = { _, _, _ -> },
    val pcVoice: (Boolean) -> Unit = {},
    val smarthome: SmarthomeActions = SmarthomeActions(),
    val today: (id: String, mark: String) -> Unit = { _, _ -> },
)

internal data class PowerOption(val id: String, val verb: String, val detail: String, val destructive: Boolean)

internal val POWER_OPTIONS = listOf(
    PowerOption(
        "turn_off", "Desligar",
        "O aviso do GNOME aparece na tela do PC e ele desliga em 1 minuto; quem estiver lá pode cancelar. " +
            "Os programas abertos fecham. Para ligar de novo, só no botão do PC.",
        destructive = true,
    ),
    PowerOption(
        "restart", "Reiniciar",
        "O aviso do GNOME aparece na tela do PC e ele reinicia em 1 minuto. Os programas abertos fecham; " +
            "o celular reconecta sozinho quando o PC voltar.",
        destructive = true,
    ),
    PowerOption(
        "suspend", "Suspender",
        "A tela apaga e o PC dorme na hora. Pelo celular não dá para acordar: só no teclado ou no botão do PC.",
        destructive = false,
    ),
)
