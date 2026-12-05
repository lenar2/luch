package com.luch.mobile

import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

@OptIn(ExperimentalCoroutinesApi::class)
class MediaDraftControllerTest {
    @get:Rule val temp = TemporaryFolder()
    private val a = MediaScope.fixture("fixture-a")
    private val b = MediaScope.fixture("fixture-b")
    private fun input(name: String, data: ByteArray): (CopyControl) -> SelectedMedia? = {
        SelectedMedia(MediaMetadata(name, "application/pdf", data.size.toLong(), MediaOrigin.SHARE)) { data.inputStream() }
    }

    @Test fun textSendIsFencedDuringStagingAndUntilExplicitRemoval() = runTest {
        val w = Workspace(MemoryJournal())
        w.connect(FixtureHome().gateway("fixture-a"))
        w.loadConversations(); w.selectDevice(w.state.value.devices.single()); w.selectConversation(w.state.value.conversations.single())
        w.editDraft("Use the selected file")
        val store = MediaStageStore(temp.newFolder())
        val controller = MediaDraftController(store, this, w::setMediaPending, StandardTestDispatcher(testScheduler))
        controller.bind(a, w.currentEpoch())
        assertTrue(w.state.value.mediaPending)
        advanceUntilIdle()
        assertTrue(w.state.value.canSend)
        assertTrue(controller.stage(w.currentEpoch(), listOf(input("file.pdf", byteArrayOf(1, 2, 3)))))
        assertTrue(w.state.value.mediaPending) // before any IO or progress
        w.send(); assertTrue(w.state.value.history.isEmpty())
        advanceUntilIdle()
        val item = controller.state.value.items.single()
        assertEquals(StagePhase.READY, item.phase)
        w.send(); assertTrue(w.state.value.history.isEmpty())
        controller.remove(item.id)
        advanceUntilIdle()
        assertFalse(w.state.value.mediaPending)
        w.send()
        assertEquals(1, w.state.value.history.size)
        w.send()
        assertEquals(1, w.state.value.history.size)
    }

    @Test fun sameAccountRecoveryAndDifferentAccountIsolationIncludingStalePicker() = runTest {
        val w = Workspace(MemoryJournal())
        val fixture = FixtureHome()
        val store = MediaStageStore(temp.newFolder())
        val m = MediaDraftController(store, this, w::setMediaPending, StandardTestDispatcher(testScheduler))
        w.connect(fixture.gateway("fixture-a")); val epochA = w.currentEpoch()
        m.bind(a, epochA); advanceUntilIdle()
        m.stage(epochA, listOf(input("A-only.pdf", byteArrayOf(42)))); advanceUntilIdle()
        val refA = m.state.value.items.single().ref!!
        m.detach(); w.disconnect(); w.connect(fixture.gateway("fixture-b"))
        m.bind(b, w.currentEpoch()); advanceUntilIdle()
        assertTrue(m.state.value.items.isEmpty())
        assertFalse(m.stage(epochA, listOf(input("late-A.pdf", byteArrayOf(2)))))
        assertFalse(w.state.value.mediaPending)
        m.detach(); w.disconnect(); w.connect(fixture.gateway("fixture-a"))
        m.bind(a, w.currentEpoch()); advanceUntilIdle()
        assertEquals(refA, m.state.value.items.single().ref)
        assertTrue(w.state.value.mediaPending)
        m.detach(purge = true); w.disconnect()
        advanceUntilIdle()
        assertTrue(store.recover(a).isEmpty())
    }

    @Test fun cancelledBeforeWorkerStartsAndFailedSelectionDoNotSilentlySend() = runTest {
        val w = Workspace(MemoryJournal())
        w.connect(FixtureHome().gateway("fixture-a"))
        val m = MediaDraftController(MediaStageStore(temp.newFolder()), this, w::setMediaPending, StandardTestDispatcher(testScheduler))
        m.bind(a, w.currentEpoch()); advanceUntilIdle()
        var opened = false
        assertTrue(m.stage(w.currentEpoch(), listOf({
            opened = true; SelectedMedia(MediaMetadata("file.pdf", "application/pdf", 1, MediaOrigin.SHARE)) { byteArrayOf(1).inputStream() }
        })))
        m.cancelCopy(); advanceUntilIdle()
        assertFalse(opened); assertFalse(w.state.value.mediaPending)
        assertTrue(m.stage(w.currentEpoch(), listOf({ null })))
        advanceUntilIdle()
        assertEquals(MediaDraftNotice.IMPORT_UNAVAILABLE, m.state.value.notice)
        assertTrue(w.state.value.mediaPending)
        m.dismissImportFailure()
        assertFalse(w.state.value.mediaPending)
    }
}
