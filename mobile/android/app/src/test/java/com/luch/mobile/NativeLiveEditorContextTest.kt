package com.luch.mobile

import android.app.Activity
import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
import android.util.DisplayMetrics
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import androidx.compose.ui.InternalComposeUiApi
import androidx.compose.ui.ExperimentalComposeUiApi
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

/** Actual host Compose editor/Android input connection; no installed keyboard, auth or device. */
@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeLiveEditorContextTest : SignedInExampleHarness() {
    @Test fun sameTurnUnicodeAndComposingInputKeepLiveEditorAndExactOwnedRecord() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 320, 720)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            checkEmptyHint(ui, "Опишите задачу и выберите чат.", false)
            val route = chooseRoute(ui, model); val owner = model.workspace.state.value.account!!.journalScope
            val voice = model.workspace.dictationAnchor(HomeLocale.RU)!!
            assertTrue(model.workspace.beginDictation(voice)); model.workspace.finishDictation(voice, "Synthetic local seed")
            ui.waitFor("managed editor") { ui.editable("composer") == "Synthetic local seed" }
            val node = ui.tag("composer")!!
            focusAndCaret(ui, "Synthetic local seed".length)
            val context = model.workspace.state.value.signedInEditorAnchor(HomeLocale.RU)!!
            val initialRevision = model.workspace.state.value.composerRevision
            val input = ui.tag("composer")!!.config[SemanticsActions.SetText].action!!
            val first = "  Мой точно сохранённый текст\nи"
            val second = (1..10).joinToString("\n") { "$it. Строка $it 🌿" } + "\n  EXACT END"
            // Both native callbacks arrive in one UI turn, before a collected draft can redraw.
            assertTrue(input.invoke(AnnotatedString(first)))
            assertEquals(first, model.workspace.state.value.draft)
            assertTrue(input.invoke(AnnotatedString(second)))
            assertEquals(second, model.workspace.state.value.draft)
            assertEquals(context, model.workspace.state.value.signedInEditorAnchor(HomeLocale.RU))
            assertTrue(model.workspace.state.value.composerRevision > initialRevision)
            ui.waitFor("live current Unicode input") { ui.editable("composer") == second }
            assertEquals(node.id, ui.tag("composer")!!.id)
            assertEquals(second, app.voiceDraftStore.read()!!.text)
            focusAndCaret(ui, second.length)
            val ime = shadowOf(activity.getSystemService(InputMethodManager::class.java))
            val priorIme = ime.isSoftInputVisible; val keyboardChanges = mutableListOf<Boolean>()
            ime.setSoftInputVisibilityHandler { keyboardChanges += it }

            // Drive the focused Android Compose input target, not a model substitute for IME.
            val editorView = NativeTestWindows.activeRoot(ui.decor) as View
            val connection = editorView.onCreateInputConnection(EditorInfo()) ?: error("Actual focused Compose input connection unavailable")
            try {
                assertTrue(connection.setComposingText("и\u0306", 1))
                ui.waitFor("first composing text") { ui.editable("composer") == second + "и\u0306" }
                assertEquals(second + "и\u0306", app.voiceDraftStore.read()!!.text)
                assertTrue(connection.setComposingText("й🌿", 1))
                ui.waitFor("composing text replaced, not appended") { ui.editable("composer") == second + "й🌿" }
                assertTrue(connection.commitText("й🌿", 1))
                val composed = second + "й🌿"
                ui.waitFor("exact committed composition/caret") {
                    ui.editable("composer") == composed && ui.tag("composer")!!.config.getOrNull(SemanticsProperties.TextSelectionRange) == TextRange(composed.length)
                }
                assertEquals(context, model.workspace.state.value.signedInEditorAnchor(HomeLocale.RU))
                assertEquals(composed, app.voiceDraftStore.read()!!.text)
                assertEquals(node.id, ui.tag("composer")!!.id)
                assertEquals(true, ui.tag("composer")!!.config.getOrNull(SemanticsProperties.Focused))
                assertEquals(priorIme, ime.isSoftInputVisible); assertTrue(keyboardChanges.isEmpty())
                checkEmptyHint(ui, "Проверьте текст перед отправкой.", true)
                ui.raster("m20-phone-live-ime-ru-320x720-font200")
                assertOwned(model, owner, route, composed, HomeLocale.RU)
                println("M20_LIVE_EDITOR sameTurn=2 sameNode=${node.id} contextStable=true composingReplacement=true exactChars=${composed.length} sha256=${sha256(composed.encodeToByteArray())} focus=true imeUnchanged=true")
            } finally { connection.closeConnection() }

            // Explicit page/locale round trips before Compose has an intermediate frame:
            // the old logical destination is spent, but the live editor is not re-keyed.
            val observed = model.session.state.value
            val before = model.workspace.state.value.draft
            val journal = File(app.noBackupFilesDir, "m7-test-voice/draft.bin")
            val bytes = journal.readBytes()
            model.chooseVoiceAware(observed.selection.copy(section = MobileDestination.TASKS))
            model.chooseVoiceAware(observed.selection)
            model.chooseVoiceAware(observed.selection.copy(locale = HomeLocale.EN))
            model.chooseVoiceAware(observed.selection)
            assertFalse(model.editSignedInDraft(context, observed, "Synthetic outgoing input"))
            assertEquals(before, model.workspace.state.value.draft)
            assertArrayEquals(bytes, journal.readBytes())
            ui.advance()
            assertEquals(node.id, ui.tag("composer")!!.id)
            val fresh = "$before\n  Current edit 🌿\n"
            ui.edit("composer", fresh); assertEquals(fresh, app.voiceDraftStore.read()!!.text)
            focusAndCaret(ui, fresh.length - 4)
            assertOwned(model, owner, route, fresh, HomeLocale.RU)
            assertNoDispatch(ui)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletEditorContextTest : SignedInExampleHarness() {
    @Test fun replacedAccountAndDisposedActivityCannotChangeNewEditorButFreshInputWorks() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val first = parent.get(); var ui = Ui(first, 900, 1000)
            val model = ViewModelProvider(first)[SessionViewModel::class.java]
            checkEmptyHint(ui, "Describe a task and choose a conversation.", false)
            val a = model.workspace.state.value.account!!.journalScope
            ui.edit("composer", "  A's local draft 🌿\n")
            val aInput = ui.tag("composer")!!.config[SemanticsActions.SetText].action!!
            model.signOut()
            ui.waitFor("synthetic sign-out") { ui.tag("first-intent-editor") != null && model.workspace.state.value.account == null }
            ui.scrollBy(1600f); ui.clickTag("fixture-sign-in")
            val shadow = shadowOf(first); val approval = shadow.nextStartedActivityForResult!!
            shadow.nextStartedActivity?.let { launched ->
                assertEquals(approval.intent.component, launched.component)
                assertEquals(approval.intent.action, launched.action)
                assertEquals(approval.intent.dataString, launched.dataString)
            }
            assertNull(shadow.nextStartedActivity); assertNull(shadow.nextStartedActivityForResult)
            val start = parseFixtureStart(approval.intent)!!
            shadow.callOnActivityResult(approval.requestCode, Activity.RESULT_OK,
                Intent().setData(Uri.parse(app.authority.approve(start, "fixture-b"))))
            ui.waitFor("current synthetic B editor") { model.workspace.state.value.account?.username == "fixture-b" && ui.editable("composer") == "" }
            val b = model.workspace.state.value.account!!.journalScope; assertNotEquals(a, b)
            val voice = model.workspace.dictationAnchor(HomeLocale.EN)!!
            assertTrue(model.workspace.beginDictation(voice)); model.workspace.finishDictation(voice, "Synthetic local B seed")
            ui.waitFor("new managed editor") { ui.editable("composer") == "Synthetic local B seed" }
            val draft = (1..10).joinToString("\n") { "$it. Exact B line 🌿" } + "\n  END B"
            ui.edit("composer", draft); focusAndCaret(ui, draft.length - 4)
            invokeWithoutChange(ui, model, { aInput.invoke(AnnotatedString("Synthetic disposed text")) },
                "M20 prior editor after explicit synthetic account change", "m20-tablet-b-live-en-900x1000-font200", true)
            assertOwned(model, b, null, draft, HomeLocale.EN, owner = "fixture-b")
            val oldActivityInput = ui.tag("composer")!!.config[SemanticsActions.SetText].action!!
            val landscape = Configuration(first.resources.configuration).apply {
                orientation = Configuration.ORIENTATION_LANDSCAPE; screenWidthDp = 720; screenHeightDp = 480; smallestScreenWidthDp = 480
            }
            val metrics = DisplayMetrics().apply { setTo(first.resources.displayMetrics); widthPixels = 720; heightPixels = 480 }
            parent.configurationChange(landscape, metrics, first.resources.configuration.diff(landscape)).visible().windowFocusChanged(true)
            val rotated = parent.get(); ui = Ui(rotated, 720, 480)
            assertNotSame(first, rotated); assertSame(model, ViewModelProvider(rotated)[SessionViewModel::class.java])
            ui.waitFor("exact restored editor") { ui.editable("composer") == draft }
            val latest = "$draft\n  Новый текст после поворота 🧑‍💻\n"
            ui.edit("composer", latest); focusAndCaret(ui, latest.length - 4)
            invokeWithoutChange(ui, model, { oldActivityInput.invoke(AnnotatedString("Synthetic disposed text")) },
                "M20 disposed Activity editor", "m20-rotated-b-live-en-720x480-font200", true)
            assertOwned(model, b, null, latest, HomeLocale.EN, owner = "fixture-b")
            assertEquals(latest, app.voiceDraftStore.read()!!.text)
            assertNoDispatch(ui)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}
