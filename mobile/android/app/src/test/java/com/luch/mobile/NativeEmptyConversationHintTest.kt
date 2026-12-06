package com.luch.mobile

import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Canvas
import android.util.DisplayMetrics
import android.view.inputmethod.InputMethodManager
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextRange
import androidx.lifecycle.ViewModelProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import kotlin.math.roundToInt

/** Checks the actual clipped native layout bounds, not only the presence of a string in semantics. */
internal abstract class EmptyConversationHintHarness : BrandVisualHarness() {
    private fun fullyInHistory(ui: Ui, node: SemanticsNode): Boolean {
        val b = node.boundsInRoot
        val h = ui.tag("history")!!.boundsInRoot
        return b.width >= node.size.width - .5f && b.height >= node.size.height - .5f &&
            b.top >= h.top - .5f && b.bottom <= h.bottom + .5f && b.left >= h.left - .5f && b.right <= h.right + .5f
    }

    private fun scrollHistory(ui: Ui, delta: Float) {
        assertTrue(ui.tag("history")!!.config[SemanticsActions.ScrollBy].action!!.invoke(0f, delta))
        ui.advance()
    }

    protected fun checkEmptyHint(ui: Ui, expected: String, hasDraft: Boolean) {
        ui.waitFor("contextual empty-conversation hint: $expected") {
            ui.tag("empty-conversation-hint")?.config?.getOrNull(SemanticsProperties.Text)?.singleOrNull()?.text == expected
        }
        val tag = "empty-conversation-hint"
        // Draft-filled state must fit immediately; the blank state retains its example and
        // may scroll normally on short screens. Its entire hint and action must be reachable.
        if (!hasDraft) repeat(16) {
            if (!fullyInHistory(ui, ui.tag(tag)!!)) scrollHistory(ui, 32f)
        }
        val hint = ui.tag(tag)!!
        val group = ui.tag("empty-conversation")!!
        assertEquals(true, group.config.getOrNull(SemanticsProperties.IsTraversalGroup))
        assertTrue("entire actual hint fits in history: ${hint.boundsInRoot} / ${hint.size} / ${ui.tag("history")!!.boundsInRoot}", fullyInHistory(ui, hint))
        assertNull(hint.config.getOrNull(SemanticsProperties.InvisibleToUser))
        assertNull(hint.config.getOrNull(SemanticsProperties.ContentDescription))
        assertNull(hint.config.getOrNull(SemanticsActions.OnClick))
        assertNull(hint.config.getOrNull(SemanticsActions.RequestFocus))
        val layouts = mutableListOf<TextLayoutResult>()
        assertTrue(hint.config[SemanticsActions.GetTextLayoutResult].action!!.invoke(layouts))
        val layout = layouts.single { it.layoutInput.text.text == expected }
        assertFalse("actual hint layout overflows: ${layout.size}, lines=${layout.lineCount}, scale=${layout.layoutInput.density.fontScale}", layout.hasVisualOverflow)
        assertEquals(LuchBrand.type.bodyLarge.fontSize, layout.layoutInput.style.fontSize)
        assertEquals(LuchBrand.type.bodyLarge.fontWeight, layout.layoutInput.style.fontWeight)
        assertEquals(LuchBrand.family, layout.layoutInput.style.fontFamily)
        assertEquals(2f, layout.layoutInput.density.fontScale)
        for (i in 0 until layout.lineCount) {
            assertFalse(layout.isLineEllipsized(i))
            assertTrue("full line $i lies in actual text bounds", layout.getLineLeft(i) >= -.5f && layout.getLineRight(i) <= layout.size.width + .5f &&
                layout.getLineTop(i) >= -.5f && layout.getLineBottom(i) <= layout.size.height + .5f)
        }
        val nodes = ui.nodes()
        fun index(name: String) = nodes.indexOfFirst { it.config.getOrNull(SemanticsProperties.TestTag) == name }.also { assertTrue("$name exists", it >= 0) }
        assertTrue(index(tag) < index("conversation-chooser"))
        assertTrue(index("conversation-chooser") < index("composer"))
        assertTrue(index("composer") < index("attach-content"))
        assertTrue(index("attach-content") < index("voice-dictate"))
        assertTrue(index("voice-dictate") < index("send"))
        assertTrue(hint.boundsInRoot.bottom <= ui.tag("conversation-chooser")!!.boundsInRoot.top + .5f)
        for (name in listOf("conversation-chooser", "composer", "send")) {
            val node = ui.tag(name)!!; val b = node.boundsInRoot
            assertTrue("$name remains fully reachable", b.width >= node.size.width - .5f && b.height >= node.size.height - .5f &&
                b.top >= -.5f && b.bottom <= ui.height + .5f && b.left >= -.5f && b.right <= ui.width + .5f)
        }
        assertTrue(ui.tag("send")!!.size.height >= 48 && ui.tag("send")!!.size.width >= 48)
        assertEquals(1, nodes.count { it.config.getOrNull(SemanticsProperties.Text)?.any { text -> text.text == expected } == true })
        assertFalse(ui.shown("Выберите чат и отправьте.")); assertFalse(ui.shown("Choose a conversation, then send."))
        if (hasDraft) {
            assertNull(ui.tag("empty-conversation-heading")); assertNull(ui.tag("signed-in-example"))
        } else {
            assertNotNull(ui.tag("empty-conversation-heading")!!.config.getOrNull(SemanticsProperties.Heading))
            assertTrue(index("empty-conversation-heading") < index(tag) && index(tag) < index("signed-in-example"))
        }
        println("M17_HINT ${ui.width}x${ui.height} draft=$hasDraft text=$expected lines=${layout.lineCount} visible=${hint.boundsInRoot} size=${hint.size} history=${ui.tag("history")!!.boundsInRoot} ordered=true")
    }

