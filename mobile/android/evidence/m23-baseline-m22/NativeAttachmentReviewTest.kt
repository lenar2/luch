package com.luch.mobile

import android.content.res.Configuration
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextRange
import androidx.lifecycle.ViewModelProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayInputStream

/** Actual SessionActivity, native Compose layout/graphics, and existing M2 controller/store.
 * The selected byte streams are synthetic; no provider, physical picker, auth or Send. */
internal abstract class NativeAttachmentReviewHarness : NativePickerContextHarness() {
    protected data class Sample(val name: String, val bytes: ByteArray)
    protected fun samples() = (1..6).map { n ->
        Sample(mediaName("$n — Документы для проверки / Project records ".replace("/", "·") +
            ("АБВГДЕЖЗИ LongFilenameWithoutSpaces".repeat(4)).take(105) + "-$n.pdf"),
            ByteArray(9 + n) { i -> (n * 17 + i).toByte() })
    }

    protected fun addSamples(ui: Ui, model: SessionViewModel, samples: List<Sample>) {
        assertTrue(model.media.stage(model.workspace.currentEpoch(), samples.map { sample -> { _: CopyControl ->
            SelectedMedia(MediaMetadata(sample.name, "application/pdf", sample.bytes.size.toLong(), MediaOrigin.DOCUMENT_PICKER)) {
                ByteArrayInputStream(sample.bytes)
            }
        } }))
        settle(ui, model)
    }

    private fun fullyVisible(node: SemanticsNode?, ui: Ui, viewport: SemanticsNode? = null): Boolean {
        if (node == null) return false
        val b = node.boundsInRoot
        val area = viewport?.boundsInRoot
        return node.size.width > 0 && node.size.height > 0 && b.width >= node.size.width - .5f &&
            b.height >= node.size.height - .5f && b.left >= (area?.left ?: 0f) - .5f &&
            b.top >= (area?.top ?: 0f) - .5f && b.right <= (area?.right ?: ui.width.toFloat()) + .5f &&
            b.bottom <= (area?.bottom ?: ui.height.toFloat()) + .5f
    }

    private fun visibleText(ui: Ui) = ui.nodes().flatMap {
        it.config.getOrNull(SemanticsProperties.Text)?.map { x -> x.text }.orEmpty()
    }

    private fun mainObservation(ui: Ui, model: SessionViewModel, name: String, count: Int): Boolean {
        ui.advance()
        val editor = ui.tag("composer"); val send = ui.tag("send"); val review = ui.tag("review-local-files")
        val hashExposed = visibleText(ui).any { it.contains("SHA-256") }
        val nestedFixedList = ui.nodes().filter { it.config.getOrNull(SemanticsActions.ScrollBy)?.action != null }
            .filter { it.config.getOrNull(SemanticsProperties.TestTag) != "history" && it.config.getOrNull(SemanticsProperties.TestTag) != "composer" }
        val ok = fullyVisible(editor, ui) && fullyVisible(send, ui) && fullyVisible(review, ui) && !hashExposed
        ui.raster("$name-main-$count")
        println("M23_MAIN count=$count editor=${editor?.size}/${editor?.boundsInRoot} send=${send?.size}/${send?.boundsInRoot} review=${review?.boundsInRoot} primaryHash=$hashExposed otherScrollBounds=${nestedFixedList.map { it.boundsInRoot }} canSend=${model.workspace.state.value.canSend}")
        return ok
    }

    protected fun openReview(ui: Ui) {
        ui.clickTag("review-local-files")
        ui.waitFor("actual file review window") { NativeTestWindows.dialog() != null && ui.tag("local-files-dialog") != null }
        assertTrue(fullyVisible(ui.tag("close-local-files"), ui))
        assertTrue("explicit return action has actual 48dp target", ui.tag("close-local-files")!!.size.height >= 48)
    }

    protected fun closeReview(ui: Ui) {
        ui.clickTag("close-local-files")
        ui.waitFor("return to same draft") { NativeTestWindows.dialog() == null && ui.tag("composer") != null }
    }

