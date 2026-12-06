package com.luch.mobile

import android.content.res.Configuration
import android.os.SystemClock
import android.view.MotionEvent
import androidx.compose.ui.semantics.ProgressBarRangeInfo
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
import java.io.IOException
import java.io.InputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.math.abs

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
        val countLabel = if (name.contains("-ru-")) "Файлы · $count/6" else "Files · $count/6"
        val ok = fullyVisible(editor, ui) && fullyVisible(send, ui) && fullyVisible(review, ui) &&
            ui.shown(countLabel) && !hashExposed && nestedFixedList.isEmpty()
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

    protected fun findInList(ui: Ui, tag: String): SemanticsNode {
        val scrollTag = "local-files-list"
        fun scroll(delta: Float) {
            if (abs(delta) < .5f) return
            assertTrue(ui.tag(scrollTag)!!.config[SemanticsActions.ScrollBy].action!!.invoke(0f, delta))
            repeat(3) { ui.advance() }
        }
        // All six actual rows are measured in one column. Use their real unclipped
        // layout position to bring each item fully into the single scroll viewport.
        repeat(5) {
            val n = ui.tag(tag) ?: return@repeat
            val viewport = ui.tag(scrollTag)!!
            if (fullyVisible(n, ui, viewport)) return n
            val area = viewport.boundsInRoot
            val target = area.top + ((area.height - n.size.height) / 2f).coerceAtLeast(0f)
            scroll(n.positionInRoot.y - target)
        }
        scroll(-100000f)
        repeat(90) {
            val n = ui.tag(tag)
            if (fullyVisible(n, ui, ui.tag(scrollTag))) return n!!
            if (n != null && n.boundsInRoot.height > 0) {
                val area = ui.tag(scrollTag)!!.boundsInRoot
                scroll(n.positionInRoot.y - area.top)
                ui.tag(tag)?.let { if (fullyVisible(it, ui, ui.tag(scrollTag))) return it }
            }
            scroll(80f)
        }
        error("actual fully visible $tag not reachable in single local file scroll: ${ui.tag(tag)?.size}/${ui.tag(tag)?.boundsInRoot} viewport=${ui.tag(scrollTag)?.boundsInRoot}")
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
            assertNotNull(ui.tag("local-files-scroll-hint"))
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
            val retainedRemove = findInList(ui, "media-remove-${last.id}").config[SemanticsActions.OnClick].action!!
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
            retainedRemove.invoke(); ui.advance()
            verifyBytes(model, scope, expected)
            openReview(ui)
            retainedRemove.invoke(); ui.advance()
            assertEquals(before, model.media.state.value.items)
            closeReview(ui)
            verifyBytes(model, scope, expected); verifyDraft(ui, model, scope, route, draft, locale, journal)
            assertEquals(caret, ui.tag("composer")!!.config[SemanticsProperties.TextSelectionRange])
            openReview(ui)
            // Individual explicit removal, not clearing a batch; actual IDs/bytes of the
            // other five remain. After last removal the same native editor is available.
            val remaining = expected.toMutableList()
            before.reversed().forEach { row ->
                findInList(ui, "media-remove-${row.id}")
                if (remaining.size == 1) {
                    assertTrue(ui.shown(if (locale == HomeLocale.RU) "Файлы · 1/6" else "Files · 1/6"))
                    ui.raster("$name-review-1")
                }
                ui.clickTag("media-remove-${row.id}")
                remaining.removeAt(remaining.lastIndex)
                ui.waitFor("exact persisted removal") { !model.media.state.value.busy && model.media.state.value.items.size == remaining.size }
                verifyBytes(model, scope, remaining)
                assertEquals(before.take(remaining.size), model.media.state.value.items)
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

/** A selected stream that publishes one actual chunk, then waits for the existing M2
 * cancellation close. Only synthetic bytes; the test never reads an external file. */
private class ReviewProgressStream : InputStream() {
    private val gate = CountDownLatch(1)
    private var first = true
    override fun read(): Int = error("Expected bounded bulk read")
    override fun read(buffer: ByteArray, offset: Int, length: Int): Int {
        if (first) {
            first = false
            val n = minOf(4096, length)
            for (i in 0 until n) buffer[offset + i] = (i % 251).toByte()
            return n
        }
        if (!gate.await(25, TimeUnit.SECONDS)) throw IOException("Synthetic copy gate timed out")
        throw IOException("Synthetic copy closed")
    }
    override fun close() { gate.countDown() }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeAttachmentProgressReviewTest : NativeAttachmentReviewHarness() {
    @Test fun actualProgressCancelOutsideAndFailedSelectionKeepExistingBytesAndDraft() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val streams = mutableListOf<ReviewProgressStream>()
        try {
            val activity = parent.get(); val ui = Ui(activity, 320, 720)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ready(ui, model); val route = chooseRoute(ui, model); val scope = model.media.state.value.scope!!
            val draft = "  Сохраните точный текст 🌿\nA second exact line\n"
            seedDraft(ui, model, HomeLocale.RU, draft)
            val journal = journalBytes()
            addSamples(ui, model, listOf(Sample("existing.pdf", byteArrayOf(1, 2, 3, 4))))
            val existing = model.media.state.value.items.single()
            val originalBytes = store().open(scope, existing.ref!!).use { it.readBytes() }
            for (expected in listOf(8192L, null)) {
                val stream = ReviewProgressStream().also { streams += it }
                assertTrue(model.media.stage(model.workspace.currentEpoch(), listOf({ _: CopyControl ->
                    SelectedMedia(MediaMetadata("new-local.pdf", "application/pdf", expected, MediaOrigin.DOCUMENT_PICKER)) { stream }
                })))
                println("M23_PROGRESS_STARTED expected=$expected")
                ui.waitFor("actual four KiB copied") { model.media.state.value.progress?.read == 4096L && model.media.state.value.copying }
                assertEquals(expected, model.media.state.value.progress!!.expected)
                ui.raster("m23-progress-${if (expected != null) "known" else "unknown"}-main")
                openReview(ui)
                val p = ui.tag("local-files-progress")!!.config[SemanticsProperties.ProgressBarRangeInfo]
                if (expected != null) assertEquals(.5f, p.current, .001f)
                else assertEquals(ProgressBarRangeInfo.Indeterminate, p)
                assertTrue(ui.shown(if (expected != null) "4,0 КБ / 8,0 КБ" else "4,0 КБ · размер неизвестен"))
                assertNotNull(ui.tag("media-remove-${existing.id}")!!.config.getOrNull(SemanticsProperties.Disabled))
                findInList(ui, "cancel-local-copy")
                ui.raster("m23-progress-${if (expected != null) "known" else "unknown"}-review")
                // Outside dismissal is not a request to cancel or delete anything.
                val now = SystemClock.uptimeMillis()
                val event = MotionEvent.obtain(now, now, MotionEvent.ACTION_OUTSIDE, -24f, -24f, 0)
                try { NativeTestWindows.dialog()!!.dispatchTouchEvent(event) } finally { event.recycle() }
                ui.waitFor("native outside dismissal") { NativeTestWindows.dialog() == null && ui.tag("composer") != null }
                assertTrue(model.media.state.value.copying)
                assertEquals(listOf(existing), model.media.state.value.items)
                openReview(ui); findInList(ui, "cancel-local-copy"); ui.clickTag("cancel-local-copy")
                settle(ui, model)
                val rows = model.media.state.value.items
                assertEquals(2, rows.size); assertEquals(existing, rows.first())
                val cancelled = rows.last(); assertEquals(StagePhase.CANCELLED, cancelled.phase); assertNull(cancelled.ref)
                assertTrue(model.workspace.state.value.mediaPending); assertFalse(model.workspace.state.value.canSend)
                findInList(ui, "media-status-${cancelled.id}")
                assertTrue(ui.shown("Отменено"))
                assertFalse(ui.shown("Файлы сохранены на устройстве. Отправка вложений пока недоступна. Уберите их, чтобы отправить текст."))
                ui.raster("m23-progress-${if (expected != null) "known" else "unknown"}-cancelled")
                closeReview(ui); assertEquals(rows, store().rows(scope))
                verifyDraft(ui, model, scope, route, draft, HomeLocale.RU, journal)
                openReview(ui); findInList(ui, "media-remove-${cancelled.id}"); ui.clickTag("media-remove-${cancelled.id}")
                ui.waitFor("only canceled entry removed") { !model.media.state.value.busy && model.media.state.value.items == listOf(existing) }
                closeReview(ui)
            }
            // Failed selection and its explicit notice dismissal also keep READY files.
            assertTrue(model.media.stage(model.workspace.currentEpoch(), listOf({ null }))); settle(ui, model)
            assertEquals(MediaDraftNotice.IMPORT_UNAVAILABLE, model.media.state.value.notice)
            openReview(ui); findInList(ui, "dismiss-local-import"); ui.clickTag("dismiss-local-import")
            ui.waitFor("notice alone dismissed") { model.media.state.value.notice == MediaDraftNotice.NONE }
            assertEquals(listOf(existing), model.media.state.value.items)
            assertArrayEquals(originalBytes, store().open(scope, existing.ref!!).use { it.readBytes() })
            assertFalse(model.workspace.state.value.canSend)
            closeReview(ui)
            // A denied input uses the existing real failure row, with no fabricated ref.
            assertTrue(model.media.stage(model.workspace.currentEpoch(), listOf({ _: CopyControl ->
                SelectedMedia(MediaMetadata("denied.pdf", "application/pdf", 4, MediaOrigin.DOCUMENT_PICKER)) { throw SecurityException("synthetic denied") }
            }))); settle(ui, model)
            val denied = model.media.state.value.items.last()
            assertEquals(StagePhase.PERMISSION_DENIED, denied.phase); assertNull(denied.ref)
            openReview(ui); findInList(ui, "media-status-${denied.id}")
            assertTrue(ui.shown("Доступ к файлу запрещён или отозван"))
            ui.raster("m23-progress-denied-review")
            findInList(ui, "media-remove-${denied.id}"); ui.clickTag("media-remove-${denied.id}")
            ui.waitFor("only denied entry removed") { !model.media.state.value.busy && model.media.state.value.items == listOf(existing) }
            assertFalse(model.workspace.state.value.canSend)
            findInList(ui, "media-remove-${existing.id}"); ui.clickTag("media-remove-${existing.id}")
            ui.waitFor("explicit last removal returns") { NativeTestWindows.dialog() == null && model.workspace.state.value.canSend }
            verifyDraft(ui, model, scope, route, draft, HomeLocale.RU, journal)
            assertTrue(store().rows(scope).isEmpty()); assertNoDispatch(ui)
            println("M23_PROGRESS known=0.5 unknown=indeterminate copied=4096 outsidePreserved=true cancelledRowsExplicit=true deniedRefAbsent=true dismissKeptOriginal=true draftJournalExact=true sends=${app.home.sends}")
        } finally { streams.forEach { it.close() }; parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativePhoneAttachmentReviewTest : NativeAttachmentReviewHarness() {
    @Test fun ru200OneAndSixFiles() = layoutCase(320, 720, HomeLocale.RU, 2f)
}

// The existing test runner deliberately forks per native suite. A real Dialog/Activity
// root from one Robolectric case must not be reused across a different locale/font case.
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativePhoneEn200AttachmentReviewTest : NativeAttachmentReviewHarness() {
    @Test fun en200OneAndSixFiles() = layoutCase(320, 720, HomeLocale.EN, 2f)
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativePhoneRu100AttachmentReviewTest : NativeAttachmentReviewHarness() {
    @Test fun ru100OneAndSixFiles() = layoutCase(320, 720, HomeLocale.RU, 1f)
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativePhoneEn100AttachmentReviewTest : NativeAttachmentReviewHarness() {
    @Test fun en100OneAndSixFiles() = layoutCase(320, 720, HomeLocale.EN, 1f)
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletAttachmentReviewTest : NativeAttachmentReviewHarness() {
    @Test fun en200OneAndSixFiles() = layoutCase(900, 1000, HomeLocale.EN, 2f)
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletRu200AttachmentReviewTest : NativeAttachmentReviewHarness() {
    @Test fun ru200OneAndSixFiles() = layoutCase(900, 1000, HomeLocale.RU, 2f)
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletRu100AttachmentReviewTest : NativeAttachmentReviewHarness() {
    @Test fun ru100OneAndSixFiles() = layoutCase(900, 1000, HomeLocale.RU, 1f)
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletEn100AttachmentReviewTest : NativeAttachmentReviewHarness() {
    @Test fun en100OneAndSixFiles() = layoutCase(900, 1000, HomeLocale.EN, 1f)
}