    protected fun checkBlankExampleReachable(ui: Ui) {
        val tag = "signed-in-example"
        repeat(16) { if (!fullyInHistory(ui, ui.tag(tag)!!)) scrollHistory(ui, 48f) }
        val example = ui.tag(tag)!!
        assertTrue("example can be fully brought into the actual viewport", fullyInHistory(ui, example))
        assertTrue(example.size.height >= 48)
        assertNotNull(example.config.getOrNull(SemanticsActions.OnClick))
        // Return to the heading via the same native scroll region; no focus or send action.
        if (!fullyInHistory(ui, ui.tag("empty-conversation-heading")!!)) scrollHistory(ui, -10000f)
        ui.waitFor("first blank heading fully visible") { fullyInHistory(ui, ui.tag("empty-conversation-heading")!!) }
    }

    protected fun assertOwned(model: SessionViewModel, scope: String, route: Conversation?, draft: String, locale: HomeLocale,
                              destination: MobileDestination = MobileDestination.CHAT, owner: String = "fixture-a") {
        val state = model.workspace.state.value
        assertEquals(scope, state.account!!.journalScope); assertEquals(owner, state.account.username)
        assertEquals(route, state.selectedConversation); assertEquals(draft, state.draft)
        assertEquals(HomeSelection(destination, locale), model.session.state.value.selection)
        assertTrue(state.visibleHistory.isEmpty()); assertEquals(0, app.home.sends)
    }

    protected fun chooseRoute(ui: Ui, model: SessionViewModel): Conversation {
        ui.clickTag("conversation-chooser"); ui.clickTag("choose-conversation-chatgpt-0")
        ui.waitFor("explicit committed conversation") { NativeTestWindows.dialog() == null && model.workspace.state.value.selectedConversation != null }
        return model.workspace.state.value.selectedConversation!!
    }

    protected fun editorPixels(ui: Ui, upperBand: Int): IntArray {
        ui.advance()
        val node = ui.tag("composer")!!; val b = node.boundsInRoot
        assertEquals(node.size.height.toFloat(), b.height, .5f)
        assertEquals(node.size.width.toFloat(), b.width, .5f)
        val width = node.size.width
        val bitmap = Bitmap.createBitmap(width, upperBand, Bitmap.Config.ARGB_8888)
        try {
            val canvas = Canvas(bitmap)
            canvas.translate(-b.left.roundToInt().toFloat(), -b.top.roundToInt().toFloat())
            ui.decor.draw(canvas)
            return IntArray(width * upperBand).also { pixels ->
                bitmap.getPixels(pixels, 0, width, 0, 0, width, upperBand)
                assertTrue("actual editor text must render", pixels.toSet().size > 10)
            }
        } finally { bitmap.recycle() }
    }

