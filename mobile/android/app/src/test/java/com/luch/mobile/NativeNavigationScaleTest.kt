package com.luch.mobile

import android.content.res.Configuration
import android.util.DisplayMetrics
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.text.TextLayoutResult
import androidx.lifecycle.ViewModelProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** Actual rendered navigation semantics, text layout and geometry, not a string-width mock. */
abstract class NavigationScaleHarness : BrandVisualHarness() {
    protected fun verifyNavigation(ui: Ui, locale: String, wide: Boolean, section: String, scale: Float): Int {
        val groupTag = if (wide) "main-navigation-rail" else "main-navigation-bottom"
        val otherTag = if (wide) "main-navigation-bottom" else "main-navigation-rail"
        val tags = listOf("nav-chat", "nav-tasks")
        val labels = if (locale == "ru") listOf("Чат", "История") else listOf("Chat", "History")
        ui.waitFor("actual $groupTag $locale $section") {
            ui.tag(groupTag) != null && tags.indices.all { i ->
                ui.tag(tags[i])?.config?.getOrNull(SemanticsProperties.Text)?.any { it.text == labels[i] } == true &&
                    ui.tag(tags[i])?.config?.getOrNull(SemanticsProperties.Selected) == (tags[i] == section)
            }
        }
        assertNull(ui.tag(otherTag)); assertNull(ui.tag("nav-account"))
        val group = ui.tag(groupTag)!!
        assertNotNull(group.config.getOrNull(SemanticsProperties.SelectableGroup))
        assertNull(group.config.getOrNull(SemanticsActions.OnClick))
        val tabs = tags.map { ui.tag(it)!! }
        val widths = tabs.mapIndexed { i, tab ->
            ui.assertWithin(tags[i])
            assertTrue("actual 48dp touch target", tab.size.width >= 48 && tab.size.height >= 48)
            assertEquals(tab.size.width.toFloat(), tab.boundsInRoot.width, .5f)
            assertEquals(tab.size.height.toFloat(), tab.boundsInRoot.height, .5f)
            assertEquals(Role.Tab, tab.config.getOrNull(SemanticsProperties.Role))
            assertEquals(tags[i] == section, tab.config.getOrNull(SemanticsProperties.Selected))
            assertNotNull(tab.config.getOrNull(SemanticsActions.OnClick)?.action)
            assertNull(tab.config.getOrNull(SemanticsProperties.Disabled))
            val layouts = mutableListOf<TextLayoutResult>()
            assertTrue(tab.config[SemanticsActions.GetTextLayoutResult].action!!.invoke(layouts))
            val label = layouts.single { it.layoutInput.text.text == labels[i] }
            assertEquals("complete localized navigation word", 1, label.lineCount)
            assertFalse("actual label does not overflow: ${labels[i]} ${label.size}", label.hasVisualOverflow)
            assertFalse(label.isLineEllipsized(0))
            assertTrue(label.getLineLeft(0) >= -.5f && label.getLineRight(0) <= label.size.width + .5f)
            assertEquals(LuchBrand.type.labelLarge.fontSize, label.layoutInput.style.fontSize)
            assertEquals(LuchBrand.type.labelLarge.fontWeight, label.layoutInput.style.fontWeight)
            assertEquals(LuchBrand.family, label.layoutInput.style.fontFamily)
            assertEquals(scale, label.layoutInput.density.fontScale)
            println("M16_NAV_LABEL $locale ${labels[i]} size=${label.size} line=${label.getLineLeft(0)}..${label.getLineRight(0)} fontScale=${label.layoutInput.density.fontScale} target=${tab.size}")
            label.size.width
        }
        assertEquals(2, ui.nodes().count { it.config.getOrNull(SemanticsProperties.Role) == Role.Tab })
        if (wide) {
            assertTrue(tabs[0].boundsInRoot.bottom <= tabs[1].boundsInRoot.top + .5f)
            assertEquals(tabs[0].size.width, tabs[1].size.width)
            assertEquals(maxOf(126, widths.max() + 32), group.size.width)
            assertEquals(1, ui.nodes().count { it.config.getOrNull(SemanticsProperties.TestTag) == "luch-full-wordmark" })
            assertEquals(100, ui.tag("luch-full-wordmark")!!.size.width)
        } else {
            assertTrue(tabs[0].boundsInRoot.right <= tabs[1].boundsInRoot.left + .5f)
            assertEquals(ui.width, group.size.width)
            assertEquals(tabs[0].size.height, tabs[1].size.height)
        }
        println("M16_NAV_LAYOUT $locale ${ui.width}x${ui.height} font=$scale wide=$wide selected=$section group=${group.size} labels=$widths targets=${tabs.map { it.size }}")
        return group.size.width
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeTabletNavigationScaleTest : NavigationScaleHarness() {
    @Test fun actualTabletRailFitsFullWordsAcrossScaleLocaleAndResizeWithoutChangingOwnedDraftOrDestination() {
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val draft = "  Мой точный черновик\nSecond line 🌿\n\n"
        try {
            val initial = parent.get(); var ui = Ui(initial, 900, 1000)
            val model = ViewModelProvider(initial)[SessionViewModel::class.java]
            assertEquals(126, verifyNavigation(ui, "ru", true, "nav-chat", 1f))
            ui.waitFor("verified tablet composer") { ui.tag("composer") != null }
            ui.clickTag("conversation-chooser"); ui.clickTag("choose-conversation-chatgpt-0")
            ui.waitFor("explicit committed conversation") { model.workspace.state.value.selectedConversation != null && NativeTestWindows.dialog() == null }
            val route = model.workspace.state.value.selectedConversation!!
            val account = model.workspace.state.value.account!!.journalScope
            ui.edit("composer", draft)
            fun assertOwnedDraft(section: MobileDestination, locale: HomeLocale) {
                val state = model.workspace.state.value
                assertEquals(account, state.account!!.journalScope); assertEquals("fixture-a", state.account.username)
                assertEquals(route, state.selectedConversation); assertEquals(draft, state.draft)
                assertEquals(HomeSelection(section, locale), model.session.state.value.selection)
                assertEquals(0, app.home.sends); assertEquals(1, app.authority.exchangeCount)
            }
            ui.clickTag("nav-tasks"); ui.waitFor("selected history before scale change") { ui.shown("Задачи и файлы") }
            assertOwnedDraft(MobileDestination.TASKS, HomeLocale.RU)

            // Actual configuration change and replacement Activity: the font scale, not a
            // supplied fake width, now makes the existing rail admit the full label.
            val before = Configuration(initial.resources.configuration)
            val enlarged = Configuration(before).apply { fontScale = 2f }
            val metrics = DisplayMetrics().apply { setTo(initial.resources.displayMetrics); widthPixels = 900; heightPixels = 1000 }
            parent.configurationChange(enlarged, metrics, before.diff(enlarged)).visible().windowFocusChanged(true)
            val large = parent.get(); ui = Ui(large, 900, 1000)
            assertNotSame(initial, large); assertSame(model, ViewModelProvider(large)[SessionViewModel::class.java])
            assertEquals(2f, large.resources.configuration.fontScale)
            assertTrue("rail must actually expand above M15 fixed 126dp", verifyNavigation(ui, "ru", true, "nav-tasks", 2f) > 126)
            assertOwnedDraft(MobileDestination.TASKS, HomeLocale.RU)
            ui.raster("m16-tablet-history-ru-900x1000-font200")
            ui.clickTag("nav-chat"); ui.waitFor("same exact multiline draft after font scale") { ui.editable("composer") == draft }
            verifyNavigation(ui, "ru", true, "nav-chat", 2f); assertOwnedDraft(MobileDestination.CHAT, HomeLocale.RU)
            assertTrue(ui.tag("nav-chat")!!.boundsInRoot.right < ui.tag("composer")!!.boundsInRoot.left)
            ui.raster("m16-tablet-chat-ru-900x1000-font200")
            ui.clickTag("nav-tasks"); ui.clickTag("locale-switch")
            ui.waitFor("history remains selected in EN") { model.session.state.value.selection == HomeSelection(MobileDestination.TASKS, HomeLocale.EN) }
            verifyNavigation(ui, "en", true, "nav-tasks", 2f); assertOwnedDraft(MobileDestination.TASKS, HomeLocale.EN)
            ui.raster("m16-tablet-history-en-900x1000-font200")

            // Minimum existing wide layout threshold; no new destination or route behavior.
            val landscape = Configuration(large.resources.configuration).apply {
                orientation = Configuration.ORIENTATION_LANDSCAPE; screenWidthDp = 720; screenHeightDp = 480; smallestScreenWidthDp = 480
            }
            val smallWide = DisplayMetrics().apply { setTo(large.resources.displayMetrics); widthPixels = 720; heightPixels = 480 }
            parent.configurationChange(landscape, smallWide, large.resources.configuration.diff(landscape)).visible().windowFocusChanged(true)
            val resized = parent.get(); ui = Ui(resized, 720, 480)
            assertNotSame(large, resized); assertSame(model, ViewModelProvider(resized)[SessionViewModel::class.java])
            verifyNavigation(ui, "en", true, "nav-tasks", 2f); assertOwnedDraft(MobileDestination.TASKS, HomeLocale.EN)
            ui.clickTag("locale-switch"); ui.waitFor("explicit RU at threshold") { model.session.state.value.selection == HomeSelection(MobileDestination.TASKS, HomeLocale.RU) }
            verifyNavigation(ui, "ru", true, "nav-tasks", 2f); assertOwnedDraft(MobileDestination.TASKS, HomeLocale.RU)
            ui.raster("m16-tablet-history-ru-720x480-font200")
            ui.clickTag("nav-chat"); ui.waitFor("same owned draft at wide threshold") { ui.editable("composer") == draft }
            assertOwnedDraft(MobileDestination.CHAT, HomeLocale.RU)
            assertNull(shadowOf(resized).nextStartedActivity); assertNull(shadowOf(resized).nextStartedActivityForResult)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativePhoneNavigationScaleTest : NavigationScaleHarness() {
    @Test fun actual320DpBottomNavigationKeepsFullRuEnWordsAndSameOwnedDraftAtTwoHundredPercent() {
        val config = Configuration(app.resources.configuration).apply { fontScale = 2f }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val draft = "  Черновик 🌿\nExact line\n"
        try {
            val activity = parent.get(); val ui = Ui(activity, 320, 720)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            verifyNavigation(ui, "ru", false, "nav-chat", 2f)
            ui.clickTag("conversation-chooser"); ui.clickTag("choose-conversation-chatgpt-0")
            ui.waitFor("explicit phone route") { model.workspace.state.value.selectedConversation != null && NativeTestWindows.dialog() == null }
            val route = model.workspace.state.value.selectedConversation!!
            val account = model.workspace.state.value.account!!.journalScope
            ui.edit("composer", draft); ui.raster("m16-phone-chat-ru-320x720-font200")
            ui.clickTag("nav-tasks"); ui.waitFor("phone history") { ui.shown("Задачи и файлы") }
            verifyNavigation(ui, "ru", false, "nav-tasks", 2f); ui.raster("m16-phone-history-ru-320x720-font200")
            ui.clickTag("locale-switch"); ui.waitFor("EN phone history remains selected") { model.session.state.value.selection == HomeSelection(MobileDestination.TASKS, HomeLocale.EN) }
            verifyNavigation(ui, "en", false, "nav-tasks", 2f); ui.raster("m16-phone-history-en-320x720-font200")
            ui.clickTag("nav-chat"); ui.waitFor("same exact phone draft") { ui.editable("composer") == draft }
            verifyNavigation(ui, "en", false, "nav-chat", 2f)
            assertEquals(route, model.workspace.state.value.selectedConversation); assertEquals(draft, model.workspace.state.value.draft)
            assertEquals(account, model.workspace.state.value.account!!.journalScope); assertEquals("fixture-a", model.workspace.state.value.account!!.username)
            assertEquals(HomeSelection(MobileDestination.CHAT, HomeLocale.EN), model.session.state.value.selection)
            assertEquals(0, app.home.sends); assertEquals(1, app.authority.exchangeCount)
            assertNull(shadowOf(activity).nextStartedActivity); assertNull(shadowOf(activity).nextStartedActivityForResult)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}
