package com.luch.mobile

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.io.IOException

internal const val TASK_A = "a148b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
internal const val TASK_B = "b148b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
internal const val TASK_ACTIVE = "a248b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
private fun job(id: String = TASK_A, state: String = "PENDING", error: String? = null, unknown: Boolean = false, tool: String = "device_list") =
    CoreJob(id, tool, "device-fixture", state, error, unknown)

private class TaskServer {
    val scopeA = sha256("verified-issuer-subject-a-generation-1".encodeToByteArray())
    val scopeB = sha256("verified-issuer-subject-b-generation-1".encodeToByteArray())
    var jobsA = listOf(job(), job(TASK_ACTIVE, "CLAIMED"))
    var jobsB = listOf(job(TASK_B))
    var partial = false
    var canCancel = true
    var offline = false
    var revoked = false
    var reads = 0
    val cancellations = mutableListOf<String>()
    var submissions = 0
    var plan: (suspend (String) -> CancelReceipt)? = null
    var onList: (suspend () -> JobsPage)? = null
    fun cancelNormally(id: String): CancelReceipt {
        jobsA = jobsA.map { if (it.id == id) it.copy(state = "DONE", error = "CANCELLED_BY_USER") else it }
        return CancelReceipt(id, CancelKind.CANCELLED, "CANCELLED_BY_USER")
    }
    fun gateway(a: Boolean = true, scope: String = if (a) scopeA else scopeB): MobileGateway {
        val base = FixtureHome().gateway(if (a) "fixture-a" else "fixture-b")
        return object : MobileGateway by base {
            override suspend fun account() = base.account().copy(journalScope = scope)
            override suspend fun jobs(): JobsPage {
                reads++
                if (a && revoked) throw AccessLost()
                if (offline) throw IOException("fixture offline")
                return if (a && onList != null) onList!!.invoke() else JobsPage(if (a) jobsA else jobsB, partial, canCancel)
            }
            override suspend fun cancelWaitingJob(jobId: String): CancelReceipt {
                cancellations += jobId
                if (a && revoked) throw AccessLost()
                if (!a || jobsA.none { it.id == jobId }) return CancelReceipt(jobId, CancelKind.NOT_FOUND)
                return plan?.invoke(jobId) ?: cancelNormally(jobId)
            }
            override suspend fun send(message: OutboundMessage): ChatRun { submissions++; return base.send(message) }
        }
    }
    fun workspace(journal: NativeTaskJournal = MemoryTaskJournal()) = Workspace(MemoryJournal(), taskJournal = journal)
}
private fun Workspace.entry(id: String = TASK_A) = state.value.nativeTasks.entries.single { it.id == id }

class NativeTaskRecoveryTest {
    @get:Rule val folder = TemporaryFolder()

    @Test fun explicitPendingCancellationPersistsExactReceiptAndNeverRepeatsOnDuplicateTap() = runTest {
        val s = TaskServer(); val journal = MemoryTaskJournal(); val w = s.workspace(journal); w.connect(s.gateway())
        assertTrue(w.state.value.nativeTasks.mayCancel(w.entry())); assertFalse(w.state.value.nativeTasks.mayCancel(w.entry(TASK_ACTIVE)))
        w.cancelTask(TASK_ACTIVE); w.cancelTask(TASK_A); w.cancelTask(TASK_A)
        assertEquals(listOf(TASK_A), s.cancellations); assertEquals(0, s.submissions)
        assertEquals(NativeTaskPhase.CANCELLED, w.entry().phase); assertEquals(TaskFreshness.RECEIPT, w.entry().freshness)
        val memo = journal.read(s.scopeA).single { it.id == TASK_A }
        assertTrue(memo.terminal); assertTrue(REQUEST_ID.matches(memo.cancel!!.intentId)); assertEquals(CancelKind.CANCELLED, memo.cancel.receipt!!.kind)
        w.refreshTasks(); assertEquals(TaskFreshness.CURRENT, w.entry().freshness)
        assertEquals(TaskReadback.TERMINAL, w.entry().memo!!.cancel!!.readback)
        w.cancelTask(TASK_A); assertEquals(1, s.cancellations.size)
    }

