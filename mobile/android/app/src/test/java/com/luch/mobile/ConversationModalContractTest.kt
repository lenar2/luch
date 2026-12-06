package com.luch.mobile

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class ConversationModalContractTest {
    @Test fun cancelDuringOriginalDeviceReadWithLateMissingDeviceDoesNotChangeCommittedRouteOrDraft() = runTest {
        val home = FixtureHome(); val base = home.gateway("fixture-a")
        val arrived = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        var delayed = false
        val g = object : MobileGateway by base {
            override suspend fun devices(): List<Device> {
                if (!delayed) return base.devices()
                arrived.complete(Unit); release.await(); return emptyList()
            }
        }
        val w = Workspace(MemoryJournal()); w.connect(g); voiceSelect(w)
        w.editDraft("Unsent exact\nчерновик 🌿"); val route = w.state.value.selectedConversation
        var modalOpen = true; delayed = true
        val read = launch { w.loadConversations { modalOpen } }
        arrived.await(); modalOpen = false; release.complete(Unit); read.join()
        assertEquals(route, w.state.value.selectedConversation)
        assertEquals("Unsent exact\nчерновик 🌿", w.state.value.draft)
        assertFalse(w.state.value.busy); assertEquals(0, home.sends)
    }

    @Test fun cancelDuringConversationReadDoesNotApplyLateMissingChoices() = runTest {
        val home = FixtureHome(); val base = home.gateway("fixture-a")
        val arrived = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        var delayed = false
        val g = object : MobileGateway by base {
            override suspend fun conversations(deviceId: String): List<Conversation> {
                if (!delayed) return base.conversations(deviceId)
                arrived.complete(Unit); release.await(); return emptyList()
            }
        }
        val w = Workspace(MemoryJournal()); w.connect(g); voiceSelect(w)
        val route = w.state.value.selectedConversation; val device = w.state.value.selectedDevice!!
        w.editDraft("Keep exactly")
        var modalOpen = true; delayed = true
        val read = launch { w.selectDevice(device) { modalOpen } }
        arrived.await(); modalOpen = false; release.complete(Unit); read.join()
        assertEquals(route, w.state.value.selectedConversation); assertEquals("Keep exactly", w.state.value.draft)
        assertEquals(0, home.sends); assertFalse(w.state.value.busy)
        // A *current*, authoritative missing route is not resurrected by cancelling the UI.
        w.selectDevice(device) { true }
        assertNull(w.state.value.selectedConversation); assertEquals("Keep exactly", w.state.value.draft)
        assertFalse(w.state.value.canSend)
    }

    @Test fun modalOwnerIsExactEpochAccountSessionAndLocaleAndNeverFollowsNewWorkspace() = runTest {
        val home = FixtureHome(); val w = Workspace(MemoryJournal()); w.connect(home.gateway("fixture-a")); voiceSelect(w)
        val current = w.state.value
        val owner = ConversationChooserOwner(current.epoch, current.account!!.journalScope, "session-a", HomeLocale.RU)
        val ticket = ConversationChooserRequest(owner); val newer = ConversationChooserRequest(owner)
        assertTrue(owner.matches(current)); assertNotSame(ticket, newer)
        assertNotEquals(owner, owner.copy(session = "session-b")); assertNotEquals(owner, owner.copy(locale = HomeLocale.EN))
        w.connect(home.gateway("fixture-b"))
        assertFalse(owner.matches(w.state.value)); assertNull(w.state.value.selectedConversation)
        assertEquals(0, home.sends)
    }
}
