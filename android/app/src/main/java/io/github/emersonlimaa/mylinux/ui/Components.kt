package io.github.emersonlimaa.mylinux.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Popup
import androidx.compose.ui.window.PopupProperties
import java.util.Locale

private val BlockShape = RoundedCornerShape(20.dp)
private val ButtonShape = RoundedCornerShape(13.dp)
private val SmallButtonShape = RoundedCornerShape(11.dp)

val AreaInset = PaddingValues(start = 16.dp, end = 16.dp, top = 10.dp, bottom = 112.dp)

val BlockSpacing = 12.dp

private fun Modifier.clickableIf(onClick: (() -> Unit)?): Modifier =
    if (onClick != null) clickable(onClick = onClick) else this

@Composable
fun SupportingText(text: String, modifier: Modifier = Modifier, lines: Int = Int.MAX_VALUE, center: Boolean = false) {
    Text(
        text,
        style = MaterialTheme.typography.bodySmall,
        color = colors.ink2,
        maxLines = lines,
        overflow = TextOverflow.Ellipsis,
        textAlign = if (center) TextAlign.Center else null,
        modifier = modifier,
    )
}

@Composable
fun Dot(color: Color, size: Dp = 8.dp, halo: Boolean = true) {
    Box(
        Modifier
            .size(size + if (halo) 6.dp else 0.dp)
            .drawBehind {
                if (halo) drawCircle(color.copy(alpha = 0.2f))
                drawCircle(color, radius = size.toPx() / 2)
            },
    )
}

@Composable
fun Spinner(size: Dp = 14.dp) {
    CircularProgressIndicator(Modifier.size(size), color = colors.accent, trackColor = colors.ink3, strokeWidth = 2.dp)
}