    @Test fun processRestartRetainsSameActiveIdWhenRecentListIsPartialOrBoundedAndReadsLaterStatus() = runTest {
        val s = TaskServer(); val root = folder.newFolder(); val first = s.workspace(FileTaskJournal(root)); first.connect(s.gateway())
        assertEquals(setOf(TASK_A, TASK_ACTIVE), FileTaskJournal(root).read(s.scopeA).map { it.id }.toSet())
        val originalBytes = File(root, "${s.scopeA}.json").readText()
        assertFalse(originalBytes.contains("device-fixture") || originalBytes.contains("device_list"))
        s.jobsA = emptyList(); s.partial = true
        val fresh = s.workspace(FileTaskJournal(root)); fresh.connect(s.gateway())
        assertEquals(TaskFreshness.NOT_VISIBLE, fresh.entry().freshness); assertEquals(NativeTaskPhase.UNKNOWN, fresh.entry().phase)
        assertFalse(fresh.state.value.nativeTasks.mayCancel(fresh.entry()))
        s.partial = false; fresh.refreshTasks(); assertEquals(TaskFreshness.NOT_VISIBLE, fresh.entry().freshness)
        s.jobsA = listOf(job(state = "CLAIMED")); fresh.refreshTasks()
        assertEquals(TASK_A, fresh.entry().id); assertEquals(NativeTaskPhase.DISPATCHED, fresh.entry().phase)
        assertTrue(s.cancellations.isEmpty() && s.submissions == 0)
    }

    @Test fun lostCancellationReceiptReconcilesSameTaskAfterNewProcessWithoutResubmit() = runTest {
        val s = TaskServer(); val root = folder.newFolder(); val first = s.workspace(FileTaskJournal(root)); first.connect(s.gateway())
        s.plan = { s.cancelNormally(it); throw IOException("response lost after server cancel") }
        first.cancelTask(TASK_A)
        assertEquals(NativeTaskPhase.UNKNOWN, first.entry().phase); assertEquals(CancelKind.UNCONFIRMED, first.entry().memo!!.cancel!!.receipt!!.kind)
        first.cancelTask(TASK_A); assertEquals(1, s.cancellations.size)
        val fresh = s.workspace(FileTaskJournal(root)); fresh.connect(s.gateway())
        assertEquals(NativeTaskPhase.CANCELLED, fresh.entry().phase)
        assertEquals(TaskReadback.TERMINAL, fresh.entry().memo!!.cancel!!.readback)
        assertEquals(CancelKind.UNCONFIRMED, fresh.entry().memo!!.cancel!!.receipt!!.kind) // list, not fabricated direct receipt
        assertEquals(listOf(TASK_A), s.cancellations); assertEquals(0, s.submissions)
    }

    @Test fun crashAfterDurableIntentRequiresFreshWaitingReadAndNewExplicitCancel() = runTest {
        val s = TaskServer(); val root = folder.newFolder(); val j = FileTaskJournal(root); val first = s.workspace(j); first.connect(s.gateway())
        val committed = TaskRecovery(j).begin(s.scopeA, first.entry())!!
        assertNull(committed.cancel!!.receipt); assertTrue(s.cancellations.isEmpty())
        val restarted = s.workspace(FileTaskJournal(root)); s.offline = true; restarted.connect(s.gateway())
        assertEquals(TaskFreshness.UNAVAILABLE, restarted.entry().freshness); restarted.cancelTask(TASK_A); assertTrue(s.cancellations.isEmpty())
        s.offline = false; restarted.refreshTasks()
        assertEquals(TaskReadback.WAITING, restarted.entry().memo!!.cancel!!.readback)
        assertTrue(restarted.state.value.nativeTasks.mayCancel(restarted.entry())); assertTrue(s.cancellations.isEmpty())
        restarted.cancelTask(TASK_A)
        assertNotEquals(committed.cancel.intentId, restarted.entry().memo!!.cancel!!.intentId)
        assertEquals(listOf(TASK_A), s.cancellations)
    }

