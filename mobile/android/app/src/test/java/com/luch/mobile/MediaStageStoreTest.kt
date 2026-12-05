package com.luch.mobile

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.ByteArrayInputStream
import java.io.File
import java.io.InputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

class MediaStageStoreTest {
    @get:Rule val temp = TemporaryFolder()
    private val a = MediaScope.fixture("fixture-a")
    private val b = MediaScope.fixture("fixture-b")
    private fun selection(name: String, mime: String, bytes: ByteArray, expected: Long? = bytes.size.toLong(),
                          origin: MediaOrigin = MediaOrigin.DOCUMENT_PICKER) =
        SelectedMedia(MediaMetadata(name, mime, expected, origin)) { bytes.inputStream() }
    private fun saved(result: StageResult) = (result as StageResult.Saved).item
    private fun localFile(root: File, scope: MediaScope, id: String, name: String) = File(root, "${scope.key}/staged/$id/$name")
    private fun assertNoBytes(root: File, scope: MediaScope, item: StagedMedia) {
        assertNull(item.ref)
        assertFalse(localFile(root, scope, item.id, "payload.bin").exists())
        assertFalse(localFile(root, scope, item.id, "payload.part").exists())
    }

    @Test fun sharedPhotoVideoDocumentFixtureRecoversExactSnapshotsInOrder() {
        val root = temp.newFolder()
        val stage = MediaStageStore(root)
        val fixture = javaClass.classLoader!!.getResourceAsStream("media-v2-fixture.json")!!.bufferedReader().use { it.readText() }
        val j = Json.parseToJsonElement(fixture).jsonObject
        assertEquals(stage.limits.files, j["limits"]!!.jsonObject["items"]!!.jsonPrimitive.int)
        assertEquals(stage.limits.bytes, j["limits"]!!.jsonObject["aggregateBytes"]!!.jsonPrimitive.long)
        val expected = j["items"]!!.jsonArray.map { it.jsonObject }
        val ids = expected.map { row ->
            val data = row.mString("hex").chunked(2).map { it.toInt(16).toByte() }.toByteArray()
            val progress = mutableListOf<CopyProgress>()
            val item = saved(stage.stage(a, selection(row.mString("name"), row.mString("mime"), data,
                origin = MediaOrigin.valueOf(row.mString("origin"))), CopyControl(), progress::add))
            assertEquals(StagePhase.READY, item.phase)
            assertEquals(row.mLong("bytes"), item.bytes)
            assertEquals(row.mString("sha256"), item.sha256)
            assertEquals(0L, progress.first().read)
            assertEquals(item.bytes, progress.last().read)
            assertTrue(progress.zipWithNext().all { (x, y) -> y.read >= x.read && y.read <= y.bound })
            assertArrayEquals(data, stage.open(a, item.ref!!).use { it.readBytes() })
            assertFalse(localFile(root, a, item.id, "record.json").readText().contains("content://"))
            item.id
        }
        val recovered = MediaStageStore(root).recover(a)
        assertEquals(ids, recovered.map { it.id })
        assertEquals(expected.map { it.mString("sha256") }, recovered.map { it.sha256 })
        assertTrue(MediaStageStore(root).recover(b).isEmpty())
    }

    @Test fun aggregateLimitUsesActualBytesAndRejectsKnownOversizeBeforeOpen() {
        val root = temp.newFolder()
        val stage = MediaStageStore(root, MediaLimits(bytes = 10))
        val one = saved(stage.stage(a, selection("a", "application/octet-stream", ByteArray(6)), CopyControl()))
        val two = saved(stage.stage(a, selection("b", "application/octet-stream", ByteArray(4), null), CopyControl()))
        assertEquals(10L, one.ref!!.bytes + two.ref!!.bytes)
        var opened = false
        val oversized = SelectedMedia(MediaMetadata("c", "text/plain", 1, MediaOrigin.SHARE)) {
            opened = true; byteArrayOf(1).inputStream()
        }
        val failed = saved(stage.stage(a, oversized, CopyControl()))
        assertEquals(StagePhase.SIZE_LIMIT, failed.phase)
        assertFalse(opened)
        assertNoBytes(root, a, failed)
        val unknown = saved(stage.stage(a, selection("d", "text/plain", byteArrayOf(1), null), CopyControl()))
        assertEquals(StagePhase.SIZE_LIMIT, unknown.phase)
        assertNoBytes(root, a, unknown)
    }

