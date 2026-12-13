package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AddPhotoAlternate
import androidx.compose.material.icons.outlined.DarkMode
import androidx.compose.material.icons.outlined.Palette
import androidx.compose.material.icons.outlined.Shuffle
import androidx.compose.material.icons.outlined.Wallpaper
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.net.ColorOptions
import io.github.emersonlimaa.mylinux.net.Look
import io.github.emersonlimaa.mylinux.net.Palette
import io.github.emersonlimaa.mylinux.net.ThemeState
import io.github.emersonlimaa.mylinux.net.Wallpapers

internal const val FOLLOWS_WALLPAPER = "wallpaper"
internal const val THEME_IMAGE_KEY = "theme"
internal const val WALLPAPER_IMAGE_KEY = "wallpaper"
private const val PALETTES_PER_ROW = 4

data class VisualActions(
    val dark: (Boolean) -> Unit = {},
    val applyLook: (Look) -> Unit = {},
    val palette: (String) -> Unit = {},
    val follow: (Boolean) -> Unit = {},
    val variant: (String) -> Unit = {},
    val intensity: (Int) -> Unit = {},
    val reset: () -> Unit = {},
)

data class WallpaperActions(
    val use: (String) -> Unit = {},
    val next: () -> Unit = {},
    val rotation: (Boolean) -> Unit = {},
    val upload: () -> Unit = {},
)

internal val ThemeState.followsWallpaper: Boolean
    get() = source == FOLLOWS_WALLPAPER

internal fun lookImageKey(look: Look) = "$THEME_IMAGE_KEY:${look.id}"

internal fun wallpaperImageKey(name: String) = "$WALLPAPER_IMAGE_KEY:$name"

@Composable
fun VisualArea(section: AreaSection?, data: Data, actions: Actions, open: (Sheet) -> Unit) {
    if (section == AreaSection.VisualWallpapers) WallpapersSection(data, actions.wallpapers) else ThemesSection(data, actions.visual, open)
}

@Composable
private fun ThemesSection(data: Data, actions: VisualActions, open: (Sheet) -> Unit) {
    val state = data.state ?: return
    val theme = state.theme
    ScrollingArea {
        Block(Modifier.fillMaxWidth()) {
            Column {
                ListRow(
                    if (theme.applied) "Tema do MyLinux" else "Padrão do Ubuntu",
                    sub = if (theme.followsWallpaper) "Cores tiradas do papel de parede" else currentPaletteText(theme, data.options),
                    leading = { Swatch(hexColor(theme.accent), hexColor(theme.tone), 36.dp) },
                )
                ListRow(
                    "Modo escuro",
                    sub = "No PC inteiro",
                    icon = Icons.Outlined.DarkMode,
                    first = false,
                    trailing = { ToggleSwitch(theme.dark, actions.dark, "Modo escuro no PC") },
                )
            }
        }
        LooksBlock(data.looks, open)
        ColorsBlock(theme, data.options, actions)
    }
}

private fun currentPaletteText(theme: ThemeState, options: ColorOptions?): String? =
    options?.palettes?.firstOrNull { it.id == theme.palette }?.let { "Paleta ${it.name}" }

@Composable
private fun LooksBlock(looks: List<Look>?, open: (Sheet) -> Unit) {
    Block(Modifier.fillMaxWidth()) {
        BlockHeader("Temas prontos", Icons.Outlined.Palette, info = "Cores, barra, dock, widgets e papel de parede do PC de uma vez.")
        when {
            looks == null -> LoadingIndicator()
            looks.isEmpty() -> Empty("Nenhum tema pronto no PC.")
            else -> TwoColumnGrid(looks) { look, modifier -> LookTile(look, modifier) { open(Sheet.Theme(look.id)) } }
        }
    }
}

@Composable
private fun ColorsBlock(theme: ThemeState, options: ColorOptions?, actions: VisualActions) {
    val following = theme.followsWallpaper
    Block(Modifier.fillMaxWidth()) {
        BlockHeader("Cores", action = "Voltar ao padrão", onAction = actions.reset)
        ListRow(
            "Seguir o papel de parede",
            sub = "Cada troca de fundo refaz as cores",
            trailing = { ToggleSwitch(following, actions.follow, "Seguir o papel de parede") },
        )
        when {
            following -> options?.let { ModePills(it.variants.map { v -> v.id to v.name }, theme.variant) { id -> actions.variant(id) } }
            options == null -> LoadingIndicator()
            else -> {
                PaletteGrid(options.palettes, theme.palette, actions.palette)
                IntensityRow(theme.intensity, actions.intensity)
            }
        }
    }
}

@Composable
private fun PaletteGrid(palettes: List<Palette>, current: String, onPick: (String) -> Unit) {
    val c = colors
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        palettes.chunked(PALETTES_PER_ROW).forEach { row ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                row.forEach { palette ->
                    val chosen = current == palette.id
                    Column(
                        Modifier.weight(1f).clip(RoundedCornerShape(14.dp)).clickable(role = Role.RadioButton) { onPick(palette.id) }.padding(vertical = 6.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Swatch(hexColor(palette.accent), hexColor(palette.tone), 44.dp, selected = chosen)
                        Text(
                            palette.name,
                            style = MaterialTheme.typography.labelMedium,
                            color = if (chosen) c.ink else c.ink2,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            textAlign = TextAlign.Center,
                        )
                    }
                }
                repeat(PALETTES_PER_ROW - row.size) { Spacer(Modifier.weight(1f)) }
            }
        }
    }
}