    @Test fun unconfirmedCancellationCanOnlyBeExplicitlyRetriedAfterFreshCurrentWaitingStatus() = runTest {
        val s = TaskServer(); val w = s.workspace(); w.connect(s.gateway()); s.plan = { CancelReceipt(it, CancelKind.UNCONFIRMED) }
        w.cancelTask(TASK_A); w.cancelTask(TASK_A); assertEquals(1, s.cancellations.size)
        s.jobsA = emptyList(); s.partial = true; w.refreshTasks(); w.cancelTask(TASK_A); assertEquals(1, s.cancellations.size)
        s.jobsA = listOf(job()); s.partial = false; w.refreshTasks(); assertTrue(w.state.value.nativeTasks.mayCancel(w.entry()))
        s.plan = null; w.cancelTask(TASK_A); assertEquals(listOf(TASK_A, TASK_A), s.cancellations)
        assertEquals(NativeTaskPhase.CANCELLED, w.entry().phase)
    }

    @Test fun concurrentTwoClientsAndDuplicateTapConsumeOnlyOneDurableIntent() = runTest {
        val s = TaskServer(); val root = folder.newFolder(); val a = s.workspace(FileTaskJournal(root)); val b = s.workspace(FileTaskJournal(root))
        a.connect(s.gateway()); b.connect(s.gateway())
        val entered = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        s.plan = { entered.complete(Unit); release.await(); s.cancelNormally(it) }
        val op = launch { a.cancelTask(TASK_A) }; entered.await()
        assertNull(FileTaskJournal(root).read(s.scopeA).single { it.id == TASK_A }.cancel!!.receipt)
        a.cancelTask(TASK_A); b.cancelTask(TASK_A)
        assertEquals(listOf(TASK_A), s.cancellations)
        release.complete(Unit); op.join(); b.refreshTasks()
        assertEquals(NativeTaskPhase.CANCELLED, b.entry().phase)
    }

    @Test fun lateSnapshotCannotRegressAlreadyConfirmedTerminalCancellation() = runTest {
        val s = TaskServer(); val j = MemoryTaskJournal(); val a = s.workspace(j); val b = s.workspace(j)
        a.connect(s.gateway()); b.connect(s.gateway())
        val entered = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>(); val stale = JobsPage(s.jobsA, false, true)
        s.onList = { entered.complete(Unit); release.await(); stale }
        val read = launch { b.refreshTasks() }; entered.await()
        a.cancelTask(TASK_A); release.complete(Unit); read.join()
        assertEquals(TaskFreshness.CONFLICT, b.entry().freshness); assertFalse(b.state.value.nativeTasks.mayCancel(b.entry()))
        assertEquals(NativeTaskPhase.CANCELLED, j.read(s.scopeA).single { it.id == TASK_A }.phase)
        s.onList = null; b.refreshTasks(); assertEquals(NativeTaskPhase.CANCELLED, b.entry().phase)
    }

    @Test fun listStartedBeforeCancellationCannotAuthorizeAnotherAttemptFromStaleWaitingRead() = runTest {
        val s = TaskServer(); val j = MemoryTaskJournal(); val a = s.workspace(j); val b = s.workspace(j); a.connect(s.gateway()); b.connect(s.gateway())
        val entered = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>(); val stale = JobsPage(s.jobsA, false, true)
        s.onList = { entered.complete(Unit); release.await(); stale }
        val read = launch { b.refreshTasks() }; entered.await()
        s.plan = { CancelReceipt(it, CancelKind.UNCONFIRMED) }; a.cancelTask(TASK_A)
        release.complete(Unit); read.join()
        assertFalse(b.state.value.nativeTasks.mayCancel(b.entry())); b.cancelTask(TASK_A); assertEquals(1, s.cancellations.size)
        s.onList = null; b.refreshTasks(); assertTrue(b.state.value.nativeTasks.mayCancel(b.entry()))
    }

    @Test fun alreadyDoneRaceIsNotASuccessfulResultUntilFreshSummaryRead() = runTest {
        val s = TaskServer(); s.jobsA = listOf(job(tool = "files_read")); val w = s.workspace(); w.connect(s.gateway())
        s.plan = { id -> s.jobsA = listOf(job(id, "DONE", tool = "files_read")); CancelReceipt(id, CancelKind.ALREADY_DONE) }
        w.cancelTask(TASK_A); assertEquals(NativeTaskPhase.FINISHED, w.entry().phase)
        assertFalse(w.entry().mayReadFile); assertFalse(w.state.value.nativeTasks.mayCancel(w.entry()))
        w.refreshTasks(); assertEquals(NativeTaskPhase.COMPLETED, w.entry().phase); assertTrue(w.entry().mayReadFile)
        assertNull(w.state.value.artifact) // summary is not the independent byte receipt
        assertEquals(1, s.cancellations.size)
    }