    @Test fun actualTwentyMiBBoundAndSixItems() {
        val root = temp.newFolder()
        val stage = MediaStageStore(root)
        val source = SelectedMedia(MediaMetadata("clip.mp4", "video/mp4", null, MediaOrigin.PHOTO_PICKER)) {
            object : InputStream() {
                var left = stage.limits.bytes
                override fun read(): Int = if (left-- > 0) 7 else -1
                override fun read(buffer: ByteArray, off: Int, len: Int): Int {
                    if (left <= 0) return -1
                    val n = minOf(left, len.toLong()).toInt()
                    buffer.fill(7, off, off + n); left -= n
                    return n
                }
            }
        }
        val item = saved(stage.stage(a, source, CopyControl()))
        assertEquals(20L * 1024 * 1024, item.bytes)
        for (i in 1..5) assertEquals(StagePhase.READY,
            saved(stage.stage(a, selection("empty-$i.txt", "text/plain", byteArrayOf()), CopyControl())).phase)
        var opened = false
        val seventh = SelectedMedia(MediaMetadata("extra.txt", "text/plain", 0, MediaOrigin.SHARE)) {
            opened = true; byteArrayOf().inputStream()
        }
        assertEquals(StageResult.Rejected(StageReject.TOO_MANY), stage.stage(a, seventh, CopyControl()))
        assertFalse(opened)
        assertEquals(6, stage.recover(a).size)
    }

    @Test fun incorrectDeclaredSizeAndActualOverflowLeaveNoPartialBytes() {
        val root = temp.newFolder()
        val stage = MediaStageStore(root, MediaLimits(bytes = 5))
        val truncated = saved(stage.stage(a, selection("short.pdf", "application/pdf", byteArrayOf(1, 2), 3), CopyControl()))
        assertEquals(StagePhase.SIZE_MISMATCH, truncated.phase); assertNoBytes(root, a, truncated)
        val tooLong = saved(stage.stage(a, selection("large.mp4", "video/mp4", ByteArray(8), null), CopyControl()))
        assertEquals(StagePhase.SIZE_LIMIT, tooLong.phase); assertNoBytes(root, a, tooLong)
        val wrong = saved(stage.stage(a, selection("changed", "text/plain", ByteArray(4), 2), CopyControl()))
        assertEquals(StagePhase.SIZE_MISMATCH, wrong.phase); assertNoBytes(root, a, wrong)
        val emptyCapture = saved(stage.stage(a, selection("photo.jpg", "image/jpeg", byteArrayOf(),
            origin = MediaOrigin.CAMERA_PHOTO), CopyControl()))
        assertEquals(StagePhase.SIZE_MISMATCH, emptyCapture.phase); assertNoBytes(root, a, emptyCapture)
    }

    @Test fun permissionDenialAndRevocationMidReadAreNotReady() {
        val root = temp.newFolder()
        val stage = MediaStageStore(root)
        val meta = MediaMetadata("selected.pdf", "application/pdf", null, MediaOrigin.SHARE)
        val denied = saved(stage.stage(a, SelectedMedia(meta) { throw SecurityException("no grant") }, CopyControl()))
        assertEquals(StagePhase.PERMISSION_DENIED, denied.phase); assertNoBytes(root, a, denied)
        val revoked = SelectedMedia(meta) {
            object : InputStream() {
                var once = false
                override fun read() = throw SecurityException("revoked")
                override fun read(b: ByteArray, off: Int, len: Int): Int {
                    if (once) throw SecurityException("revoked")
                    once = true; b[off] = 9; return 1
                }
            }
        }
        val second = saved(stage.stage(a, revoked, CopyControl()))
        assertEquals(StagePhase.PERMISSION_DENIED, second.phase); assertNoBytes(root, a, second)
    }

    @Test fun explicitCancellationClosesInputAndCannotCommit() {
        val root = temp.newFolder()
        val stage = MediaStageStore(root)
        val token = CopyControl()
        var closed = false
        val input = object : ByteArrayInputStream(ByteArray(140_000)) {
            override fun close() { closed = true; super.close() }
        }
        val item = saved(stage.stage(a, SelectedMedia(MediaMetadata("clip", "video/mp4", 140_000, MediaOrigin.SHARE)) { input }, token) {
            if (it.read > 0) token.cancel()
        })
        assertTrue(closed); assertEquals(StagePhase.CANCELLED, item.phase); assertNoBytes(root, a, item)
        val before = CopyControl().also { it.cancel() }
        var opened = false
        val pending = saved(stage.stage(a, SelectedMedia(MediaMetadata("x", "text/plain", 1, MediaOrigin.SHARE)) {
            opened = true; byteArrayOf(0).inputStream()
        }, before))
        assertFalse(opened); assertEquals(StagePhase.CANCELLED, pending.phase); assertNoBytes(root, a, pending)
    }

