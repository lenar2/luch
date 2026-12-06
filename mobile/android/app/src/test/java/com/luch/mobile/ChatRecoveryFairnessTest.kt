package com.luch.mobile

import kotlinx.coroutines.delay
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

/** Deterministic complement to the actual HTTP/SQLite and native control witness. */
class ChatRecoveryFairnessTest {
    private val ids = (1..26).map { it.toString(16).padStart(32,'0') }
    private val route = Conversation("device-fixture-a","chatgpt","conversation-fixture-a")
    private val carrier = "a168b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
    private fun row(id: String, terminal: Boolean = false) =
        ChatRun(id,route,"M25 original",if(terminal) ChatPhase.DONE else ChatPhase.ADMITTING,1,
            carrier.takeIf { terminal },"M25 saved".takeIf { terminal },
            sha256("M25 saved".encodeToByteArray()).takeIf { terminal })

    @Test fun nonTerminalPrefixCannotPinEveryBoundedRefresh() = runTest {
        val home=FixtureHome()
        val base=home.gateway("fixture-a")
        val scope=base.account().journalScope
        val journal=MemoryJournal()
        ids.forEach { assertTrue(journal.add(scope,it)) }
        val terminal=ids[21]
        assertTrue(journal.admit(scope,terminal,carrier))
        val reads=mutableListOf<String>()
        val wire=object : MobileGateway by base {
            override suspend fun history()=emptyList<ChatRun>()
            override suspend fun recoverChat(id:String):ChatRun {
                reads+=id
                if(id==ids.first()) throw IOException("M25 lost read")
                return row(id,id==terminal)
            }
        }
        val w=Workspace(journal)
        w.connect(wire)
        assertEquals(ids.take(20),reads)
        reads.clear()
        w.refresh()
        println("M25_UNIT_ROTATION read=$reads terminalVisible=${w.state.value.history.any{it.id==terminal && it.isProven}}")
        assertEquals(20,reads.size)
        assertTrue("later retained ID is not starved by persistent unfinished prefix",terminal in reads)
        assertTrue(w.state.value.history.any { it.id==terminal && it.isProven })
        assertEquals(ids.toSet()-terminal,journal.ids(scope))
        assertTrue(ids.first() in w.state.value.unresolved)
        assertEquals(0,home.sends)
    }

    @Test fun wholeBudgetTimeoutAdvancesNextAttemptAcrossNewWorkspaceWithoutEviction() = runTest {
        val home=FixtureHome()
        val base=home.gateway("fixture-a")
        val scope=base.account().journalScope
        val journal=MemoryJournal()
        ids.forEach { journal.add(scope,it) }
        val reads=mutableListOf<String>()
        val wire=object : MobileGateway by base {
            override suspend fun history()=emptyList<ChatRun>()
            override suspend fun recoverChat(id:String):ChatRun {
                reads+=id
                delay(HOME_CALL_TIMEOUT_MILLIS*2)
                return row(id)
            }
        }
        Workspace(journal).connect(wire)
        assertEquals(listOf(ids[0]),reads)
        val cold=Workspace(journal)
        cold.connect(wire)
        println("M25_UNIT_COLD_TIMEOUT read=$reads retained=${journal.ids(scope).size}")
        assertEquals(listOf(ids[0],ids[1]),reads)
        assertEquals(ids.toSet(),journal.ids(scope))
        assertEquals(ids.toSet(),cold.state.value.chatRecoveryIds)
        assertEquals(ids.toSet(),cold.state.value.unresolved)
        assertEquals(0,home.sends)
    }

    @Test fun aLaterBudgetTimeoutDoesNotDiscardAlreadyVerifiedTerminalPrefix() = runTest {
        val home=FixtureHome()
        val base=home.gateway("fixture-a")
        val scope=base.account().journalScope
        val journal=MemoryJournal()
        val terminal=ids[0]; val slow=ids[1]; val untouched=ids[2]
        journal.admit(scope,terminal,carrier)
        journal.add(scope,slow);journal.add(scope,untouched)
        val reads=mutableListOf<String>()
        val wire=object : MobileGateway by base {
            override suspend fun history()=emptyList<ChatRun>()
            override suspend fun recoverChat(id:String):ChatRun {
                reads+=id
                if(id==slow) delay(HOME_CALL_TIMEOUT_MILLIS*2)
                return row(id,id==terminal)
            }
        }
        val w=Workspace(journal)
        w.connect(wire)
        println("M25_UNIT_PREFIX_TIMEOUT read=$reads visible=${w.state.value.history.map { it.id }} retained=${journal.ids(scope)}")
        assertEquals(listOf(terminal,slow),reads)
        assertTrue(w.state.value.history.singleOrNull { it.id==terminal }?.isProven==true)
        assertEquals(setOf(slow,untouched),journal.ids(scope))
        assertEquals(setOf(slow,untouched),w.state.value.chatRecoveryIds)
        assertFalse(w.state.value.busy)
        assertEquals(0,home.sends)
    }
}