    private fun findInList(ui: Ui, tag: String): SemanticsNode {
        val scrollTag = "local-files-list"
        fun scroll(delta: Float) {
            assertTrue(ui.tag(scrollTag)!!.config[SemanticsActions.ScrollBy].action!!.invoke(0f, delta))
            ui.advance()
        }
        scroll(-100000f)
        repeat(55) {
            val n = ui.tag(tag)
            if (fullyVisible(n, ui, ui.tag(scrollTag))) return n!!
            scroll(220f)
        }
        error("actual fully visible $tag not reachable in single local file scroll: ${ui.tag(tag)?.boundsInRoot}")
    }

    private fun exactLayout(node: SemanticsNode, expected: String, font: Float) {
        val layouts = mutableListOf<TextLayoutResult>()
        assertTrue(node.config[SemanticsActions.GetTextLayoutResult].action!!.invoke(layouts))
        val layout = layouts.single { it.layoutInput.text.text == expected }
        assertFalse("file review text overflows: $expected, size=${layout.size}", layout.hasVisualOverflow)
        assertEquals(font, layout.layoutInput.density.fontScale)
        assertEquals(LuchBrand.family, layout.layoutInput.style.fontFamily)
        for (i in 0 until layout.lineCount) assertFalse(layout.isLineEllipsized(i))
    }

    private fun verifyBytes(model: SessionViewModel, scope: MediaScope, expected: List<Sample>) {
        val rows = model.media.state.value.items
        assertEquals(expected.map { it.name }, rows.map { it.meta.name })
        assertEquals(rows, store().rows(scope))
        rows.zip(expected).forEach { (row, sample) ->
            assertEquals(StagePhase.READY, row.phase)
            assertEquals(sha256(sample.bytes), row.ref!!.sha256)
            assertArrayEquals(sample.bytes, store().open(scope, row.ref!!).use { it.readBytes() })
        }
        assertEquals(expected.isNotEmpty(), model.workspace.state.value.mediaPending)
        assertEquals(expected.isEmpty(), model.workspace.state.value.canSend)
    }

