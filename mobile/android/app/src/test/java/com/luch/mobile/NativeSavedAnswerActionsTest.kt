package com.luch.mobile

import android.content.ClipboardManager
import android.content.Intent
import android.content.res.Configuration
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.text.TextLayoutResult
import androidx.lifecycle.ViewModelProvider
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import kotlin.math.roundToInt

abstract class SavedAnswerActionHarness : BrandVisualHarness() {
    protected fun seed(text: String = "Первая строка.\nВторая 🌿"): ChatRun = runBlocking {
        val w = Workspace(MemoryJournal()); w.connect(app.home.gateway("fixture-a")); voiceCompleted(w, text)
    }

    protected fun open(ui: Ui, locale: String, row: ChatRun) {
        val label = if (locale == "ru") "Открыть сохранённый ответ" else "Open saved answer"
        ui.waitFor("owned history") { ui.shown(label) }; ui.clickText(label)
        ui.waitFor("owned saved reply") { ui.tag("saved-chat-reply") != null && ui.shown(row.reply!!) }
    }

    protected fun actionTags(row: ChatRun, surface: String = "detail") = listOf(
        "reply-copy-$surface-${row.id}", "reply-share-$surface-${row.id}", "voice-read-$surface-${row.id}")

    protected fun verifyLayout(ui: Ui, row: ChatRun, locale: String, maxRows: Int, surface: String = "detail", speaking: Boolean = false) {
        val tags = actionTags(row, surface)
        ui.waitFor("complete saved-answer action group") { tags.all { ui.tag(it)?.let { n -> n.boundsInRoot.height + .5f >= n.size.height } == true } }
        val group = ui.tag("saved-answer-actions-$surface-${row.id}")!!
        assertEquals(true, group.config.getOrNull(SemanticsProperties.IsTraversalGroup))
        val labels = if (locale == "ru") listOf("Копировать", "Поделиться", if (speaking) "Стоп" else "Озвучить")
                     else listOf("Copy", "Share", if (speaking) "Stop reading" else "Read aloud")
        val descriptions = if (locale == "ru") listOf("Копировать сохранённый ответ", "Поделиться сохранённым ответом",
            if (speaking) "Остановить озвучивание сохранённого ответа" else "Озвучить сохранённый ответ")
        else listOf("Copy saved answer", "Share saved answer", if (speaking) "Stop reading saved answer" else "Read saved answer aloud")
        val nodes = tags.map { ui.tag(it)!! }
        nodes.forEachIndexed { i, n ->
            ui.assertWithin(tags[i]); assertTrue("actual 48dp target $i", n.size.width >= 48 && n.size.height >= 48)
            assertEquals(n.size.width.toFloat(), n.boundsInRoot.width, .5f)
            assertEquals(n.size.height.toFloat(), n.boundsInRoot.height, .5f)
            assertEquals(Role.Button, n.config.getOrNull(SemanticsProperties.Role))
            assertEquals(listOf(descriptions[i]), n.config.getOrNull(SemanticsProperties.ContentDescription))
            assertNotNull(n.config.getOrNull(SemanticsActions.OnClick)?.action)
            assertNull(n.config.getOrNull(SemanticsProperties.Disabled))
            assertTrue("visible localized label", ui.shown(labels[i]))
            val layouts = mutableListOf<TextLayoutResult>()
            assertTrue("actual native label layout", n.config[SemanticsActions.GetTextLayoutResult].action!!.invoke(layouts))
            val l = layouts.single { it.layoutInput.text.text == labels[i] }
            println("M15_LABEL ${labels[i]} size=${l.size} constraints=${l.layoutInput.constraints} lines=${l.lineCount} left=${l.getLineLeft(0)} right=${l.getLineRight(0)} overflowW=${l.didOverflowWidth} overflowH=${l.didOverflowHeight}")
            assertFalse("label ${labels[i]} must not be clipped: size=${l.size} constraints=${l.layoutInput.constraints} widthOverflow=${l.didOverflowWidth} heightOverflow=${l.didOverflowHeight}", l.hasVisualOverflow)
            assertEquals("no label split at accepted widths", 1, l.lineCount)
            assertFalse(l.isLineEllipsized(0)); assertTrue(l.getLineLeft(0) >= -.5f && l.getLineRight(0) <= l.size.width + .5f)
        }
        for (i in nodes.indices) for (j in i + 1 until nodes.size) {
            val a = nodes[i].boundsInRoot; val b = nodes[j].boundsInRoot
            assertTrue("separate native tap targets", a.right <= b.left + .5f || b.right <= a.left + .5f ||
                a.bottom <= b.top + .5f || b.bottom <= a.top + .5f)
        }
        val rows = nodes.map { it.positionInRoot.y.roundToInt() }.distinct().size
        assertTrue("at most $maxRows action rows, actual=$rows", rows <= maxRows)
        if (maxRows == 2) assertTrue("compact scaled group height", group.size.height <= 144)
        println("M15_ACTION_LAYOUT $locale ${ui.width}x${ui.height} font=${ui.activity.resources.configuration.fontScale} surface=$surface speaking=$speaking rows=$rows groupHeight=${group.size.height} targets=" + nodes.map { "${it.size.width}x${it.size.height}" })
    }

