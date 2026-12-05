package com.luch.mobile

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.io.IOException

internal fun noticeProof(owner: String = "a", session: String = "session-$owner", generation: Long? = 1) =
    SessionProof(HomePrincipal(LUCH_ISSUER, "synthetic-subject-$owner", "synthetic-user-$owner"), "Synthetic $owner",
        session, generation, 4_000_000_000L)
internal val noticeA = NoticeBinding.verified(noticeProof())!!
internal val noticeB = NoticeBinding.verified(noticeProof("b"))!!
internal fun nativeObservation(id: String = TASK_ACTIVE, phase: ObservedPhase = ObservedPhase.UNRESOLVED,
                               file: Boolean = false) = TaskObservation(ResultKind.NATIVE, id, phase, file = file)
internal fun chatObservation(phase: ObservedPhase = ObservedPhase.UNRESOLVED, carrier: String = TASK_A,
                             receipt: String = "d".repeat(64)) =
    TaskObservation(ResultKind.CHAT, "c".repeat(32), phase, carrier, receipt.takeIf { phase == ObservedPhase.COMPLETED })

internal class RecordedNotificationPlatform : TaskNoticePlatform {
    var allowed = true
    var loseReceipt = false
    val attempts = mutableListOf<Pair<NoticeReservation, HomeLocale>>()
    val visible = linkedSetOf<String>()
    override fun permitted(locale: HomeLocale) = allowed
    override fun post(reservation: NoticeReservation, locale: HomeLocale): Boolean {
        attempts += reservation to locale
        visible += reservation.token
        if (loseReceipt) throw IOException("synthetic OS receipt lost")
        return true
    }
    override fun cancelExcept(tokens: Set<String>) { visible.retainAll(tokens) }
    override fun dismiss(token: String) { visible.remove(token) }
}

class TaskNotificationRecoveryTest {
    @get:Rule val folder = TemporaryFolder()
    private val pending = nativeObservation()
    private val completed = nativeObservation(phase = ObservedPhase.COMPLETED, file = true)
    private val locale = HomeLocale.RU

    @Test fun oldTerminalHistoryIsBaselineAndCannotBeRearmedByStalePending() {
        val journal = MemoryNoticeJournal(); val platform = RecordedNotificationPlatform()
        val n = TaskNoticeCoordinator(NoticeBook(journal), platform)
        n.activate(noticeA, locale)
        n.observe(noticeA, listOf(completed, chatObservation(ObservedPhase.COMPLETED)), locale)
        n.observe(noticeA, listOf(pending, chatObservation()), locale)
        n.observe(noticeA, listOf(completed, chatObservation(ObservedPhase.COMPLETED)), locale)
        assertTrue(platform.attempts.isEmpty()); assertEquals(2, journal.read().records.size)
    }

    @Test fun physicalJournalRestartPreservesEarlierActiveIdentityAndPostsExactlyOnceOnObservedFinal() {
        val file = File(folder.newFolder(), "observations.json")
        val platform = RecordedNotificationPlatform()
        fun coordinator() = TaskNoticeCoordinator(NoticeBook(FileNoticeJournal(file)), platform)
        coordinator().apply { activate(noticeA, locale); observe(noticeA, listOf(pending), locale) }
        assertTrue(platform.attempts.isEmpty())
        val next = coordinator()
        next.activate(noticeA, locale); next.observe(noticeA, listOf(completed), locale)
        val (reservation, lang) = platform.attempts.single()
        assertEquals(locale, lang); assertEquals(completed, reservation.observation)
        val fresh = coordinator(); fresh.activate(noticeA, locale)
        assertEquals(completed, fresh.resolve(noticeA, reservation.token))
        repeat(3) { fresh.observe(noticeA, listOf(completed), locale) }
        assertEquals(1, platform.attempts.size)
        assertEquals(setOf(reservation.token), platform.visible)
        fresh.dismiss(reservation.token); assertTrue(platform.visible.isEmpty())
        // A later click is an idempotent read of the same target, never a new alert.
        assertEquals(completed, fresh.resolve(noticeA, reservation.token))
        val disk = file.readText()
        assertFalse(disk.contains("Synthetic a") || disk.contains("session-a") || disk.contains("synthetic-subject-a"))
        assertFalse(disk.contains("reply") || disk.contains("filename"))
    }

