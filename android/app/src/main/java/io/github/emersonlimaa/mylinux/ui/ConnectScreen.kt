package io.github.emersonlimaa.mylinux.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Computer
import androidx.compose.material.icons.rounded.WifiFind
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.PairingStep
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.net.FoundPc

@Composable
fun ConnectScreen(
    found: List<FoundPc>,
    pairing: PairingStep?,
    onPick: (FoundPc) -> Unit,
    onAddress: (host: String, port: Int) -> Unit,
    onCode: (String) -> Unit,
    onCancel: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 32.dp),
        verticalArrangement = Arrangement.spacedBy(24.dp),
    ) {
        Intro()
        FoundPcsSection(found, onPick)
        AddressSection(onAddress)
    }
    when (pairing) {
        is PairingStep.Contacting -> ContactingDialog(pairing.pcName, onCancel)
        is PairingStep.AskingCode -> CodeDialog(pairing, onCode, onCancel)
        null -> Unit
    }
}

@Composable
private fun Intro() {
    Column(Modifier.padding(horizontal = 4.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("MyLinux", style = MaterialTheme.typography.headlineLarge)
        Text(
            "Controle o MyLinux do PC por aqui. No PC, abra o MyLinux, vá em Controle remoto e ligue " +
                "\"Deixar o celular controlar este PC\". O celular precisa estar no mesmo Wi-Fi.",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun FoundPcsSection(found: List<FoundPc>, onPick: (FoundPc) -> Unit) {
    Section(
        "PCs na rede",
        action = {
            if (found.isEmpty()) {
                CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        },
    ) {
        if (found.isEmpty()) {
            Line(
                "Procurando…",
                "Se não aparecer, confira se o firewall do PC libera a porta (o comando está na página " +
                    "Controle remoto do MyLinux) ou digite o endereço abaixo.",
                leading = { Icon(Icons.Rounded.WifiFind, contentDescription = null) },
            )
        }
        found.forEachIndexed { index, pc ->
            if (index > 0) LineDivider()
            Line(
                pc.name,
                "${pc.host}:${pc.port}",
                leading = { Icon(Icons.Rounded.Computer, contentDescription = null) },
                onClick = { onPick(pc) },
            )
        }
    }
}

@Composable
private fun AddressSection(onAddress: (host: String, port: Int) -> Unit) {
    var address by rememberSaveable { mutableStateOf("") }
    Section("Endereço do PC") {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            OutlinedTextField(
                value = address,
                onValueChange = { address = it },
                placeholder = { Text("ex.: 192.168.1.20") },
                singleLine = true,
                shape = MaterialTheme.shapes.medium,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Go),
                modifier = Modifier.fillMaxWidth(),
            )
            val parsed = MyLinuxClient.parseAddress(address)
            PrimaryButton("Conectar", { parsed?.let { onAddress(it.first, it.second) } }, Modifier.fillMaxWidth(), enabled = parsed != null)
        }
    }
}

@Composable
private fun ContactingDialog(pcName: String, onCancel: () -> Unit) {
    AlertDialog(
        onDismissRequest = onCancel,
        confirmButton = {},
        dismissButton = { TextButton(onClick = onCancel) { Text("Cancelar") } },
        title = { Text("Falando com $pcName") },
        text = {
            Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(Modifier.size(24.dp))
                Spacer(Modifier.size(16.dp))
                Text("Pedindo um código ao PC…")
            }
        },
    )
}

@Composable
private fun CodeDialog(step: PairingStep.AskingCode, onCode: (String) -> Unit, onCancel: () -> Unit) {
    var code by remember { mutableStateOf("") }
    val complete = code.count(Char::isDigit) == 6
    AlertDialog(
        onDismissRequest = onCancel,
        title = { Text("Código do PC") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("Apareceu uma notificação no PC (${step.pcName}) com um código de 6 números. Digite aqui:")
                OutlinedTextField(
                    value = code,
                    onValueChange = { value -> code = value.filter(Char::isDigit).take(6) },
                    singleLine = true,
                    enabled = !step.checking,
                    isError = step.error != null,
                    supportingText = step.error?.let { { Text(it) } },
                    textStyle = MaterialTheme.typography.headlineSmall.copy(fontFamily = FontFamily.Monospace, letterSpacing = 6.sp),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword, imeAction = ImeAction.Done),
                    modifier = Modifier.fillMaxWidth(),
                )
                Text(
                    "Confira se a página Controle remoto do PC mostra esta impressão digital:",
                    style = MaterialTheme.typography.bodySmall,
                )
                Text(
                    step.shortFingerprint,
                    fontFamily = FontFamily.Monospace,
                    fontWeight = FontWeight.Bold,
                    style = MaterialTheme.typography.titleMedium,
                )
                if (step.checking) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                        Spacer(Modifier.size(8.dp))
                        Text("Conferindo…", style = MaterialTheme.typography.bodySmall)
                    }
                }
                Spacer(Modifier.height(0.dp))
            }
        },
        confirmButton = {
            Button(onClick = { onCode(code) }, enabled = complete && !step.checking) { Text("Parear") }
        },
        dismissButton = { TextButton(onClick = onCancel) { Text("Cancelar") } },
    )
}
