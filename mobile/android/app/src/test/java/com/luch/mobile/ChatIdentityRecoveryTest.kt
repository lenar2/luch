package com.luch.mobile

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

/** Recovery consumes only owned exact reads, never a new message or execution. */
class ChatIdentityRecoveryTest {
    private val pendingId = "1".repeat(32)
    private val uncertainId = "2".repeat(32)
    private val carrier = "a168b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
    private val differentCarrier = "b268b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
    private val route = Conversation("device-fixture-a", "chatgpt", "conversation-fixture-a")
    private fun row(id: String, phase: ChatPhase, job: String? = null) =
        ChatRun(id, route, "Original synthetic request", phase, 1, job,
            if (phase == ChatPhase.DONE) "Exact saved answer" else null,
            if (phase == ChatPhase.DONE) sha256("Exact saved answer".encodeToByteArray()) else null)

    @Test fun noCarrierIsNotAdmissionAndExplicitNewDraftOnlyAbandonsUncertainMarker() = runTest {
        val home = FixtureHome()
        val base = home.gateway("fixture-a")
        val scope = base.account().journalScope
        val journal = MemoryJournal()
        assertTrue(journal.add(scope, uncertainId))
        var saved = row(uncertainId, ChatPhase.ADMITTING)
        val reads = mutableListOf<String>()
        val wire = object : MobileGateway by base {
            override suspend fun history() = listOf(row(pendingId, ChatPhase.PENDING, carrier), saved)
            override suspend fun recoverChat(id: String): ChatRun { reads += id; return saved }
        }
        val w = Workspace(journal)
        w.connect(wire)
        assertEquals(setOf(uncertainId), w.state.value.unresolved)
        // Even an admitted task learned from History, not a local send, keeps its exact carrier.
        assertEquals(mapOf(pendingId to carrier), journal.admitted(scope))
        saved = row(uncertainId, ChatPhase.UNKNOWN)
        w.readResult(uncertainId)
        assertEquals(setOf(uncertainId), w.state.value.unresolved)
        assertEquals(ChatPhase.UNKNOWN, w.state.value.history.single { it.id == uncertainId }.phase)
        assertEquals(listOf(uncertainId), reads)
        w.startNewDraft()
        assertTrue(w.state.value.unresolved.isEmpty())
        assertEquals(setOf(pendingId), journal.ids(scope))
        assertEquals(0, home.sends)
    }

    @Test fun exactReadCanProveAdmissionThenTerminalButNeverSubstituteCarrier() = runTest {
        val home = FixtureHome()
        val base = home.gateway("fixture-a")
        val scope = base.account().journalScope
        val journal = MemoryJournal()
        assertTrue(journal.add(scope, pendingId))
        var visible = emptyList<ChatRun>()
        var saved = row(pendingId, ChatPhase.PENDING, carrier)
        val wire = object : MobileGateway by base {
            override suspend fun history() = visible
            override suspend fun recoverChat(id: String): ChatRun { assertEquals(pendingId,id); return saved }
            override suspend fun result(previous: ChatRun) = saved
        }
        val w = Workspace(journal)
        w.connect(wire)
        assertEquals(mapOf(pendingId to carrier), journal.admitted(scope))
        assertTrue(w.state.value.unresolved.isEmpty())
        assertEquals(carrier,w.state.value.history.single().carrierId)
        // Both the recent snapshot and exact read disagree with the durable original.
        saved = row(pendingId, ChatPhase.DONE, differentCarrier)
        visible = listOf(saved)
        w.refresh()
        assertTrue(w.state.value.history.isEmpty())
        assertEquals(setOf(pendingId),w.state.value.chatRecoveryIds)
        assertEquals(mapOf(pendingId to carrier),journal.admitted(scope))
        w.readResult(pendingId)
        assertTrue(w.state.value.history.isEmpty())
        assertEquals(setOf(pendingId),w.state.value.chatRecoveryIds)
        saved = row(pendingId, ChatPhase.DONE, carrier)
        w.readResult(pendingId)
        assertEquals(carrier,w.state.value.history.single().carrierId)
        assertTrue(w.state.value.history.single().isProven)
        assertTrue(journal.ids(scope).isEmpty())
        assertTrue(w.state.value.chatRecoveryIds.isEmpty())
        assertEquals(0,home.sends)
    }

