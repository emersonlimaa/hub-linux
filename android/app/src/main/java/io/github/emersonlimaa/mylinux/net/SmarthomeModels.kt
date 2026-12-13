package io.github.emersonlimaa.mylinux.net

import kotlinx.serialization.Serializable

@Serializable data class SmarthomeAccount(
    val linked: Boolean = false,
    val needsSignIn: Boolean = false,
    val name: String = "",
    val domain: String = "",
)

@Serializable data class SmarthomeCapabilities(
    val brightness: Boolean = false,
    val color: Boolean = false,
    val white: Boolean = false,
    val temperature: Boolean = false,
    val modes: Boolean = false,
)

@Serializable data class SmarthomeTemperature(
    val target: Double? = null,
    val ambient: Double? = null,
    val min: Int = 16,
    val max: Int = 30,
)

@Serializable data class SmarthomeMode(
    val id: String,
    val name: String,
    val current: String? = null,
    val options: List<SmarthomeModeOption> = emptyList(),
)

@Serializable data class SmarthomeModeOption(val id: String, val name: String)

@Serializable data class SmarthomeDevice(
    val id: String,
    val name: String,
    val type: String = "",
    val typeName: String = "",
    val manufacturer: String = "",
    val capabilities: SmarthomeCapabilities = SmarthomeCapabilities(),
    val on: Boolean? = null,
    val brightness: Int? = null,
    val color: String? = null,
    val kelvin: Int? = null,
    val reachable: Boolean = true,
    val temperature: SmarthomeTemperature? = null,
    val modes: List<SmarthomeMode> = emptyList(),
)

@Serializable data class SmarthomeOption(val id: String, val name: String, val hex: String, val kelvin: Int? = null)

@Serializable data class Smarthome(
    val account: SmarthomeAccount = SmarthomeAccount(),
    val devices: List<SmarthomeDevice> = emptyList(),
    val colors: List<SmarthomeOption> = emptyList(),
    val whites: List<SmarthomeOption> = emptyList(),
    val error: String? = null,
)

@Serializable data class FieldChoice(val value: String, val label: String)

@Serializable data class ProviderField(
    val name: String,
    val label: String,
    val kind: String = TEXT,
    val required: Boolean = true,
    val choices: List<FieldChoice> = emptyList(),
    val placeholder: String = "",
    val secret: Boolean = false,
) {
    val isChoice: Boolean
        get() = kind == CHOICE && choices.isNotEmpty()

    companion object {
        const val TEXT = "text"
        const val CHOICE = "choice"
    }
}

@Serializable data class ProviderKind(
    val kind: String,
    val title: String,
    val signIn: Boolean = false,
    val fields: List<ProviderField> = emptyList(),
)

@Serializable data class ProviderKinds(val kinds: List<ProviderKind> = emptyList())

@Serializable data class SmarthomeProvider(
    val id: String,
    val kind: String,
    val name: String,
    val title: String = "",
    val signIn: Boolean = false,
    val needsSignIn: Boolean = false,
)

@Serializable data class SmarthomeProviders(
    val providers: List<SmarthomeProvider> = emptyList(),
    val added: SmarthomeProvider? = null,
)