    @Test fun terminalSnapshotDuringCancellationIsNotDowngradedByLateAlreadyDoneReceipt() = runTest {
        val s = TaskServer(); val j = MemoryTaskJournal(); val a = s.workspace(j); val b = s.workspace(j)
        a.connect(s.gateway()); b.connect(s.gateway())
        val entered = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        s.plan = { id -> entered.complete(Unit); release.await(); CancelReceipt(id, CancelKind.ALREADY_DONE) }
        val op = launch { a.cancelTask(TASK_A) }; entered.await()
        s.jobsA = listOf(job(state = "DONE")); b.refreshTasks()
        release.complete(Unit); op.join()
        assertEquals(NativeTaskPhase.COMPLETED, a.entry().phase)
        assertEquals(NativeTaskPhase.COMPLETED, j.read(s.scopeA).single { it.id == TASK_A }.phase)
        assertFalse(a.state.value.nativeTasks.mayCancel(a.entry())); assertEquals(1, s.cancellations.size)
    }

    @Test fun claimedRaceShowsDispatchedOrOutcomeUnknownNotCancelled() = runTest {
        val s = TaskServer(); val w = s.workspace(); w.connect(s.gateway())
        s.plan = { id -> s.jobsA = listOf(job(id, "CLAIMED", unknown = true)); CancelReceipt(id, CancelKind.CLAIMED, outcomeUnknown = true, retryAllowed = false) }
        w.cancelTask(TASK_A); assertEquals(NativeTaskPhase.UNKNOWN, w.entry().phase)
        assertEquals(CancelKind.CLAIMED, w.entry().memo!!.cancel!!.receipt!!.kind)
        w.refreshTasks(); w.cancelTask(TASK_A); assertEquals(1, s.cancellations.size)
        assertEquals(TaskReadback.DISPATCHED, w.entry().memo!!.cancel!!.readback)
    }

    @Test fun revokedSessionClearsAllVisibleTasksAndLeavesOnlyOpaqueOldScopeIntent() = runTest {
        val s = TaskServer(); val j = MemoryTaskJournal(); val w = s.workspace(j); w.connect(s.gateway())
        s.plan = { id -> s.cancelNormally(id); throw AccessLost() }
        w.cancelTask(TASK_A)
        assertEquals(Notice.SIGN_IN_REQUIRED, w.state.value.notice); assertNull(w.state.value.account); assertTrue(w.state.value.nativeTasks.entries.isEmpty())
        assertNull(j.read(s.scopeA).single { it.id == TASK_A }.cancel!!.receipt)
        w.connect(s.gateway(false)); assertEquals(listOf(TASK_B), w.state.value.nativeTasks.entries.map { it.id })
        assertTrue(j.read(s.scopeB).none { it.id == TASK_A })
    }

    @Test fun lateCancellationReplyAfterAccountSwitchCannotRevealOldTaskOrMutateNewScope() = runTest {
        val s = TaskServer(); val j = MemoryTaskJournal(); val w = s.workspace(j); w.connect(s.gateway())
        val entered = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        s.plan = { id -> val r = s.cancelNormally(id); entered.complete(Unit); release.await(); r }
        val op = launch { w.cancelTask(TASK_A) }; entered.await()
        w.connect(s.gateway(false)); release.complete(Unit); op.join()
        assertEquals(listOf(TASK_B), w.state.value.nativeTasks.entries.map { it.id })
        assertNull(j.read(s.scopeA).single { it.id == TASK_A }.cancel!!.receipt)
        w.connect(s.gateway()); assertEquals(NativeTaskPhase.CANCELLED, w.entry().phase)
        assertEquals(listOf(TASK_A), s.cancellations)
    }

