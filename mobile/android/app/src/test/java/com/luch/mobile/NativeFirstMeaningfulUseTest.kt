package com.luch.mobile

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.res.Configuration
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.text.TextLayoutResult
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** Same native Activity, viewport, font scale and multiline draft as the immutable M10 probe. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeFirstMeaningfulUseTest : BrandVisualHarness() {
    @Test fun ru200PercentEmptyAndDraftActionAreInitiallyFullyReachableAndOpenOnlyRealWebsite() {
        val config = Configuration(app.resources.configuration).apply { fontScale = 2f }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        app.vault.write(AuthDisk(selection = HomeSelection(locale = HomeLocale.RU)))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 320, 720)
            val clipboard = activity.getSystemService(ClipboardManager::class.java)
            assertEquals(2f, activity.resources.configuration.fontScale)
            ui.waitFor("RU M11 first editor") { ui.tag("first-intent-editor") != null && ui.tag("guest-web-entry") != null }
            fun measure(name: String) {
                val viewport = ui.tag("first-use")!!.boundsInRoot
                val action = ui.tag("guest-web-entry")!!
                val editor = ui.tag("first-intent-editor")!!
                val mark = ui.tag("luch-full-wordmark")!!
                val required = (action.positionInRoot.y + action.size.height - viewport.bottom).coerceAtLeast(0f)
                println("M11_AFTER $name viewport=$viewport editorY=${editor.positionInRoot.y} editorH=${editor.size.height} " +
                    "ctaY=${action.positionInRoot.y} ctaH=${action.size.height} visibleH=${action.boundsInRoot.height} " +
                    "scrollNeeded=$required mark=${mark.size.width}x${mark.size.height} visibleMark=${mark.boundsInRoot.height}")
                assertEquals("no preliminary scrolling to the principal action", 0f, required, .5f)
                assertEquals("full action visible", action.size.height.toFloat(), action.boundsInRoot.height, .5f)
                assertTrue(action.size.height >= 48); assertTrue(editor.boundsInRoot.height >= 58)
                assertTrue(action.positionInRoot.y > editor.positionInRoot.y)
                assertEquals(108, mark.size.width); assertEquals(108, mark.size.height)
                assertEquals(108f, mark.boundsInRoot.width, .5f); assertEquals(108f, mark.boundsInRoot.height, .5f)
                ui.assertWithin("guest-web-entry"); ui.assertWithin("first-intent-editor")
                val heading = ui.tag("first-intent-heading")!!
                assertNotNull(heading.config.getOrNull(SemanticsProperties.Heading))
                val layout = mutableListOf<TextLayoutResult>()
                assertTrue(heading.config[SemanticsActions.GetTextLayoutResult].action!!.invoke(layout))
                assertFalse(layout.single().hasVisualOverflow)
                // Original Material headlineMedium size, unchanged in M11. Font scaling is OS-owned.
                assertEquals(28f, layout.single().layoutInput.style.fontSize.value, .01f)
                ui.raster("m11-after-$name-320x720-font200")
            }
            fun handoff(url: String) {
                val intent = shadowOf(activity).nextStartedActivity ?: error("Actual native browser handoff absent")
                assertEquals(Intent.ACTION_VIEW, intent.action); assertEquals(url, intent.dataString)
                assertTrue(intent.hasCategory(Intent.CATEGORY_BROWSABLE)); assertNull(intent.getStringExtra(Intent.EXTRA_TEXT))
                assertEquals(0, app.home.sends); assertEquals(0, app.authority.exchangeCount); assertNull(app.vault.read().saved)
            }
            assertEquals("", ui.editable("first-intent-editor"))
            measure("empty-ru")
            clipboard.setPrimaryClip(ClipData.newPlainText("sentinel", "not the draft"))
            ui.clickTag("guest-web-entry"); handoff("https://luchone.com/ru/")
            assertEquals("not the draft", clipboard.primaryClip!!.getItemAt(0).text.toString())
            val draft = "Проверь сайт LUCH.\nДай краткий ответ 🌿"
            ui.edit("first-intent-editor", draft); ui.scrollBy(-2000f)
            assertEquals(draft, ui.editable("first-intent-editor")); measure("draft-ru")
            ui.clickTag("guest-web-entry"); handoff("https://luchone.com/ru/")
            assertEquals(draft, clipboard.primaryClip!!.getItemAt(0).text.toString())
            assertTrue(clipboard.primaryClipDescription!!.extras!!.getBoolean("android.content.extra.IS_SENSITIVE"))
            assertEquals(draft, ui.editable("first-intent-editor"))
            ui.clickTag("locale-switch"); ui.waitFor("explicit EN with unchanged multiline draft") {
                ui.shown(firstUseCopy(HomeLocale.EN).question) && ui.editable("first-intent-editor") == draft
            }
            assertEquals(HomeLocale.EN, app.vault.read().selection.locale)
            measure("draft-en")
            ui.clickTag("guest-web-entry"); handoff("https://luchone.com/")
            assertEquals(draft, clipboard.primaryClip!!.getItemAt(0).text.toString())
            // Secondary guidance and the existing example have been reordered, not removed.
            val description = firstUseCopy(HomeLocale.EN).descriptor
            val text = ui.nodes().first { n -> n.config.getOrNull(SemanticsProperties.Text)?.any { it.text == description } == true }
            ui.scrollBy((text.positionInRoot.y - ui.tag("first-use")!!.boundsInRoot.top).coerceAtLeast(0f))
            ui.waitFor("deferred descriptor still reachable") { ui.nodes().any { n ->
                n.config.getOrNull(SemanticsProperties.Text)?.any { it.text == description } == true && n.boundsInRoot.height > 0
            } }
            assertTrue(ui.shown("Describe what you need done. You choose where to continue."))
            val example = ui.tag("first-intent-example")!!
            ui.scrollBy(example.positionInRoot.y - ui.tag("first-use")!!.boundsInRoot.top)
            ui.clickTag("first-intent-example")
            ui.waitFor("M12 explicit replace confirmation for the existing M11 draft") { ui.tag("replace-first-draft") != null }
            ui.clickTag("keep-first-draft")
            ui.waitFor("M11 draft still exact after cancellation") { ui.editable("first-intent-editor") == draft }
            ui.clickTag("first-intent-example")
            ui.clickTag("replace-first-draft")
            ui.waitFor("only intentional example replacement") { ui.editable("first-intent-editor") == firstUseCopy(HomeLocale.EN).example }
            assertEquals(firstUseCopy(HomeLocale.EN).example, ui.editable("first-intent-editor"))
            assertNull(shadowOf(activity).nextStartedActivity); assertEquals(0, app.home.sends)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeTabletFirstMeaningfulUseTest : BrandVisualHarness() {
    @Test fun tabletKeepsFullBrandIntroAndActualLocalizedWebEntryWithoutNativeLogin() {
        app.vault.write(AuthDisk(selection = HomeSelection(locale = HomeLocale.RU)))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 900, 1000)
            ui.waitFor("tablet first entry") { ui.tag("guest-web-entry") != null }
            val mark = ui.tag("luch-full-wordmark")!!
            assertEquals(108, mark.size.width); assertEquals(108, mark.size.height)
            val descriptor = ui.nodes().first { n -> n.config.getOrNull(SemanticsProperties.Text)?.any {
                it.text == firstUseCopy(HomeLocale.RU).descriptor
            } == true }
            val heading = ui.tag("first-intent-heading")!!
            assertTrue(descriptor.positionInRoot.y < heading.positionInRoot.y) // unchanged normal/wide order
            val action = ui.tag("guest-web-entry")!!
            assertEquals(action.size.height.toFloat(), action.boundsInRoot.height, .5f)
            assertNull(ui.tag("nav-chat")); assertNull(ui.tag("nav-tasks"))
            ui.raster("m11-after-empty-ru-tablet-900x1000")
            ui.clickTag("guest-web-entry")
            assertEquals("https://luchone.com/ru/", shadowOf(parent.get()).nextStartedActivity!!.dataString)
            assertEquals(0, app.home.sends); assertEquals(0, app.authority.exchangeCount); assertNull(app.vault.read().saved)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}
