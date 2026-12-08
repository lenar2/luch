package com.luch.mobile

import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

internal class RecoveredChatReferenceTest {
    private val route = Conversation("device-fixture-a", "chatgpt", "conversation-fixture-a")
    private val carrier = "a168b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
    private fun id(number: Int) = number.toString(16).padStart(32, '0')
    private fun terminal(number: Int) = ChatRun(id(number), route, "Owned request $number", ChatPhase.DONE,
        number.toLong(), carrier, "Owned answer $number", sha256("Receipt $number".encodeToByteArray()))

    @Test fun boundedReferencesNeverDisplacePendingOrOtherOwnerAndContainNoBody() {
        val journal = MemoryJournal()
        val scope = "a".repeat(64)
        val otherScope = "b".repeat(64)
        val pending = id(111)
        assertTrue(journal.add(scope, pending))
        for (number in (2..21).toList() + 1) {
            val row = terminal(number)
            assertTrue(journal.admit(scope, row.id, carrier))
            val saved = RecoveredChatReference.of(row)!!
            assertEquals(saved, RecoveredChatReference.decode(saved.encode()))
            assertFalse(saved.encode().contains(row.message))
            assertFalse(saved.encode().contains(row.reply!!))
            assertTrue(journal.complete(scope, saved))
        }
        val b = RecoveredChatReference.of(terminal(222))!!
        assertTrue(journal.add(otherScope, b.id))
        assertTrue(journal.complete(otherScope, b))
        assertEquals(((3..21).toList() + 1).map(::id), journal.completed(scope).map(RecoveredChatReference::id))
        assertEquals(setOf(pending), journal.ids(scope))
        assertTrue(journal.admitted(scope).isEmpty())
        assertEquals(listOf(b), journal.completed(otherScope))
        journal.clearCompleted(scope)
        assertTrue(journal.completed(scope).isEmpty())
        assertEquals(setOf(pending), journal.ids(scope))
        assertEquals(listOf(b), journal.completed(otherScope))
        assertNull(RecoveredChatReference.decode("malformed"))
    }

    @Test fun earlierReferenceUsesExplicitExistingReadWhenPendingFillsTheBudget() = runTest {
        val home = FixtureHome()
        val base = home.gateway("fixture-a")
        val scope = base.account().journalScope
        val journal = MemoryJournal()
        val row = terminal(1)
        val reference = RecoveredChatReference.of(row)!!
        assertTrue(journal.add(scope, row.id))
        assertTrue(journal.complete(scope, reference))
        for (number in 2..21) assertTrue(journal.add(scope, id(number)))
        val pendingReads = mutableListOf<String>()
        val earlierReads = mutableListOf<TaskObservation>()
        val gateway = object : MobileGateway by base {
            override suspend fun history() = emptyList<ChatRun>()
            override suspend fun recoverChat(id: String): ChatRun {
                pendingReads += id
                throw IOException("Fixture pending read temporarily unavailable")
            }
            override suspend fun savedChat(target: TaskObservation): ChatRun {
                earlierReads += target
                return row
            }
        }
        val workspace = Workspace(journal)
        workspace.connect(gateway)
        assertEquals((2..21).map(::id), pendingReads)
        assertTrue(earlierReads.isEmpty())
        assertEquals(listOf(reference), workspace.state.value.earlierSavedChats)
        assertFalse(row.id in workspace.state.value.unresolved)
        assertFalse(row.id in workspace.state.value.chatRecoveryIds)
        assertTrue(workspace.openSavedResult(scope, workspace.state.value.earlierSavedChats.single().target))
        assertEquals(row, workspace.state.value.openedResult?.chat)
        assertEquals(listOf(reference.target), earlierReads)
        assertEquals(0, home.sends)
    }

    @Test fun mismatchedBodyOrRevokedAccountNeverUsesTheReferenceAsHistory() = runTest {
        val home = FixtureHome()
        val base = home.gateway("fixture-a")
        val account = base.account()
        val scope = account.journalScope
        val journal = MemoryJournal()
        val row = terminal(1)
        val reference = RecoveredChatReference.of(row)!!
        assertTrue(journal.add(scope, row.id))
        assertTrue(journal.complete(scope, reference))
        var revoked = false
        var changeBody = true
        var exposeAsRecent = true
        val gateway = object : MobileGateway by base {
            override suspend fun account() = if (revoked) throw AccessLost() else account
            override suspend fun history() = if (exposeAsRecent) listOf(row.copy(reply = "Changed same receipt")) else emptyList()
            override suspend fun savedChat(target: TaskObservation) =
                if (changeBody) row.copy(reply = "Changed same receipt") else row.also { revoked = true }
        }
        val workspace = Workspace(journal)
        workspace.connect(gateway)
        assertTrue(workspace.state.value.history.isEmpty())
        assertEquals(listOf(reference), workspace.state.value.earlierSavedChats)
        assertTrue(workspace.openSavedResult(scope, reference.target))
        assertEquals(ResultViewPhase.UNAVAILABLE, workspace.state.value.openedResult?.phase)
        assertNull(workspace.state.value.openedResult?.chat)
        workspace.closeSavedResult()
        changeBody = false
        exposeAsRecent = false
        workspace.refresh()
        assertNull(workspace.state.value.account)
        assertTrue(workspace.state.value.history.isEmpty())
        assertTrue(workspace.state.value.earlierSavedChats.isEmpty())
        assertTrue(journal.completed(scope).isEmpty())
        assertEquals(0, home.sends)
    }
}