    @Test fun interruptedCopyIsRecoveredAsReselectionNotAsComplete() {
        val root = temp.newFolder()
        val stage = MediaStageStore(root)
        class SimulatedProcessDeath : Error()
        val source = SelectedMedia(MediaMetadata("a.pdf", "application/pdf", 3, MediaOrigin.DOCUMENT_PICKER)) {
            object : InputStream() {
                var read = false
                override fun read(): Int = throw SimulatedProcessDeath()
                override fun read(b: ByteArray, off: Int, len: Int): Int {
                    if (read) throw SimulatedProcessDeath()
                    read = true; b[off] = 4; return 1
                }
            }
        }
        try { stage.stage(a, source, CopyControl()); fail("expected simulated interruption") } catch (_: SimulatedProcessDeath) {}
        val unfinished = stage.rows(a).single()
        assertEquals(StagePhase.COPYING, unfinished.phase)
        assertTrue(localFile(root, a, unfinished.id, "payload.part").exists())
        val recovered = MediaStageStore(root).recover(a).single()
        assertEquals(unfinished.id, recovered.id); assertEquals(StagePhase.INTERRUPTED, recovered.phase)
        assertNoBytes(root, a, recovered)
    }

    @Test fun changedSnapshotIsNeverExportedAndScopePurgeIsIsolated() {
        val root = temp.newFolder()
        val stage = MediaStageStore(root)
        val old = saved(stage.stage(a, selection("a.txt", "text/plain", byteArrayOf(1, 2)), CopyControl()))
        val other = saved(stage.stage(b, selection("b.txt", "text/plain", byteArrayOf(3, 4)), CopyControl()))
        try { stage.open(b, old.ref!!); fail("foreign scope") } catch (_: IllegalArgumentException) {}
        localFile(root, a, old.id, "payload.bin").writeBytes(byteArrayOf(4, 5))
        try { stage.open(a, old.ref!!); fail("changed data") } catch (_: java.io.IOException) {}
        val recovered = stage.recover(a).single()
        assertEquals(StagePhase.CORRUPT, recovered.phase); assertNoBytes(root, a, recovered)
        stage.purge(a)
        assertTrue(stage.recover(a).isEmpty())
        assertArrayEquals(byteArrayOf(3, 4), stage.open(b, other.ref!!).use { it.readBytes() })
    }

    @Test fun durableRevokeMarkerSurvivesInterruptionAndRemovesOnlyOriginalScope() {
        val root = temp.newFolder()
        val stage = MediaStageStore(root)
        val item = saved(stage.stage(a, selection("a", "text/plain", byteArrayOf(1)), CopyControl()))
        val other = saved(stage.stage(b, selection("b", "text/plain", byteArrayOf(2)), CopyControl()))
        stage.markPurge(a) // Simulate process exit after deletion intent but before cleanup.
        try { stage.open(a, item.ref!!); fail("revoked snapshot") } catch (_: java.io.IOException) {}
        assertEquals(StageResult.Rejected(StageReject.STORE_UNAVAILABLE), stage.stage(a,
            selection("new", "text/plain", byteArrayOf(3)), CopyControl()))
        val recreated = MediaStageStore(root)
        assertTrue(recreated.recover(a).isEmpty())
        assertEquals(other.ref, recreated.recover(b).single().ref)
    }

    @Test fun oneActiveCopyPerScopeAndCancellationUnblocksProvider() {
        val root = temp.newFolder()
        val stage = MediaStageStore(root)
        val started = CountDownLatch(1)
        val returned = CountDownLatch(1)
        val token = CopyControl()
        val result = AtomicReference<StageResult>()
        val blocking = SelectedMedia(MediaMetadata("pipe", "application/octet-stream", null, MediaOrigin.SHARE)) {
            object : InputStream() {
                override fun read(): Int { started.countDown(); returned.await(3, TimeUnit.SECONDS); return -1 }
                override fun close() { returned.countDown() }
            }
        }
        val worker = Thread { result.set(stage.stage(a, blocking, token)) }
        worker.start()
        try {
            assertTrue(started.await(3, TimeUnit.SECONDS))
            val busy = stage.stage(a, selection("new", "text/plain", byteArrayOf(1)), CopyControl())
            assertEquals(StageResult.Rejected(StageReject.BUSY), busy)
            assertEquals(StagePhase.READY, saved(stage.stage(b, selection("b", "text/plain", byteArrayOf(2)), CopyControl())).phase)
        } finally { token.cancel(); worker.join(3000) }
        assertFalse(worker.isAlive)
        assertEquals(StagePhase.CANCELLED, saved(result.get()).phase)
    }
}
