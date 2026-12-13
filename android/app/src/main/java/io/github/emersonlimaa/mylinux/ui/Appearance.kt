package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.R
import io.github.emersonlimaa.mylinux.data.Accent
import io.github.emersonlimaa.mylinux.data.Theme

@Immutable
data class Colors(
    val dark: Boolean,
    val background: Color,
    val surface: Color,
    val surface2: Color,
    val surface3: Color,
    val border: Color,
    val border2: Color,
    val ink: Color,
    val ink2: Color,
    val ink3: Color,
    val accent: Color,
    val accentInk: Color,
    val accentSoft: Color,
    val good: Color = Color(0xFF3CCF8E),
    val warning: Color = Color(0xFFF5B547),
    val danger: Color = Color(0xFFFF6B6B),
    val glass: Color,
)

fun mix(a: Color, b: Color, amountOfA: Float): Color = Color(
    red = a.red * amountOfA + b.red * (1 - amountOfA),
    green = a.green * amountOfA + b.green * (1 - amountOfA),
    blue = a.blue * amountOfA + b.blue * (1 - amountOfA),
    alpha = a.alpha * amountOfA + b.alpha * (1 - amountOfA),
)

fun accentColor(accent: Accent, theme: Theme): Color =
    Color(if (theme == Theme.Light) accent.light else accent.dark)

fun colorsFor(theme: Theme, accent: Accent): Colors {
    val tint = accentColor(accent, theme)
    return if (theme == Theme.Light) lightPalette(tint) else darkPalette(tint)
}

private fun lightPalette(accent: Color) = Colors(
    dark = false,
    background = Color(0xFFF3F4F7), surface = Color(0xFFFFFFFF), surface2 = Color(0xFFF0F1F4), surface3 = Color(0xFFE6E8EC),
    border = Color(0x140F172A), border2 = Color(0x290F172A),
    ink = Color(0xFF12141A), ink2 = Color(0xFF5D6470), ink3 = Color(0xFF8D939D),
    accent = accent, accentInk = Color.White, accentSoft = accent.copy(alpha = 0.12f),
    glass = Color(0xD1FFFFFF),
)

private fun darkPalette(accent: Color) = Colors(
    dark = true,
    background = Color(0xFF0B0C0F), surface = Color(0xFF15171C), surface2 = Color(0xFF1C1F25), surface3 = Color(0xFF262A32),
    border = Color(0x12FFFFFF), border2 = Color(0x24FFFFFF),
    ink = Color(0xFFF2F3F5), ink2 = Color(0xFF9BA1AB), ink3 = Color(0xFF6B717C),
    accent = accent, accentInk = Color(0xFF0B0C0F), accentSoft = accent.copy(alpha = 0.15f),
    glass = Color(0xEB15171C),
)

val LocalColors = staticCompositionLocalOf { colorsFor(Theme.Dark, Accent.Blue) }

val colors: Colors
    @Composable get() = LocalColors.current

private val PlusJakartaSans = FontFamily(
    Font(R.font.plus_jakarta_sans_regular, FontWeight.Normal),
    Font(R.font.plus_jakarta_sans_medium, FontWeight.Medium),
    Font(R.font.plus_jakarta_sans_semibold, FontWeight.SemiBold),
    Font(R.font.plus_jakarta_sans_bold, FontWeight.Bold),
    Font(R.font.plus_jakarta_sans_extrabold, FontWeight.ExtraBold),
)

private fun textStyle(size: Float, weight: FontWeight, tracking: Float = 0f, lineHeight: Float = 1.35f) = TextStyle(
    fontFamily = PlusJakartaSans,
    fontSize = size.sp,
    fontWeight = weight,
    letterSpacing = (size * tracking).sp,
    lineHeight = (size * lineHeight).sp,
)

