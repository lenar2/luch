package com.luch.mobile

import android.content.ClipboardManager
import android.content.Intent
import android.content.res.Configuration
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.text.TextLayoutResult
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

private fun seedExportReply(app: NativeVoiceTestApplication): ChatRun = runBlocking {
    val w = Workspace(MemoryJournal()); w.connect(app.home.gateway("fixture-a"))
    voiceCompleted(w, "First line.\n  Точная вторая 🌿\nThird line.")
}

/** Local synthetic fixture only; the rendered Android controls exercise the actual system intents. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w390dp-h844dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeSavedAnswerExportTest : BrandVisualHarness() {
    @Test fun actualChatAndHistoryCopyShareExactSavedBodyAndReopenNeverReplaysTheExport() {
        val row = seedExportReply(app); val answer = row.reply!!
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            var ui = Ui(parent.get(), 390, 844)
            val clipboard = parent.get().getSystemService(ClipboardManager::class.java)
            writeSensitiveText(parent.get(), "unchanged before user tap")
            val chatCopy = "reply-copy-history-${row.id}"
            ui.waitFor("proven reply on chat") { ui.shown(answer) && ui.tag(chatCopy) != null }
            assertEquals("unchanged before user tap", clipboard.primaryClip!!.getItemAt(0).text)
            assertEquals(0, app.home.savedResultReads); assertEquals(1, app.home.sends)
            ui.raster("m9-chat-reply-en-390x844")
            ui.clickTag(chatCopy)
            ui.waitFor("actual clipboard feedback") { ui.shown("Copied") }
            assertEquals(answer, clipboard.primaryClip!!.getItemAt(0).text.toString())
            assertTrue(clipboard.primaryClipDescription!!.extras!!.getBoolean("android.content.extra.IS_SENSITIVE"))

            ui.clickTag("nav-tasks"); ui.clickText("Open saved answer")
            ui.waitFor("same owned detail") { ui.tag("saved-chat-reply") != null && ui.shown(answer) }
            val detailCopy = "reply-copy-detail-${row.id}"; val detailShare = "reply-share-detail-${row.id}"
            ui.assertWithin(detailCopy); ui.assertWithin(detailShare)
            writeSensitiveText(parent.get(), "detail sentinel")
            ui.clickTag(detailCopy); ui.waitFor("detail copied") { ui.shown("Copied") }
            assertEquals(answer, clipboard.primaryClip!!.getItemAt(0).text.toString())
            ui.raster("m9-saved-reply-en-390x844")
            ui.clickTag(detailShare)
            val chooser = shadowOf(parent.get()).nextStartedActivity!!
            assertEquals(Intent.ACTION_CHOOSER, chooser.action)
            val payload = chooser.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)!!
            assertEquals(Intent.ACTION_SEND, payload.action); assertEquals("text/plain", payload.type)
            assertEquals(answer, payload.getStringExtra(Intent.EXTRA_TEXT)); assertEquals(setOf(Intent.EXTRA_TEXT), payload.extras!!.keySet())
            assertNull(payload.data); assertNull(payload.`package`); assertNull(payload.component)
            // Android may migrate EXTRA_TEXT into a text-only ClipData when starting a chooser.
            // No URI, attachment, structured intent, html or additional bytes may be carried.
            payload.clipData?.let { clip ->
                assertEquals(1, clip.itemCount); val item = clip.getItemAt(0)
                assertEquals(answer, item.text.toString()); assertNull(item.uri); assertNull(item.intent); assertNull(item.htmlText)
            }
            assertEquals(0, payload.flags and Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
            ui.waitFor("chooser only, not delivered to recipient") { ui.shown("Share menu opened") }
            assertEquals(4, app.home.savedResultReads); assertEquals(1, app.home.sends)
            assertEquals(1, app.authority.exchangeCount)
            parent.pause().stop().destroy()
            parent = Robolectric.buildActivity(SessionActivity::class.java).setup(); ui = Ui(parent.get(), 390, 844)
            ui.waitFor("returning verified history") { ui.tag("nav-tasks") != null && ui.shown("Open saved answer") }
            assertNull(shadowOf(parent.get()).nextStartedActivity)
            assertEquals(4, app.home.savedResultReads); assertEquals(1, app.home.sends)
            assertEquals(1, app.authority.exchangeCount)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w390dp-h844dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeSavedReplyRevocationTest : BrandVisualHarness() {
    @Test fun revocationWithCachedReplyAndOldUiCallbackCannotShareOrOverwriteClipboard() {
        val row = seedExportReply(app); val saved = app.signedIn("fixture-a", HomeSelection())
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 390, 844)
            val tag = "reply-share-history-${row.id}"
            ui.waitFor("cached reply share action") { ui.shown(row.reply!!) && ui.tag(tag)?.config?.getOrNull(SemanticsActions.OnClick)?.action != null }
            val stale = ui.tag(tag)!!.config[SemanticsActions.OnClick].action!!
            val staleSpeech = ui.tag("voice-read-history-${row.id}")!!.config[SemanticsActions.OnClick].action!!
            val clipboard = parent.get().getSystemService(ClipboardManager::class.java)
            writeSensitiveText(parent.get(), "keep existing clipboard")
            app.grants.remove(sha256(saved.credential.value.encodeToByteArray()))
            assertTrue(stale.invoke()); ui.advance()
            ui.waitFor("revoked session removed original answer") { ui.tag("first-intent-editor") != null }
            assertNull(ui.tag(tag)); assertFalse(ui.shown(row.reply!!))
            stale.invoke(); staleSpeech.invoke(); ui.advance()
            assertNull(shadowOf(parent.get()).nextStartedActivity)
            assertEquals("keep existing clipboard", clipboard.primaryClip!!.getItemAt(0).text.toString())
            assertEquals(1, app.home.sends); assertEquals(0, app.home.savedResultReads)
            assertTrue(app.outputs.isEmpty())
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeCompactSavedReplyTest : BrandVisualHarness() {
    @Test fun russianSavedReplyActionsWrapAtTwoHundredPercentAndCopyActualText() {
        val config = Configuration(app.resources.configuration).apply { fontScale = 2f }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        val row = runBlocking {
            val w = Workspace(MemoryJournal()); w.connect(app.home.gateway("fixture-a"))
            voiceCompleted(w, "Первая строка.\nВторая 🌿")
        }
        app.signedIn("fixture-a", HomeSelection(MobileDestination.TASKS, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 320, 720)
            assertEquals(2f, parent.get().resources.configuration.fontScale)
            ui.waitFor("Russian history") { ui.shown("Открыть сохранённый ответ") }
            ui.clickText("Открыть сохранённый ответ")
            ui.waitFor("Russian verified reply") { ui.tag("saved-chat-reply") != null }
            val copy = "reply-copy-detail-${row.id}"; val share = "reply-share-detail-${row.id}"
            ui.scrollBy(230f)
            ui.waitFor("scrollable copy and share") { ui.tag(copy)?.boundsInRoot?.height?.let { it > 0 } == true &&
                ui.tag(share)?.boundsInRoot?.height?.let { it > 0 } == true }
            ui.assertWithin(copy); ui.assertWithin(share); ui.assertWithin("voice-read-detail-${row.id}")
            val title = mutableListOf<TextLayoutResult>()
            assertTrue(ui.tag("page-title")!!.config[SemanticsActions.GetTextLayoutResult].action!!.invoke(title))
            assertEquals(1, title.single().lineCount); assertFalse(title.single().hasVisualOverflow)
            ui.raster("m9-saved-reply-ru-320x720-font200")
            ui.clickTag(copy); ui.waitFor("large type localized feedback") { ui.shown("Скопировано") }
            assertEquals(row.reply, parent.get().getSystemService(ClipboardManager::class.java).primaryClip!!.getItemAt(0).text.toString())
            assertEquals(1, app.home.sends); assertEquals(2, app.home.savedResultReads)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}
