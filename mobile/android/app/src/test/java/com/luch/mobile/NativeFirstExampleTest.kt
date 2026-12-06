package com.luch.mobile

import android.app.Activity
import android.app.Dialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
import android.os.SystemClock
import android.util.DisplayMetrics
import android.view.Gravity
import android.view.MotionEvent
import android.view.WindowManager
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextLayoutResult
import androidx.lifecycle.ViewModelProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.RobolectricTestRunner

abstract class FirstExampleHarness : BrandVisualHarness() {
    protected fun modal() = NativeTestWindows.dialog() ?: error("No actual native example confirmation window")
    protected fun open(ui: Ui): Dialog {
        val example = ui.tag("first-intent-example") ?: error("No example")
        val viewport = ui.tag("first-use")!!.boundsInRoot
        ui.scrollBy((example.positionInRoot.y - viewport.top).coerceAtLeast(0f))
        ui.clickTag("first-intent-example")
        ui.waitFor("native example confirmation") { ui.tag("example-replacement-dialog") != null }
        val dialog = modal()
        val p = dialog.window!!.attributes
        assertEquals(0, p.flags and WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL)
        assertEquals(0, p.flags and WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE)
        assertTrue(p.flags and WindowManager.LayoutParams.FLAG_DIM_BEHIND != 0)
        assertEquals(.30f, p.dimAmount, .001f); assertEquals(Gravity.CENTER, p.gravity)
        assertTrue(ui.nodes().any { it.config.getOrNull(SemanticsProperties.IsDialog) != null })
        assertTrue(ui.backgroundNodes().any { it.config.getOrNull(SemanticsProperties.InvisibleToUser) != null })
        assertNull(ui.tag("first-intent-editor")); assertNull(ui.tag("guest-web-entry"))
        ui.waitFor("safe Keep draft focus first") { ui.tag("keep-first-draft")?.config?.getOrNull(SemanticsProperties.Focused) == true }
        return dialog
    }
    protected fun assertPanel(ui: Ui, width: Int, bothVisible: Boolean = true) {
        ui.advance()
        val panel = ui.tag("example-replacement-dialog")!!
        assertEquals(width, panel.size.width)
        val heading = ui.tag("example-replacement-heading")!!
        assertNotNull(heading.config.getOrNull(SemanticsProperties.Heading))
        for (n in ui.nodes()) {
            val layout = mutableListOf<TextLayoutResult>()
            if (n.config.getOrNull(SemanticsActions.GetTextLayoutResult)?.action?.invoke(layout) == true)
                for (line in layout) assertFalse("untruncated dialog text: " + line.layoutInput.text.text +
                    " size=" + line.size + " constraints=" + line.layoutInput.constraints +
                    " widthOverflow=" + line.didOverflowWidth + " heightOverflow=" + line.didOverflowHeight, line.hasVisualOverflow)
        }
        for (tag in listOf("keep-first-draft", "replace-first-draft")) {
            val b = ui.tag(tag)!!
            assertTrue(b.size.height >= 48)
            if (bothVisible) {
                assertEquals(b.size.height.toFloat(), b.boundsInRoot.height, .5f)
                assertTrue(b.boundsInRoot.top >= panel.boundsInRoot.top - .5f)
                assertTrue(b.boundsInRoot.bottom <= panel.boundsInRoot.bottom + .5f)
            }
            ui.assertWithin(tag)
        }
    }
    protected fun outside(dialog: Dialog) {
        val now = SystemClock.uptimeMillis()
        val event = MotionEvent.obtain(now, now, MotionEvent.ACTION_OUTSIDE, -24f, -24f, 0)
        try { dialog.dispatchTouchEvent(event) } finally { event.recycle() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w390dp-h844dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeFirstExampleTest : FirstExampleHarness() {
    @Test fun emptyShortcutSafeModalBackOutsideAndOneCurrentExplicitReplaceThenVerifiedWorkspaceScope() {
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 390, 844)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ui.waitFor("signed-out first use") { ui.tag("first-intent-editor") != null }
            ui.clickTag("first-intent-example")
            assertEquals(firstUseCopy(HomeLocale.EN).example, ui.editable("first-intent-editor"))
            assertNull(NativeTestWindows.dialog())
            ui.clickTag("first-intent-example"); assertNull(NativeTestWindows.dialog()) // identical text, no friction
            val original = "  My own draft\nПроверь условия 🌿\n\n"
            ui.edit("first-intent-editor", original)
            val clipboard = activity.getSystemService(ClipboardManager::class.java)
            clipboard.setPrimaryClip(ClipData.newPlainText("sentinel", "unchanged clipboard"))
            val tags = listOf("locale-switch", "web-sign-in", "guest-web-entry", "guest-browser-web-entry", "fixture-sign-in", "first-intent-example")
            val oldActions = tags.associateWith { ui.tag(it)!!.config[SemanticsActions.OnClick].action!! }
            val oldEdit = ui.tag("first-intent-editor")!!.config[SemanticsActions.SetText].action!!
            val first = open(ui); ui.raster("m12-example-en-390x844"); assertPanel(ui, 358)
            assertTrue(ui.shown("The example will replace your text. Nothing will be sent."))
            val staleReplace = ui.tag("replace-first-draft")!!.config[SemanticsActions.OnClick].action!!
            val staleKeep = ui.tag("keep-first-draft")!!.config[SemanticsActions.OnClick].action!!
            oldActions.values.forEach { it.invoke() }; oldEdit(AnnotatedString("not intended")); ui.advance()
            assertSame(first, modal()); assertEquals(original, model.firstIntent.text.value)
            assertEquals(HomeSelection(), model.session.state.value.selection)
            assertNull(model.workspace.state.value.account); assertNull(model.workspace.state.value.selectedConversation)
            assertNull(shadowOf(activity).nextStartedActivity); assertNull(shadowOf(activity).nextStartedActivityForResult)
            assertEquals("unchanged clipboard", clipboard.primaryClip!!.getItemAt(0).text.toString())
            ui.clickTag("keep-first-draft")
            ui.waitFor("exact draft after Keep") { NativeTestWindows.dialog() == null && ui.editable("first-intent-editor") == original }
            ui.waitFor("focus restored without editor") { ui.tag("first-intent-example")?.config?.getOrNull(SemanticsProperties.Focused) == true }
            assertNotEquals(true, ui.tag("first-intent-editor")!!.config.getOrNull(SemanticsProperties.Focused))
            val second = open(ui)
            staleReplace.invoke(); staleKeep.invoke(); ui.advance()
            assertSame(second, modal()); assertEquals(original, model.firstIntent.text.value)
            second.onBackPressed()
            ui.waitFor("native Back retains draft") { NativeTestWindows.dialog() == null && ui.editable("first-intent-editor") == original }
            outside(open(ui))
            ui.waitFor("native outside retains draft") { NativeTestWindows.dialog() == null && ui.editable("first-intent-editor") == original }
            open(ui); ui.clickTag("replace-first-draft")
            ui.waitFor("only deliberate replacement") { NativeTestWindows.dialog() == null && ui.editable("first-intent-editor") == firstUseCopy(HomeLocale.EN).example }
            assertEquals("unchanged clipboard", clipboard.primaryClip!!.getItemAt(0).text.toString())
            assertNull(shadowOf(activity).nextStartedActivity); assertEquals(0, app.home.sends); assertEquals(0, app.authority.exchangeCount)
            ui.edit("first-intent-editor", original); open(ui)
            val oldOwnedChoice = ui.tag("replace-first-draft")!!.config[SemanticsActions.OnClick].action!!
            ui.clickTag("keep-first-draft"); ui.waitFor("guest draft returned") { ui.editable("first-intent-editor") == original }
            ui.scrollBy(1600f); ui.clickTag("fixture-sign-in")
            val signIn = shadowOf(activity).nextStartedActivityForResult!!
            val start = parseFixtureStart(signIn.intent)!!
            shadowOf(activity).callOnActivityResult(signIn.requestCode, Activity.RESULT_OK,
                Intent().setData(Uri.parse(app.authority.approve(start, "fixture-a"))))
            ui.waitFor("same exact local intent in verified account") { ui.editable("composer") == original }
            ui.clickTag("conversation-chooser"); ui.waitFor("available route") { ui.shown("ChatGPT conversation") }
            ui.clickText("ChatGPT conversation")
            ui.waitFor("explicit owned conversation") { model.workspace.state.value.selectedConversation != null && NativeTestWindows.dialog() == null }
            val committed = model.workspace.state.value.selectedConversation
            oldOwnedChoice.invoke(); staleReplace.invoke(); ui.advance()
            assertEquals(original, ui.editable("composer")); assertEquals(committed, model.workspace.state.value.selectedConversation)
            assertEquals("fixture-a", model.workspace.state.value.account!!.username); assertEquals(0, app.home.sends)
            model.signOut()
            ui.waitFor("new signed-out scope") { ui.tag("first-intent-editor") != null }
            ui.edit("first-intent-editor", "Different local draft")
            oldOwnedChoice.invoke(); ui.advance()
            assertEquals("Different local draft", ui.editable("first-intent-editor"))
            assertNull(model.firstIntent.exampleRequest.value); assertNull(model.workspace.state.value.selectedConversation)
            assertEquals(1, app.authority.exchangeCount); assertEquals(0, app.home.sends)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeCompactExampleRotationTest : FirstExampleHarness() {
    @Test fun russianTwoHundredPercentActualConfigurationRotationRetainsExactOriginalAndRejectsOldWindowChoice() {
        val config = Configuration(app.resources.configuration).apply { fontScale = 2f }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        app.vault.write(AuthDisk(selection = HomeSelection(locale = HomeLocale.RU)))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val initial = parent.get(); val ui = Ui(initial, 320, 720)
            val model = ViewModelProvider(initial)[SessionViewModel::class.java]
            val draft = "Проверь сайт LUCH.\nДай краткий ответ 🌿"
            ui.waitFor("initial RU first-use editor") { ui.tag("first-intent-editor") != null }
            assertEquals(2f, initial.resources.configuration.fontScale)
            ui.edit("first-intent-editor", draft); ui.scrollBy(-2000f)
            val action = ui.tag("guest-web-entry")!!
            assertEquals(0f, (action.positionInRoot.y + action.size.height - ui.tag("first-use")!!.boundsInRoot.bottom).coerceAtLeast(0f), .5f)
            ui.raster("m12-original-ru-320x720-font200")
            open(ui); assertPanel(ui, 288)
            assertTrue(ui.shown("Заменить черновик?")); assertTrue(ui.shown("Оставить черновик"))
            ui.raster("m12-example-ru-320x720-font200")
            val request = model.firstIntent.exampleRequest.value!!
            val oldReplace = ui.tag("replace-first-draft")!!.config[SemanticsActions.OnClick].action!!
            val oldKeep = ui.tag("keep-first-draft")!!.config[SemanticsActions.OnClick].action!!
            val before = Configuration(initial.resources.configuration)
            val landscape = Configuration(before).apply {
                orientation = Configuration.ORIENTATION_LANDSCAPE; screenWidthDp = 720; screenHeightDp = 320; smallestScreenWidthDp = 320
            }
            val metrics = DisplayMetrics().apply { setTo(initial.resources.displayMetrics); widthPixels = 720; heightPixels = 320 }
            // Robolectric's configurationChange creates/resumes the new Activity but does
            // not attach its new decor window. Complete the visible-window lifecycle.
            parent.configurationChange(landscape, metrics, before.diff(landscape)).visible().windowFocusChanged(true)
            val rotated = parent.get(); val wide = Ui(rotated, 720, 320)
            assertNotSame(initial, rotated)
            assertSame(model, ViewModelProvider(rotated)[SessionViewModel::class.java])
            assertEquals(Configuration.ORIENTATION_LANDSCAPE, rotated.resources.configuration.orientation)
            assertEquals(2f, rotated.resources.configuration.fontScale)
            wide.waitFor("same retained request after configuration rotation") { wide.tag("example-replacement-dialog") != null }
            assertSame(request, model.firstIntent.exampleRequest.value); assertEquals(draft, model.firstIntent.text.value)
            oldReplace.invoke(); oldKeep.invoke(); wide.advance()
            assertSame(request, model.firstIntent.exampleRequest.value); assertEquals(draft, model.firstIntent.text.value)
            assertPanel(wide, 480)
            wide.raster("m12-example-ru-landscape-720x320-font200")
            modal().onBackPressed()
            wide.waitFor("rotated native Back preserves original") { NativeTestWindows.dialog() == null && wide.editable("first-intent-editor") == draft }
            val portrait = Configuration(rotated.resources.configuration).apply {
                orientation = Configuration.ORIENTATION_PORTRAIT; screenWidthDp = 320; screenHeightDp = 720
            }
            val portraitMetrics = DisplayMetrics().apply { setTo(rotated.resources.displayMetrics); widthPixels = 320; heightPixels = 720 }
            parent.configurationChange(portrait, portraitMetrics, rotated.resources.configuration.diff(portrait)).visible().windowFocusChanged(true)
            val back = Ui(parent.get(), 320, 720)
            back.waitFor("portrait exact retained draft") { back.editable("first-intent-editor") == draft }
            back.scrollBy(-2000f); back.raster("m12-preserved-ru-320x720-font200")
            open(back); back.clickTag("replace-first-draft")
            back.waitFor("intentional RU replacement and M13 actual review") {
                back.editable("first-intent-editor") == firstUseCopy(HomeLocale.RU).example &&
                    model.firstIntent.exampleReview.value == null &&
                    listOf("first-intent-editor", "guest-web-entry").all { tag ->
                        back.tag(tag)?.let { it.boundsInRoot.height + .5f >= it.size.height } == true
                    }
            }
            val editor = back.tag("first-intent-editor")!!
            println("M13_POST_REPLACE editorVisibleHeight=" + editor.boundsInRoot.height + " editorFullHeight=" + editor.size.height +
                " actionVisibleHeight=" + back.tag("guest-web-entry")!!.boundsInRoot.height)
            back.raster("m13-post-m12-rotation-replace-ru-320x720-font200")
            assertEquals(0, app.home.sends); assertEquals(0, app.authority.exchangeCount); assertNull(app.vault.read().saved)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeTabletFirstExampleTest : FirstExampleHarness() {
    @Test fun tabletKeepsFullPearlEntryAndCenteredExplicitReplaceWithoutDispatch() {
        app.vault.write(AuthDisk(selection = HomeSelection(locale = HomeLocale.RU)))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 900, 1000)
            ui.waitFor("tablet first use") { ui.tag("first-intent-editor") != null }
            assertEquals(108, ui.tag("luch-full-wordmark")!!.size.width)
            val original = "Мой собственный черновик"
            ui.edit("first-intent-editor", original)
            open(ui); ui.raster("m12-example-ru-tablet-900x1000"); assertPanel(ui, 480)
            ui.clickTag("keep-first-draft")
            ui.waitFor("tablet exact cancellation") { ui.editable("first-intent-editor") == original }
            open(ui); ui.clickTag("replace-first-draft")
            ui.waitFor("explicit tablet example") { ui.editable("first-intent-editor") == firstUseCopy(HomeLocale.RU).example }
            assertNull(shadowOf(parent.get()).nextStartedActivity); assertEquals(0, app.home.sends); assertEquals(0, app.authority.exchangeCount)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}
