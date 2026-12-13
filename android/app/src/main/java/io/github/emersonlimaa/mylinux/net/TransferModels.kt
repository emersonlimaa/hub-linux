package io.github.emersonlimaa.mylinux.net

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable data class TransferList(
    val version: String = "",
    val changed: Boolean = true,
    val storing: Boolean = true,
    val items: List<TransferItem> = emptyList(),
)

@Serializable data class TransferItem(
    val id: String,
    val type: String,
    val source: String,
    val created: Long,
    val size: Long = 0,
    val text: String = "",
    val complete: Boolean = true,
    val mime: String = "",
) {
    val isText: Boolean
        get() = type == TYPE_TEXT

    companion object {
        const val TYPE_TEXT = "text"
        const val TYPE_IMAGE = "image"
    }
}

@Serializable data class TransferText(val id: String, val text: String)

@Serializable data class TransferSent(
    val id: String = "",
    @SerialName("on_pc") val onPc: Boolean = false,
    val message: String = "",
)