    protected fun layoutCase(width: Int, height: Int, locale: HomeLocale, font: Float) {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = font }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, locale))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, width, height)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ready(ui, model); val route = chooseRoute(ui, model); val scope = model.media.state.value.scope!!
            val draft = (1..8).joinToString("\n") { "  $it. Мой exact draft 🌿" } + "\n  FINAL LINE"
            seedDraft(ui, model, locale, draft)
            val journal = journalBytes(); val expected = samples()
            val name = "m23-${locale.wire}-${width}x${height}-font${(font * 100).toInt()}"
            addSamples(ui, model, expected.take(1)); verifyBytes(model, scope, expected.take(1))
            val oneOK = mainObservation(ui, model, name, 1)
            addSamples(ui, model, expected.drop(1)); verifyBytes(model, scope, expected)
            val sixOK = mainObservation(ui, model, name, 6)
            verifyDraft(ui, model, scope, route, draft, locale, journal)
            assertTrue("with one and six local files the complete composer/Send and explicit review control must remain reachable, without a raw hash in the primary composer", oneOK && sixOK)
            assertNull(ui.tag("send")!!.config.getOrNull(SemanticsActions.SetText))
            assertNotNull(ui.tag("send")!!.config.getOrNull(SemanticsProperties.Disabled))
            assertNotNull(ui.tag("attach-content")!!.config.getOrNull(SemanticsProperties.Disabled))
            val editorId = ui.tag("composer")!!.id
            focusAndCaret(ui, draft.length - 7)
            val caret = ui.tag("composer")!!.config[SemanticsProperties.TextSelectionRange]
            val before = model.media.state.value.items
            openReview(ui)
            val copy = if (locale == HomeLocale.RU) "Файлы сохранены на устройстве. Отправка вложений пока недоступна. Уберите их, чтобы отправить текст."
                else "Files are saved on this device. Sending attachments isn’t available yet. Remove them to send text."
            val count = if (locale == HomeLocale.RU) "Файлы · 6/6" else "Files · 6/6"
            assertTrue(ui.shown(count)); assertTrue(ui.shown(copy))
            exactLayout(ui.tag("local-files-explanation")!!, copy, font)
            assertEquals("one scrollable modal body", 1, ui.nodes().count { it.config.getOrNull(SemanticsActions.ScrollBy)?.action != null })
            assertFalse(visibleText(ui).any { it.contains("SHA-256") })
            ui.raster("$name-review-6-top")
            before.forEachIndexed { index, row ->
                val fileName = findInList(ui, "media-name-${row.id}")
                exactLayout(fileName, expected[index].name, font)
                val remove = findInList(ui, "media-remove-${row.id}")
                assertTrue(remove.size.height >= 48 && remove.size.width >= 48)
                assertNotNull(remove.config.getOrNull(SemanticsActions.OnClick)?.action)
                assertTrue(remove.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { row.meta.name in it })
                assertTrue(ui.tag("close-local-files")?.let { fullyVisible(it, ui) } == true)
            }
            ui.raster("$name-review-6-last")
            val last = before.last()
            findInList(ui, "media-details-${last.id}")
            ui.clickTag("media-details-${last.id}")
            val hash = "SHA-256 ${last.ref!!.sha256}"
            exactLayout(findInList(ui, "media-hash-${last.id}"), hash, font)
            ui.raster("$name-details")
            // Native Back and the explicit return both preserve exact files and draft.
            NativeTestWindows.dialog()!!.onBackPressed()
            ui.waitFor("Back returns to composer") { NativeTestWindows.dialog() == null && ui.tag("composer") != null }
            verifyBytes(model, scope, expected); verifyDraft(ui, model, scope, route, draft, locale, journal)
            assertEquals(editorId, ui.tag("composer")!!.id)
            assertEquals(caret, ui.tag("composer")!!.config[SemanticsProperties.TextSelectionRange])
            openReview(ui); closeReview(ui)
            verifyBytes(model, scope, expected); verifyDraft(ui, model, scope, route, draft, locale, journal)
            assertEquals(caret, ui.tag("composer")!!.config[SemanticsProperties.TextSelectionRange])
            openReview(ui)
            // Individual explicit removal, not clearing a batch; actual IDs/bytes of the
            // other five remain. After last removal the same native editor is available.
            val remaining = expected.toMutableList()
            before.reversed().forEachIndexed { index, row ->
                findInList(ui, "media-remove-${row.id}")
                if (remaining.size == 1) ui.raster("$name-review-1")
                ui.clickTag("media-remove-${row.id}")
                remaining.removeAt(remaining.lastIndex)
                ui.waitFor("exact persisted removal") { !model.media.state.value.busy && model.media.state.value.items.size == remaining.size }
                verifyBytes(model, scope, remaining)
                assertEquals(draft, model.workspace.state.value.draft); assertArrayEquals(journal, journalBytes())
            }
            ui.waitFor("last explicit removal enables current text action") { NativeTestWindows.dialog() == null && ui.tag("send")?.config?.getOrNull(SemanticsProperties.Disabled) == null && ui.tag("composer") != null }
            assertEquals(editorId, ui.tag("composer")!!.id)
            assertEquals(caret, ui.tag("composer")!!.config[SemanticsProperties.TextSelectionRange])
            verifyDraft(ui, model, scope, route, draft, locale, journal)
            assertTrue(fullyVisible(ui.tag("send"), ui)); assertTrue(fullyVisible(ui.tag("composer"), ui))
            assertNull(ui.tag("review-local-files")); assertNoDispatch(ui)
            ui.raster("$name-return-empty")
            println("M23_PASS matrix=$name sixLongNames=true singleScroll=true exactIndividualRemovals=6 nativeBackPreserved=true closePreserved=true draftCaret=$caret journalExact=true sendEnabled=true sends=${app.home.sends}")
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativePhoneAttachmentReviewTest : NativeAttachmentReviewHarness() {
    @Test fun ru200OneAndSixFiles() = layoutCase(320, 720, HomeLocale.RU, 2f)
    @Test fun en200OneAndSixFiles() = layoutCase(320, 720, HomeLocale.EN, 2f)
    @Test fun ru100OneAndSixFiles() = layoutCase(320, 720, HomeLocale.RU, 1f)
    @Test fun en100OneAndSixFiles() = layoutCase(320, 720, HomeLocale.EN, 1f)
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletAttachmentReviewTest : NativeAttachmentReviewHarness() {
    @Test fun ru200OneAndSixFiles() = layoutCase(900, 1000, HomeLocale.RU, 2f)
    @Test fun en200OneAndSixFiles() = layoutCase(900, 1000, HomeLocale.EN, 2f)
    @Test fun ru100OneAndSixFiles() = layoutCase(900, 1000, HomeLocale.RU, 1f)
    @Test fun en100OneAndSixFiles() = layoutCase(900, 1000, HomeLocale.EN, 1f)
}
