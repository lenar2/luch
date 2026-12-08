package com.luch.mobile

import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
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

internal abstract class NativeM27AnswerHarness : NativeM24Harness() {
    protected val old22 = "a0000000000000000000000000000016"
    protected val old26 = "a000000000000000000000000000001a"
    protected fun exactCarrier(number: Int) = "a5f00000-bb07-4d58-ae8a-${number.toString(16).padStart(12, '0')}"

    protected fun reachHistory(ui: Ui, tag: String, position: Int) {
        fun visible() = ui.tag(tag)?.let { node ->
            node.boundsInRoot.width + .5f >= node.size.width &&
                node.boundsInRoot.height + .5f >= node.size.height &&
                node.size.height > 0 && node.config.getOrNull(SemanticsProperties.Disabled) == null
        } == true
        settled(ui, model(ui))
        if (!visible()) {
            val list = ui.nodes().first { it.config.getOrNull(SemanticsActions.ScrollToIndex)?.action != null }
            assertTrue(list.config[SemanticsActions.ScrollToIndex].action!!.invoke(position))
            repeat(6) { frame(ui) }
            repeat(6) { if (!visible()) scrollLive(ui, 120f) }
        }
        await(ui, "visible History control $tag") { visible() }
    }

    private fun layout(node: SemanticsNode, label: String): TextLayoutResult {
        val layouts = mutableListOf<TextLayoutResult>()
        assertTrue(node.config[SemanticsActions.GetTextLayoutResult].action!!.invoke(layouts))
        return layouts.single { it.layoutInput.text.text == label }
    }

