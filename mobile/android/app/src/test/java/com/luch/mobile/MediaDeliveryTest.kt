package com.luch.mobile

import kotlinx.coroutines.*
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.io.IOException
import java.io.InputStream

class MediaDeliveryTest {
    @get:Rule val temp = TemporaryFolder()
    private val a = MediaScope.fixture("fixture-a")
    private val b = MediaScope.fixture("fixture-b")
    private fun add(stage: MediaStageStore, scope: MediaScope, name: String, data: ByteArray): StagedMedia =
        (stage.stage(scope, SelectedMedia(MediaMetadata(name, "application/octet-stream", data.size.toLong(), MediaOrigin.SHARE)) {
            data.inputStream()
        }, CopyControl()) as StageResult.Saved).item

    /**
     * In-memory remote receipt fixture, not a server. Checks the exact supplied bytes before
     * issuing a synthetic reference, and records the explicit port call count.
     */
    private class Port : MediaTransferPort {
        var enabled = true
        var allowed: MediaScope? = null
        var submits = 0
        var reads = 0
        var before: suspend () -> Unit = {}
        var after: suspend (MediaReceipt) -> MediaReceipt = { it }
        var readOverride: TransferStatus? = null
        val saved = mutableMapOf<Pair<String, String>, MediaReceipt>()
        override fun admitted(scope: MediaScope) = enabled && (allowed == null || scope == allowed)
        override suspend fun submit(intent: MediaIntent, open: (MediaByteRef) -> InputStream, onBytes: (Long) -> Unit): MediaReceipt {
            submits++
            before()
            require(admitted(intent.scope))
            var read = 0L
            val refs = intent.items.map { ref ->
                val data = open(ref).use { it.readBytes() }
                assertEquals(ref.bytes, data.size.toLong())
                assertEquals(ref.sha256, sha256(data))
                read += data.size
                onBytes(read)
                MediaRemoteRef(ref.id, ref.bytes, ref.sha256, "fixture:${intent.id}:${ref.id}")
            }
            val receipt = MediaReceipt(intent.scope.key, intent.id, intent.manifestSha256, refs, "a".repeat(64))
            saved[intent.scope.key to intent.id] = receipt
            return after(receipt)
        }
        override suspend fun status(scope: MediaScope, transferId: String, manifestSha256: String): TransferStatus {
            reads++
            if (!admitted(scope)) return TransferStatus.Denied
            readOverride?.let { return it }
            val receipt = saved[scope.key to transferId] ?: return TransferStatus.Missing
            if (receipt.manifestSha256 != manifestSha256) return TransferStatus.Denied
            return TransferStatus.Confirmed(receipt)
        }
    }

    @Test fun noAdmittedEndpointCannotReserveOrUpload() = runTest {
        val stage = MediaStageStore(temp.newFolder())
        val item = add(stage, a, "photo.jpg", byteArrayOf(1, 2))
        val journal = MediaTransferJournal(stage)
        val port = Port().also { it.enabled = false }
        val delivery = MediaDelivery(stage, journal, port)
        assertEquals(TransferOutcome.UNAVAILABLE, delivery.explicitUpload(a, listOf(item.id), { true }).outcome)
        assertTrue(journal.rows(a).isEmpty())
        assertEquals(0, port.submits)
        assertEquals(0, port.reads)
        assertFalse(Capabilities(chat = true).mediaUpload)
    }

    @Test fun lostReceiptReopensSameManifestAndNeverSubmitsAgain() = runTest {
        val root = temp.newFolder()
        val stage = MediaStageStore(root)
        val fixture = javaClass.classLoader!!.getResourceAsStream("media-v2-fixture.json")!!.bufferedReader().use { it.readText() }
        val j = Json.parseToJsonElement(fixture).jsonObject
        val items = j.getValue("items").jsonArray.map { it.jsonObject }.map { row ->
            add(stage, a, row.mString("name"), row.mString("hex").chunked(2).map { it.toInt(16).toByte() }.toByteArray())
        }
        val ids = items.map { it.id }
        val journal = MediaTransferJournal(stage)
        val port = Port().also { it.after = { throw IOException("Only acknowledgement lost") } }
        val progress = mutableListOf<Long>()
        val delivery = MediaDelivery(stage, journal, port)
        val unknown = delivery.explicitUpload(a, ids, { true }) { bytes, total ->
            assertTrue(bytes <= total); progress.add(bytes)
        }
        assertEquals(TransferOutcome.UNCERTAIN, unknown.outcome)
        val original = unknown.record!!
        assertEquals(TransferPhase.UNKNOWN, original.phase)
        assertEquals(1, port.submits)
        assertEquals(items.sumOf { it.bytes!! }, progress.last())
        val recreatedStore = MediaStageStore(root)
        val restarted = MediaDelivery(recreatedStore, MediaTransferJournal(recreatedStore), port)
        val recovered = restarted.reconcile(a, original.intent.id) { true }
        assertEquals(TransferOutcome.COMMITTED, recovered.outcome)
        assertEquals(original.intent, recovered.record!!.intent)
        assertTrue(recovered.record.receipt!!.matches(original.intent))
        assertEquals(1, port.submits); assertEquals(1, port.reads)
        assertEquals(TransferOutcome.EXISTING, restarted.explicitUpload(a, ids, { true }).outcome)
        assertEquals(TransferOutcome.EXISTING, restarted.explicitUpload(a, listOf(ids[1]), { true }).outcome)
        assertEquals(1, port.submits)
        // The account-scoped receipt and refs never become available in a different account.
        assertEquals(TransferOutcome.INVALID_SELECTION, restarted.reconcile(b, original.intent.id) { true }.outcome)
        assertEquals(1, port.reads)
        val recordBytes = File(stage.transferDir(a), "${original.intent.id}.json").readText()
        assertFalse(recordBytes.contains("Документ")); assertFalse(recordBytes.contains("content://"))
    }