    protected fun assertNoDispatch(ui: Ui) {
        assertEquals(0, app.home.sends)
        assertNull(shadowOf(ui.activity).nextStartedActivity)
        assertNull(shadowOf(ui.activity).nextStartedActivityForResult)
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativePhoneEmptyConversationHintTest : EmptyConversationHintHarness() {
    @Test fun contextualHintFitsBeforeComposerAtTwoHundredPercentAndKeepsActualFocusedScrolledDraftAndAccountScope() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        val saved = app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        // Exactly the previous M16 cropped-raster draft, including the leading/trailing whitespace.
        val draft = "  Черновик 🌿\nExact line\n"
        try {
            val activity = parent.get(); val ui = Ui(activity, 320, 720)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            checkEmptyHint(ui, "Опишите задачу и выберите чат.", false)
            checkBlankExampleReachable(ui)
            val account = model.workspace.state.value.account!!.journalScope
            assertOwned(model, account, null, "", HomeLocale.RU)
            val editor = ui.tag("composer")!!
            assertTrue(editor.config[SemanticsActions.RequestFocus].action!!.invoke())
            ui.waitFor("user explicitly focuses editor") { ui.tag("composer")!!.config.getOrNull(SemanticsProperties.Focused) == true }
            val ime = shadowOf(activity.getSystemService(InputMethodManager::class.java))
            val keyboardChanges = mutableListOf<Boolean>()
            ime.setSoftInputVisibilityHandler { keyboardChanges += it }
            val oldIme = ime.isSoftInputVisible
            ui.edit("composer", draft)
            checkEmptyHint(ui, "Выберите чат для ответа.", true)
            assertEquals(editor.id, ui.tag("composer")!!.id)
            assertEquals(true, ui.tag("composer")!!.config.getOrNull(SemanticsProperties.Focused))
            assertEquals(oldIme, ime.isSoftInputVisible); assertTrue(keyboardChanges.isEmpty())
            assertOwned(model, account, null, draft, HomeLocale.RU)
            assertNotNull(ui.tag("send")!!.config.getOrNull(SemanticsProperties.Disabled))
            ui.raster("m17-phone-unselected-ru-320x720-font200")

            ui.clickTag("conversation-chooser")
            ui.waitFor("actual dialog") { NativeTestWindows.dialog() != null }
            NativeTestWindows.dialog()!!.onBackPressed()
            ui.waitFor("Back cancels without selecting") { NativeTestWindows.dialog() == null }
            checkEmptyHint(ui, "Выберите чат для ответа.", true)
            assertOwned(model, account, null, draft, HomeLocale.RU)
            val route = chooseRoute(ui, model)
            checkEmptyHint(ui, "Проверьте текст перед отправкой.", true)
            assertOwned(model, account, route, draft, HomeLocale.RU)
            assertNotEquals(true, ui.tag("composer")!!.config.getOrNull(SemanticsProperties.Focused))
            assertNull(ui.tag("send")!!.config.getOrNull(SemanticsProperties.Disabled))
            ui.raster("m17-phone-selected-ru-320x720-font200")
            ui.clickTag("locale-switch")
            checkEmptyHint(ui, "Review your draft before sending.", true)
            assertOwned(model, account, route, draft, HomeLocale.EN)
            ui.raster("m17-phone-selected-en-320x720-font200")

            // Actual editor remains the existing BasicTextField: move a real caret through its
            // internal scrolling viewport, insert at the caret and compare unaffected pixels.
            val longDraft = (1..12).joinToString("\n") { "$it. Строка $it 🌿" } + "\n"
            ui.edit("composer", longDraft)
            val node = ui.tag("composer")!!
            assertTrue(node.config[SemanticsActions.RequestFocus].action!!.invoke())
            ui.waitFor("focused editor") { ui.tag("composer")!!.config.getOrNull(SemanticsProperties.Focused) == true }
            fun select(offset: Int) {
                assertTrue(ui.tag("composer")!!.config[SemanticsActions.SetSelection].action!!.invoke(offset, offset, false))
                ui.waitFor("editor caret $offset") { ui.tag("composer")!!.config[SemanticsProperties.TextSelectionRange] == TextRange(offset) }
            }
            select(0); val first = editorPixels(ui, 24)
            val end = longDraft.length - 2
            // Choose a safe Unicode codepoint boundary immediately before the last emoji.
            val safeEnd = if (Character.isLowSurrogate(longDraft[end])) end - 1 else end
            select(safeEnd); val last = editorPixels(ui, 24)
            assertFalse("actual internal viewport has scrolled", first.contentEquals(last))
            val previousIme = ime.isSoftInputVisible; keyboardChanges.clear()
            assertTrue(ui.tag("composer")!!.config[SemanticsActions.InsertTextAtCursor].action!!.invoke(AnnotatedString("!")))
            val expected = longDraft.substring(0, safeEnd) + "!" + longDraft.substring(safeEnd)
            ui.waitFor("exact ordinary edit") { ui.editable("composer") == expected && ui.tag("composer")!!.config[SemanticsProperties.TextSelectionRange] == TextRange(safeEnd + 1) }
            checkEmptyHint(ui, "Review your draft before sending.", true)
            assertEquals(node.id, ui.tag("composer")!!.id)
            assertEquals(true, ui.tag("composer")!!.config.getOrNull(SemanticsProperties.Focused))
            assertArrayEquals("ordinary edit preserves the already-scrolled upper editor pixels", last, editorPixels(ui, 24))
            assertEquals(previousIme, ime.isSoftInputVisible); assertTrue(keyboardChanges.isEmpty())
            assertOwned(model, account, route, expected, HomeLocale.EN)
            ui.raster("m17-phone-focused-long-draft-en-320x720-font200")
            assertEquals(1, app.authority.exchangeCount); assertNoDispatch(ui)

            // Existing account revocation and replacement must not leave the previous hint,
            // selected conversation, or private draft attached to the new owner.
            app.grants.remove(sha256(saved.credential.value.encodeToByteArray())); model.foreground()
            ui.waitFor("revoked A hides owned composer") { ui.tag("first-intent-editor") != null && ui.tag("composer") == null }
            assertNull(ui.tag("empty-conversation-hint")); assertNull(model.workspace.state.value.account)
            assertNull(model.workspace.state.value.selectedConversation); assertEquals("", model.workspace.state.value.draft)
            parent.pause().stop().destroy()
            app.signedIn("fixture-b", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
            parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
            val fresh = Ui(parent.get(), 320, 720); val next = ViewModelProvider(parent.get())[SessionViewModel::class.java]
            checkEmptyHint(fresh, "Describe a task and choose a conversation.", false)
            checkBlankExampleReachable(fresh)
            val nextScope = next.workspace.state.value.account!!.journalScope
            assertNotEquals(account, nextScope); assertOwned(next, nextScope, null, "", HomeLocale.EN, owner = "fixture-b")
            assertEquals("", fresh.editable("composer")); assertEquals(2, app.authority.exchangeCount); assertNoDispatch(fresh)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletEmptyConversationHintTest : EmptyConversationHintHarness() {
    @Test fun actualTabletAndExistingWideThresholdRetainOwnedHintDraftDestinationAndExplicitLocaleAfterRecreation() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val draft = "  Многострочный черновик\nExact text 🌿\nThird line\n"
        try {
            val activity = parent.get(); var ui = Ui(activity, 900, 1000)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            checkEmptyHint(ui, "Опишите задачу и выберите чат.", false)
            val account = model.workspace.state.value.account!!.journalScope
            ui.edit("composer", draft)
            checkEmptyHint(ui, "Выберите чат для ответа.", true)
            val route = chooseRoute(ui, model)
            checkEmptyHint(ui, "Проверьте текст перед отправкой.", true)
            assertOwned(model, account, route, draft, HomeLocale.RU)
            ui.raster("m17-tablet-selected-ru-900x1000-font200")
            val landscape = Configuration(activity.resources.configuration).apply {
                orientation = Configuration.ORIENTATION_LANDSCAPE; screenWidthDp = 720; screenHeightDp = 480; smallestScreenWidthDp = 480
            }
            val metrics = DisplayMetrics().apply { setTo(activity.resources.displayMetrics); widthPixels = 720; heightPixels = 480 }
            parent.configurationChange(landscape, metrics, activity.resources.configuration.diff(landscape)).visible().windowFocusChanged(true)
            val resized = parent.get(); ui = Ui(resized, 720, 480)
            assertNotSame(activity, resized); assertSame(model, ViewModelProvider(resized)[SessionViewModel::class.java])
            checkEmptyHint(ui, "Проверьте текст перед отправкой.", true)
            assertOwned(model, account, route, draft, HomeLocale.RU)
            assertEquals(draft, ui.editable("composer")); assertNotNull(ui.tag("main-navigation-rail"))
            ui.raster("m17-tablet-selected-ru-720x480-font200")
            ui.clickTag("nav-tasks"); ui.waitFor("History selected") { ui.shown("Задачи и файлы") }
            assertOwned(model, account, route, draft, HomeLocale.RU, MobileDestination.TASKS)
            ui.clickTag("locale-switch")
            ui.waitFor("EN History remains selected") { model.session.state.value.selection == HomeSelection(MobileDestination.TASKS, HomeLocale.EN) }
            ui.clickTag("nav-chat")
            checkEmptyHint(ui, "Review your draft before sending.", true)
            assertOwned(model, account, route, draft, HomeLocale.EN)
            ui.raster("m17-tablet-selected-en-720x480-font200")
            // Explicitly clearing the editor does not discard the committed route. The
            // blank welcome has the truthful next step and a reachable native example.
            ui.edit("composer", "")
            checkEmptyHint(ui, "Describe your task.", false)
            checkBlankExampleReachable(ui)
            assertOwned(model, account, route, "", HomeLocale.EN)
            ui.raster("m17-tablet-empty-selected-en-720x480-font200")
            assertNotNull(ui.tag("send")!!.config.getOrNull(SemanticsProperties.Disabled))
            assertEquals(1, app.authority.exchangeCount); assertNoDispatch(ui)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}
