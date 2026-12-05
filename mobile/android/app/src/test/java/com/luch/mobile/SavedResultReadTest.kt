package com.luch.mobile

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

class SavedResultReadTest {
    private suspend fun select(w: Workspace) {
        w.loadConversations(); w.selectDevice(w.state.value.devices.single()); w.selectConversation(w.state.value.conversations.single())
    }

    @Test fun exactExistingChatResultOpensBeyondRecentListAndNeverResendsOrChangesDraft() = runTest {
        val fixture = FixtureHome(); val w = Workspace(MemoryJournal())
        val base = fixture.gateway("fixture-a")
        val proof = noticeProof().copy(username = "fixture-a")
        val binding = NoticeBinding.verified(proof)!!
        val p = RecordedNotificationPlatform(); val n = TaskNoticeCoordinator(NoticeBook(MemoryNoticeJournal()), p)
        n.activate(binding, HomeLocale.RU)
        w.onTaskObservation = { _, scope, observations ->
            assertEquals(binding.scope, scope); n.observe(binding, observations, HomeLocale.RU)
        }
        w.connect(PrincipalGateway(base, proof)); select(w)
        w.editDraft("M5 one synthetic message"); w.send()
        val runId = w.state.value.history.single().id
        w.readResult(runId); w.readResult(runId)
        val reservation = p.attempts.single().first
        assertEquals(ResultKind.CHAT, reservation.observation.kind)
        assertEquals(runId, reservation.observation.id)
        w.refresh(); assertEquals(1, p.attempts.size)
        val bounded = object : MobileGateway by fixture.gateway("fixture-a") {
            override suspend fun history(): List<ChatRun> = emptyList() // no longer in recent twenty
        }
        w.connect(PrincipalGateway(bounded, proof)); assertTrue(w.state.value.history.isEmpty())
        w.editDraft("leave this unsent")
        assertTrue(w.openSavedResult(binding.scope, n.resolve(binding, reservation.token)!!))
        val view = w.state.value.openedResult!!
        assertEquals(ResultViewPhase.CHAT, view.phase); assertEquals(runId, view.chat!!.id)
        assertEquals("Fixture result for: M5 one synthetic message", view.chat.reply)
        assertEquals("leave this unsent", w.state.value.draft); assertEquals(1, fixture.sends)
        assertEquals(1, fixture.savedResultReads); assertEquals(1, p.attempts.size)
        w.closeSavedResult(); assertNull(w.state.value.openedResult)
    }

    @Test fun directOwnedFileWorksEvenAfterRecentListDropsItAndUsesSameExactBytes() = runTest {
        val fixture = FixtureHome(); val base = fixture.gateway("fixture-a")
        val w = Workspace(MemoryJournal()); w.connect(base)
        val job = w.state.value.jobs.single()
        val target = nativeObservation(job.id, ObservedPhase.COMPLETED, file = true)
        val hidden = object : MobileGateway by fixture.gateway("fixture-a") {
            override suspend fun jobs() = JobsPage(emptyList(), true, sources = mapOf("companion" to JobSource(true, true)))
        }
        w.connect(hidden)
        assertTrue(w.state.value.jobs.isEmpty())
        assertTrue(w.openSavedResult(w.state.value.account!!.journalScope, target))
        assertEquals(ResultViewPhase.FILE, w.state.value.openedResult!!.phase)
        assertEquals(job.id, w.state.value.artifact!!.jobId)
        assertArrayEquals("Synthetic artifact for fixture-a\n".encodeToByteArray(), w.state.value.artifact!!.bytes())
        assertEquals(1, fixture.artifactReads); assertEquals(0, fixture.sends)
        w.closeSavedResult(); assertNull(w.state.value.artifact)
    }