    @Test fun permissionDenialTracksWithoutAlertsNoBackfillAndFutureTransitionWorks() {
        val j = MemoryNoticeJournal(); val p = RecordedNotificationPlatform().apply { allowed = false }
        val n = TaskNoticeCoordinator(NoticeBook(j), p)
        assertFalse(n.activate(noticeA, locale).permitted)
        n.observe(noticeA, listOf(pending), locale); n.observe(noticeA, listOf(completed), locale)
        assertTrue(p.attempts.isEmpty()); assertEquals(ObservedPhase.COMPLETED, j.read().records.single().observation.phase)
        p.allowed = true; n.activate(noticeA, locale); n.observe(noticeA, listOf(completed), locale)
        assertTrue(p.attempts.isEmpty())
        n.observe(noticeA, listOf(chatObservation()), HomeLocale.EN)
        n.observe(noticeA, listOf(chatObservation(ObservedPhase.COMPLETED)), HomeLocale.EN)
        val reservation = p.attempts.single().first
        assertEquals(HomeLocale.EN, p.attempts.single().second)
        p.allowed = false; n.activate(noticeA, locale)
        assertTrue(p.visible.isEmpty()); assertNull(n.resolve(noticeA, reservation.token))
        p.allowed = true; n.activate(noticeA, locale); n.observe(noticeA, listOf(chatObservation(ObservedPhase.COMPLETED)), locale)
        assertEquals(1, p.attempts.size)
    }

    @Test fun durableReservationBeforePostingMeansProcessDeathOrLostOsReceiptDoesNotDuplicate() {
        val file = File(folder.newFolder(), "observations.json")
        val j = FileNoticeJournal(file); val book = NoticeBook(j)
        book.activate(noticeA, true); book.accept(noticeA, listOf(pending), true)
        val reserved = book.accept(noticeA, listOf(completed), true)!!.reservations.single()
        // Process disappears here, before an OS receipt.
        val p = RecordedNotificationPlatform()
        val after = TaskNoticeCoordinator(NoticeBook(FileNoticeJournal(file)), p)
        after.activate(noticeA, locale); after.observe(noticeA, listOf(completed), locale)
        assertTrue(p.attempts.isEmpty()); assertEquals(completed, after.resolve(noticeA, reserved.token))
        after.observe(noticeA, listOf(chatObservation()), locale)
        p.loseReceipt = true; after.observe(noticeA, listOf(chatObservation(ObservedPhase.COMPLETED)), locale)
        assertEquals(1, p.attempts.size); assertTrue(p.visible.isEmpty())
        val failed = p.attempts.single().first
        after.observe(noticeA, listOf(chatObservation(ObservedPhase.COMPLETED)), locale)
        assertEquals(1, p.attempts.size); assertNull(after.resolve(noticeA, failed.token))
    }

    @Test fun accountSwitchAndNewSessionInvalidateOldTokenAndLateObservationCannotRebind() {
        val j = MemoryNoticeJournal(); val p = RecordedNotificationPlatform(); val n = TaskNoticeCoordinator(NoticeBook(j), p)
        n.activate(noticeA, locale); n.observe(noticeA, listOf(pending), locale); n.observe(noticeA, listOf(completed), locale)
        val tokenA = p.attempts.single().first.token
        n.activate(noticeB, locale)
        assertTrue(p.visible.isEmpty()); assertNull(n.resolve(noticeB, tokenA)); assertNull(n.resolve(noticeA, tokenA))
        assertFalse(n.observe(noticeA, listOf(chatObservation(), chatObservation(ObservedPhase.COMPLETED)), locale).journalReady)
        assertEquals(noticeB, j.read().active)
        // Same opaque ID in another account is a distinct subject-scoped observation.
        n.observe(noticeB, listOf(pending), locale); n.observe(noticeB, listOf(completed), locale)
        assertEquals(2, p.attempts.size)
        val b = p.attempts.last().first.token
        val newA = NoticeBinding.verified(noticeProof(session = "new-session-a"))!!
        n.activate(newA, locale)
        assertNull(n.resolve(newA, tokenA)); assertNull(n.resolve(newA, b)); assertTrue(p.visible.isEmpty())
        n.observe(newA, listOf(completed), locale); assertEquals(2, p.attempts.size)
        n.activate(null, locale); assertNull(j.read().active)
        assertNull(NoticeBinding.verified(noticeProof(generation = null)))
    }

