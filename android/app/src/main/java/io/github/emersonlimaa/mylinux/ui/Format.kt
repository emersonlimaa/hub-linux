package io.github.emersonlimaa.mylinux.ui

import java.util.Locale

private fun decimal(value: Double, places: Int): String = String.format(Locale.ROOT, "%.${places}f", value).replace('.', ',')

private val UNITS = listOf("B", "KB", "MB", "GB", "TB")

internal fun memoryText(bytes: Long?): String {
    var value = maxOf(bytes ?: 0L, 0L).toDouble()
    var unit = 0
    while (value >= 1024 && unit < UNITS.lastIndex) {
        value /= 1024
        unit++
    }
    val places = if (unit == 0 || value >= 100) 0 else 1
    return "${decimal(value, places)} ${UNITS[unit]}"
}

internal fun sizeText(bytes: Long?): String {
    val value = (bytes ?: 0L).toDouble()
    return when {
        value < 1000 -> "${value.toLong()} B"
        value < 1e6 -> "${Math.round(value / 1e3)} KB"
        value < 1e9 -> "${decimal(value / 1e6, 1)} MB"
        else -> "${decimal(value / 1e9, 1)} GB"
    }
}

internal fun speedText(perSecond: Double?): String = if ((perSecond ?: 0.0) > 0) "${sizeText(perSecond!!.toLong())}/s" else ""

internal fun clockText(seconds: Long): String {
    val hours = seconds / 3600
    val minutes = (seconds % 3600) / 60
    val secs = seconds % 60
    return if (hours > 0) String.format(Locale.ROOT, "%d:%02d:%02d", hours, minutes, secs) else String.format(Locale.ROOT, "%d:%02d", minutes, secs)
}

internal fun durationText(seconds: Long): String {
    val minutes = seconds / 60
    return when {
        minutes < 1 -> "menos de 1 min"
        minutes < 60 -> "$minutes min"
        minutes < 24 * 60 -> if (minutes % 60 == 0L) "${minutes / 60} h" else "${minutes / 60} h ${minutes % 60} min"
        else -> (minutes / (24 * 60)).let { days -> if (days == 1L) "1 dia" else "$days dias" }
    }
}

internal fun countText(count: Int): String = String.format(Locale.ROOT, "%,d", count).replace(',', '.')

internal fun plural(count: Int, one: String, many: String): String = "${countText(count)} ${if (count == 1) one else many}"

internal fun minutes(ms: Long): String {
    val total = (ms / 1000).coerceAtLeast(0)
    return String.format(Locale.ROOT, "%d:%02d", total / 60, total % 60)
}

fun compact(tokens: Long): String = when {
    tokens >= 1_000_000 -> String.format(Locale.ROOT, "%.1f M", tokens / 1_000_000.0).replace('.', ',')
    tokens >= 1_000 -> "${tokens / 1_000} mil"
    else -> "$tokens"
}