    @Test fun missingResultAndOfflineAreUnavailableAndExplicitReadbackDoesNotResubmit() = runTest {
        val fixture = FixtureHome(); val base = fixture.gateway("fixture-a"); val w = Workspace(MemoryJournal())
        var online = false
        val gateway = object : MobileGateway by base {
            override suspend fun artifact(jobId: String): Artifact {
                if (!online) throw IOException("offline synthetic connection")
                return base.artifact(jobId)
            }
        }
        w.connect(gateway); val scope = w.state.value.account!!.journalScope
        val target = nativeObservation(w.state.value.jobs.single().id, ObservedPhase.COMPLETED, file = true)
        w.openSavedResult(scope, target)
        assertEquals(ResultViewPhase.UNAVAILABLE, w.state.value.openedResult!!.phase); assertNull(w.state.value.artifact)
        online = true; w.openSavedResult(scope, target)
        assertEquals(ResultViewPhase.FILE, w.state.value.openedResult!!.phase)
        w.openSavedResult(scope, nativeObservation(TASK_B, ObservedPhase.COMPLETED, file = true))
        assertEquals(ResultViewPhase.UNAVAILABLE, w.state.value.openedResult!!.phase); assertNull(w.state.value.artifact)
        assertEquals(1, fixture.artifactReads); assertEquals(0, fixture.sends)
    }

    @Test fun accountScopeMismatchCannotMakeReadAndDelayedOldResultCannotAppearAfterSwitch() = runTest {
        val fixture = FixtureHome(); val base = fixture.gateway("fixture-a")
        val arrived = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        val gateway = object : MobileGateway by base {
            override suspend fun artifact(jobId: String): Artifact {
                val file = base.artifact(jobId); arrived.complete(Unit); release.await(); return file
            }
        }
        val w = Workspace(MemoryJournal()); w.connect(gateway)
        val scope = w.state.value.account!!.journalScope
        val target = nativeObservation(w.state.value.jobs.single().id, ObservedPhase.COMPLETED, file = true)
        assertFalse(w.openSavedResult("a".repeat(64), target)); assertEquals(0, fixture.artifactReads)
        val read = launch { w.openSavedResult(scope, target) }
        arrived.await()
        w.connect(fixture.gateway("fixture-b"))
        release.complete(Unit); read.join()
        assertEquals("fixture-b", w.state.value.account!!.username); assertNull(w.state.value.openedResult); assertNull(w.state.value.artifact)
        assertFalse(w.openSavedResult(scope, target)); assertEquals(1, fixture.artifactReads); assertEquals(0, fixture.sends)
    }

    @Test fun revocationFencesDirectReadAndClosingInFlightDoesNotReopenDetail() = runTest {
        val fixture = FixtureHome(); val w = Workspace(MemoryJournal())
        val base = fixture.gateway("fixture-a"); val arrived = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        var revoked = false
        val gateway = object : MobileGateway by base {
            override suspend fun artifact(jobId: String): Artifact {
                if (revoked) throw AccessLost()
                val file = base.artifact(jobId); arrived.complete(Unit); release.await(); return file
            }
        }
        w.connect(gateway); val scope = w.state.value.account!!.journalScope
        val target = nativeObservation(w.state.value.jobs.single().id, ObservedPhase.COMPLETED, file = true)
        val read = launch { w.openSavedResult(scope, target) }
        arrived.await(); w.closeSavedResult(); release.complete(Unit); read.join()
        assertNull(w.state.value.openedResult); assertNull(w.state.value.artifact)
        revoked = true; w.openSavedResult(scope, target)
        assertNull(w.state.value.account); assertNull(w.state.value.openedResult); assertNull(w.state.value.artifact)
        assertEquals(Notice.SIGN_IN_REQUIRED, w.state.value.notice)
    }

    @Test fun sessionRevokedAfterFileBodyBeforePresentationClearsBytesAndResult() = runTest {
        val fixture = FixtureHome(); val w = Workspace(MemoryJournal()); val base = fixture.gateway("fixture-a")
        var revoked = false
        val gateway = object : MobileGateway by base {
            override suspend fun account(): AccountView {
                if (revoked) throw AccessLost()
                return base.account()
            }
            override suspend fun artifact(jobId: String): Artifact =
                base.artifact(jobId).also { revoked = true }
        }
        w.connect(gateway); val scope = w.state.value.account!!.journalScope
        val target = nativeObservation(w.state.value.jobs.single().id, ObservedPhase.COMPLETED, file = true)
        w.openSavedResult(scope, target)
        assertNull(w.state.value.account); assertNull(w.state.value.artifact); assertNull(w.state.value.openedResult)
        assertEquals(Notice.SIGN_IN_REQUIRED, w.state.value.notice)
        assertEquals(1, fixture.artifactReads); assertEquals(0, fixture.sends)
    }