    @Test fun unavailableReadKeepsAdmittedAndUnconfirmedIdsSeparateAcrossColdStart() = runTest {
        val home = FixtureHome()
        val base = home.gateway("fixture-a")
        val scope = base.account().journalScope
        val journal = MemoryJournal()
        journal.admit(scope,pendingId,carrier)
        journal.add(scope,uncertainId)
        val requests = mutableListOf<String>()
        var historyOffline = false
        val wire = object : MobileGateway by base {
            override suspend fun history(): List<ChatRun> =
                if (historyOffline) throw IOException("history offline") else emptyList()
            override suspend fun recoverChat(id: String): ChatRun {
                requests += id
                throw if (id == pendingId) IOException("lost body") else HttpFailure(404)
            }
        }
        val w = Workspace(journal)
        w.connect(wire)
        assertEquals(setOf(pendingId,uncertainId), w.state.value.chatRecoveryIds)
        assertEquals(setOf(uncertainId), w.state.value.unresolved)
        assertEquals(setOf(pendingId,uncertainId), journal.ids(scope))
        assertEquals(setOf(pendingId,uncertainId),requests.toSet())
        val cold = Workspace(journal)
        cold.connect(wire)
        assertEquals(setOf(pendingId,uncertainId),cold.state.value.chatRecoveryIds)
        assertEquals(setOf(uncertainId),cold.state.value.unresolved)
        assertFalse(cold.state.value.canSend)
        val priorReads = requests.size
        historyOffline = true
        cold.refresh()
        assertEquals(priorReads,requests.size)
        assertEquals(setOf(pendingId,uncertainId),cold.state.value.chatRecoveryIds)
        assertEquals(setOf(uncertainId),cold.state.value.unresolved)
        assertEquals(0,home.sends)
    }

    @Test fun lateExactRecoveryCannotCommitIntoReplacementAccount() = runTest {
        val home = FixtureHome()
        val baseA = home.gateway("fixture-a")
        val baseB = home.gateway("fixture-b")
        val scopeA = baseA.account().journalScope
        val scopeB = baseB.account().journalScope
        val journal = MemoryJournal()
        journal.add(scopeA,pendingId)
        val arrived = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        val wire = object : MobileGateway by baseA {
            override suspend fun history() = emptyList<ChatRun>()
            override suspend fun recoverChat(id: String): ChatRun {
                assertEquals(pendingId,id); arrived.complete(Unit); release.await()
                return row(id,ChatPhase.PENDING,carrier)
            }
        }
        val w = Workspace(journal)
        val old = launch { w.connect(wire) }
        arrived.await()
        w.connect(baseB)
        release.complete(Unit); old.join()
        assertEquals(scopeB,w.state.value.account!!.journalScope)
        assertTrue(w.state.value.history.isEmpty())
        assertTrue(w.state.value.chatRecoveryIds.isEmpty())
        assertTrue(w.state.value.unresolved.isEmpty())
        assertFalse(w.state.value.busy)
        assertEquals(setOf(pendingId),journal.ids(scopeA))
        assertTrue(journal.admitted(scopeA).isEmpty())
        assertTrue(journal.ids(scopeB).isEmpty())
        assertEquals(0,home.sends)
    }

    @Test fun missingReadersShareTheExistingSingleCallTimeBudgetWithoutEviction() = runTest {
        val home = FixtureHome()
        val base = home.gateway("fixture-a")
        val scope = base.account().journalScope
        val journal = MemoryJournal()
        journal.admit(scope,pendingId,carrier)
        journal.add(scope,uncertainId)
        var reads = 0
        val wire = object : MobileGateway by base {
            override suspend fun history() = emptyList<ChatRun>()
            override suspend fun recoverChat(id: String): ChatRun {
                reads++
                delay(HOME_CALL_TIMEOUT_MILLIS * 2)
                return row(id,ChatPhase.PENDING,carrier)
            }
        }
        val w = Workspace(journal)
        w.connect(wire)
        assertEquals(1,reads)
        assertEquals(setOf(pendingId,uncertainId),w.state.value.chatRecoveryIds)
        assertEquals(setOf(uncertainId),w.state.value.unresolved)
        assertFalse(w.state.value.busy)
        assertEquals(setOf(pendingId,uncertainId),journal.ids(scope))
        assertEquals(0,home.sends)
    }
}
