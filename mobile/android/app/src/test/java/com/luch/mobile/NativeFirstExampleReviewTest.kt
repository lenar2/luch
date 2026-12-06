package com.luch.mobile

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.res.Configuration
import android.util.DisplayMetrics
import android.view.inputmethod.InputMethodManager
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.lifecycle.ViewModelProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

abstract class FirstReviewHarness : FirstExampleHarness() {
    protected fun scrollPosition(ui: Ui): Float =
        ui.nodes().first { it.config.getOrNull(SemanticsProperties.VerticalScrollAxisRange) != null }
            .config[SemanticsProperties.VerticalScrollAxisRange].value()

    protected fun showExample(ui: Ui) {
        val example = ui.tag("first-intent-example")!!
        val viewport = ui.tag("first-use")!!.boundsInRoot
        ui.scrollBy((example.positionInRoot.y - viewport.top).coerceAtLeast(0f))
        ui.waitFor("example visible in actual viewport") {
            ui.tag("first-intent-example")?.let { it.boundsInRoot.height + .5f >= it.size.height } == true
        }
    }

    protected fun fullyRevealed(ui: Ui): Boolean {
        val viewport = ui.tag("first-use")?.boundsInRoot ?: return false
        return listOf("first-intent-editor", "guest-web-entry").all { tag ->
            ui.tag(tag)?.let { n -> n.boundsInRoot.height + .5f >= n.size.height &&
                n.positionInRoot.y >= viewport.top - .5f &&
                n.positionInRoot.y + n.size.height <= viewport.bottom + .5f } == true
        }
    }

    protected fun waitReview(ui: Ui, expected: String, label: String, editorFocused: Boolean = false) {
        val model = ViewModelProvider(ui.activity as SessionActivity)[SessionViewModel::class.java]
        ui.waitFor(label) { NativeTestWindows.dialog() == null && ui.editable("first-intent-editor") == expected &&
            fullyRevealed(ui) && model.firstIntent.exampleReview.value == null }
        val editor = ui.tag("first-intent-editor")!!
        val action = ui.tag("guest-web-entry")!!
        val card = ui.tag("first-intent-review")!!
        println("M13_VIEWPORT " + label + " editorVisibleHeight=" + editor.boundsInRoot.height +
            " editorFullHeight=" + editor.size.height + " actionVisibleHeight=" + action.boundsInRoot.height +
            " actionFullHeight=" + action.size.height + " scroll=" + scrollPosition(ui))
        assertEquals(editor.size.height.toFloat(), editor.boundsInRoot.height, .5f)
        assertEquals(action.size.height.toFloat(), action.boundsInRoot.height, .5f)
        assertTrue(action.size.height >= 48); assertTrue(editor.size.height >= 58)
        assertNotNull(card.config.getOrNull(SemanticsProperties.ContentDescription))
        assertNull(card.config.getOrNull(SemanticsActions.OnClick))
        assertNotEquals(true, action.config.getOrNull(SemanticsProperties.Focused))
        assertEquals(editorFocused, editor.config.getOrNull(SemanticsProperties.Focused) == true)
        if (!editorFocused) ui.waitFor("nonediting review focus") {
            ui.tag("first-intent-review")?.config?.getOrNull(SemanticsProperties.Focused) == true
        }
    }