    @Test fun activeObservationFromRevokedSessionCannotTriggerFirstFinalInReplacementSession() {
        val j = MemoryNoticeJournal(); val p = RecordedNotificationPlatform(); val n = TaskNoticeCoordinator(NoticeBook(j), p)
        n.activate(noticeA, locale); n.observe(noticeA, listOf(pending), locale)
        n.activate(null, locale)
        val replacement = NoticeBinding.verified(noticeProof(session = "replacement"))!!
        n.activate(replacement, locale); n.observe(replacement, listOf(completed), locale)
        assertTrue(p.attempts.isEmpty())
    }

    @Test fun chatHomeCarrierAndReceiptArePersistedAndConflictingFinalInvalidatesLinkWithoutRealert() {
        val j = MemoryNoticeJournal(); val p = RecordedNotificationPlatform(); val n = TaskNoticeCoordinator(NoticeBook(j), p)
        val target = chatObservation(ObservedPhase.COMPLETED)
        n.activate(noticeA, locale); n.observe(noticeA, listOf(chatObservation()), locale); n.observe(noticeA, listOf(target), locale)
        val token = p.attempts.single().first.token
        assertEquals(target, n.resolve(noticeA, token))
        n.observe(noticeA, listOf(chatObservation(ObservedPhase.COMPLETED, receipt = "e".repeat(64))), locale)
        assertTrue(j.read().records.single().conflict); assertNull(n.resolve(noticeA, token)); assertTrue(p.visible.isEmpty())
        n.observe(noticeA, listOf(target), locale)
        assertEquals(1, p.attempts.size)
    }

    @Test fun conflictingCarrierBeforeFinalCannotBeConvertedIntoNotificationForDifferentJob() {
        val p = RecordedNotificationPlatform(); val j = MemoryNoticeJournal(); val n = TaskNoticeCoordinator(NoticeBook(j), p)
        n.activate(noticeA, locale); n.observe(noticeA, listOf(chatObservation()), locale)
        n.observe(noticeA, listOf(chatObservation(ObservedPhase.COMPLETED, carrier = TASK_B)), locale)
        n.observe(noticeA, listOf(chatObservation(ObservedPhase.COMPLETED)), locale)
        assertTrue(p.attempts.isEmpty()); assertTrue(j.read().records.single().conflict)
    }

    @Test fun sameCoreCarrierInChatAndNativeListsNotifiesOnceWithVerifiedChatReply() {
        val p = RecordedNotificationPlatform(); val j = MemoryNoticeJournal(); val n = TaskNoticeCoordinator(NoticeBook(j), p)
        val chatPending = chatObservation(); val chatFinal = chatObservation(ObservedPhase.COMPLETED)
        val nativePending = nativeObservation(TASK_A); val nativeFinal = nativeObservation(TASK_A, ObservedPhase.COMPLETED)
        n.activate(noticeA, locale); n.observe(noticeA, listOf(nativePending, chatPending), locale)
        n.observe(noticeA, listOf(nativeFinal), locale)
        assertTrue(p.attempts.isEmpty()) // companion summary is not the chat result receipt
        n.observe(noticeA, listOf(chatFinal, nativeFinal), locale)
        val alert = p.attempts.single().first
        assertEquals(chatFinal, n.resolve(noticeA, alert.token))
        n.observe(noticeA, listOf(nativeFinal, chatFinal), locale); assertEquals(1, p.attempts.size)
    }

    @Test fun priorNativeAlertForLaterDiscoveredExactChatCarrierKeepsSameTapTokenWithoutSecondAlert() {
        val p = RecordedNotificationPlatform(); val j = MemoryNoticeJournal(); val n = TaskNoticeCoordinator(NoticeBook(j), p)
        val nativeFinal = nativeObservation(TASK_A, ObservedPhase.COMPLETED)
        n.activate(noticeA, locale); n.observe(noticeA, listOf(nativeObservation(TASK_A), nativeFinal), locale)
        val token = p.attempts.single().first.token
        assertEquals(nativeFinal, n.resolve(noticeA, token))
        val final = chatObservation(ObservedPhase.COMPLETED)
        n.observe(noticeA, listOf(chatObservation(), final), locale)
        assertEquals(final, n.resolve(noticeA, token))
        assertEquals(1, p.attempts.size); assertEquals(setOf(token), p.visible)
        n.activate(null, locale); assertNull(n.resolve(noticeA, token))
    }

