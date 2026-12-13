package io.github.emersonlimaa.mylinux

import io.github.emersonlimaa.mylinux.data.Accent
import io.github.emersonlimaa.mylinux.data.CardSize
import io.github.emersonlimaa.mylinux.data.CardSizes
import io.github.emersonlimaa.mylinux.data.Cards
import io.github.emersonlimaa.mylinux.data.Store
import io.github.emersonlimaa.mylinux.data.Theme
import io.github.emersonlimaa.mylinux.data.rows
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class CardSizesTest {
    private val livingRoom = Cards.light("l2")

    private fun encoded(vararg sizes: Pair<String, CardSize>): String =
        sizes.joinToString(",", "{", "}") { (id, size) -> "\"$id\":\"${size.code}\"" }

    @Test
    fun defaultsFollowTheDesign() {
        val sizes = CardSizes.DEFAULT
        assertEquals(CardSize.Large, sizes.of(Cards.PC))
        assertEquals(CardSize.Large, sizes.of(Cards.MUSIC))
        assertEquals(CardSize.Small, sizes.of(Cards.AC))
        assertEquals(CardSize.Small, sizes.of(livingRoom))
        assertEquals(CardSize.Small, sizes.of(Cards.SERVERS))
        assertEquals(CardSize.Large, sizes.of(Cards.SCENES))
        assertEquals(CardSize.Large, sizes.of(Cards.TODAY))
        assertFalse(sizes.changed)
    }

    @Test
    fun changesApplyAtOnceAndOnlyDifferencesAreKept() {
        val sizes = CardSizes.DEFAULT.with(Cards.PC, CardSize.Small).with(livingRoom, CardSize.Large)
        assertEquals(CardSize.Small, sizes.of(Cards.PC))
        assertEquals(CardSize.Large, sizes.of(livingRoom))
        assertEquals(CardSize.Small, sizes.of(Cards.AC))
        assertEquals(mapOf(Cards.PC to CardSize.Small, livingRoom to CardSize.Large), sizes.chosen)
        val backToDefault = sizes.with(Cards.PC, CardSize.Large)
        assertEquals(mapOf(livingRoom to CardSize.Large), backToDefault.chosen)
        assertEquals(CardSize.Small, CardSizes.DEFAULT.toggle(Cards.SCENES).of(Cards.SCENES))
        assertEquals(CardSize.Large, CardSizes.DEFAULT.toggle(Cards.SCENES).toggle(Cards.SCENES).of(Cards.SCENES))
    }

    @Test
    fun alertAndAskBarAlwaysTakeTheFullWidth() {
        val sizes = CardSizes.DEFAULT.with(Cards.ALERT, CardSize.Small).with(Cards.ASK, CardSize.Small)
        assertEquals(CardSize.Large, sizes.of(Cards.ALERT))
        assertEquals(CardSize.Large, sizes.of(Cards.ASK))
        assertFalse(sizes.changed)
        val handEdited = CardSizes.parse(encoded(Cards.ALERT to CardSize.Small, Cards.ASK to CardSize.Small))
        assertEquals(CardSize.Large, handEdited.of(Cards.ALERT))
    }

    @Test
    fun encodedTextRoundTrips() {
        val sizes = CardSizes.DEFAULT.with(Cards.PC, CardSize.Small).with(Cards.light("device:x;y=z"), CardSize.Large)
        assertEquals(sizes, CardSizes.parse(sizes.encode()))
        assertEquals(CardSizes.DEFAULT, CardSizes.parse(null))
        assertEquals(CardSizes.DEFAULT, CardSizes.parse("isso não é json"))
        val withUnknownCode = encoded(Cards.PC to CardSize.Small).dropLast(1) + ",\"${Cards.MUSIC}\":\"X\"}"
        assertEquals(CardSizes.DEFAULT.with(Cards.PC, CardSize.Small), CardSizes.parse(withUnknownCode))
    }

    @Test
    fun storedOnTheDeviceAndResetToDefault() {
        val context = RuntimeEnvironment.getApplication()
        val store = Store(context)
        assertEquals(CardSizes.DEFAULT, store.sizes)
        store.sizes = CardSizes.DEFAULT.with(Cards.SCENES, CardSize.Small).with(livingRoom, CardSize.Large)
        val after = Store(context).sizes
        assertEquals(CardSize.Small, after.of(Cards.SCENES))
        assertEquals(CardSize.Large, after.of(livingRoom))
        Store(context).clear()
        assertTrue(Store(context).sizes.changed)
        store.sizes = CardSizes.DEFAULT
        assertEquals(CardSizes.DEFAULT, Store(context).sizes)
        val settings = context.getSharedPreferences("settings", android.content.Context.MODE_PRIVATE)
        assertFalse(settings.contains("home_sizes"))
    }

    @Test
    fun theModelKeepsTheChangeAndTheReset() {
        val app = RuntimeEnvironment.getApplication()
        val model = AppModel(app)
        model.setSize(Cards.PC, CardSize.Small)
        assertEquals(CardSize.Small, model.sizes.value.of(Cards.PC))
        assertEquals(CardSize.Small, AppModel(app).sizes.value.of(Cards.PC))
        model.resetSizes()
        assertEquals(CardSizes.DEFAULT, model.sizes.value)
        assertEquals(CardSizes.DEFAULT, AppModel(app).sizes.value)
    }

    @Test
    fun themeAndAccentAreStored() {
        val context = RuntimeEnvironment.getApplication()
        assertEquals(Theme.Dark, Store(context).theme)
        assertEquals(Accent.Blue, Store(context).accent)
        Store(context).theme = Theme.Light
        Store(context).accent = Accent.Green
        assertEquals(Theme.Light, Store(context).theme)
        assertEquals(Accent.Green, Store(context).accent)
    }

    @Test
    fun rowsPairSmallCardsLikeADenseGrid() {
        val sizes = mapOf("a" to CardSize.Large, "b" to CardSize.Small, "c" to CardSize.Large, "d" to CardSize.Small, "e" to CardSize.Small)
        assertEquals(listOf(listOf("a"), listOf("b", "d"), listOf("c"), listOf("e")), rows(sizes.keys.toList()) { sizes.getValue(it) })
        assertEquals(listOf(listOf("x", "y"), listOf("z")), rows(listOf("x", "y", "z")) { CardSize.Small })
        assertEquals(emptyList<List<String>>(), rows(emptyList<String>()) { CardSize.Small })
    }
}
