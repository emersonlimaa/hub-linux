package io.github.emersonlimaa.mylinux.ui

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.em

data class MarkdownStyles(
    val code: SpanStyle = SpanStyle(fontFamily = FontFamily.Monospace, background = Color(0x22888888)),
    val link: SpanStyle = SpanStyle(textDecoration = TextDecoration.Underline),
    val heading: SpanStyle = SpanStyle(fontWeight = FontWeight.SemiBold, fontSize = 1.08.em),
    val quote: SpanStyle = SpanStyle(fontStyle = FontStyle.Italic),
)

private val FENCE = Regex("^\\s*```")
private val HEADING = Regex("^\\s{0,3}#{1,6}\\s+(.*?)\\s*#*\\s*$")
private val BULLET = Regex("^(\\s*)[-*+]\\s+(.*)$")
private val NUMBERED = Regex("^(\\s*)(\\d+)[.)]\\s+(.*)$")
private val QUOTE = Regex("^\\s*>\\s?(.*)$")
private val RULE = Regex("^\\s*([-*_])(\\s*\\1){2,}\\s*$")
private val TABLE_SEPARATOR = Regex("^\\s*\\|?\\s*:?-{2,}:?\\s*(\\|\\s*:?-{2,}:?\\s*)*\\|?\\s*$")

private val INLINE = Regex(
    "(\\*\\*|__)(.+?)\\1" +
        "|`([^`]+)`" +
        "|\\[([^\\]]+)]\\(([^)\\s]+)\\)" +
        "|~~(.+?)~~" +
        "|(?<![\\w*])\\*(?![\\s*])(.+?)(?<![\\s*])\\*(?![\\w*])",
)

fun markdown(text: String, styles: MarkdownStyles = MarkdownStyles()): AnnotatedString = buildAnnotatedString {
    var inCode = false
    var wrote = false
    text.trim('\n').replace("\r\n", "\n").split("\n").forEach { raw ->
        if (FENCE.containsMatchIn(raw)) {
            inCode = !inCode
            return@forEach
        }
        if (!inCode && isTableSeparator(raw)) return@forEach
        if (wrote) append("\n")
        wrote = true
        if (inCode) styled(styles.code) { append(raw) } else line(raw, styles)
    }
}

private fun isTableSeparator(raw: String): Boolean = raw.trimStart().startsWith("|") && TABLE_SEPARATOR.matches(raw)

private fun AnnotatedString.Builder.styled(style: SpanStyle, block: AnnotatedString.Builder.() -> Unit) {
    pushStyle(style)
    block()
    pop()
}

private fun AnnotatedString.Builder.line(raw: String, styles: MarkdownStyles) {
    HEADING.matchEntire(raw)?.let { heading ->
        styled(styles.heading) { inline(heading.groupValues[1], styles) }
        return
    }
    if (RULE.matches(raw)) {
        append("———")
        return
    }
    BULLET.matchEntire(raw)?.let { bullet ->
        append(indent(bullet.groupValues[1]))
        append("•  ")
        inline(bullet.groupValues[2], styles)
        return
    }
    NUMBERED.matchEntire(raw)?.let { numbered ->
        append(indent(numbered.groupValues[1]))
        append("${numbered.groupValues[2]}. ")
        inline(numbered.groupValues[3], styles)
        return
    }
    QUOTE.matchEntire(raw)?.let { quote ->
        styled(styles.quote) {
            append("│ ")
            inline(quote.groupValues[1], styles)
        }
        return
    }
    if (raw.trimStart().startsWith("|")) {
        tableRow(raw, styles)
        return
    }
    inline(raw, styles)
}

private fun indent(leadingSpaces: String): String = "   ".repeat(leadingSpaces.length / 2)

private fun AnnotatedString.Builder.tableRow(raw: String, styles: MarkdownStyles) {
    raw.trim().trim('|').split("|").map { it.trim() }.forEachIndexed { index, cell ->
        if (index > 0) append("  ·  ")
        inline(cell, styles)
    }
}

private val BOLD = SpanStyle(fontWeight = FontWeight.SemiBold)
private val STRIKETHROUGH = SpanStyle(textDecoration = TextDecoration.LineThrough)
private val ITALIC = SpanStyle(fontStyle = FontStyle.Italic)

private fun AnnotatedString.Builder.inline(text: String, styles: MarkdownStyles) {
    var at = 0
    for (match in INLINE.findAll(text)) {
        if (match.range.first < at) continue
        append(text.substring(at, match.range.first))
        val groups = match.groupValues
        when {
            groups[2].isNotEmpty() -> styled(BOLD) { inline(groups[2], styles) }
            groups[3].isNotEmpty() -> styled(styles.code) { append(groups[3]) }
            groups[4].isNotEmpty() -> styled(styles.link) { inline(groups[4], styles) }
            groups[6].isNotEmpty() -> styled(STRIKETHROUGH) { inline(groups[6], styles) }
            groups[7].isNotEmpty() -> styled(ITALIC) { inline(groups[7], styles) }
            else -> append(match.value)
        }
        at = match.range.last + 1
    }
    append(text.substring(at))
}
