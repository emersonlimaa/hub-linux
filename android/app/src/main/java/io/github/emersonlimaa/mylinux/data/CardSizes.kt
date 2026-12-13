package io.github.emersonlimaa.mylinux.data

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

enum class CardSize(val code: String, val label: String) {
    Small("S", "Pequeno"),
    Large("L", "Grande"),
    ;

    val other: CardSize
        get() = if (this == Small) Large else Small

    companion object {
        fun fromCode(code: String?): CardSize? = entries.firstOrNull { it.code == code }
    }
}

object Cards {
    const val ALERT = "alert"
    const val ASK = "ask"
    const val PC = "pc"
    const val MUSIC = "music"
    const val AC = "ac"
    const val SERVERS = "servers"
    const val SCENES = "scenes"
    const val TODAY = "today"
    const val LIGHT = "light:"

    fun light(id: String) = LIGHT + id

    val FIXED = setOf(ALERT, ASK)

    fun isEditable(id: String) = id !in FIXED

    fun defaultSize(id: String): CardSize = when {
        id in FIXED -> CardSize.Large
        id == AC || id == SERVERS || id.startsWith(LIGHT) -> CardSize.Small
        else -> CardSize.Large
    }
}

data class CardSizes(val chosen: Map<String, CardSize> = emptyMap()) {
    fun of(id: String): CardSize = if (!Cards.isEditable(id)) CardSize.Large else chosen[id] ?: Cards.defaultSize(id)

    fun with(id: String, size: CardSize): CardSizes = when {
        !Cards.isEditable(id) -> this
        size == Cards.defaultSize(id) -> copy(chosen = chosen - id)
        else -> copy(chosen = chosen + (id to size))
    }

    fun toggle(id: String): CardSizes = with(id, of(id).other)

    val changed: Boolean
        get() = chosen.isNotEmpty()

    fun encode(): String = JsonObject(chosen.toSortedMap().mapValues { JsonPrimitive(it.value.code) }).toString()

    companion object {
        val DEFAULT = CardSizes()

        fun parse(text: String?): CardSizes {
            if (text.isNullOrBlank()) return DEFAULT
            val saved = runCatching { Json.parseToJsonElement(text).jsonObject }.getOrNull() ?: return DEFAULT
            return saved.entries.fold(DEFAULT) { sizes, (id, value) ->
                val size = runCatching { CardSize.fromCode(value.jsonPrimitive.content) }.getOrNull()
                if (size == null) sizes else sizes.with(id, size)
            }
        }
    }
}

fun <T> rows(items: List<T>, size: (T) -> CardSize): List<List<T>> {
    val result = mutableListOf<MutableList<T>>()
    var openRow: MutableList<T>? = null
    for (item in items) {
        if (size(item) == CardSize.Large) {
            result += mutableListOf(item)
            continue
        }
        val half = openRow
        if (half != null) {
            half += item
            openRow = null
        } else {
            val row = mutableListOf(item)
            result += row
            openRow = row
        }
    }
    return result
}
