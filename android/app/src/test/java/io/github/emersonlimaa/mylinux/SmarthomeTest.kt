package io.github.emersonlimaa.mylinux

import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import io.github.emersonlimaa.mylinux.data.Theme
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.net.PcInfo
import io.github.emersonlimaa.mylinux.net.PcState
import io.github.emersonlimaa.mylinux.net.Smarthome
import io.github.emersonlimaa.mylinux.net.SmarthomeAccount
import io.github.emersonlimaa.mylinux.net.SmarthomeCapabilities
import io.github.emersonlimaa.mylinux.net.SmarthomeDevice
import io.github.emersonlimaa.mylinux.net.SmarthomeMode
import io.github.emersonlimaa.mylinux.net.SmarthomeModeOption
import io.github.emersonlimaa.mylinux.net.SmarthomeOption
import io.github.emersonlimaa.mylinux.net.SmarthomeProvider
import io.github.emersonlimaa.mylinux.net.SmarthomeTemperature
import io.github.emersonlimaa.mylinux.net.SystemState
import io.github.emersonlimaa.mylinux.net.ThemeState
import io.github.emersonlimaa.mylinux.net.WallpaperState
import io.github.emersonlimaa.mylinux.ui.Actions
import io.github.emersonlimaa.mylinux.ui.Data
import io.github.emersonlimaa.mylinux.ui.DeviceContent
import io.github.emersonlimaa.mylinux.ui.HomeActions
import io.github.emersonlimaa.mylinux.ui.NO_CONNECTIONS
import io.github.emersonlimaa.mylinux.ui.SIGN_IN_AGAIN
import io.github.emersonlimaa.mylinux.ui.MyLinuxTheme
import io.github.emersonlimaa.mylinux.ui.Sheet
import io.github.emersonlimaa.mylinux.ui.SmarthomeActions
import io.github.emersonlimaa.mylinux.ui.SmarthomeArea
import io.github.emersonlimaa.mylinux.ui.connectionLine
import io.github.emersonlimaa.mylinux.ui.degrees
import io.github.emersonlimaa.mylinux.ui.removeQuestion
import io.github.emersonlimaa.mylinux.ui.selectedColorId
import io.github.emersonlimaa.mylinux.ui.selectedWhiteId
import io.github.emersonlimaa.mylinux.ui.smarthomeColor
import io.github.emersonlimaa.mylinux.ui.toggle
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

