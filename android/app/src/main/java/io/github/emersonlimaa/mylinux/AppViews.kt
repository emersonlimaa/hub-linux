package io.github.emersonlimaa.mylinux

import io.github.emersonlimaa.mylinux.net.ClaudeSessions
import io.github.emersonlimaa.mylinux.net.ProviderKind
import io.github.emersonlimaa.mylinux.net.Question
import io.github.emersonlimaa.mylinux.net.RoutineDetail
import io.github.emersonlimaa.mylinux.net.RoutineOptions
import io.github.emersonlimaa.mylinux.net.ServerItem
import io.github.emersonlimaa.mylinux.net.Servers
import io.github.emersonlimaa.mylinux.net.Smarthome
import io.github.emersonlimaa.mylinux.net.SmarthomeProvider
import io.github.emersonlimaa.mylinux.net.TransferList

sealed interface Link {
    data object Connecting : Link
    data object Searching : Link
    data object Online : Link
    data class Offline(val reason: String) : Link
}

sealed interface PairingStep {
    data class Contacting(val pcName: String) : PairingStep
    data class AskingCode(
        val pcName: String,
        val shortFingerprint: String,
        val error: String? = null,
        val checking: Boolean = false,
    ) : PairingStep
}

data class Editing(val routine: RoutineDetail, val options: RoutineOptions)

data class Asking(val item: ServerItem, val action: String, val question: Question)

sealed interface ServersView {
    data object Loading : ServersView
    data class Ready(val servers: Servers) : ServersView
    data class Missing(val reason: String) : ServersView
}

sealed interface ClaudeView {
    data object Loading : ClaudeView
    data class Ready(val sessions: ClaudeSessions) : ClaudeView
    data class Missing(val reason: String) : ClaudeView
}

sealed interface SmarthomeView {
    data object Loading : SmarthomeView
    data class Ready(val smarthome: Smarthome) : SmarthomeView
    data class Missing(val reason: String) : SmarthomeView
}

data class Connections(
    val providers: List<SmarthomeProvider>? = null,
    val kinds: List<ProviderKind>? = null,
    val adding: Boolean = false,
    val error: String? = null,
)

sealed interface TransferView {
    data object Loading : TransferView
    data class Ready(val list: TransferList) : TransferView
    data class Missing(val reason: String) : TransferView
}