@Composable
private fun IntensityRow(intensity: Int, onChange: (Int) -> Unit) {
    var level by remember(intensity) { mutableFloatStateOf(intensity.toFloat()) }
    Column {
        ListRow("Intensidade do tom", sub = "Quanto o tom tinge os fundos cinzas", data = "${level.toInt()}%")
        AdjustSlider(level, { level = it }, { onChange(level.toInt()) }, 0f..100f, "Intensidade do tom")
    }
}

@Composable
private fun LookTile(look: Look, modifier: Modifier, onClick: () -> Unit) {
    val c = colors
    val shape = RoundedCornerShape(16.dp)
    Column(
        modifier.clip(shape).background(c.surface2).border(1.dp, c.border, shape).clickable(role = Role.Button, onClick = onClick)
            .semantics { contentDescription = "Tema ${look.name}" },
    ) {
        RemoteImage(lookImageKey(look), Modifier.fillMaxWidth().aspectRatio(16f / 10f))
        Text(
            look.name,
            style = MaterialTheme.typography.titleSmall.copy(fontSize = 13.5.sp),
            color = c.ink,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
        )
    }
}

@Composable
fun ThemeSheet(id: String, data: Data, actions: Actions, close: () -> Unit) {
    val look = data.looks?.firstOrNull { it.id == id }
    if (look == null) {
        BaseSheet("Tema", close) { Empty("Este tema não está mais no PC.") }
        return
    }
    BaseSheet(
        "Aplicar ${look.name}?",
        close,
        footer = {
            ActionButton("Agora não", close, Modifier.weight(1f))
            ActionButton("Aplicar", { close(); actions.visual.applyLook(look) }, Modifier.weight(1f), type = ButtonType.Filled)
        },
    ) {
        RemoteImage(lookImageKey(look), Modifier.fillMaxWidth().aspectRatio(16f / 9f).clip(RoundedCornerShape(16.dp)))
        Text(
            look.description.ifBlank { "Muda cores, barra, dock, widgets e papel de parede do PC." } + " No PC, \"Voltar ao anterior\" desfaz.",
            style = MaterialTheme.typography.bodyLarge,
            color = colors.ink2,
        )
    }
}

@Composable
private fun WallpapersSection(data: Data, actions: WallpaperActions) {
    val wallpapers = data.wallpapers
    ScrollingArea {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            ActionButton("Foto do celular", actions.upload, Modifier.weight(1f), type = ButtonType.Filled, icon = Icons.Outlined.AddPhotoAlternate)
            ActionButton("Próximo", actions.next, Modifier.weight(1f), icon = Icons.Outlined.Shuffle)
        }
        if (wallpapers == null) {
            LoadingIndicator()
            return@ScrollingArea
        }
        Block(Modifier.fillMaxWidth()) {
            ListRow(
                "Trocar sozinho",
                sub = "A cada ${wallpapers.interval} min, com as imagens da pasta",
                trailing = { ToggleSwitch(wallpapers.autoRotate, actions.rotation, "Trocar sozinho") },
            )
        }
        FolderImages(wallpapers, data.state?.wallpaper?.current.orEmpty(), actions)
    }
}

@Composable
private fun FolderImages(wallpapers: Wallpapers, current: String, actions: WallpaperActions) {
    var showAll by rememberSaveable { mutableStateOf(false) }
    Block(Modifier.fillMaxWidth()) {
        BlockHeader("Na pasta do PC · ${wallpapers.images.size}", Icons.Outlined.Wallpaper, info = "A pasta ${wallpapers.folder}. Um toque põe a imagem no PC.")
        if (wallpapers.images.isEmpty()) {
            Empty("A pasta ${wallpapers.folder} ainda não tem imagens. Mande uma foto do celular.")
            return@Block
        }
        val shown = wallpapers.images.collapsed(showAll, limit = 10, preview = 8)
        TwoColumnGrid(shown) { name, modifier -> WallpaperTile(name, name == current, modifier) { actions.use(name) } }
        if (shown.size < wallpapers.images.size) SeeMore(wallpapers.images.size - shown.size) { showAll = true }
    }
}

@Composable
private fun WallpaperTile(name: String, inUse: Boolean, modifier: Modifier, onClick: () -> Unit) {
    val shape = RoundedCornerShape(14.dp)
    RemoteImage(
        wallpaperImageKey(name),
        modifier.aspectRatio(16f / 10f).clip(shape)
            .let { if (inUse) it.border(2.dp, colors.accent, shape) else it }
            .clickable(role = Role.Button, onClick = onClick)
            .semantics { contentDescription = if (inUse) "$name, em uso" else name },
    )
}

@Composable
fun Swatch(accent: Color, tone: Color, size: Dp, selected: Boolean = false) {
    val ring = MaterialTheme.colorScheme.onSurface
    Canvas(
        Modifier.size(size).clip(CircleShape).background(tone).let {
            if (selected) it.border(3.dp, ring, CircleShape) else it
        },
    ) {
        drawArc(accent, startAngle = 135f, sweepAngle = 180f, useCenter = true, topLeft = Offset.Zero, size = Size(this.size.width, this.size.height))
    }
}
