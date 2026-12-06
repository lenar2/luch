package com.luch.mobile

import androidx.compose.ui.text.AnnotatedString
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

class SavedAnswerExportTest {
    private val answer = "Exact first line.\n  Точная вторая 🌿\nThird line.  "
    private val ticket = answerVoiceTicket(answer)

    @Test fun wholeAndExplicitSelectionAreExactAndRepeatedCallbackHasNoEffect() {
        val effects = mutableListOf<Pair<AnswerExportAction, String>>()
        val gate = AnswerExportGate { it == ticket }
        val deliver: (AnswerExportAction, String) -> Unit = { action, body -> effects += action to body }
        assertTrue(effects.isEmpty())
        val copy = gate.begin(ticket, AnswerExportAction.COPY)!!
        assertEquals(AnswerExportPhase.VERIFYING, gate.state.value.phase)
        assertNull(gate.begin(ticket, AnswerExportAction.SHARE))
        gate.finish(copy, answer, deliver); gate.finish(copy, answer, deliver)
        assertEquals(AnswerExportPhase.COPIED, gate.state.value.phase)
        val selected = "\n  Точная вторая 🌿\n"
        gate.finish(gate.begin(ticket, AnswerExportAction.COPY, selected)!!, answer, deliver)
        gate.finish(gate.begin(ticket, AnswerExportAction.SHARE)!!, answer, deliver)
        assertEquals(AnswerExportPhase.SHARE_OPENED, gate.state.value.phase)
        assertEquals(listOf(AnswerExportAction.COPY to answer, AnswerExportAction.COPY to selected,
            AnswerExportAction.SHARE to answer), effects)
        assertEquals(sha256(answer.encodeToByteArray()), sha256(effects.first().second.encodeToByteArray()))
    }

    @Test fun unverifiedChangedMissingAndInvalidSelectionCannotExportAndOsFailureIsTruthful() {
        val gate = AnswerExportGate { true }
        val forbidden: (AnswerExportAction, String) -> Unit = { _, _ -> fail("unverified export") }
        for (body in listOf(null, "$answer modified")) {
            gate.finish(gate.begin(ticket, AnswerExportAction.COPY)!!, body, forbidden)
            assertEquals(AnswerExportPhase.UNAVAILABLE, gate.state.value.phase)
        }
        for (selection in listOf("not part of reply", "🌿".first().toString())) {
            gate.finish(gate.begin(ticket, AnswerExportAction.COPY, selection)!!, answer, forbidden)
            assertEquals(AnswerExportPhase.UNAVAILABLE, gate.state.value.phase)
        }
        assertNull(gate.begin(ticket, AnswerExportAction.COPY, ""))
        assertNull(gate.begin(ticket, AnswerExportAction.SHARE, "first"))
        gate.finish(gate.begin(ticket, AnswerExportAction.SHARE)!!, answer) { _, _ -> throw SecurityException() }
        assertEquals(AnswerExportPhase.UNAVAILABLE, gate.state.value.phase)
        assertEquals(AnswerExportAction.SHARE, gate.state.value.deliveryUnavailable)
    }

    @Test fun onlyActualOsRejectionNamesTheUnavailableActionAndNoFallbackRuns() {
        val gate = AnswerExportGate { it == ticket }
        val effects = mutableListOf<AnswerExportAction>()
        gate.finish(gate.begin(ticket, AnswerExportAction.SHARE)!!, null) { action, _ -> effects += action }
        assertEquals(AnswerExportPhase.UNAVAILABLE, gate.state.value.phase)
        assertNull(gate.state.value.deliveryUnavailable); assertTrue(effects.isEmpty())
        for (action in AnswerExportAction.entries) {
            val request = gate.begin(ticket, action)!!
            gate.finish(request, answer) { actual, text ->
                assertEquals(action, actual); assertEquals(answer, text); effects += actual
                throw IllegalStateException("synthetic OS unavailable")
            }
            gate.finish(request, answer) { actual, _ -> effects += actual }
            assertEquals(AnswerExportPhase.UNAVAILABLE, gate.state.value.phase)
            assertEquals(action, gate.state.value.deliveryUnavailable)
        }
        assertEquals(AnswerExportAction.entries.toList(), effects)
        gate.finish(gate.begin(ticket, AnswerExportAction.COPY)!!, answer) { _, _ -> }
        assertEquals(AnswerExportPhase.COPIED, gate.state.value.phase); assertNull(gate.state.value.deliveryUnavailable)
    }