    @Test fun onlyCurrentKnownTerminalOrExactCancellationReceiptProducesObservation() {
        val row = CoreJob(TASK_ACTIVE, "files_read", "synthetic", "DONE", null, false)
        fun entry(r: CoreJob = row, freshness: TaskFreshness = TaskFreshness.CURRENT) =
            TaskEntry(r.id, r, r.taskPhase(), freshness, null)
        assertEquals(completed, entry().taskObservation())
        assertNull(entry(row.copy(outcomeUnknown = true)).taskObservation())
        assertNull(entry(row.copy(error = "JOB_FAILED")).taskObservation())
        for (f in listOf(TaskFreshness.CONFLICT, TaskFreshness.NOT_VISIBLE, TaskFreshness.UNAVAILABLE, TaskFreshness.RECEIPT))
            assertNull(entry(freshness = f).taskObservation())
        val memo = TaskMemo(TASK_ACTIVE, NativeTaskPhase.CANCELLED, true,
            CancelMark("7".repeat(32), CancelReceipt(TASK_ACTIVE, CancelKind.CANCELLED, "CANCELLED_BY_USER")))
        val cancelled = TaskEntry(TASK_ACTIVE, row.copy(state = "PENDING"), NativeTaskPhase.CANCELLED, TaskFreshness.RECEIPT, memo)
        val cancel = nativeObservation(phase = ObservedPhase.CANCELLED)
        assertEquals(cancel, cancelled.taskObservation())
        assertNull(cancelled.copy(phase = NativeTaskPhase.FINISHED).taskObservation())
        assertNull(cancelled.copy(memo = memo.copy(cancel = CancelMark("8".repeat(32), CancelReceipt(TASK_ACTIVE, CancelKind.ALREADY_DONE)))).taskObservation())
        val p = RecordedNotificationPlatform(); val n = TaskNoticeCoordinator(NoticeBook(MemoryNoticeJournal()), p)
        n.activate(noticeA, locale); n.observe(noticeA, listOf(pending, cancel, cancel), locale)
        assertEquals(cancel, p.attempts.single().first.observation)
    }

    @Test fun corruptJournalAndWriteFailureNeverEmitOsNotificationOrLeakOldLink() {
        val file = File(folder.newFolder(), "observations.json")
        file.writeText("not valid metadata")
        val p = RecordedNotificationPlatform(); val n = TaskNoticeCoordinator(NoticeBook(FileNoticeJournal(file)), p)
        assertFalse(n.activate(noticeA, locale).journalReady)
        assertFalse(n.observe(noticeA, listOf(pending, completed), locale).journalReady)
        assertNull(n.resolve(noticeA, "6".repeat(32))); assertTrue(p.attempts.isEmpty())
        val good = MemoryNoticeJournal()
        val fail = object : NoticeJournal by good {
            override fun replace(expected: NoticeDisk, next: NoticeDisk) = false
        }
        val noWrite = TaskNoticeCoordinator(NoticeBook(fail), p)
        assertFalse(noWrite.activate(noticeA, locale).journalReady); assertTrue(p.attempts.isEmpty())
    }

    @Test fun casAndRepeatedFinalAcrossTwoRecreatedControllersHaveOnlyOneReservation() {
        val file = File(folder.newFolder(), "observations.json")
        val first = NoticeBook(FileNoticeJournal(file))
        val other = NoticeBook(FileNoticeJournal(file))
        first.activate(noticeA, true); first.accept(noticeA, listOf(pending), true)
        assertEquals(1, first.accept(noticeA, listOf(completed), true)!!.reservations.size)
        assertTrue(other.accept(noticeA, listOf(completed), true)!!.reservations.isEmpty())
        assertNull(other.resolve(noticeA, "wrong"))
    }
}