private typealias Sent = Triple<String, String, String?>

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class SmarthomeTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()

    private val sent = mutableListOf<Sent>()
    private val actions = SmarthomeActions(act = { device, action, value -> sent += Triple(device.id, action, value) })

    private fun show(content: @Composable () -> Unit) {
        compose.setContent { MyLinuxTheme(theme = Theme.Dark) { content() } }
    }

    private fun showDevice(device: SmarthomeDevice, home: Smarthome) = show {
        Column(Modifier.verticalScroll(rememberScrollState())) { DeviceContent(device, home, actions) }
    }

    private fun showArea(home: Smarthome, opened: MutableList<Sheet> = mutableListOf(), connections: Connections = Connections()) = show {
        SmarthomeArea(
            Data(pcName = "PC", link = Link.Online, state = STATE, smarthome = SmarthomeView.Ready(home), connections = connections),
            Actions(home = HomeActions(smarthome = actions)),
            go = {},
            open = { opened += it },
        )
    }

    @Test
    fun readsWhatThePcSends() {
        val home = MyLinuxClient.JSON.decodeFromString<Smarthome>(
            """{"account": {"linked": true, "needsSignIn": false, "name": "Conta", "domain": "amazon.com.br"},
               "devices": [{"id": "ent-1", "name": "Luz do quarto", "type": "LIGHT", "typeName": "Lâmpada",
                 "manufacturer": "Ekaza", "capabilities": {"brightness": true, "color": true, "white": true},
                 "on": true, "brightness": 80, "color": "#1e88e5", "kelvin": null, "reachable": true, "unknown": 1}],
               "colors": [{"id": "blue", "name": "Azul", "hex": "#1e88e5"}],
               "whites": [{"id": "warm_white", "name": "Quente", "kelvin": 2200, "hex": "#ffb46b"}],
               "error": null}""",
        )
        val lamp = home.devices.single()
        assertEquals(true, lamp.capabilities.color)
        assertEquals("blue", selectedColorId(lamp, home.colors))
        assertNull(selectedWhiteId(lamp, home.whites))
        assertEquals(2200, home.whites.single().kelvin)
    }

    @Test
    fun whiteIsTheNearestToneAndColorsParse() {
        val home = sample()
        assertEquals("soft_white", selectedWhiteId(home.devices[0], home.whites))
        assertEquals("cool_white", selectedWhiteId(home.devices[0].copy(kelvin = 6800), home.whites))
        assertNull(selectedColorId(home.devices[0], home.colors))
        assertEquals("26 °C", degrees(26.0))
        assertEquals("25,5 °C", degrees(25.5))
        assertEquals(Color(0xFF1E88E5), smarthomeColor("#1e88e5"))
        assertNull(smarthomeColor("azul"))
    }

    @Test
    fun theScreenChangesBeforeThePcAnswers() {
        val home = sample()
        val lamp = home.devices[1]
        assertEquals(false, guessSmarthome(lamp, "turn_off", null, home).on)
        val red = guessSmarthome(lamp.copy(on = false), "color", "red", home)
        assertEquals(true, red.on)
        assertEquals("#e53935", red.color)
        val warm = guessSmarthome(lamp, "white", "warm_white", home)
        assertEquals(null, warm.color)
        assertEquals(2200, warm.kelvin)
        assertEquals(35, guessSmarthome(lamp, "brightness", "35", home).brightness)
    }

    @Test
    fun toggleSendsTheOppositeOfTheCurrentState() {
        val home = sample()
        actions.toggle(home.devices[0])
        actions.toggle(home.devices[2])
        assertEquals(listOf(Triple("l1", "turn_off", null), Triple("l3", "turn_on", null)), sent)
    }

    @Test
    fun tapTogglesAndAdjustOpensTheDeviceSheet() {
        val opened = mutableListOf<Sheet>()
        showArea(sample(), opened)
        compose.onNodeWithText("Luz do quarto").performClick()
        compose.onNodeWithText("Luz da cozinha").performClick()
        assertEquals(listOf(Triple("l1", "turn_off", null), Triple("l3", "turn_on", null)), sent)
        compose.onNodeWithText("Abajur").performClick()
        assertEquals(2, sent.size)
        compose.onNodeWithContentDescription("Brilho e cor: Luz da sala").performClick()
        assertEquals(listOf<Sheet>(Sheet.Device("l2")), opened)
    }

    @Test
    fun turnOffAllTurnsOffOnlyTheLitOnes() {
        showArea(sample())
        compose.onNodeWithText("Apagar todas").performClick()
        assertEquals(listOf(Triple("l1", "turn_off", null), Triple("l2", "turn_off", null)), sent)
    }

    @Test
    fun colorAndWhiteGoByTheirIds() {
        val home = sample()
        showDevice(home.devices[1], home)
        compose.onNodeWithContentDescription("Vermelho").performClick()
        compose.onNodeWithContentDescription("Fria").performClick()
        assertEquals(listOf(Triple("l2", "color", "red"), Triple("l2", "white", "cool_white")), sent)
    }

    @Test
    fun airConditionerReadsTemperatureAndModes() {
        val home = MyLinuxClient.JSON.decodeFromString<Smarthome>(
            """{"account": {"linked": true}, "devices": [{"id": "ar", "name": "Ar condicionado da sala",
                 "type": "AIR_CONDITIONER", "typeName": "Ar-condicionado", "manufacturer": "SmartThings",
                 "capabilities": {"brightness": false, "color": false, "white": false, "temperature": true, "modes": true},
                 "on": true, "brightness": null, "color": null, "kelvin": null, "reachable": true,
                 "temperature": {"target": 26.0, "ambient": 26.5, "min": 16, "max": 30},
                 "modes": [{"id": "AC.ACMode", "name": "Modo", "current": "ACMode.cool",
                            "options": [{"id": "ACMode.cool", "name": "Frio"}, {"id": "ACMode.dry", "name": "Seco"}]},
                           {"id": "AC.FanMode", "name": "Ventilação", "current": "FanMode.auto",
                            "options": [{"id": "FanMode.auto", "name": "Auto"}, {"id": "FanMode.low", "name": "Baixa"}]}]}]}""",
        )
        val ac = home.devices.single()
        assertEquals(26.5, ac.temperature?.ambient)
        assertEquals(23.0, guessSmarthome(ac, "temperature", "23", home).temperature?.target)
        assertEquals("FanMode.low", guessSmarthome(ac, "mode", "FanMode.low", home).modes[1].current)
        assertEquals("ACMode.cool", guessSmarthome(ac, "mode", "FanMode.low", home).modes[0].current)
    }

    @Test
    fun airConditionerSendsTemperatureAfterTheLastTapAndModesRightAway() {
        val ac = airConditioner().copy(temperature = SmarthomeTemperature(target = 26.0, ambient = 26.0))
        compose.mainClock.autoAdvance = false
        showDevice(ac, sample())
        compose.onNodeWithContentDescription("1 °C a menos").performClick()
        compose.onNodeWithContentDescription("1 °C a menos").performClick()
        compose.mainClock.advanceTimeBy(300)
        assertEquals(emptyList<Sent>(), sent)
        compose.mainClock.advanceTimeBy(800)
        assertEquals(listOf(Triple("ar", "temperature", "24")), sent)
        compose.onNodeWithText("Baixa").performClick()
        assertEquals(Triple("ar", "mode", "FanMode.low"), sent.last())
    }

    @Test
    fun withoutConnectionsItOffersToAddADevice() {
        val opened = mutableListOf<Sheet>()
        showArea(Smarthome(), opened)
        compose.onNodeWithText(NO_CONNECTIONS).assertExists()
        compose.onNodeWithText("Adicionar dispositivo").performClick()
        assertEquals(listOf<Sheet>(Sheet.AddDevice), opened)
    }

    @Test
    fun anAlexaAccountThatNeedsSignInDoesNotHideTheOtherDevices() {
        val home = sample().copy(account = SmarthomeAccount(linked = true, needsSignIn = true))
        showArea(home)
        compose.onNodeWithText(SIGN_IN_AGAIN).assertExists()
        compose.onNodeWithText("Luz do quarto").assertExists()
    }

    @Test
    fun onlyAnAlexaAccountThatNeedsSignInAsksForItAlone() {
        showArea(Smarthome(account = SmarthomeAccount(linked = false, needsSignIn = true)))
        compose.onNodeWithText(SIGN_IN_AGAIN).assertExists()
        compose.onNodeWithText(NO_CONNECTIONS).assertDoesNotExist()
    }

    @Test
    fun connectionsSayWhatTheyAre() {
        val hue = SmarthomeProvider("hue-1", "hue", "Ponte da sala", "Philips Hue")
        assertEquals("Philips Hue", connectionLine(hue))
        assertNull(connectionLine(hue.copy(name = "Philips Hue")))
        assertEquals("Entre de novo pelo MyLinux no PC", connectionLine(hue.copy(needsSignIn = true)))
        assertEquals("Remover Ponte da sala?", removeQuestion(hue).title)
        assertEquals("Sair", removeQuestion(hue.copy(signIn = true)).button)
    }

    @Test
    fun connectionsAreRemovedAfterConfirming() {
        val removed = mutableListOf<String>()
        val hue = SmarthomeProvider("hue-1", "hue", "Ponte da sala", "Philips Hue")
        val alexa = SmarthomeProvider("alexa-1", "alexa", "Casa", "Conta Alexa", signIn = true, needsSignIn = true)
        val withRemove = SmarthomeActions(remove = { removed += it.id })
        show {
            SmarthomeArea(
                Data(pcName = "PC", link = Link.Online, state = STATE, smarthome = SmarthomeView.Ready(sample()),
                    connections = Connections(providers = listOf(alexa, hue))),
                Actions(home = HomeActions(smarthome = withRemove)),
                go = {},
                open = {},
            )
        }
        compose.onNodeWithText("Entre de novo pelo MyLinux no PC").performScrollTo().assertExists()
        compose.onNodeWithContentDescription("Remover Ponte da sala").performScrollTo().performClick()
        compose.onNodeWithText("Remover Ponte da sala?").assertExists()
        compose.onNodeWithText("Cancelar").performClick()
        assertEquals(emptyList<String>(), removed)
        compose.onNodeWithContentDescription("Remover Casa").performScrollTo().performClick()
        compose.onNodeWithText("Sair da conta Alexa?").assertExists()
        compose.onNodeWithText("Sair").performClick()
        assertEquals(listOf("alexa-1"), removed)
    }

    companion object {
        private val STATE = PcState(
            pc = PcInfo("PC", "1.0.0"),
            theme = ThemeState(applied = true, dark = true, accent = "#3584e4", tone = "#1c71d8", intensity = 30),
            wallpaper = WallpaperState(false, 30),
            system = SystemState(12, 40),
        )

        val COLORS = listOf(
            SmarthomeOption("red", "Vermelho", "#e53935"), SmarthomeOption("orange", "Laranja", "#fb8c00"),
            SmarthomeOption("yellow", "Amarelo", "#fdd835"), SmarthomeOption("green", "Verde", "#43a047"),
            SmarthomeOption("cyan", "Ciano", "#00bcd4"), SmarthomeOption("blue", "Azul", "#1e88e5"),
            SmarthomeOption("purple", "Roxo", "#8e24aa"), SmarthomeOption("magenta", "Magenta", "#d81b60"),
            SmarthomeOption("pink", "Rosa", "#f48fb1"),
        )
        val WHITES = listOf(
            SmarthomeOption("warm_white", "Quente", "#ffb46b", 2200), SmarthomeOption("soft_white", "Suave", "#ffc98f", 2700),
            SmarthomeOption("white", "Neutra", "#ffe8d1", 4000), SmarthomeOption("daylight_white", "Dia", "#fff6ed", 5500),
            SmarthomeOption("cool_white", "Fria", "#e6eeff", 7000),
        )
        private val ALL = SmarthomeCapabilities(brightness = true, color = true, white = true)

        fun airConditioner() = SmarthomeDevice(
            "ar", "Ar condicionado da sala", "AIR_CONDITIONER", "Ar-condicionado", "SmartThings",
            SmarthomeCapabilities(temperature = true, modes = true), on = true,
            temperature = SmarthomeTemperature(target = 24.0, ambient = 26.0),
            modes = listOf(
                SmarthomeMode("AC.ACMode", "Modo", "ACMode.cool", listOf(SmarthomeModeOption("ACMode.cool", "Frio"),
                    SmarthomeModeOption("ACMode.dry", "Seco"), SmarthomeModeOption("ACMode.wind", "Purificar"))),
                SmarthomeMode("AC.FanMode", "Ventilação", "FanMode.auto", listOf(SmarthomeModeOption("FanMode.auto", "Auto"),
                    SmarthomeModeOption("FanMode.low", "Baixa"), SmarthomeModeOption("FanMode.medium", "Média"),
                    SmarthomeModeOption("FanMode.high", "Alta"))),
            ),
        )

        fun sample() = Smarthome(
            account = SmarthomeAccount(linked = true, name = "Conta", domain = "amazon.com.br"),
            devices = listOf(
                SmarthomeDevice("l1", "Luz do quarto", "LIGHT", "Lâmpada", "Ekaza", ALL, on = true, brightness = 80, kelvin = 2700),
                SmarthomeDevice("l2", "Luz da sala", "LIGHT", "Lâmpada", "Ekaza", ALL, on = true, brightness = 45, color = "#1e88e5"),
                SmarthomeDevice("l3", "Luz da cozinha", "LIGHT", "Lâmpada", "Ekaza", ALL, on = false, brightness = 100),
                SmarthomeDevice("p1", "Abajur", "SMARTPLUG", "Tomada", "Ekaza", on = false, reachable = false),
            ),
            colors = COLORS,
            whites = WHITES,
        )
    }
}
