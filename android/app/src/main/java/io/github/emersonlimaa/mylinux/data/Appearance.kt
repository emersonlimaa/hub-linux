package io.github.emersonlimaa.mylinux.data

enum class Theme(val code: String, val label: String) {
    Dark("dark", "Escuro"),
    Light("light", "Claro"),
    ;

    companion object {
        fun fromCode(code: String?) = entries.firstOrNull { it.code == code } ?: Dark
    }
}

enum class Accent(val code: String, val label: String, val dark: Long, val light: Long) {
    Blue("blue", "Azul", 0xFF7D9BFF, 0xFF3D63E0),
    Green("green", "Verde", 0xFF3CCF8E, 0xFF14945A),
    Amber("amber", "Âmbar", 0xFFF5B547, 0xFFB97A08),
    Violet("violet", "Violeta", 0xFFA98BFF, 0xFF6D48E0),
    White("white", "Branco", 0xFFF2F3F5, 0xFF12141A),
    ;

    companion object {
        fun fromCode(code: String?) = entries.firstOrNull { it.code == code } ?: Blue
    }
}