private val MyLinuxTypography = Typography(
    displayLarge = textStyle(40f, FontWeight.Bold, -0.03f, 1.05f),
    displayMedium = textStyle(36f, FontWeight.Bold, -0.03f, 1.05f),
    displaySmall = textStyle(32f, FontWeight.Bold, -0.03f, 1.05f),
    headlineLarge = textStyle(28f, FontWeight.Bold, -0.02f, 1.2f),
    headlineMedium = textStyle(24f, FontWeight.Bold, -0.02f, 1.2f),
    headlineSmall = textStyle(22f, FontWeight.Bold, -0.02f, 1.2f),
    titleLarge = textStyle(19f, FontWeight.Bold, -0.01f, 1.25f),
    titleMedium = textStyle(15.5f, FontWeight.SemiBold, 0f, 1.3f),
    titleSmall = textStyle(14f, FontWeight.SemiBold, 0.01f, 1.3f),
    bodyLarge = textStyle(15f, FontWeight.Normal, 0f, 1.45f),
    bodyMedium = textStyle(14f, FontWeight.Normal, 0f, 1.45f),
    bodySmall = textStyle(13f, FontWeight.Normal, 0f, 1.4f),
    labelLarge = textStyle(14.5f, FontWeight.SemiBold, 0f, 1.25f),
    labelMedium = textStyle(12.5f, FontWeight.Medium, 0f, 1.25f),
    labelSmall = textStyle(11.5f, FontWeight.SemiBold, 0f, 1.2f),
)

private val MyLinuxShapes = Shapes(
    extraSmall = RoundedCornerShape(9.dp),
    small = RoundedCornerShape(13.dp),
    medium = RoundedCornerShape(16.dp),
    large = RoundedCornerShape(20.dp),
    extraLarge = RoundedCornerShape(26.dp),
)

private fun materialSchemeFor(c: Colors): ColorScheme = if (c.dark) {
    darkColorScheme(
        primary = c.accent, onPrimary = c.accentInk,
        primaryContainer = mix(c.accent, c.surface, 0.18f), onPrimaryContainer = c.ink,
        secondary = c.ink2, onSecondary = c.background,
        secondaryContainer = c.surface3, onSecondaryContainer = c.ink,
        tertiary = c.ink2, onTertiary = c.background,
        background = c.background, onBackground = c.ink,
        surface = c.background, onSurface = c.ink,
        surfaceVariant = c.surface2, onSurfaceVariant = c.ink2,
        surfaceTint = Color.Transparent,
        surfaceContainerLowest = c.background, surfaceContainerLow = c.surface,
        surfaceContainer = c.surface, surfaceContainerHigh = c.surface2, surfaceContainerHighest = c.surface3,
        outline = mix(Color.White, c.surface, 0.14f), outlineVariant = mix(Color.White, c.surface, 0.07f),
        error = c.danger, onError = c.background,
        errorContainer = mix(c.danger, c.surface2, 0.18f), onErrorContainer = c.danger,
        inverseSurface = c.ink, inverseOnSurface = c.background, inversePrimary = c.background,
        scrim = Color.Black,
    )
} else {
    lightColorScheme(
        primary = c.accent, onPrimary = c.accentInk,
        primaryContainer = mix(c.accent, c.surface, 0.12f), onPrimaryContainer = c.ink,
        secondary = c.ink2, onSecondary = c.surface,
        secondaryContainer = c.surface3, onSecondaryContainer = c.ink,
        tertiary = c.ink2, onTertiary = c.surface,
        background = c.background, onBackground = c.ink,
        surface = c.background, onSurface = c.ink,
        surfaceVariant = c.surface2, onSurfaceVariant = c.ink2,
        surfaceTint = Color.Transparent,
        surfaceContainerLowest = c.surface, surfaceContainerLow = c.surface,
        surfaceContainer = c.surface, surfaceContainerHigh = c.surface2, surfaceContainerHighest = c.surface3,
        outline = mix(Color(0xFF0F172A), c.surface, 0.16f), outlineVariant = mix(Color(0xFF0F172A), c.surface, 0.08f),
        error = Color(0xFFD64545), onError = Color.White,
        errorContainer = mix(c.danger, c.surface2, 0.16f), onErrorContainer = Color(0xFFB42318),
        inverseSurface = c.ink, inverseOnSurface = c.surface, inversePrimary = c.surface,
        scrim = Color.Black,
    )
}

@Composable
fun MyLinuxTheme(theme: Theme = Theme.Dark, accent: Accent = Accent.Blue, content: @Composable () -> Unit) {
    val c = remember(theme, accent) { colorsFor(theme, accent) }
    CompositionLocalProvider(LocalColors provides c) {
        MaterialTheme(colorScheme = materialSchemeFor(c), typography = MyLinuxTypography, shapes = MyLinuxShapes, content = content)
    }
}