    @Test fun statusMissingIsUncertainNotPermissionToReplay() = runTest {
        val stage = MediaStageStore(temp.newFolder())
        val item = add(stage, a, "video", byteArrayOf(1, 2, 3))
        val port = Port().also { it.before = { throw IOException("transport disconnected") } }
        val journal = MediaTransferJournal(stage)
        val delivery = MediaDelivery(stage, journal, port)
        val first = delivery.explicitUpload(a, listOf(item.id), { true })
        assertEquals(TransferOutcome.UNCERTAIN, first.outcome)
        assertEquals(TransferOutcome.UNCERTAIN, delivery.reconcile(a, first.record!!.intent.id) { true }.outcome)
        assertEquals(TransferOutcome.EXISTING, delivery.explicitUpload(a, listOf(item.id), { true }).outcome)
        assertEquals(1, port.submits); assertEquals(1, port.reads)
    }

    @Test fun cancelAfterRemoteCommitKeepsSameTransferForReadOnlyRecovery() = runTest {
        val stage = MediaStageStore(temp.newFolder())
        val item = add(stage, a, "binary", byteArrayOf(0, -1, 42))
        val port = Port()
        val committed = CompletableDeferred<Unit>()
        port.after = { committed.complete(Unit); awaitCancellation() }
        val journal = MediaTransferJournal(stage)
        val delivery = MediaDelivery(stage, journal, port)
        val sending = launch { delivery.explicitUpload(a, listOf(item.id), { true }) }
        committed.await()
        sending.cancelAndJoin()
        val pending = journal.rows(a).single()
        assertEquals(TransferPhase.UNKNOWN, pending.phase)
        assertEquals(TransferOutcome.COMMITTED, delivery.reconcile(a, pending.intent.id) { true }.outcome)
        assertEquals(1, port.submits); assertEquals(1, port.reads)
    }

    @Test fun wrongReceiptScopeDigestAndBytesAreNotExposed() = runTest {
        val stage = MediaStageStore(temp.newFolder())
        val item = add(stage, a, "photo.jpg", byteArrayOf(1, 2, 3))
        val port = Port().also { it.after = { r -> r.copy(scopeKey = b.key) } }
        val delivery = MediaDelivery(stage, MediaTransferJournal(stage), port)
        val attempt = delivery.explicitUpload(a, listOf(item.id), { true })
        val pending = attempt.record!!
        assertEquals(TransferOutcome.UNCERTAIN, attempt.outcome)
        assertNull(pending.receipt)
        val valid = port.saved.values.single()
        for (invalid in listOf(
            valid.copy(scopeKey = b.key),
            valid.copy(manifestSha256 = "b".repeat(64)),
            valid.copy(files = valid.files.map { it.copy(bytes = it.bytes + 1) }),
            valid.copy(files = valid.files.map { it.copy(sha256 = "c".repeat(64)) }),
            valid.copy(transferId = "d".repeat(32)),
        )) {
            port.readOverride = TransferStatus.Confirmed(invalid)
            val r = delivery.reconcile(a, pending.intent.id) { true }
            assertEquals(TransferOutcome.UNCERTAIN, r.outcome); assertNull(r.record!!.receipt)
        }
        assertEquals(1, port.submits)
    }

    @Test fun accountSwitchAndRevocationDuringReceiptFenceLateResult() = runTest {
        val stage = MediaStageStore(temp.newFolder())
        val item = add(stage, a, "private.pdf", byteArrayOf(1, 2))
        var active = true
        val port = Port().also { it.after = { r -> active = false; r } }
        val journal = MediaTransferJournal(stage)
        val delivery = MediaDelivery(stage, journal, port)
        val old = delivery.explicitUpload(a, listOf(item.id), { active })
        assertEquals(TransferOutcome.UNCERTAIN, old.outcome)
        assertNull(old.record); assertTrue(journal.rows(b).isEmpty())
        val id = journal.rows(a).single().intent.id
        assertEquals(TransferOutcome.INVALID_SELECTION, delivery.reconcile(b, id) { true }.outcome)
        active = true; port.enabled = false
        assertEquals(TransferOutcome.UNAVAILABLE, delivery.reconcile(a, id) { active }.outcome)
        port.enabled = true
        assertEquals(TransferOutcome.COMMITTED, delivery.reconcile(a, id) { active }.outcome)
        assertEquals(1, port.submits); assertEquals(1, port.reads)
    }

