package com.luch.mobile

import android.app.Activity
import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
import android.util.DisplayMetrics
import android.view.inputmethod.InputMethodManager
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.text.AnnotatedString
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
import java.io.File

/** Hold the actual action delivered by the native blank-state semantics node, as the platform
 * may deliver an already captured accessibility/click callback after a newer editor event. */
internal abstract class SignedInExampleHarness : EmptyConversationHintHarness() {
    protected fun retainedExample(ui: Ui, locale: HomeLocale): () -> Boolean {
        ui.waitFor("current localized blank example") { ui.tag("signed-in-example") != null && ui.shown(firstUseCopy(locale).exampleTitle) }
        repeat(16) {
            val node = ui.tag("signed-in-example")!!
            val b = node.boundsInRoot; val history = ui.tag("history")!!.boundsInRoot
            if (b.height >= node.size.height - .5f && b.width >= node.size.width - .5f &&
                b.top >= history.top - .5f && b.bottom <= history.bottom + .5f) {
                assertTrue(node.size.height >= 48)
                assertNull(node.config.getOrNull(SemanticsProperties.Disabled))
                return node.config[SemanticsActions.OnClick].action!!
            }
            ui.tag("history")!!.config[SemanticsActions.ScrollBy].action!!.invoke(0f, 48f)
            ui.advance()
        }
        error("Visible current native example action was not reachable")
    }

    protected fun focusAndCaret(ui: Ui, offset: Int) {
        val editor = ui.tag("composer")!!
        if (editor.config.getOrNull(SemanticsProperties.Focused) != true)
            assertTrue(editor.config[SemanticsActions.RequestFocus].action!!.invoke())
        ui.waitFor("explicit existing editor focus") { ui.tag("composer")!!.config.getOrNull(SemanticsProperties.Focused) == true }
        if (ui.tag("composer")!!.config.getOrNull(SemanticsProperties.TextSelectionRange) != TextRange(offset))
            assertTrue(ui.tag("composer")!!.config[SemanticsActions.SetSelection].action!!.invoke(offset, offset, false))
        ui.waitFor("exact caret $offset") { ui.tag("composer")!!.config[SemanticsProperties.TextSelectionRange] == TextRange(offset) }
    }

    protected fun invokeWithoutChange(ui: Ui, model: SessionViewModel, oldAction: () -> Boolean, reason: String,
                                      raster: String? = null, compareEditorPixels: Boolean = false) {
        ui.advance()
        val before = model.workspace.state.value
        val selection = model.session.state.value.selection
        val editor = ui.tag("composer")
        val editorText = ui.editable("composer")
        val caret = editor?.config?.getOrNull(SemanticsProperties.TextSelectionRange)
        val focused = editor?.config?.getOrNull(SemanticsProperties.Focused)
        val pixels = if (compareEditorPixels) editorPixels(ui, 24) else null
        val ime = shadowOf(ui.activity.getSystemService(InputMethodManager::class.java))
        val oldIme = ime.isSoftInputVisible
        val keyboardChanges = mutableListOf<Boolean>()
        ime.setSoftInputVisibilityHandler { keyboardChanges += it }
        val journal = File(app.noBackupFilesDir, "m7-test-voice/draft.bin")
        val journalBytes = if (journal.isFile) journal.readBytes() else null
        val journalRecord = app.voiceDraftStore.read()
        // The semantics wrapper may report handled=true even if the scoped callback is a no-op.
        oldAction.invoke(); ui.advance()
        raster?.let { ui.raster(it) }
        val after = model.workspace.state.value
        println("M18_NATIVE $reason before=${sha256(before.draft.encodeToByteArray())} after=${sha256(after.draft.encodeToByteArray())} beforeChars=${before.draft.length} afterChars=${after.draft.length} equal=${before.draft == after.draft}")
        assertEquals("$reason: retained example must preserve the newer exact native draft", before.draft, after.draft)
        assertEquals(editorText, ui.editable("composer"))
        assertEquals(before.account, after.account); assertEquals(before.epoch, after.epoch)
        assertEquals(before.selectedConversation, after.selectedConversation); assertEquals(selection, model.session.state.value.selection)
        assertEquals(editor?.id, ui.tag("composer")?.id)
        assertEquals(caret, ui.tag("composer")?.config?.getOrNull(SemanticsProperties.TextSelectionRange))
        assertEquals(focused, ui.tag("composer")?.config?.getOrNull(SemanticsProperties.Focused))
        if (pixels != null) assertArrayEquals("unchanged actual scrolled editor pixels", pixels, editorPixels(ui, 24))
        assertEquals(oldIme, ime.isSoftInputVisible); assertTrue("no keyboard visibility change", keyboardChanges.isEmpty())
        assertEquals(journalRecord, app.voiceDraftStore.read())
        if (journalBytes == null) assertFalse(journal.isFile) else assertArrayEquals(journalBytes, journal.readBytes())
        assertEquals(0, app.home.sends)
        assertNull(NativeTestWindows.dialog())
    }

