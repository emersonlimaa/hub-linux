package io.github.emersonlimaa.mylinux.data

import android.content.Context

data class SavedPc(
    val fingerprint: String,
    val name: String,
    val host: String,
    val port: Int,
    val token: String,
)

class Store(context: Context) {
    private val prefs = context.getSharedPreferences("pc", Context.MODE_PRIVATE)
    private val settings = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

    var claudeAlerts: Boolean
        get() = settings.getBoolean(CLAUDE_ALERTS, false)
        set(value) {
            settings.edit().putBoolean(CLAUDE_ALERTS, value).apply()
        }

    var sizes: CardSizes
        get() = CardSizes.parse(settings.getString(HOME_SIZES, null))
        set(value) {
            settings.edit().apply { if (value.changed) putString(HOME_SIZES, value.encode()) else remove(HOME_SIZES) }.apply()
        }

    var theme: Theme
        get() = Theme.fromCode(settings.getString(THEME, null))
        set(value) {
            settings.edit().putString(THEME, value.code).apply()
        }

    var accent: Accent
        get() = Accent.fromCode(settings.getString(ACCENT, null))
        set(value) {
            settings.edit().putString(ACCENT, value.code).apply()
        }

    fun load(): SavedPc? {
        val fingerprint = prefs.getString("fp", null) ?: return null
        val token = prefs.getString("token", null) ?: return null
        return SavedPc(
            fingerprint = fingerprint,
            name = prefs.getString("name", null) ?: "PC",
            host = prefs.getString("host", null) ?: return null,
            port = prefs.getInt("port", 0),
            token = token,
        )
    }

    fun recent(): List<String> =
        prefs.getString(RECENT, null)?.split(",")?.filter { it.isNotBlank() }.orEmpty()

    fun save(pc: SavedPc) {
        val recent = (listOf(pc.host) + recent().filter { it != pc.host }).take(MAX_RECENT)
        prefs.edit()
            .putString(RECENT, recent.joinToString(","))
            .putString("fp", pc.fingerprint)
            .putString("name", pc.name)
            .putString("host", pc.host)
            .putInt("port", pc.port)
            .putString("token", pc.token)
            .apply()
    }

    fun clear() {
        prefs.edit().clear().apply()
    }

    private companion object {
        const val MAX_RECENT = 6
        const val RECENT = "recent"
        const val CLAUDE_ALERTS = "claude_alerts"
        const val HOME_SIZES = "home_sizes"
        const val THEME = "theme"
        const val ACCENT = "accent"
    }
}