    @Test fun authorizationRevokedMidTransferAndCorruptJournalBlockFurtherSend() = runTest {
        val stage = MediaStageStore(temp.newFolder())
        val item = add(stage, a, "one", byteArrayOf(1))
        val second = add(stage, a, "two", byteArrayOf(2))
        val port = Port()
        val journal = MediaTransferJournal(stage)
        val delivery = MediaDelivery(stage, journal, port)
        val attempt = delivery.explicitUpload(a, listOf(item.id, second.id), { true }) { _, _ -> port.enabled = false }
        assertEquals(TransferOutcome.UNCERTAIN, attempt.outcome)
        assertNull(attempt.record) // authorization was lost before receipt
        assertEquals(1, port.submits)
        port.enabled = true
        assertEquals(TransferOutcome.EXISTING, delivery.explicitUpload(a, listOf(second.id), { true }).outcome)
        val earlier = journal.rows(a).single()
        File(stage.transferDir(a), "${earlier.intent.id}.json").writeText("broken journal")
        val third = add(stage, a, "third", byteArrayOf(3))
        assertEquals(TransferOutcome.JOURNAL_UNAVAILABLE, delivery.explicitUpload(a, listOf(third.id), { true }).outcome)
        assertEquals(1, port.submits)
    }

    @Test fun wrongAccountSelectionAndOverlappingConcurrentAdmissionNeverSendTwice() = runTest {
        val stage = MediaStageStore(temp.newFolder())
        val item = add(stage, a, "a", byteArrayOf(1, 2))
        val journal = MediaTransferJournal(stage)
        val port = Port()
        val delivery = MediaDelivery(stage, journal, port)
        assertEquals(TransferOutcome.INVALID_SELECTION, delivery.explicitUpload(b, listOf(item.id), { true }).outcome)
        val entered = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        port.before = { entered.complete(Unit); release.await() }
        val first = async { delivery.explicitUpload(a, listOf(item.id), { true }) }
        entered.await()
        assertEquals(TransferOutcome.EXISTING, delivery.explicitUpload(a, listOf(item.id), { true }).outcome)
        release.complete(Unit)
        assertEquals(TransferOutcome.COMMITTED, first.await().outcome)
        assertEquals(1, port.submits)
    }

    @Test fun durableReservationWithoutAcknowledgementReconcilesAndDoesNotReplay() = runTest {
        val root = temp.newFolder()
        val stage = MediaStageStore(root)
        val item = add(stage, a, "photo", byteArrayOf(1))
        val intent = MediaIntent(a, requestId(), listOf(item.ref!!))
        val journal = MediaTransferJournal(stage)
        assertTrue(journal.reserve(intent) is MediaTransferJournal.Reservation.New)
        // A crash could have happened at any point after the durable admission intent.
        val reopened = MediaStageStore(root)
        val port = Port()
        val restarted = MediaDelivery(reopened, MediaTransferJournal(reopened), port)
        assertEquals(TransferOutcome.UNCERTAIN, restarted.reconcile(a, intent.id) { true }.outcome)
        assertEquals(TransferOutcome.EXISTING, restarted.explicitUpload(a, listOf(item.id), { true }).outcome)
        assertEquals(0, port.submits); assertEquals(1, port.reads)
    }

    @Test fun impossibleProgressCannotBecomeAConfirmedTransfer() = runTest {
        val stage = MediaStageStore(temp.newFolder())
        val item = add(stage, a, "doc", byteArrayOf(1, 2))
        var sends = 0
        val port = object : MediaTransferPort {
            override fun admitted(scope: MediaScope) = true
            override suspend fun submit(intent: MediaIntent, open: (MediaByteRef) -> InputStream,
                                        onBytes: (Long) -> Unit): MediaReceipt {
                sends++
                onBytes(intent.totalBytes + 1)
                error("invalid progress must abort")
            }
            override suspend fun status(scope: MediaScope, transferId: String, manifestSha256: String) = TransferStatus.Missing
        }
        val delivery = MediaDelivery(stage, MediaTransferJournal(stage), port)
        assertEquals(TransferOutcome.UNCERTAIN, delivery.explicitUpload(a, listOf(item.id), { true }).outcome)
        assertEquals(TransferOutcome.EXISTING, delivery.explicitUpload(a, listOf(item.id), { true }).outcome)
        assertEquals(1, sends)
    }
}