    @Test fun unavailablePostBodySessionReadWithholdsBytesUntilExplicitSameIdReadback() = runTest {
        val fixture = FixtureHome(); val w = Workspace(MemoryJournal()); val base = fixture.gateway("fixture-a")
        var networkFailure = false; var failAfterBody = true
        val gateway = object : MobileGateway by base {
            override suspend fun account(): AccountView {
                if (networkFailure) throw IOException("session read unavailable")
                return base.account()
            }
            override suspend fun artifact(jobId: String): Artifact =
                base.artifact(jobId).also { networkFailure = failAfterBody }
        }
        w.connect(gateway); val scope = w.state.value.account!!.journalScope
        val target = nativeObservation(w.state.value.jobs.single().id, ObservedPhase.COMPLETED, file = true)
        w.openSavedResult(scope, target)
        assertEquals(ResultViewPhase.UNAVAILABLE, w.state.value.openedResult!!.phase); assertNull(w.state.value.artifact)
        failAfterBody = false; networkFailure = false
        w.openSavedResult(scope, target)
        assertEquals(ResultViewPhase.FILE, w.state.value.openedResult!!.phase)
        assertEquals(target.id, w.state.value.artifact!!.jobId)
        assertEquals(2, fixture.artifactReads); assertEquals(0, fixture.sends)
    }

    @Test fun cancellationOpensOnlyFreshSavedStatusAndUnknownOrMissingDoesNotBecomeAResult() = runTest {
        val fixture = FixtureHome(FixtureNativeTasks()); val base = fixture.gateway("fixture-a")
        var omit = false; var companionUnavailable = false; var cancelCalls = 0
        val gateway = object : MobileGateway by base {
            override suspend fun jobs(): JobsPage = base.jobs().let {
                when {
                    omit -> it.copy(jobs = emptyList(), partial = true)
                    companionUnavailable -> it.copy(sources = mapOf("companion" to JobSource(false, true)))
                    else -> it
                }
            }
            override suspend fun cancelWaitingJob(jobId: String): CancelReceipt { cancelCalls++; return base.cancelWaitingJob(jobId) }
        }
        val w = Workspace(MemoryJournal()); w.connect(gateway)
        val scope = w.state.value.account!!.journalScope
        w.cancelTask(TASK_A)
        val cancelled = nativeObservation(TASK_A, ObservedPhase.CANCELLED)
        w.openSavedResult(scope, cancelled)
        assertEquals(ResultViewPhase.STATUS, w.state.value.openedResult!!.phase)
        assertEquals(NativeTaskPhase.CANCELLED, w.state.value.openedResult!!.status)
        assertNull(w.state.value.artifact)
        companionUnavailable = true; w.openSavedResult(scope, cancelled)
        assertEquals(ResultViewPhase.UNAVAILABLE, w.state.value.openedResult!!.phase)
        companionUnavailable = false
        omit = true; w.openSavedResult(scope, cancelled)
        assertEquals(ResultViewPhase.UNAVAILABLE, w.state.value.openedResult!!.phase)
        assertEquals(1, cancelCalls); assertEquals(0, fixture.sends); assertEquals(0, fixture.artifactReads)
    }

    @Test fun cachedHistoryOfflineAndUnavailableCompanionCannotGenerateNewObservation() = runTest {
        val fixture = FixtureHome(FixtureNativeTasks()); val base = fixture.gateway("fixture-a")
        val w = Workspace(MemoryJournal())
        var offline = false
        var unavailableCompanion = false
        val observations = mutableListOf<TaskObservation>()
        w.onTaskObservation = { _, _, values -> observations += values }
        val gateway = object : MobileGateway by base {
            override suspend fun history(): List<ChatRun> {
                if (offline) throw IOException("offline")
                return base.history()
            }
            override suspend fun jobs(): JobsPage {
                if (offline) throw IOException("offline")
                return base.jobs().let { if (unavailableCompanion) it.copy(sources = mapOf("companion" to JobSource(false, true))) else it }
            }
        }
        w.connect(gateway); assertTrue(observations.any { it.id == TASK_ACTIVE && !it.terminal })
        select(w); w.editDraft("one message"); w.send()
        assertTrue(observations.any { it.kind == ResultKind.CHAT && !it.terminal })
        observations.clear(); offline = true; w.refresh()
        assertTrue(observations.isEmpty()); assertEquals(1, w.state.value.history.size)
        offline = false; unavailableCompanion = true
        w.refreshTasks(); assertTrue(observations.isEmpty())
    }
}