    @Test fun switchedSessionOrNavigationAndBackNeverReanimatePriorUserIntent() {
        var current = ticket
        val gate = AnswerExportGate { it == current }
        val forbidden: (AnswerExportAction, String) -> Unit = { _, _ -> fail("old intent") }
        val old = gate.begin(ticket, AnswerExportAction.SHARE)!!
        current = ticket.copy(epoch = ticket.epoch + 1)
        assertTrue(gate.reconcile()); assertNull(gate.begin(ticket, AnswerExportAction.COPY))
        current = ticket // return to the same visible result after navigation
        val new = gate.begin(ticket, AnswerExportAction.COPY)!!
        gate.finish(old, answer, forbidden)
        assertEquals(AnswerExportPhase.VERIFYING, gate.state.value.phase)
        // A paused/destroyed Activity explicitly abandons the request and a fresh Activity has no replay.
        gate.abandon(new); gate.finish(new, answer, forbidden)
        assertEquals(AnswerExportState(), gate.state.value)
        assertEquals(AnswerExportState(), AnswerExportGate { true }.state.value)
        val request = gate.begin(ticket, AnswerExportAction.SHARE)!!
        current = ticket.copy(locale = HomeLocale.EN)
        gate.finish(request, answer, forbidden); assertEquals(AnswerExportState(), gate.state.value)
    }

    @Test fun selectionClipboardRoutesOnlyThroughIntentAndDisablesDetachedToolbarCallbacks() {
        val selected = mutableListOf<String>()
        val clipboard = SavedReplySelectionClipboard { selected += it }
        clipboard.setText(AnnotatedString("  Точная вторая 🌿\n"))
        assertEquals(listOf("  Точная вторая 🌿\n"), selected)
        assertNull(clipboard.getText()); assertFalse(clipboard.hasText())
        clipboard.detach(); clipboard.setText(AnnotatedString("old selection"))
        assertEquals(1, selected.size)
    }

    @Test fun sameOwnedBodyReadbackAfterLostReceiptAndOfflineDoesNotDispatchAnotherTask() = runTest {
        val home = FixtureHome(); val base = home.gateway("fixture-a")
        var offline = false
        val gateway = object : MobileGateway by base {
            override suspend fun savedChat(target: TaskObservation): ChatRun {
                val row = base.savedChat(target)
                if (offline) throw IOException("response lost")
                return row
            }
        }
        val w = Workspace(MemoryJournal()); w.connect(gateway)
        val row = voiceCompleted(w, answer); val t = w.answerTicket(row.id, AnswerSurface.HISTORY, HomeLocale.RU)!!
        val gate = AnswerExportGate(w::matchesAnswer)
        val effects = mutableListOf<String>()
        offline = true
        gate.finish(gate.begin(t, AnswerExportAction.COPY)!!, w.readVerifiedAnswer(t)) { _, body -> effects += body }
        assertEquals(AnswerExportPhase.UNAVAILABLE, gate.state.value.phase); assertTrue(effects.isEmpty())
        offline = false
        gate.finish(gate.begin(t, AnswerExportAction.COPY)!!, w.readVerifiedAnswer(t)) { _, body -> effects += body }
        assertEquals(listOf(row.reply), effects)
        assertEquals(2, home.savedResultReads); assertEquals(1, home.sends)
    }

    @Test fun delayedOriginalReadAfterAccountSwitchOrPostBodyRevocationCannotExport() = runTest {
        for (switch in listOf(false, true)) {
            val home = FixtureHome(); val base = home.gateway("fixture-a")
            val arrived = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
            var returned = false
            val gateway = object : MobileGateway by base {
                override suspend fun savedChat(target: TaskObservation): ChatRun {
                    val row = base.savedChat(target); arrived.complete(Unit); release.await(); returned = true; return row
                }
                override suspend fun account(): AccountView {
                    if (returned && !switch) throw AccessLost()
                    return base.account()
                }
            }
            val w = Workspace(MemoryJournal()); w.connect(gateway)
            val row = voiceCompleted(w); val t = w.answerTicket(row.id, AnswerSurface.HISTORY, HomeLocale.RU)!!
            val gate = AnswerExportGate(w::matchesAnswer); val request = gate.begin(t, AnswerExportAction.SHARE)!!
            val reading = launch {
                gate.finish(request, w.readVerifiedAnswer(t)) { _, _ -> fail("lost authority") }
            }
            arrived.await()
            if (switch) w.connect(home.gateway("fixture-b"))
            release.complete(Unit); reading.join()
            assertEquals(AnswerExportState(), gate.state.value)
            assertEquals(if (switch) "fixture-b" else null, w.state.value.account?.username)
            assertEquals(1, home.sends); assertEquals(1, home.savedResultReads)
        }
    }
}