    protected fun assertPolite(ui: Ui, tag: String) = assertEquals(LiveRegionMode.Polite,
        ui.tag(tag)!!.config.getOrNull(SemanticsProperties.LiveRegion))
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w390dp-h844dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeSavedAnswerActionsTest : SavedAnswerActionHarness() {
    @Test fun compactNativeActionsCopyShareSpeakStopRejectOldTicketAndReportActualUnavailable() {
        val row = seed("First line.\n  Точная вторая 🌿\nThird line."); val answer = row.reply!!
        app.signedIn("fixture-a", HomeSelection(MobileDestination.TASKS, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 390, 844)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            val clipboard = activity.getSystemService(ClipboardManager::class.java)
            writeSensitiveText(activity, "untouched sentinel")
            open(ui, "en", row)
            val (copy, share, speak) = actionTags(row)
            verifyLayout(ui, row, "en", 1)
            val speakNode = ui.tag(speak)!!; val speakSize = speakNode.size
            val originalTicket = model.workspace.answerTicket(row.id, AnswerSurface.DETAIL, HomeLocale.EN)!!
            val readsBefore = app.home.savedResultReads
            assertEquals(1, readsBefore); assertEquals(1, app.home.sends); assertTrue(app.outputs.isEmpty())
            assertEquals("untouched sentinel", clipboard.primaryClip!!.getItemAt(0).text.toString())
            assertNull(shadowOf(activity).nextStartedActivity)
            ui.raster("m15-saved-actions-en-390x844")

            assertTrue(ui.tag(copy)!!.config[SemanticsActions.RequestFocus].action!!.invoke())
            ui.waitFor("keyboard action focus") { ui.tag(copy)?.config?.getOrNull(SemanticsProperties.Focused) == true }
            ui.raster("m15-saved-actions-focus-en-390x844")
            ui.clickTag(copy); ui.waitFor("quiet copy feedback") { ui.shown("Copied") }
            assertPolite(ui, "reply-export-status")
            assertEquals(answer, clipboard.primaryClip!!.getItemAt(0).text.toString())
            assertTrue(clipboard.primaryClipDescription!!.extras!!.getBoolean("android.content.extra.IS_SENSITIVE"))
            ui.raster("m15-saved-actions-copied-en-390x844")
            ui.clickTag(share); ui.waitFor("share menu opened only") { ui.shown("Share menu opened") }
            val chooser = shadowOf(activity).nextStartedActivity!!
            assertEquals(Intent.ACTION_CHOOSER, chooser.action)
            val payload = chooser.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)!!
            assertEquals(Intent.ACTION_SEND, payload.action); assertEquals("text/plain", payload.type)
            assertEquals(answer, payload.getStringExtra(Intent.EXTRA_TEXT)); assertEquals(setOf(Intent.EXTRA_TEXT), payload.extras!!.keySet())
            assertNull(payload.data); assertNull(payload.component); assertNull(payload.`package`)

            // Actual Android startActivity through the native host, with fixture OS resolution
            // deliberately unavailable. This is not a production share or recipient delivery.
            writeSensitiveText(activity, "share failure sentinel")
            shadowOf(app).checkActivities(true)
            try {
                assertNull(activity.packageManager.resolveActivity(answerShareIntent(answer), 0))
                ui.clickTag(share)
                ui.waitFor("truthful rejected system share") { ui.shown("System share is unavailable. You can copy the saved answer instead.") }
            } finally { shadowOf(app).checkActivities(false) }
            assertPolite(ui, "reply-export-status")
            assertEquals("share failure sentinel", clipboard.primaryClip!!.getItemAt(0).text.toString())
            assertNull(shadowOf(activity).nextStartedActivity)
            ui.raster("m15-saved-actions-share-unavailable-en-390x844")

            ui.clickTag(speak); ui.waitFor("exact admitted local engine") { app.outputs.size == 1 }
            val engine = app.outputs.single(); assertEquals(HomeLocale.EN, engine.locale)
            assertTrue(engine.utterances.isEmpty()); engine.events.ready(4000)
            val utterance = engine.utterances.single(); assertEquals(answer, utterance.second)
            engine.events.start(utterance.first); ui.waitFor("actual reading state") { ui.shown("Reading…") }
            assertPolite(ui, "voice-read-status"); verifyLayout(ui, row, "en", 1, speaking = true)
            assertEquals(speakNode.id, ui.tag(speak)!!.id); assertEquals(speakSize, ui.tag(speak)!!.size)
            model.readAloud(originalTicket); ui.advance(); assertEquals(1, app.outputs.size)
            ui.raster("m15-saved-actions-speaking-en-390x844")
            ui.clickTag(speak); ui.waitFor("actual stop") { ui.shown("Stopped") }; assertEquals(1, engine.closed)
            engine.events.done(utterance.first); assertEquals(1, engine.utterances.size)

            ui.clickTag(speak); ui.waitFor("second explicit local engine") { app.outputs.size == 2 }
            val unavailable = app.outputs.last(); unavailable.events.unavailable()
            ui.waitFor("truthful voice unavailable") { ui.shown("Local system voice unavailable.") }
            assertPolite(ui, "voice-read-status"); assertTrue(unavailable.utterances.isEmpty()); assertEquals(1, unavailable.closed)
            ui.raster("m15-saved-actions-voice-unavailable-en-390x844")

            // Same row ID, but the explicit locale changes the exact ticket. Old Read/Stop
            // cannot target the new playback or read the new result, even if an old callback survives.
            ui.clickTag("locale-switch"); ui.waitFor("same answer in RU") { ui.shown("Озвучить") && ui.tag(speak) != null }
            val beforeStale = app.home.savedResultReads
            model.readAloud(originalTicket); ui.advance()
            assertEquals(beforeStale, app.home.savedResultReads); assertEquals(2, app.outputs.size)
            ui.clickTag(speak); ui.waitFor("RU explicit read") { app.outputs.size == 3 }
            val ru = app.outputs.last(); assertEquals(HomeLocale.RU, ru.locale); ru.events.ready(4000)
            assertEquals(answer, ru.utterances.single().second)
            model.stopAnswer(originalTicket); ui.advance(); assertEquals(0, ru.closed)
            ui.clickTag(speak); ui.waitFor("RU stop only") { ui.shown("Остановлено") }; assertEquals(1, ru.closed)
            assertEquals(readsBefore + 6, app.home.savedResultReads) // copy, share, rejected OS share, three explicit reads
            assertEquals(1, app.home.sends); assertEquals(1, app.authority.exchangeCount)
            assertEquals("share failure sentinel", clipboard.primaryClip!!.getItemAt(0).text.toString())
            assertNull(shadowOf(activity).nextStartedActivity)
        } finally { shadowOf(app).checkActivities(false); parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeCompactSavedAnswerActionsTest : SavedAnswerActionHarness() {
    @Test fun readableRuAndEnActionGroupsAt320DpTwoHundredPercent() {
        val config = Configuration(app.resources.configuration).apply { fontScale = 2f }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        val row = seed(); app.signedIn("fixture-a", HomeSelection(MobileDestination.TASKS, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 320, 720)
            assertEquals(2f, parent.get().resources.configuration.fontScale)
            open(ui, "ru", row); ui.scrollBy(230f)
            verifyLayout(ui, row, "ru", 3)
            val speakTag = actionTags(row)[2]; val speakNode = ui.tag(speakTag)!!; val speakSize = speakNode.size
            ui.raster("m15-saved-actions-ru-320x720-font200")
            ui.clickTag(actionTags(row)[0]); ui.waitFor("localized actual copy") { ui.shown("Скопировано") }
            assertEquals(row.reply, parent.get().getSystemService(ClipboardManager::class.java).primaryClip!!.getItemAt(0).text.toString())
            assertPolite(ui, "reply-export-status")
            ui.raster("m15-saved-actions-copied-ru-320x720-font200")
            ui.clickTag(actionTags(row)[2]); ui.waitFor("RU large-text explicit local voice") { app.outputs.size == 1 }
            val engine = app.outputs.single(); engine.events.ready(4000); val spoken = engine.utterances.single()
            assertEquals(row.reply, spoken.second); engine.events.start(spoken.first)
            ui.waitFor("RU large-text reading") { ui.shown("Читаем…") }
            verifyLayout(ui, row, "ru", 3, speaking = true)
            assertEquals(speakNode.id, ui.tag(speakTag)!!.id); assertEquals(speakSize, ui.tag(speakTag)!!.size)
            ui.raster("m15-saved-actions-speaking-ru-320x720-font200")
            ui.clickTag(actionTags(row)[2]); ui.waitFor("RU large-text stop") { ui.shown("Остановлено") }
            assertEquals(1, engine.closed)
            ui.clickTag("locale-switch"); ui.waitFor("EN visible on same result") { ui.shown("Copy") }
            verifyLayout(ui, row, "en", 2)
            ui.raster("m15-saved-actions-en-320x720-font200")
            assertEquals(1, app.home.sends); assertEquals(3, app.home.savedResultReads)
            assertEquals(1, app.outputs.size); assertNull(shadowOf(parent.get()).nextStartedActivity)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeTabletSavedAnswerActionsTest : SavedAnswerActionHarness() {
    @Test fun wideRussianActionsStayOneCompactAccessibleRowEvenAtLargeText() {
        val config = Configuration(app.resources.configuration).apply { fontScale = 2f }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        val row = seed(); app.signedIn("fixture-a", HomeSelection(MobileDestination.TASKS, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 900, 1000)
            open(ui, "ru", row); verifyLayout(ui, row, "ru", 1)
            ui.raster("m15-saved-actions-ru-tablet-900x1000-font200")
            assertEquals(1, app.home.sends); assertEquals(1, app.home.savedResultReads)
            assertTrue(app.outputs.isEmpty()); assertNull(shadowOf(parent.get()).nextStartedActivity)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}