    protected fun fillFresh(ui: Ui, model: SessionViewModel, locale: HomeLocale): () -> Boolean {
        val current = retainedExample(ui, locale)
        val node = ui.tag("composer")!!
        val focused = node.config.getOrNull(SemanticsProperties.Focused)
        val ime = shadowOf(ui.activity.getSystemService(InputMethodManager::class.java))
        val oldIme = ime.isSoftInputVisible; val keyboardChanges = mutableListOf<Boolean>()
        ime.setSoftInputVisibilityHandler { keyboardChanges += it }
        current.invoke()
        val exact = firstUseCopy(locale).example
        ui.waitFor("fresh blank example fills approved locale exactly") { ui.editable("composer") == exact && model.workspace.state.value.draft == exact }
        assertEquals(node.id, ui.tag("composer")!!.id)
        assertEquals(focused, ui.tag("composer")!!.config.getOrNull(SemanticsProperties.Focused))
        assertEquals(oldIme, ime.isSoftInputVisible); assertTrue(keyboardChanges.isEmpty())
        assertNull(NativeTestWindows.dialog()); assertEquals(0, app.home.sends)
        return current
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativePhoneSignedInExampleTest : SignedInExampleHarness() {
    @Test fun retainedBlankActionCannotOverwriteNewlyTypedFocusedMultilineDraft() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 320, 720)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            checkEmptyHint(ui, "Опишите задачу и выберите чат.", false)
            // Actual native button observed in a genuinely blank owned editor.
            val old = retainedExample(ui, HomeLocale.RU)
            ui.raster("m18-phone-current-blank-example-ru-320x720-font200")
            val draft = (1..12).joinToString("\n") { "$it. Мой текст $it 🌿" } + "\n  EXACT END"
            focusAndCaret(ui, 0); ui.edit("composer", draft)
            focusAndCaret(ui, draft.length - 4)
            checkEmptyHint(ui, "Выберите чат для ответа.", true)
            assertEquals(draft, ui.editable("composer"))
            ui.raster("m18-phone-draft-before-retained-example-ru-320x720-font200")
            invokeWithoutChange(ui, model, old, "newly typed focused Unicode multiline", "m18-phone-draft-after-retained-example-ru-320x720-font200", true)

            // A mere live-isBlank guard would incorrectly resurrect the first action once
            // the user clears the editor. Its original presentation revision must be spent.
            ui.edit("composer", "")
            val afterClear = retainedExample(ui, HomeLocale.RU)
            invokeWithoutChange(ui, model, old, "clear back to blank must not revive prior example")
            // Deliver an actual editor semantics event and the retained action in the same
            // main dispatcher turn, before Compose can hide the old blank-state button.
            val immediate = "  Новое намерение\nNew exact line 🌿\n"
            assertTrue(ui.tag("composer")!!.config[SemanticsActions.SetText].action!!.invoke(AnnotatedString(immediate)))
            assertEquals(immediate, model.workspace.state.value.draft)
            afterClear.invoke()
            ui.waitFor("same-turn native typing wins") { ui.editable("composer") == immediate }
            assertEquals(immediate, model.workspace.state.value.draft)

            ui.edit("composer", "")
            val fromBlank = retainedExample(ui, HomeLocale.RU)
            // Two ordinary synchronous model edits can conflate to the same visible text.
            // The currently rendered blank action must get a new revision nevertheless.
            model.workspace.editDraft("temporary exact UI edit")
            model.workspace.editDraft("")
            ui.advance()
            invokeWithoutChange(ui, model, fromBlank, "rapid edit/clear ABA before rendering")
            val accepted = fillFresh(ui, model, HomeLocale.RU)
            ui.raster("m18-phone-fresh-example-ru-320x720-font200")
            invokeWithoutChange(ui, model, accepted, "duplicate of accepted blank-fill")
            assertNoDispatch(ui); assertEquals(1, app.authority.exchangeCount)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeConversationTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletSignedInExampleTest : SignedInExampleHarness() {
    @Test fun staleRouteLocalePageAccountAndDisposedActivityCannotFillCurrentBlankOrOwnedDraft() {
        val fixture = app as NativeConversationTestApplication
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); var ui = Ui(activity, 900, 1000)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            checkEmptyHint(ui, "Describe a task and choose a conversation.", false)
            val scopeA = model.workspace.state.value.account!!.journalScope
            val noRoute = retainedExample(ui, HomeLocale.EN)
            fun choose(route: Conversation) {
                ui.clickTag("conversation-chooser")
                ui.clickTag("choose-device-${route.deviceId}")
                ui.clickTag("choose-conversation-${route.provider}-0")
                ui.waitFor("actual explicit route ${route.thread}") {
                    NativeTestWindows.dialog() == null && model.workspace.state.value.selectedConversation == route
                }
            }
            choose(fixture.first)
            invokeWithoutChange(ui, model, noRoute, "old unselected route while selected editor is still blank")
            retainedExample(ui, HomeLocale.EN)
            ui.raster("m18-tablet-current-example-en-900x1000-font200")
            val enAccepted = fillFresh(ui, model, HomeLocale.EN)
            ui.raster("m18-tablet-fresh-example-en-900x1000-font200")
            invokeWithoutChange(ui, model, enAccepted, "duplicate of accepted EN blank-fill")
            ui.edit("composer", "")
            val routeA = retainedExample(ui, HomeLocale.EN)
            choose(fixture.other)
            invokeWithoutChange(ui, model, routeA, "old route after explicit different conversation")
            choose(fixture.first)
            invokeWithoutChange(ui, model, routeA, "old route after actual round trip")
            val oldLocale = retainedExample(ui, HomeLocale.EN)
            ui.clickTag("locale-switch")
            checkEmptyHint(ui, "Опишите задачу.", false)
            invokeWithoutChange(ui, model, oldLocale, "old EN example after explicit RU selection")
            val oldRu = retainedExample(ui, HomeLocale.RU)
            val selected = model.session.state.value.selection
            model.chooseVoiceAware(selected.copy(locale = HomeLocale.EN))
            model.chooseVoiceAware(selected)
            ui.advance()
            invokeWithoutChange(ui, model, oldRu, "locale round trip before rendering")
            val oldPage = retainedExample(ui, HomeLocale.RU)
            ui.clickTag("nav-tasks"); ui.waitFor("History selected") { model.session.state.value.selection.section == MobileDestination.TASKS }
            invokeWithoutChange(ui, model, oldPage, "outgoing Chat action on History")
            ui.clickTag("nav-chat"); checkEmptyHint(ui, "Опишите задачу.", false)
            invokeWithoutChange(ui, model, oldPage, "old Chat presentation after returning from History")
            assertOwned(model, scopeA, fixture.first, "", HomeLocale.RU)

            // Explicit existing synthetic sign-out/sign-in to B in the SAME Activity/model.
            // The old shell is not destroyed, so shellAlive alone cannot be the owner fence.
            val staleA = retainedExample(ui, HomeLocale.RU)
            model.signOut()
            ui.waitFor("signed-out editor and revoked workspace") { ui.tag("first-intent-editor") != null && model.workspace.state.value.account == null }
            invokeWithoutChange(ui, model, staleA, "A action after explicit sign-out")
            ui.scrollBy(1600f); ui.clickTag("fixture-sign-in")
            val shadow = shadowOf(activity)
            val approval = shadow.nextStartedActivityForResult!!
            // Robolectric records this one deliberate fixture Activity in both start queues.
            // Consume only that exact launch before asserting that later callbacks launch none.
            shadow.nextStartedActivity?.let { launched ->
                assertEquals(approval.intent.component, launched.component)
                assertEquals(approval.intent.action, launched.action)
                assertEquals(approval.intent.dataString, launched.dataString)
            }
            assertNull(shadow.nextStartedActivity); assertNull(shadow.nextStartedActivityForResult)
            val start = parseFixtureStart(approval.intent)!!
            shadow.callOnActivityResult(approval.requestCode, Activity.RESULT_OK,
                Intent().setData(Uri.parse(app.authority.approve(start, "fixture-b"))))
            ui.waitFor("B's own blank editor in the same Activity") {
                model.workspace.state.value.account?.username == "fixture-b" && ui.editable("composer") == ""
            }
            assertSame(model, ViewModelProvider(activity)[SessionViewModel::class.java])
            val scopeB = model.workspace.state.value.account!!.journalScope
            assertNotEquals(scopeA, scopeB)
            invokeWithoutChange(ui, model, staleA, "A action cannot fill B's genuinely blank owned editor")

            val staleB = retainedExample(ui, HomeLocale.RU)
            // Existing local voice-draft fixture: explicitly prepare a managed unsent record,
            // then perform an ordinary native edit. The rejection must not rewrite its bytes.
            val dictation = model.workspace.dictationAnchor(HomeLocale.RU)!!
            assertTrue(model.workspace.beginDictation(dictation))
            model.workspace.finishDictation(dictation, "Synthetic local voice draft")
            ui.waitFor("existing locally managed draft") { ui.editable("composer") == "Synthetic local voice draft" }
            val draft = (1..10).joinToString("\n") { "$it. Точный текст B 🌿" } + "\n  EXACT B END"
            ui.edit("composer", draft); focusAndCaret(ui, draft.length - 4)
            assertEquals(draft, app.voiceDraftStore.read()!!.text)
            invokeWithoutChange(ui, model, staleA, "A action cannot touch B's typed managed draft", null, true)
            invokeWithoutChange(ui, model, staleB, "B's own delayed action preserves exact encrypted unsent record",
                "m18-tablet-b-draft-preserved-ru-900x1000-font200", true)
            assertOwned(model, scopeB, null, draft, HomeLocale.RU, owner = "fixture-b")

            ui.edit("composer", "")
            val disposed = retainedExample(ui, HomeLocale.RU)
            val landscape = Configuration(activity.resources.configuration).apply {
                orientation = Configuration.ORIENTATION_LANDSCAPE; screenWidthDp = 720; screenHeightDp = 480; smallestScreenWidthDp = 480
            }
            val metrics = DisplayMetrics().apply { setTo(activity.resources.displayMetrics); widthPixels = 720; heightPixels = 480 }
            parent.configurationChange(landscape, metrics, activity.resources.configuration.diff(landscape)).visible().windowFocusChanged(true)
            val resized = parent.get(); ui = Ui(resized, 720, 480)
            assertNotSame(activity, resized); assertSame(model, ViewModelProvider(resized)[SessionViewModel::class.java])
            checkEmptyHint(ui, "Опишите задачу и выберите чат.", false)
            invokeWithoutChange(ui, model, disposed, "disposed Activity cannot fill same retained ViewModel's blank editor")
            retainedExample(ui, HomeLocale.RU)
            ui.raster("m18-tablet-b-blank-ru-720x480-font200")
            val accepted = fillFresh(ui, model, HomeLocale.RU)
            ui.raster("m18-tablet-b-fresh-example-ru-720x480-font200")
            invokeWithoutChange(ui, model, accepted, "fresh current tablet action replay is inert")
            assertOwned(model, scopeB, null, firstUseCopy(HomeLocale.RU).example, HomeLocale.RU, owner = "fixture-b")
            assertEquals(2, app.authority.exchangeCount); assertNoDispatch(ui)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}
