package io.github.emersonlimaa.mylinux.net

import kotlinx.serialization.Serializable

@Serializable data class Request(
    val id: String,
    val text: String,
    val source: String = "pc",
    val created: Long = 0,
    val state: String = "thinking",
    val reply: String = "",
    val opened: List<String> = emptyList(),
    val agent: Boolean = false,
    val voice: Boolean = false,
)

@Serializable data class PcVoice(
    val on: Boolean = false,
    val prepared: Boolean = false,
    val model: String = "small",
    val name: String = "PC",
    val device: String = "",
    val loading: Boolean = false,
    val listening: Boolean = false,
    val speaking: Boolean = false,
    val partial: String = "",
    val waiting: Boolean = false,
    val heard: String = "",
    val heardAt: Long = 0,
    val request: Boolean = false,
    val error: String = "",
)

@Serializable data class Today(
    val todo: List<TodayItem> = emptyList(),
    val unpushed: Int = 0,
    val total: Int = 0,
)

@Serializable data class TodayItem(
    val id: String,
    val project: String = "",
    val text: String = "",
    val command: String? = null,
    val type: String = TodayItem.TASK,
    val today: Boolean = false,
) {
    val needsReply: Boolean
        get() = type == REPLY

    val awaitsSomeone: Boolean
        get() = type == AWAITING

    companion object {
        const val TASK = "task"
        const val AWAITING = "awaiting"
        const val REPLY = "reply"
    }
}