    protected fun noDispatch(activity: Activity, clipboard: ClipboardManager) {
        assertEquals("keep exact clipboard", clipboard.primaryClip!!.getItemAt(0).text.toString())
        assertNull(shadowOf(activity).nextStartedActivity); assertNull(shadowOf(activity).nextStartedActivityForResult)
        assertEquals(0, app.home.sends); assertEquals(0, app.authority.exchangeCount); assertNull(app.vault.read().saved)
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeCompactFirstReviewTest : FirstReviewHarness() {
    @Test fun ruAndEnLargeTextDeliberateSelectionRevealsBothAndKeepBackOutsidePreserveExactViewport() {
        val config = Configuration(app.resources.configuration).apply { fontScale = 2f }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        app.vault.write(AuthDisk(selection = HomeSelection(locale = HomeLocale.RU)))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 320, 720)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            val clipboard = activity.getSystemService(ClipboardManager::class.java)
            clipboard.setPrimaryClip(ClipData.newPlainText("sentinel", "keep exact clipboard"))
            val ime = shadowOf(activity.getSystemService(InputMethodManager::class.java))
            val keyboardChanges = mutableListOf<Boolean>()
            ime.setSoftInputVisibilityHandler { keyboardChanges += it }
            ui.waitFor("M13 first-use page") { ui.tag("first-intent-example") != null }
            assertEquals(2f, activity.resources.configuration.fontScale)
            for (locale in listOf(HomeLocale.RU, HomeLocale.EN)) {
                if (locale == HomeLocale.EN) {
                    ui.clickTag("locale-switch")
                    ui.waitFor("EN explicit selection") { model.session.state.value.selection.locale == locale }
                    ui.edit("first-intent-editor", "")
                }
                val sample = firstUseCopy(locale).example
                showExample(ui); assertFalse("must start away from the editor/action", fullyRevealed(ui))
                if (locale == HomeLocale.RU) ui.raster("m13-before-ru-320x720-font200")
                val priorIme = ime.isSoftInputVisible
                keyboardChanges.clear()
                ui.clickTag("first-intent-example")
                waitReview(ui, sample, "blank-" + locale.wire)
                assertEquals(priorIme, ime.isSoftInputVisible); assertTrue(keyboardChanges.isEmpty())
                ui.raster("m13-blank-review-" + locale.wire + "-320x720-font200")
                noDispatch(activity, clipboard)
                showExample(ui); val away = scrollPosition(ui)
                ui.advance(); ui.advance()
                assertEquals(away, scrollPosition(ui), .5f) // consumed review does not replay
                assertFalse(fullyRevealed(ui))
                ui.clickTag("first-intent-example") // identical sample: review only, no dialog or rewrite
                waitReview(ui, sample, "identical-" + locale.wire)
                val original = "  My own draft\nПроверь условия 🌿\n\n"
                ui.edit("first-intent-editor", original)
                for (dismissal in listOf("keep", "back", "outside")) {
                    showExample(ui); val position = scrollPosition(ui)
                    ui.clickTag("first-intent-example")
                    ui.waitFor("M12 confirmation") { ui.tag("example-replacement-dialog") != null }
                    assertEquals(original, model.firstIntent.text.value); assertNull(model.firstIntent.exampleReview.value)
                    when (dismissal) {
                        "keep" -> ui.clickTag("keep-first-draft")
                        "back" -> modal().onBackPressed()
                        else -> outside(modal())
                    }
                    ui.waitFor("M12 dismissal retains exact viewport") { NativeTestWindows.dialog() == null &&
                        ui.editable("first-intent-editor") == original &&
                        ui.tag("first-intent-example")?.config?.getOrNull(SemanticsProperties.Focused) == true }
                    assertEquals(position, scrollPosition(ui), 1f)
                    assertNull(model.firstIntent.exampleReview.value)
                    assertFalse(fullyRevealed(ui))
                }
                showExample(ui)
                if (locale == HomeLocale.RU) ui.raster("m13-cancelled-ru-320x720-font200")
                ui.clickTag("first-intent-example")
                ui.waitFor("explicit replacement") { ui.tag("replace-first-draft") != null }
                keyboardChanges.clear()
                ui.clickTag("replace-first-draft")
                waitReview(ui, sample, "replace-" + locale.wire)
                assertTrue("replacement must not reopen keyboard", keyboardChanges.none { it })
                ui.raster("m13-replace-review-" + locale.wire + "-320x720-font200")
                noDispatch(activity, clipboard)
            }
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeRotatedFirstReviewTest : FirstReviewHarness() {
    @Test fun rotatedPendingConfirmationAndNewActivityRevealActualEditorAndActionWithoutOldCallbackReplay() {
        val config = Configuration(app.resources.configuration).apply { fontScale = 2f }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        app.vault.write(AuthDisk(selection = HomeSelection(locale = HomeLocale.RU)))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val initial = parent.get(); val ui = Ui(initial, 320, 720)
            val model = ViewModelProvider(initial)[SessionViewModel::class.java]
            val original = "Проверь сайт LUCH.\nДай краткий ответ 🌿"
            ui.waitFor("first use") { ui.tag("first-intent-editor") != null }
            ui.edit("first-intent-editor", original); open(ui)
            val request = model.firstIntent.exampleRequest.value!!
            val oldReplace = ui.tag("replace-first-draft")!!.config[SemanticsActions.OnClick].action!!
            val before = Configuration(initial.resources.configuration)
            val landscape = Configuration(before).apply {
                orientation = Configuration.ORIENTATION_LANDSCAPE; screenWidthDp = 720; screenHeightDp = 320; smallestScreenWidthDp = 320
            }
            val metrics = DisplayMetrics().apply { setTo(initial.resources.displayMetrics); widthPixels = 720; heightPixels = 320 }
            parent.configurationChange(landscape, metrics, before.diff(landscape)).visible().windowFocusChanged(true)
            val rotated = parent.get(); val wide = Ui(rotated, 720, 320)
            assertNotSame(initial, rotated); assertSame(model, ViewModelProvider(rotated)[SessionViewModel::class.java])
            assertEquals(Configuration.ORIENTATION_LANDSCAPE, rotated.resources.configuration.orientation)
            assertEquals(2f, rotated.resources.configuration.fontScale)
            wide.waitFor("retained current confirmation") { wide.tag("replace-first-draft") != null }
            assertSame(request, model.firstIntent.exampleRequest.value); assertEquals(original, model.firstIntent.text.value)
            oldReplace.invoke(); wide.advance()
            assertSame(request, model.firstIntent.exampleRequest.value); assertNull(model.firstIntent.exampleReview.value)
            wide.clickTag("replace-first-draft")
            repeat(4) { wide.advance() }
            val viewport = wide.tag("first-use")!!
            val editor = wide.tag("first-intent-editor")!!
            val action = wide.tag("guest-web-entry")!!
            val card = wide.tag("first-intent-review")!!
            println("M13_ROTATED_LAYOUT viewport=" + viewport.boundsInRoot + " cardY=" + card.positionInRoot.y +
                " cardH=" + card.size.height + " editorY=" + editor.positionInRoot.y + " editorH=" + editor.size.height +
                " editorVisible=" + editor.boundsInRoot.height + " actionY=" + action.positionInRoot.y +
                " actionH=" + action.size.height + " actionVisible=" + action.boundsInRoot.height +
                " pending=" + (model.firstIntent.exampleReview.value != null))
            waitReview(wide, firstUseCopy(HomeLocale.RU).example, "rotated-ru")
            wide.raster("m13-rotated-review-ru-720x320-font200")
            assertNull(shadowOf(rotated).nextStartedActivity); assertEquals(0, app.home.sends); assertEquals(0, app.authority.exchangeCount)
            val portrait = Configuration(rotated.resources.configuration).apply {
                orientation = Configuration.ORIENTATION_PORTRAIT; screenWidthDp = 320; screenHeightDp = 720
            }
            val portraitMetrics = DisplayMetrics().apply { setTo(rotated.resources.displayMetrics); widthPixels = 320; heightPixels = 720 }
            parent.configurationChange(portrait, portraitMetrics, rotated.resources.configuration.diff(portrait)).visible().windowFocusChanged(true)
            val back = Ui(parent.get(), 320, 720)
            back.waitFor("filled draft after subsequent rotation") { back.editable("first-intent-editor") == firstUseCopy(HomeLocale.RU).example }
            assertNull(model.firstIntent.exampleReview.value)
            // Deliberate identical-example tap, then actual configuration replacement
            // before advancing the composition/layout: the pending presentation is
            // retained, not consumed by the old Activity and not recreated as another task.
            showExample(back)
            val click = back.tag("first-intent-example")!!.config[SemanticsActions.OnClick].action!!
            assertTrue(click.invoke())
            val pending = model.firstIntent.exampleReview.value!!
            val portraitActivity = parent.get()
            val landscapeAgain = Configuration(portraitActivity.resources.configuration).apply {
                orientation = Configuration.ORIENTATION_LANDSCAPE; screenWidthDp = 720; screenHeightDp = 320; smallestScreenWidthDp = 320
            }
            val landscapeMetrics = DisplayMetrics().apply { setTo(portraitActivity.resources.displayMetrics); widthPixels = 720; heightPixels = 320 }
            parent.configurationChange(landscapeAgain, landscapeMetrics, portraitActivity.resources.configuration.diff(landscapeAgain)).visible().windowFocusChanged(true)
            val again = parent.get(); val interrupted = Ui(again, 720, 320)
            assertNotSame(portraitActivity, again); assertSame(model, ViewModelProvider(again)[SessionViewModel::class.java])
            assertSame(pending, model.firstIntent.exampleReview.value)
            waitReview(interrupted, firstUseCopy(HomeLocale.RU).example, "interrupted-rotation-ru")
            interrupted.raster("m13-interrupted-review-ru-720x320-font200")
            assertNull(model.firstIntent.exampleReview.value); assertEquals(0, app.home.sends); assertEquals(0, app.authority.exchangeCount)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w390dp-h844dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeFirstReviewFocusTest : FirstReviewHarness() {
    @Test fun explicitExampleKeepsAlreadyFocusedEditorAndExistingKeyboardState() {
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 390, 844)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ui.waitFor("first use") { ui.tag("first-intent-editor") != null }
            ui.edit("first-intent-editor", "  ")
            val editor = ui.tag("first-intent-editor")!!
            assertTrue(editor.config[SemanticsActions.RequestFocus].action!!.invoke())
            ui.waitFor("user's existing editable focus") { ui.tag("first-intent-editor")?.config?.getOrNull(SemanticsProperties.Focused) == true }
            val ime = shadowOf(activity.getSystemService(InputMethodManager::class.java))
            val keyboardChanges = mutableListOf<Boolean>()
            ime.setSoftInputVisibilityHandler { keyboardChanges += it }
            val priorIme = ime.isSoftInputVisible
            showExample(ui); ui.clickTag("first-intent-example")
            waitReview(ui, firstUseCopy(HomeLocale.EN).example, "existing-editor-focus-en", editorFocused = true)
            assertEquals(priorIme, ime.isSoftInputVisible); assertTrue(keyboardChanges.isEmpty())
            ui.raster("m13-editor-focus-en-390x844")
            assertNull(shadowOf(activity).nextStartedActivity); assertEquals(0, app.home.sends); assertEquals(0, app.authority.exchangeCount)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeTabletFirstReviewTest : FirstReviewHarness() {
    @Test fun tabletAlreadyVisibleCardKeepsViewportAndShowsBothAfterDirectOrConfirmedSelection() {
        app.vault.write(AuthDisk(selection = HomeSelection(locale = HomeLocale.RU)))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 900, 1000)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ui.waitFor("tablet first use") { ui.tag("first-intent-example") != null }
            assertTrue(fullyRevealed(ui)); assertEquals(108, ui.tag("luch-full-wordmark")!!.size.width)
            val position = scrollPosition(ui)
            ui.clickTag("first-intent-example")
            waitReview(ui, firstUseCopy(HomeLocale.RU).example, "tablet-blank")
            assertEquals(position, scrollPosition(ui), .5f)
            ui.edit("first-intent-editor", "Моё собственное задание")
            open(ui); ui.clickTag("replace-first-draft")
            waitReview(ui, firstUseCopy(HomeLocale.RU).example, "tablet-replace")
            ui.raster("m13-review-ru-tablet-900x1000")
            assertNull(shadowOf(activity).nextStartedActivity); assertEquals(0, app.home.sends); assertEquals(0, app.authority.exchangeCount)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}
