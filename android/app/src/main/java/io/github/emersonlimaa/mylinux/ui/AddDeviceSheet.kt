package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.emersonlimaa.mylinux.Connections
import io.github.emersonlimaa.mylinux.net.ProviderField
import io.github.emersonlimaa.mylinux.net.ProviderKind

internal const val ADD_DEVICE = "Adicionar dispositivo"
internal const val SIGN_IN_ON_PC = "Entre na conta Alexa pelo MyLinux no PC."
internal const val SIGN_IN_HOW = "No PC, abra Casa, toque em Adicionar dispositivo e escolha a conta: a Amazon pede a " +
    "senha numa janela de lá."
internal const val FORM_HELP = "Os dados, as senhas e as chaves que você incluir ficam só no PC, num arquivo que só a sua conta lê."
internal const val FILL_FIELD = "Preencha este campo."
internal const val NO_KINDS = "Nenhum tipo de dispositivo disponível no PC."

internal fun fieldTitle(field: ProviderField): String = if (field.required) field.label else "${field.label} (opcional)"

internal fun startingValues(kind: ProviderKind): Map<String, String> =
    kind.fields.filter { it.isChoice }.associate { it.name to it.choices.first().value }

internal fun missingFields(kind: ProviderKind, values: Map<String, String>): Set<String> =
    kind.fields.filter { it.required && values[it.name].isNullOrBlank() }.map { it.name }.toSet()

internal fun sentValues(kind: ProviderKind, values: Map<String, String>): Map<String, String> =
    kind.fields.associate { it.name to values[it.name].orEmpty().trim() }

@Stable
internal class ConnectionForm(val kind: ProviderKind) {
    var values by mutableStateOf(startingValues(kind))
        private set
    var submitted by mutableStateOf(false)
        private set

    val missing: Set<String>
        get() = if (submitted) missingFields(kind, values) else emptySet()

    fun set(name: String, value: String) {
        values = values + (name to value)
    }

    fun submit(): Map<String, String>? {
        submitted = true
        return if (missingFields(kind, values).isEmpty()) sentValues(kind, values) else null
    }
}

@Composable
fun AddDeviceSheet(connections: Connections, actions: SmarthomeActions, close: () -> Unit) {
    LaunchedEffect(Unit) { actions.loadKinds() }
    val kinds = connections.kinds
    var chosen by remember { mutableStateOf<String?>(null) }
    val kind = kinds?.firstOrNull { it.kind == chosen } ?: kinds?.singleOrNull()
    val form = remember(kind) { kind?.let(::ConnectionForm) }
    val connect = {
        val values = form?.submit()
        if (kind != null && values != null) actions.add(kind.kind, values, close)
    }
    BaseSheet(
        ADD_DEVICE,
        close,
        footer = if (kind == null || kind.signIn) null else {
            {
                ActionButton(
                    if (connections.adding) "Conectando…" else "Conectar",
                    connect,
                    Modifier.weight(1f),
                    type = ButtonType.Filled,
                    enabled = !connections.adding,
                )
            }
        },
    ) {
        when {
            kinds == null -> LoadingIndicator()
            kinds.isEmpty() -> Empty(NO_KINDS)
            kind == null || form == null -> KindPicker(kinds) { chosen = it.kind }
            else -> {
                ListRow("Conexão", data = kind.title, trailing = if (kinds.size > 1) {
                    { ActionButton("Trocar", { chosen = null }, type = ButtonType.Text, small = true, enabled = !connections.adding) }
                } else {
                    null
                })
                if (kind.signIn) SignInOnPc() else ConnectionFields(form, enabled = !connections.adding)
                connections.error?.takeIf { form.submitted }?.let { FormError(it) }
            }
        }
    }
}

@Composable
private fun KindPicker(kinds: List<ProviderKind>, onPick: (ProviderKind) -> Unit) {
    SupportingText("O que você quer ligar ao MyLinux?")
    Column {
        kinds.forEachIndexed { i, kind ->
            ListRow(
                kind.title,
                sub = if (kind.signIn) "Entre pelo MyLinux no PC" else null,
                first = i == 0,
                arrow = true,
                onClick = { onPick(kind) },
            )
        }
    }
}

@Composable
private fun SignInOnPc() {
    Text(SIGN_IN_ON_PC, style = MaterialTheme.typography.titleMedium, color = colors.ink)
    SupportingText(SIGN_IN_HOW)
}

@Composable
private fun ConnectionFields(form: ConnectionForm, enabled: Boolean) {
    SupportingText(FORM_HELP)
    form.kind.fields.forEach { field ->
        val value = form.values[field.name].orEmpty()
        val missing = field.name in form.missing
        if (field.isChoice) {
            ChoiceField(field, value, enabled) { form.set(field.name, it) }
        } else {
            FormTextField(field, value, missing, enabled) { form.set(field.name, it) }
        }
    }
}

@Composable
private fun FormTextField(field: ProviderField, value: String, missing: Boolean, enabled: Boolean, onChange: (String) -> Unit) {
    val c = colors
    val shape = RoundedCornerShape(12.dp)
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        SheetSubtitle(fieldTitle(field))
        Box(
            Modifier
                .fillMaxWidth()
                .clip(shape)
                .background(c.surface2)
                .border(1.dp, if (missing) c.danger else c.border, shape)
                .padding(horizontal = 14.dp, vertical = 12.dp),
        ) {
            if (value.isEmpty() && field.placeholder.isNotEmpty()) {
                Text(field.placeholder, style = MaterialTheme.typography.bodyLarge, color = c.ink3, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            BasicTextField(
                value = value,
                onValueChange = onChange,
                enabled = enabled,
                singleLine = true,
                textStyle = MaterialTheme.typography.bodyLarge.copy(color = c.ink),
                cursorBrush = SolidColor(c.accent),
                visualTransformation = if (field.secret) PasswordVisualTransformation() else VisualTransformation.None,
                keyboardOptions = KeyboardOptions(
                    keyboardType = if (field.secret) KeyboardType.Password else KeyboardType.Text,
                    autoCorrectEnabled = false,
                    imeAction = ImeAction.Next,
                ),
                modifier = Modifier.fillMaxWidth().semantics { contentDescription = field.label },
            )
        }
        if (missing) Text(FILL_FIELD, style = MaterialTheme.typography.bodySmall, color = c.danger)
    }
}

@Composable
private fun ChoiceField(field: ProviderField, value: String, enabled: Boolean, onPick: (String) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        SheetSubtitle(fieldTitle(field))
        field.choices.forEachIndexed { i, choice ->
            val chosen = choice.value == value
            ListRow(
                choice.label,
                first = i == 0,
                onClick = if (enabled && !chosen) { { onPick(choice.value) } } else null,
                trailing = if (chosen) { { Icon(Icons.Rounded.Check, contentDescription = "Escolhido", tint = colors.accent) } } else null,
            )
        }
    }
}

@Composable
private fun FormError(text: String) {
    Text(text, style = MaterialTheme.typography.bodyMedium, color = colors.danger)
}
