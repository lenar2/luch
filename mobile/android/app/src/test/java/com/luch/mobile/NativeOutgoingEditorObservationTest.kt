package com.luch.mobile

import android.content.res.Configuration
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

/** Evidence-only M19 observation on exact M18. Same synthetic account and route throughout;
 * no app patch, APK signing, cross-account mutation, network operation or submission. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeOutgoingEditorObservationTest : EmptyConversationHintHarness() {
    @Test fun outgoingChatEditorInputMustNotReplaceNewerDraftAfterReturningFromHistory() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 320, 720)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            checkEmptyHint(ui, "Опишите задачу и выберите чат.", false)
            val scope = model.workspace.state.value.account!!.journalScope
            val route = chooseRoute(ui, model)
            // Existing local managed-unsent-record fixture, no microphone or OS recognizer.
            val anchor = model.workspace.dictationAnchor(HomeLocale.RU)!!
            assertTrue(model.workspace.beginDictation(anchor))
            model.workspace.finishDictation(anchor, "Synthetic local draft seed")
            ui.waitFor("existing managed local editor") { ui.editable("composer") == "Synthetic local draft seed" }
            ui.edit("composer", "  Мой черновик до истории\nOld line 🌿\n")
            ui.waitFor("exact prior editor") { ui.editable("composer") == "  Мой черновик до истории\nOld line 🌿\n" }
            val outgoing = ui.tag("composer")!!
            val retainedInput = outgoing.config[SemanticsActions.SetText].action!!
            ui.raster("m19-outgoing-editor-ru-320x720-font200")

            ui.clickTag("nav-tasks")
            ui.waitFor("actual outgoing Chat presentation disposed") {
                model.session.state.value.selection.section == MobileDestination.TASKS && ui.tag("composer") == null
            }
            ui.clickTag("nav-chat")
            ui.waitFor("current Chat editor") { model.session.state.value.selection.section == MobileDestination.CHAT && ui.tag("composer") != null }
            assertNotEquals("outgoing and current are actual different native nodes", outgoing.id, ui.tag("composer")!!.id)
            val newer = (1..10).joinToString("\n") { "$it. Новый текст $it 🌿" } + "\n  EXACT NEW END"
            ui.edit("composer", newer)
            val current = ui.tag("composer")!!
            if (current.config.getOrNull(SemanticsProperties.Focused) != true)
                assertTrue(current.config[SemanticsActions.RequestFocus].action!!.invoke())
            ui.waitFor("explicit current editor focus") { ui.tag("composer")!!.config.getOrNull(SemanticsProperties.Focused) == true }
            val caret = TextRange(newer.length - 4)
            if (ui.tag("composer")!!.config.getOrNull(SemanticsProperties.TextSelectionRange) != caret)
                assertTrue(ui.tag("composer")!!.config[SemanticsActions.SetSelection].action!!.invoke(caret.start, caret.end, false))
            ui.waitFor("current exact caret") { ui.tag("composer")!!.config.getOrNull(SemanticsProperties.TextSelectionRange) == caret }
            checkEmptyHint(ui, "Проверьте текст перед отправкой.", true)
            assertOwned(model, scope, route, newer, HomeLocale.RU)
            assertEquals(newer, app.voiceDraftStore.read()!!.text)
            val journal = File(app.noBackupFilesDir, "m7-test-voice/draft.bin")
            val beforeJournal = journal.readBytes(); val beforePixels = editorPixels(ui, 24)
            val ime = shadowOf(activity.getSystemService(InputMethodManager::class.java))
            val priorIme = ime.isSoftInputVisible; val keyboardChanges = mutableListOf<Boolean>()
            ime.setSoftInputVisibilityHandler { keyboardChanges += it }
            ui.raster("m19-current-editor-before-delayed-input-ru-320x720-font200")

            // A retained actual native input action from the disposed editor, using only
            // harmless synthetic text in the SAME account, never an auth or send path.
            val lateText = "  Запоздавший ввод прежнего окна\nOld exact event 🌿\n"
            val handled = runCatching { retainedInput.invoke(AnnotatedString(lateText)) }
            ui.advance(); ui.raster("m19-current-editor-after-delayed-input-ru-320x720-font200")
            val after = model.workspace.state.value
            val journalEqual = journal.isFile && beforeJournal.contentEquals(journal.readBytes())
            println("M19_NATIVE_EDITOR sameAccount=${after.account?.journalScope == scope} sameRoute=${after.selectedConversation == route} oldNode=${outgoing.id} currentNode=${ui.tag("composer")?.id} handled=${handled.getOrNull()} callbackThrew=${handled.isFailure} beforeChars=${newer.length} afterChars=${after.draft.length} beforeSHA256=${sha256(newer.encodeToByteArray())} afterSHA256=${sha256(after.draft.encodeToByteArray())} exact=${after.draft == newer} journalEqual=$journalEqual sends=${app.home.sends}")
            assertEquals("outgoing native input must not replace the newer owned draft", newer, after.draft)
            assertEquals(newer, ui.editable("composer")); assertEquals(newer, app.voiceDraftStore.read()!!.text)
            assertTrue(journalEqual); assertArrayEquals(beforePixels, editorPixels(ui, 24))
            assertEquals(caret, ui.tag("composer")!!.config.getOrNull(SemanticsProperties.TextSelectionRange))
            assertEquals(true, ui.tag("composer")!!.config.getOrNull(SemanticsProperties.Focused))
            assertEquals(priorIme, ime.isSoftInputVisible); assertTrue(keyboardChanges.isEmpty())
            assertNoDispatch(ui)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}