@Composable
fun StatusChip(text: String, dot: Color?, onClick: (() -> Unit)?, modifier: Modifier = Modifier) {
    val c = colors
    Row(
        modifier
            .height(36.dp)
            .clip(CircleShape)
            .background(c.surface)
            .border(1.dp, c.border, CircleShape)
            .clickableIf(onClick)
            .padding(start = 12.dp, end = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        if (dot == null) Spinner() else Dot(dot)
        Text(text, style = MaterialTheme.typography.bodySmall.copy(fontWeight = FontWeight.Medium, fontSize = 13.5.sp), color = c.ink2, maxLines = 1)
    }
}

enum class ButtonType { Filled, Soft, Danger, Text }

@Composable
private fun buttonColors(type: ButtonType): Pair<Color, Color> {
    val c = colors
    return when (type) {
        ButtonType.Filled -> c.accent to c.accentInk
        ButtonType.Soft -> c.surface3 to c.ink
        ButtonType.Danger -> mix(c.danger, c.surface2, 0.18f) to c.danger
        ButtonType.Text -> Color.Transparent to c.ink2
    }
}

@Composable
fun ActionButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    type: ButtonType = ButtonType.Soft,
    small: Boolean = false,
    icon: ImageVector? = null,
    enabled: Boolean = true,
) {
    val (fill, ink) = buttonColors(type)
    val shape = if (small) SmallButtonShape else ButtonShape
    val horizontalPadding = when {
        type == ButtonType.Text -> 10.dp
        small -> 14.dp
        else -> 20.dp
    }
    Row(
        modifier
            .height(if (small) 36.dp else 44.dp)
            .clip(shape)
            .background(fill)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .alpha(if (enabled) 1f else 0.5f)
            .padding(horizontal = horizontalPadding),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally),
    ) {
        if (icon != null) Icon(icon, contentDescription = null, tint = ink, modifier = Modifier.size(18.dp))
        Text(
            text,
            style = MaterialTheme.typography.labelLarge.copy(fontSize = if (small) 13.5.sp else 14.5.sp),
            color = ink,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
fun ActionIconButton(
    icon: ImageVector,
    description: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    size: Dp = 40.dp,
    background: Color = Color.Transparent,
    ink: Color = colors.ink2,
    shape: Shape = RoundedCornerShape(12.dp),
    iconSize: Dp = 20.dp,
    enabled: Boolean = true,
) {
    Box(
        modifier
            .size(size)
            .clip(shape)
            .background(background)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .semantics { contentDescription = description },
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, contentDescription = null, tint = if (enabled) ink else ink.copy(alpha = 0.4f), modifier = Modifier.size(iconSize))
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun Block(
    modifier: Modifier = Modifier,
    onClick: (() -> Unit)? = null,
    onLongClick: (() -> Unit)? = null,
    border: Color = colors.border,
    background: (DrawScope.() -> Unit)? = null,
    inset: Dp = 16.dp,
    spacing: Dp = 12.dp,
    description: String? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    val touch = if (onClick != null || onLongClick != null) {
        Modifier.combinedClickable(onClick = onClick ?: {}, onLongClick = onLongClick, role = if (onClick != null) Role.Button else null)
    } else {
        Modifier
    }
    Column(
        modifier
            .clip(BlockShape)
            .background(colors.surface)
            .let { if (background != null) it.drawBehind(background) else it }
            .border(1.dp, border, BlockShape)
            .then(touch)
            .let { if (description != null) it.semantics { contentDescription = description } else it }
            .padding(inset),
        verticalArrangement = Arrangement.spacedBy(spacing),
        content = content,
    )
}

@Composable
fun BlockHeader(
    title: String,
    icon: ImageVector? = null,
    info: String? = null,
    action: String? = null,
    onAction: (() -> Unit)? = null,
    trailing: (@Composable RowScope.() -> Unit)? = null,
) {
    val c = colors
    Row(Modifier.fillMaxWidth().heightIn(min = 24.dp), verticalAlignment = Alignment.CenterVertically) {
        if (icon != null) {
            Icon(icon, contentDescription = null, tint = c.ink2, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(8.dp))
        }
        Row(Modifier.weight(1f), verticalAlignment = Alignment.CenterVertically) {
            Text(
                title,
                style = MaterialTheme.typography.titleSmall,
                color = c.ink2,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f, fill = false),
            )
            if (info != null) {
                Spacer(Modifier.width(4.dp))
                Info(info)
            }
        }
        if (action != null && onAction != null) HeaderAction(action, onAction)
        trailing?.invoke(this)
    }
}

@Composable
private fun HeaderAction(text: String, onClick: () -> Unit) {
    Text(
        text,
        style = MaterialTheme.typography.labelLarge.copy(fontSize = 13.5.sp),
        color = colors.ink2,
        maxLines = 1,
        modifier = Modifier
            .offset(x = 8.dp)
            .clip(RoundedCornerShape(9.dp))
            .clickable(role = Role.Button, onClick = onClick)
            .padding(horizontal = 8.dp, vertical = 6.dp),
    )
}

@Composable
fun Focus(
    label: String,
    title: String,
    modifier: Modifier = Modifier,
    supporting: String? = null,
    danger: Boolean = false,
    labelColor: Color? = null,
    spinning: Boolean = false,
    action: Pair<String, () -> Unit>? = null,
    secondaryAction: Pair<String, () -> Unit>? = null,
) {
    val c = colors
    val tone = if (danger) c.danger else c.accent
    val start = mix(tone, c.surface, if (danger) 0.15f else 0.16f)
    Block(
        modifier.fillMaxWidth(),
        border = mix(tone, c.border, if (danger) 0.26f else 0.22f),
        background = {
            drawRect(Brush.linearGradient(0f to start, 0.6f to c.surface, start = Offset.Zero, end = Offset(size.width, size.height)))
        },
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            if (spinning) Spinner() else Dot(labelColor ?: tone)
            Text(label, style = MaterialTheme.typography.labelMedium.copy(fontWeight = FontWeight.SemiBold, fontSize = 13.sp), color = c.ink2)
        }
        Text(title, style = MaterialTheme.typography.titleLarge.copy(fontSize = 21.sp, lineHeight = 25.sp), color = c.ink)
        if (supporting != null) Text(supporting, style = MaterialTheme.typography.bodyLarge, color = c.ink2)
        if (action != null || secondaryAction != null) {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                action?.let { (text, onClick) -> ActionButton(text, onClick, type = ButtonType.Filled) }
                secondaryAction?.let { (text, onClick) -> ActionButton(text, onClick) }
            }
        }
    }
}

enum class StatusTone { Neutral, Good, Warning, Danger, Accent }

@Composable
fun toneColor(tone: StatusTone): Color = when (tone) {
    StatusTone.Neutral -> colors.ink3
    StatusTone.Good -> colors.good
    StatusTone.Warning -> colors.warning
    StatusTone.Danger -> colors.danger
    StatusTone.Accent -> colors.accent
}

