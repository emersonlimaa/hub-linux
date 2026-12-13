package io.github.emersonlimaa.mylinux.net

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable data class ClaudeSession(
    val id: String,
    val name: String,
    val folder: String = "",
    val type: String = "window",
    val state: String = "stopped",
    @SerialName("state_text") val stateText: String = "",
    val activity: String? = null,
    val summary: String = "",
    val waiting: Int = 0,
) {
    val busy: Boolean
        get() = state == "working" || state == "running"
}

@Serializable data class ClaudeSessions(
    val sessions: List<ClaudeSession> = emptyList(),
    val hook: Boolean = true,
    val alert: String? = null,
)

@Serializable data class ClaudeItem(val n: Long, val type: String, val text: String, val time: String = "")

@Serializable data class ClaudeMessage(
    val id: String,
    val text: String,
    val created: String = "",
    val source: String = "",
    val state: String = "waiting",
    val delivered: String? = null,
    val via: String? = null,
) {
    val isDelivered: Boolean
        get() = state == "delivered"
}

@Serializable data class ClaudeDetail(
    val session: ClaudeSession,
    val items: List<ClaudeItem> = emptyList(),
    val generation: String = "",
    val partial: Boolean = false,
    val messages: List<ClaudeMessage> = emptyList(),
    val delivery: String = "",
    val hook: Boolean = true,
    val version: String = "",
) {
    fun after(previous: ClaudeDetail?): ClaudeDetail =
        if (partial && previous != null && previous.session.id == session.id && previous.generation == generation) {
            copy(items = (previous.items + items).distinctBy { it.n }.takeLast(MAX_ITEMS))
        } else {
            this
        }

    companion object {
        const val MAX_ITEMS = 40
    }
}

@Serializable data class ClaudeReplied(val message: String = "", val messages: List<ClaudeMessage> = emptyList())

@Serializable data class ClaudeAlert(
    val session: String,
    val reason: String,
    val title: String,
    val text: String = "",
    val folder: String = "",
    val name: String = "",
    val since: String = "",
    val open: Boolean = false,
)

@Serializable data class ClaudeAlerts(val version: Long, val alerts: List<ClaudeAlert> = emptyList())