    protected fun answerPresentation(width: Int, height: Int, locale: HomeLocale, scale: Float, actions: Boolean) {
        requireFixture("fairness")
        val config = Configuration(app.resources.configuration).apply { fontScale = scale }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        val saved = app.signedIn("fixture-a", HomeSelection(MobileDestination.TASKS, locale))
        val wire = M24HomeTransport('a')
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), width, height)
            val model = model(ui)
            ready(ui, model, "fixture-a")
            val prefs = app.getSharedPreferences("opaque-pending-ids", Context.MODE_PRIVATE)
            val scope = saved.proof.scopeKey
            assertTrue(prefs.edit().putStringSet(scope, setOf(old22))
                .putStringSet("admitted:$scope", setOf("$old22:${exactCarrier(22)}")).commit())
            attach(ui, model, wire, saved.proof)
            assertEquals(scale, ui.activity.resources.configuration.fontScale)
            val rows = model.workspace.state.value.history.sortedByDescending(ChatRun::createdSeconds)
            assertEquals(21, rows.size)
            val row = rows.single { it.id == old22 }
            val open = "history-open-answer-$old22"
            reachHistory(ui, open, rows.indexOf(row) + 1)
            clickLive(ui, open)
            await(ui, "exact earlier answer 22") {
                model.workspace.state.value.openedResult?.let {
                    it.chat == row && it.phase == ResultViewPhase.CHAT && !model.workspace.state.value.busy
                } == true
            }
            assertEquals("M25 a verified original 22", row.reply)
            assertEquals(exactCarrier(22), row.carrierId)
            settled(ui, model)
            val titleLabels = if (locale == HomeLocale.RU) setOf("Сохранённый результат", "Результат")
                else setOf("Saved result", "Result")
            val heading = ui.nodes().single { node ->
                node.config.getOrNull(SemanticsProperties.Text)?.any { it.text in titleLabels } == true
            }
            val title = heading.config[SemanticsProperties.Text].single { it.text in titleLabels }.text
            if (width >= 720 || scale == 1f)
                assertEquals(if (locale == HomeLocale.RU) "Сохранённый результат" else "Saved result", title)
            val titleLayout = layout(heading, title)
            val splitWord = (1 until titleLayout.lineCount).any {
                val start = titleLayout.getLineStart(it)
                start in 1 until title.length && title[start - 1].isLetter() && title[start].isLetter()
            }
            val close = if (locale == HomeLocale.RU) "Закрыть" else "Close"
            assertTrue(ui.nodes().any { node ->
                node.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
                    (node.config.getOrNull(SemanticsProperties.ContentDescription)?.contains(close) == true ||
                     node.config.getOrNull(SemanticsProperties.Text)?.any { it.text == close } == true)
            })
            rasterLive(ui, "m27-answer-${locale.wire}-${width}x$height")
            val tags = listOf("reply-copy-detail-$old22", "reply-share-detail-$old22", "voice-read-detail-$old22")
            val labels = if (locale == HomeLocale.RU) listOf("Копировать", "Поделиться", "Озвучить")
                else listOf("Copy", "Share", "Read aloud")
            val accessible = if (locale == HomeLocale.RU) listOf(
                "Копировать сохранённый ответ", "Поделиться сохранённым ответом", "Озвучить сохранённый ответ"
            ) else listOf("Copy saved answer", "Share saved answer", "Read saved answer aloud")
            fun visible(tag: String) = ui.tag(tag)?.let {
                it.boundsInRoot.height + .5f >= it.size.height && it.boundsInRoot.width + .5f >= it.size.width
            } == true
            repeat(4) { if (tags.any { !visible(it) }) scrollLive(ui, 92f) }
            await(ui, "all readable action targets") { tags.all(::visible) }
            val actionNodes = tags.map { ui.tag(it)!! }
            val spare = actionNodes.mapIndexed { i, node ->
                assertEquals(Role.Button, node.config.getOrNull(SemanticsProperties.Role))
                assertEquals(listOf(accessible[i]), node.config.getOrNull(SemanticsProperties.ContentDescription))
                assertNull(node.config.getOrNull(SemanticsProperties.Disabled))
                assertTrue(node.size.height >= 48 && node.size.width >= 48)
                val label = layout(node, labels[i])
                assertFalse(label.hasVisualOverflow)
                assertEquals(1, label.lineCount)
                node.size.width - (label.getLineRight(0) - label.getLineLeft(0))
            }
            println("M27_LAYOUT locale=$locale viewport=${width}x$height font=$scale title=$title " +
                "lineStarts=${(0 until titleLayout.lineCount).map(titleLayout::getLineStart)} " +
                "splitWord=$splitWord labelSparePx=$spare")
            noDispatch(wire)
            assertTrue("title splits a word or an action label crowds its edges", !splitWord &&
                !titleLayout.hasVisualOverflow && spare.all { it >= 15.5f })

            if (actions) {
                clickLive(ui, tags[0])
                await(ui, "exact reply copied") { ui.shown("Скопировано") }
                assertEquals(row.reply, ui.activity.getSystemService(ClipboardManager::class.java)
                    .primaryClip!!.getItemAt(0).text.toString())
                clickLive(ui, tags[1])
                await(ui, "system chooser opened") { ui.shown("Открыто меню отправки") }
                val chooser = shadowOf(parent.get()).nextStartedActivity!!
                assertEquals(Intent.ACTION_CHOOSER, chooser.action)
                assertEquals(row.reply, chooser.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)
                    ?.getStringExtra(Intent.EXTRA_TEXT))
                clickLive(ui, tags[2])
                await(ui, "exact reply read aloud") { app.outputs.size == 1 }
                val engine = app.outputs.single()
                engine.events.ready(4000)
                assertEquals(row.reply, engine.utterances.single().second)
                engine.events.start(engine.utterances.single().first)
                await(ui, "active speech can be stopped") { ui.shown("Читаем…") }
                clickLive(ui, tags[2])
                await(ui, "local speech stopped") { ui.shown("Остановлено") }
                assertEquals(1, engine.closed)
                noDispatch(wire)
                println("M27_ACTIONS exactCopy=true localChooser=true exactSpeak=true stopped=true sends=0")
            }
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeM27CompactAnswerPresentationTest : NativeM27AnswerHarness() {
    @Test fun narrowRuAtTwoHundredPercentKeepsWordsAndActionsReadable() =
        answerPresentation(320, 720, HomeLocale.RU, 2f, actions = true)
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeM27EnglishAnswerPresentationTest : NativeM27AnswerHarness() {
    @Test fun compactEnglishKeepsAccessibleActions() =
        answerPresentation(320, 720, HomeLocale.EN, 1f, actions = false)
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeM27TabletAnswerPresentationTest : NativeM27AnswerHarness() {
    @Test fun tabletKeepsFullRussianHeadingAndReadableActionsAtTwoHundredPercent() =
        answerPresentation(900, 1000, HomeLocale.RU, 2f, actions = false)
}