    @Test fun sameDisplayNameDifferentBindingDoesNotRestoreOpaqueTaskRecord() = runTest {
        val s = TaskServer(); val j = MemoryTaskJournal(); val w = s.workspace(j); w.connect(s.gateway())
        s.jobsA = emptyList()
        val newBinding = sha256("same-display-another-generation".encodeToByteArray())
        w.connect(s.gateway(scope = newBinding)); assertEquals("fixture-a", w.state.value.account!!.username)
        assertTrue(w.state.value.nativeTasks.entries.isEmpty()); assertTrue(j.read(newBinding).isEmpty())
        assertTrue(j.read(s.scopeA).any { it.id == TASK_A })
    }

    @Test fun offlineSnapshotRetainsKnownIdButNotFreshCancellationAndBacksOffThenRecovers() = runTest {
        val s = TaskServer(); val w = s.workspace(); w.connect(s.gateway()); assertEquals(5_000L, w.state.value.nativeTasks.pollDelayMillis)
        s.offline = true; w.refreshTasks(); assertEquals(TaskFreshness.UNAVAILABLE, w.entry().freshness); assertEquals(NativeTaskPhase.UNKNOWN, w.entry().phase)
        assertEquals(10_000L, w.state.value.nativeTasks.pollDelayMillis); w.refreshTasks(); assertEquals(20_000L, w.state.value.nativeTasks.pollDelayMillis)
        w.refreshTasks(); assertEquals(30_000L, w.state.value.nativeTasks.pollDelayMillis)
        w.cancelTask(TASK_A); assertTrue(s.cancellations.isEmpty())
        s.offline = false; w.refreshTasks(); assertEquals(TaskFreshness.CURRENT, w.entry().freshness); assertEquals(0, w.state.value.nativeTasks.failures)
    }

    @Test fun corruptOrUnwritableJournalStillReadsStatusButNeverSendsCancel() = runTest {
        val s = TaskServer(); val root = folder.newFolder(); val f = File(root, "${s.scopeA}.json"); f.writeText("corrupt")
        val w = s.workspace(FileTaskJournal(root)); w.connect(s.gateway())
        assertEquals(NativeTaskPhase.WAITING, w.entry().phase); assertFalse(w.state.value.nativeTasks.journalReady)
        w.cancelTask(TASK_A); assertTrue(s.cancellations.isEmpty()); assertEquals("corrupt", f.readText())
        val rejects = object : NativeTaskJournal { override fun read(scope: String) = emptyList<TaskMemo>(); override fun replace(scope: String, expected: List<TaskMemo>, next: List<TaskMemo>) = false }
        val noWrite = s.workspace(rejects); noWrite.connect(s.gateway()); noWrite.cancelTask(TASK_A); assertTrue(s.cancellations.isEmpty())
    }

    @Test fun absentCancellationCapabilityOrMissingTaskNeverMutates() = runTest {
        val s = TaskServer(); s.canCancel = false; val w = s.workspace(); w.connect(s.gateway()); w.cancelTask(TASK_A)
        assertTrue(s.cancellations.isEmpty()); s.canCancel = true; w.refreshTasks()
        s.plan = { CancelReceipt(it, CancelKind.NOT_FOUND) }; w.cancelTask(TASK_A)
        assertEquals(TaskFreshness.NOT_VISIBLE, w.entry().freshness); assertNull(w.entry().row)
        w.cancelTask(TASK_A); assertEquals(1, s.cancellations.size)
    }

    @Test fun wrongReceiptIdAndUnknownDoneNeverProveCancellationOrAFile() = runTest {
        val s = TaskServer(); val w = s.workspace(); w.connect(s.gateway()); s.plan = { CancelReceipt(TASK_B, CancelKind.CANCELLED) }
        w.cancelTask(TASK_A); assertEquals(NativeTaskPhase.UNKNOWN, w.entry().phase)
        assertEquals(CancelKind.UNCONFIRMED, w.entry().memo!!.cancel!!.receipt!!.kind)
        s.jobsA = listOf(job(state = "DONE", unknown = true, tool = "files_read")); w.refreshTasks()
        assertEquals(NativeTaskPhase.UNKNOWN, w.entry().phase); assertFalse(w.entry().mayReadFile); assertFalse(w.state.value.nativeTasks.mayCancel(w.entry()))
    }
}
