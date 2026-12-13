package io.github.emersonlimaa.mylinux

import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import io.github.emersonlimaa.mylinux.ui.markdown
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class MarkdownTest {
    @Test
    fun boldCodeAndListsLoseTheirMarks() {
        val text = markdown("3. **iPhone:** gerar o build\n- passo `um`\n  - dentro\n\nPosso *publicar*?")
        assertEquals("3. iPhone: gerar o build\n•  passo um\n   •  dentro\n\nPosso publicar?", text.text)
        val bold = text.spanStyles.first { it.item.fontWeight == FontWeight.SemiBold }
        assertEquals("iPhone:", text.text.substring(bold.start, bold.end))
        val code = text.spanStyles.first { it.item.fontFamily == FontFamily.Monospace }
        assertEquals("um", text.text.substring(code.start, code.end))
    }

    @Test
    fun headingsBlocksTablesAndLinks() {
        val text = markdown(
            "## Resumo\n```bash\nls -la\n```\n| Fase | Estado |\n|---|---|\n| 34 | pronta |\n[o PR](https://x.y/1) e nome_de_arquivo.py",
        )
        assertEquals("Resumo\nls -la\nFase  ·  Estado\n34  ·  pronta\no PR e nome_de_arquivo.py", text.text)
        assertTrue(text.spanStyles.any { text.text.substring(it.start, it.end) == "ls -la" && it.item.fontFamily == FontFamily.Monospace })
    }

    @Test
    fun plainTextStaysTheSame() {
        assertEquals("2 * 3 = 6, e a*b fica", markdown("2 * 3 = 6, e a*b fica").text)
        assertEquals("", markdown("").text)
    }

    @Test
    fun quotesRulesAndStrikethrough() {
        val text = markdown("> citado\n---\n~~velho~~ novo")
        assertEquals("│ citado\n———\nvelho novo", text.text)
        val struck = text.spanStyles.first { it.item.textDecoration == TextDecoration.LineThrough }
        assertEquals("velho", text.text.substring(struck.start, struck.end))
    }
}