@Composable
fun ListRow(
    name: String,
    modifier: Modifier = Modifier,
    sub: String? = null,
    data: String? = null,
    icon: ImageVector? = null,
    stripe: StatusTone? = null,
    first: Boolean = true,
    arrow: Boolean = false,
    onClick: (() -> Unit)? = null,
    leading: (@Composable () -> Unit)? = null,
    extra: (@Composable () -> Unit)? = null,
    trailing: (@Composable RowScope.() -> Unit)? = null,
) {
    val c = colors
    val stripeColor = stripe?.let { toneColor(it) }
    Box(modifier.fillMaxWidth()) {
        if (!first) Box(Modifier.fillMaxWidth().height(1.dp).background(c.border).align(Alignment.TopStart))
        Row(
            Modifier
                .fillMaxWidth()
                .defaultMinSize(minHeight = 52.dp)
                .clip(RoundedCornerShape(12.dp))
                .clickableIf(onClick)
                .drawBehind { if (stripeColor != null) drawStripe(stripeColor) }
                .padding(start = if (stripeColor != null) 12.dp else 0.dp, top = 8.dp, bottom = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (icon != null) Icon(icon, contentDescription = null, tint = c.ink2, modifier = Modifier.size(20.dp))
            leading?.invoke()
            Column(Modifier.weight(1f)) {
                Text(name, style = MaterialTheme.typography.bodyLarge.copy(fontWeight = FontWeight.Medium), color = c.ink, maxLines = 2, overflow = TextOverflow.Ellipsis)
                if (!sub.isNullOrBlank()) {
                    Text(sub, style = MaterialTheme.typography.bodySmall, color = c.ink2, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                extra?.invoke()
            }
            if (!data.isNullOrBlank()) {
                Text(data, style = MaterialTheme.typography.bodySmall.copy(fontSize = 13.5.sp), color = c.ink2, maxLines = 1)
            }
            trailing?.invoke(this)
            if (arrow) {
                Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, contentDescription = null, tint = c.ink3, modifier = Modifier.size(20.dp))
            }
        }
    }
}

private fun DrawScope.drawStripe(color: Color) {
    drawRoundRect(
        color,
        topLeft = Offset(0f, 12.dp.toPx()),
        size = Size(3.dp.toPx(), size.height - 24.dp.toPx()),
        cornerRadius = CornerRadius(3.dp.toPx()),
    )
}

@Composable
fun SeeMore(count: Int, onClick: () -> Unit) {
    Box(Modifier.fillMaxWidth()) {
        Box(Modifier.fillMaxWidth().height(1.dp).background(colors.border))
        Text(
            "Ver mais $count",
            style = MaterialTheme.typography.labelLarge.copy(fontSize = 13.5.sp),
            color = colors.ink2,
            textAlign = TextAlign.Center,
            modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).clickable(onClick = onClick).padding(vertical = 13.dp),
        )
    }
}

@Composable
fun StatusTag(text: String, tone: StatusTone = StatusTone.Neutral, modifier: Modifier = Modifier) {
    val c = colors
    val (fill, ink) = when (tone) {
        StatusTone.Neutral -> c.surface2 to c.ink2
        StatusTone.Accent -> c.accentSoft to c.accent
        else -> toneColor(tone).let { it.copy(alpha = 0.16f) to it }
    }
    Text(
        text,
        style = MaterialTheme.typography.labelSmall.copy(fontSize = 12.sp),
        color = ink,
        maxLines = 1,
        modifier = modifier.clip(CircleShape).background(fill).padding(horizontal = 9.dp, vertical = 4.dp),
    )
}

@Composable
fun ToggleSwitch(on: Boolean, onChange: (Boolean) -> Unit, description: String, modifier: Modifier = Modifier, enabled: Boolean = true) {
    val c = colors
    val track by animateColorAsState(if (on) c.accent else c.surface3, tween(180), label = "track")
    val knobX by animateDpAsState(if (on) 21.dp else 3.dp, tween(180), label = "knob")
    Box(
        modifier
            .size(width = 46.dp, height = 28.dp)
            .clip(RoundedCornerShape(14.dp))
            .background(track)
            .toggleable(value = on, enabled = enabled, role = Role.Switch, onValueChange = onChange)
            .semantics { contentDescription = description }
            .alpha(if (enabled) 1f else 0.5f),
    ) {
        Box(Modifier.offset(x = knobX, y = 3.dp).size(22.dp).shadow(2.dp, CircleShape).background(Color.White, CircleShape))
    }
}

@Composable
fun <T> SegmentedControl(
    options: List<Pair<T, String>>,
    chosen: T,
    onChoose: (T) -> Unit,
    modifier: Modifier = Modifier,
    fill: Boolean = false,
    accented: Boolean = false,
) {
    Row(
        modifier.clip(RoundedCornerShape(12.dp)).background(colors.surface2).padding(3.dp).selectableGroup(),
        horizontalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        options.forEach { (value, label) ->
            val selected = value == chosen
            Segment(label, selected, fill, accented, if (fill) Modifier.weight(1f) else Modifier) { if (!selected) onChoose(value) }
        }
    }
}

@Composable
private fun Segment(label: String, selected: Boolean, fill: Boolean, accented: Boolean, modifier: Modifier, onClick: () -> Unit) {
    val c = colors
    val shape = RoundedCornerShape(9.dp)
    val selectedFill = if (accented) c.accentSoft else c.surface
    val selectedInk = if (accented) c.accent else c.ink
    Box(
        modifier
            .height(32.dp)
            .let { if (selected && !accented) it.shadow(1.dp, shape) else it }
            .clip(shape)
            .background(if (selected) selectedFill else Color.Transparent)
            .selectable(selected = selected, role = Role.RadioButton, onClick = onClick)
            .padding(horizontal = if (fill) 4.dp else 11.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label,
            style = MaterialTheme.typography.labelMedium.copy(fontSize = if (fill) 12.5.sp else 13.sp, fontWeight = FontWeight.SemiBold),
            color = if (selected) selectedInk else c.ink2,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
fun Info(text: String) {
    var expanded by remember { mutableStateOf(false) }
    val c = colors
    Box {
        ActionIconButton(Icons.Outlined.Info, "Saber mais", { expanded = !expanded }, size = 28.dp, iconSize = 16.dp, ink = c.ink3, shape = CircleShape)
        if (expanded) {
            Popup(
                alignment = Alignment.TopStart,
                offset = IntOffset(0, 90),
                onDismissRequest = { expanded = false },
                properties = PopupProperties(focusable = true),
            ) {
                Text(
                    text,
                    style = MaterialTheme.typography.bodySmall,
                    color = c.background,
                    modifier = Modifier
                        .widthIn(max = 280.dp)
                        .shadow(12.dp, RoundedCornerShape(12.dp))
                        .clip(RoundedCornerShape(12.dp))
                        .background(c.ink)
                        .clickable { expanded = false }
                        .padding(horizontal = 12.dp, vertical = 10.dp),
                )
            }
        }
    }
}

@Composable
fun Ring(label: String, value: Int, modifier: Modifier = Modifier, size: Dp = 74.dp, text: String = "$value%", detail: String? = null) {
    val c = colors
    val hot = value >= 80
    Column(modifier, horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Box(Modifier.size(size), contentAlignment = Alignment.Center) {
            Canvas(Modifier.size(size)) {
                val stroke = this.size.minDimension * 7f / 72f
                val radius = this.size.minDimension * 30f / 72f
                drawCircle(c.surface3, radius = radius, style = Stroke(stroke))
                drawArc(
                    if (hot) c.warning else c.accent,
                    startAngle = -90f,
                    sweepAngle = 360f * (value.coerceIn(0, 100) / 100f),
                    useCenter = false,
                    topLeft = Offset(center.x - radius, center.y - radius),
                    size = Size(radius * 2, radius * 2),
                    style = Stroke(stroke, cap = StrokeCap.Round),
                )
            }
            Text(text, style = MaterialTheme.typography.titleMedium.copy(fontSize = 17.sp, fontWeight = FontWeight.Bold, fontFeatureSettings = "tnum"), color = c.ink)
        }
        Text(label, style = MaterialTheme.typography.labelMedium, color = c.ink2, maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (!detail.isNullOrEmpty()) {
            Text(detail, style = MaterialTheme.typography.labelSmall.copy(fontFeatureSettings = "tnum"), color = c.ink3,
                maxLines = 1, modifier = Modifier.offset(y = (-3).dp))
        }
    }
}

fun usedOfTotal(used: Long, total: Long, short: Boolean = false): String {
    if (total <= 0) return ""
    val gigabyte = 1_000_000_000.0
    val (unit, base) = if (total >= 2000 * gigabyte) "TB" to 1000 * gigabyte else "GB" to gigabyte
    val decimals = if (total / base < 100) 1 else 0
    fun amount(bytes: Long) = String.format(Locale.ROOT, "%.${decimals}f", bytes / base).replace('.', ',').removeSuffix(",0")
    return "${amount(used)}${if (short) "/" else " de "}${amount(total)} $unit"
}

@Composable
fun LevelMeter(fraction: Float, modifier: Modifier = Modifier, color: Color = colors.accent, height: Dp = 6.dp) {
    val shape = RoundedCornerShape(height / 2)
    Box(modifier.fillMaxWidth().height(height).clip(shape).background(colors.surface3)) {
        Box(Modifier.fillMaxWidth(fraction.coerceIn(0f, 1f)).height(height).clip(shape).background(color))
    }
}

@Composable
fun BigNumber(number: String, suffix: String? = null, modifier: Modifier = Modifier) {
    val c = colors
    Row(modifier, verticalAlignment = Alignment.Bottom) {
        Text(number, style = MaterialTheme.typography.displaySmall.copy(fontFeatureSettings = "tnum"), color = c.ink)
        if (suffix != null) {
            Text(suffix, style = MaterialTheme.typography.bodyLarge.copy(fontWeight = FontWeight.SemiBold), color = c.ink2, modifier = Modifier.padding(start = 4.dp, bottom = 3.dp))
        }
    }
}

@Composable
fun Scene(name: String, sub: String, icon: ImageVector, active: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier, minHeight: Dp = 96.dp) {
    val c = colors
    val shape = RoundedCornerShape(16.dp)
    Column(
        modifier
            .defaultMinSize(minHeight = minHeight)
            .clip(shape)
            .background(if (active) c.accentSoft else c.surface2)
            .border(1.dp, if (active) c.accent.copy(alpha = 0.4f) else Color.Transparent, shape)
            .clickable(role = Role.Button, onClick = onClick)
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Icon(icon, contentDescription = null, tint = if (active) c.accent else c.ink2, modifier = Modifier.size(20.dp))
        Column {
            Text(name, style = MaterialTheme.typography.titleMedium.copy(fontSize = 14.5.sp), color = c.ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (sub.isNotEmpty()) Text(sub, style = MaterialTheme.typography.labelMedium, color = if (active) c.accent else c.ink2, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
fun <T> TwoColumnGrid(items: List<T>, modifier: Modifier = Modifier, spacing: Dp = 10.dp, cell: @Composable (T, Modifier) -> Unit) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(spacing)) {
        items.chunked(2).forEach { pair ->
            Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(spacing)) {
                pair.forEach { cell(it, Modifier.weight(1f).fillMaxHeight()) }
                if (pair.size == 1) Spacer(Modifier.weight(1f))
            }
        }
    }
}

@Composable
fun Empty(text: String, modifier: Modifier = Modifier) {
    Text(
        text,
        style = MaterialTheme.typography.bodyLarge,
        color = colors.ink2,
        textAlign = TextAlign.Center,
        modifier = modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 22.dp),
    )
}

@Composable
fun LoadingIndicator(modifier: Modifier = Modifier) {
    Box(modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) { Spinner(24.dp) }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AdjustSlider(
    value: Float,
    onValueChange: (Float) -> Unit,
    onRelease: () -> Unit,
    range: ClosedFloatingPointRange<Float>,
    description: String,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
) {
    val c = colors
    Slider(
        value = value,
        onValueChange = onValueChange,
        onValueChangeFinished = onRelease,
        valueRange = range,
        enabled = enabled,
        modifier = modifier.semantics { contentDescription = description },
        thumb = {
            Box(Modifier.size(20.dp).shadow(2.dp, CircleShape).background(Color.White, CircleShape).border(1.dp, c.border2, CircleShape))
        },
        track = { state ->
            val fraction = ((state.value - state.valueRange.start) / (state.valueRange.endInclusive - state.valueRange.start)).coerceIn(0f, 1f)
            Canvas(Modifier.fillMaxWidth().height(6.dp)) {
                val corner = CornerRadius(size.height / 2)
                drawRoundRect(c.surface3, cornerRadius = corner)
                drawRoundRect(if (enabled) c.accent else c.ink3, size = Size(size.width * fraction, size.height), cornerRadius = corner)
            }
        },
    )
}
