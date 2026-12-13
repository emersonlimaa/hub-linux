package io.github.emersonlimaa.mylinux.net

import kotlinx.serialization.Serializable

@Serializable data class ServerContainer(val name: String, val image: String = "", val status: String = "")

@Serializable data class ServerItem(
    val key: String,
    val name: String,
    val type: String,
    val state: String,
    val text: String = "",
    val detail: String = "",
    val url: String? = null,
    val canControl: Boolean = false,
    val actions: List<String> = emptyList(),
    val cpu: Int? = null,
    val memory: Usage? = null,
    val disk: Usage? = null,
    val uptime: Long? = null,
    val load: Double? = null,
    val responseMs: Int? = null,
    val httpStatus: Int? = null,
    val containers: List<ServerContainer> = emptyList(),
) {
    val isOn: Boolean
        get() = state == "on"

    val isFailed: Boolean
        get() = state == "failed"
}

@Serializable data class ServerGroup(val type: String, val title: String, val items: List<ServerItem> = emptyList())

@Serializable data class Servers(val groups: List<ServerGroup> = emptyList()) {
    val items: List<ServerItem>
        get() = groups.flatMap { it.items }
}

@Serializable data class Question(val text: String, val button: String = "Confirmar")

@Serializable data class ServerResult(val message: String = "", val question: Question? = null)
