package io.github.emersonlimaa.mylinux

import androidx.activity.ComponentActivity
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import io.github.emersonlimaa.mylinux.data.Theme
import io.github.emersonlimaa.mylinux.net.FieldChoice
import io.github.emersonlimaa.mylinux.net.ProviderField
import io.github.emersonlimaa.mylinux.net.ProviderKind
import io.github.emersonlimaa.mylinux.ui.AddDeviceSheet
import io.github.emersonlimaa.mylinux.ui.ConnectionForm
import io.github.emersonlimaa.mylinux.ui.FILL_FIELD
import io.github.emersonlimaa.mylinux.ui.MyLinuxTheme
import io.github.emersonlimaa.mylinux.ui.NO_KINDS
import io.github.emersonlimaa.mylinux.ui.SIGN_IN_ON_PC
import io.github.emersonlimaa.mylinux.ui.SmarthomeActions
import io.github.emersonlimaa.mylinux.ui.fieldTitle
import io.github.emersonlimaa.mylinux.ui.missingFields
import io.github.emersonlimaa.mylinux.ui.sentValues
import io.github.emersonlimaa.mylinux.ui.startingValues
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class AddDeviceTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()

    private val tuya = ProviderKind(
        "tuya", "Tuya / Smart Life",
        fields = listOf(
            ProviderField("name", "Nome", placeholder = "Luz da sala"),
            ProviderField("local_key", "Chave local", secret = true),
            ProviderField("version", "Versão do protocolo", ProviderField.CHOICE,
                choices = listOf(FieldChoice("3.3", "3.3"), FieldChoice("3.4", "3.4"))),
            ProviderField("room", "Cômodo", required = false),
        ),
    )
    private val alexa = ProviderKind("alexa", "Conta Alexa", signIn = true)

    private val added = mutableListOf<Pair<String, Map<String, String>>>()
    private var loads = 0
    private var closed = 0
    private var connections by mutableStateOf(Connections())

    private fun showSheet(kinds: List<ProviderKind>?) {
        connections = Connections(kinds = kinds)
        val actions = SmarthomeActions(
            loadKinds = { loads++ },
            add = { kind, values, done -> added += kind to values; done() },
        )
        compose.setContent { MyLinuxTheme(theme = Theme.Dark) { AddDeviceSheet(connections, actions, close = { closed++ }) } }
    }

    private fun field(label: String) = compose.onNode(hasSetTextAction() and hasContentDescription(label))

    @Test
    fun theFormStartsOnTheFirstChoiceAndTrimsWhatItSends() {
        assertEquals(mapOf("version" to "3.3"), startingValues(tuya))
        assertEquals("Cômodo (opcional)", fieldTitle(tuya.fields[3]))
        assertEquals("Nome", fieldTitle(tuya.fields[0]))
        val typed = mapOf("name" to "  Luz  ", "local_key" to " ", "version" to "3.4", "unknown" to "x")
        assertEquals(setOf("local_key"), missingFields(tuya, typed))
        assertEquals(mapOf("name" to "Luz", "local_key" to "", "version" to "3.4", "room" to ""), sentValues(tuya, typed))
    }

    @Test
    fun missingFieldsShowOnlyAfterTheFirstTry() {
        val form = ConnectionForm(tuya)
        assertEquals(emptySet<String>(), form.missing)
        assertNull(form.submit())
        assertEquals(setOf("name", "local_key"), form.missing)
        form.set("name", "Luz da sala")
        form.set("local_key", "abc123")
        assertEquals(emptySet<String>(), form.missing)
        assertEquals(mapOf("name" to "Luz da sala", "local_key" to "abc123", "version" to "3.3", "room" to ""), form.submit())
    }

    @Test
    fun pickingAKindFillingAndConnectingSendsTheValues() {
        showSheet(listOf(alexa, tuya))
        compose.waitForIdle()
        assertEquals(1, loads)
        compose.onNodeWithText("Tuya / Smart Life").performClick()
        compose.onNodeWithText("Conectar").performClick()
        compose.onAllNodesWithText(FILL_FIELD).assertCountEquals(2)
        assertEquals(emptyList<Pair<String, Map<String, String>>>(), added)
        field("Nome").performTextInput("Luz da sala")
        field("Chave local").performTextInput("abc123")
        compose.onNodeWithText("3.4").performScrollTo().performClick()
        compose.onNodeWithText("Conectar").performClick()
        val expected = mapOf("name" to "Luz da sala", "local_key" to "abc123", "version" to "3.4", "room" to "")
        assertEquals(listOf("tuya" to expected), added)
        assertEquals(1, closed)
    }

    @Test
    fun thePcErrorShowsUnderTheFormAfterTrying() {
        showSheet(listOf(tuya))
        compose.onNodeWithText("Conexão").assertExists()
        connections = Connections(kinds = listOf(tuya), error = "Sem resposta do aparelho.")
        compose.waitForIdle()
        compose.onNodeWithText("Sem resposta do aparelho.").assertDoesNotExist()
        compose.onNodeWithText("Conectar").performClick()
        compose.onNodeWithText("Sem resposta do aparelho.").performScrollTo().assertExists()
        connections = connections.copy(adding = true)
        compose.onNodeWithText("Conectando…").assertExists()
    }

    @Test
    fun alexaIsAddedOnThePc() {
        showSheet(listOf(alexa, tuya))
        compose.onNodeWithText("Entre pelo MyLinux no PC").assertExists()
        compose.onNodeWithText("Conta Alexa").performClick()
        compose.onNodeWithText(SIGN_IN_ON_PC).assertExists()
        compose.onNodeWithText("Conectar").assertDoesNotExist()
        compose.onNodeWithText("Trocar").performClick()
        compose.onNodeWithText("Tuya / Smart Life").assertExists()
    }

    @Test
    fun withoutKindsItSaysSo() {
        showSheet(emptyList())
        compose.onNodeWithText(NO_KINDS).assertExists()
    }
}
