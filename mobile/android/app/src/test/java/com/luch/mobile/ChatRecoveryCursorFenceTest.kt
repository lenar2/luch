package com.luch.mobile

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class ChatRecoveryCursorFenceTest {
    private val first="1".repeat(32)
    private val second="2".repeat(32)
    private val carrier="a168b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
    private val route=Conversation("device-fixture-a","chatgpt","conversation-fixture-a")
    private fun terminal()=ChatRun(first,route,"M25 original",ChatPhase.DONE,1,carrier,
        "M25 reply",sha256("M25 reply".encodeToByteArray()))

    @Test fun verifiedPrefixCannotCommitAfterAccountReplacement()=runTest {
        val home=FixtureHome()
        val a=home.gateway("fixture-a");val b=home.gateway("fixture-b")
        val scopeA=a.account().journalScope;val scopeB=b.account().journalScope
        val journal=MemoryJournal()
        journal.admit(scopeA,first,carrier);journal.add(scopeA,second)
        val arrived=CompletableDeferred<Unit>();val release=CompletableDeferred<Unit>()
        val wire=object : MobileGateway by a {
            override suspend fun history()=emptyList<ChatRun>()
            override suspend fun recoverChat(id:String):ChatRun {
                if(id==first) return terminal()
                arrived.complete(Unit);release.await()
                return ChatRun(second,route,"M25 original",ChatPhase.ADMITTING,1,null,null,null)
            }
        }
        val w=Workspace(journal)
        val old=launch { w.connect(wire) }
        arrived.await()
        w.connect(b)
        release.complete(Unit);old.join()
        assertEquals(scopeB,w.state.value.account!!.journalScope)
        assertTrue(w.state.value.history.isEmpty())
        assertTrue(w.state.value.chatRecoveryIds.isEmpty())
        assertEquals(setOf(first,second),journal.ids(scopeA))
        assertEquals(second,journal.recoveryCursor(scopeA))
        assertNull(journal.recoveryCursor(scopeB))
        assertEquals(0,home.sends)
    }

    @Test fun failedCursorPersistenceStillRotatesInCurrentProcessWithoutChangingMarkers()=runTest {
        val home=FixtureHome();val a=home.gateway("fixture-a")
        val scope=a.account().journalScope;val real=MemoryJournal()
        val ids=(1..26).map { it.toString(16).padStart(32,'0') }
        ids.forEach { real.add(scope,it) }
        val journal=object : PendingJournal by real {
            override fun markRecoveryAttempt(scope:String,id:String)=false
        }
        val reads=mutableListOf<String>()
        val wire=object : MobileGateway by a {
            override suspend fun history()=emptyList<ChatRun>()
            override suspend fun recoverChat(id:String):ChatRun {
                reads+=id
                return ChatRun(id,route,"M25 original",ChatPhase.ADMITTING,1,null,null,null)
            }
        }
        val w=Workspace(journal)
        w.connect(wire);reads.clear();w.refresh()
        assertEquals((ids.drop(20)+ids.take(14)),reads)
        assertEquals(ids.toSet(),real.ids(scope))
        assertEquals(ids.toSet(),w.state.value.unresolved)
        assertNull(real.recoveryCursor(scope))
        assertEquals(0,home.sends)
    }
}
