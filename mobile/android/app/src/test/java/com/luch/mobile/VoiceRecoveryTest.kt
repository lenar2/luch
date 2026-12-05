package com.luch.mobile

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

internal fun voiceProof(account: String = "fixture-a", session: String = "synthetic-voice-session") =
    SessionProof(HomePrincipal(LUCH_ISSUER, "fixture-subject-$account", "fixture-user-$account"),
        account, session, 1, 2000000000)
internal fun voiceBinding(proof: SessionProof = voiceProof()) = NoticeBinding.verified(proof)!!
internal suspend fun voiceSelect(w: Workspace) {
    w.loadConversations()
    w.selectDevice(w.state.value.devices.single())
    w.selectConversation(w.state.value.conversations.single())
}
internal suspend fun voiceCompleted(w: Workspace, text: String = "Saved synthetic speech 🌿"): ChatRun {
    voiceSelect(w); w.editDraft(text); w.send()
    val id = w.state.value.history.single().id
    w.readResult(id); w.readResult(id)
    return w.state.value.history.single().also { check(it.isProven) }
}

class VoiceRecoveryTest {
    private val anchor = DictationAnchor(9, voiceBinding().scope, voiceBinding(), 7,
        Conversation("device-fixture-a", "chatgpt", "conversation-fixture-a"), HomeLocale.RU)

    @Test fun oneFinalOnlyPartialAndDuplicateCannotAppendAgain() {
        val gate = DictationGate(); val t = gate.begin(anchor)!!
        assertNull(gate.begin(anchor))
        assertNull(gate.accept(DictationResult(t.id, DictationPhase.LISTENING, "partial"), anchor, "typed"))
        assertEquals(t, gate.pending)
        assertEquals("текст 🌿", gate.accept(DictationResult(t.id, DictationPhase.EDITABLE, "текст 🌿"), anchor, "typed"))
        assertEquals(DictationPhase.EDITABLE, gate.phase.value)
        assertNull(gate.accept(DictationResult(t.id, DictationPhase.EDITABLE, "текст 🌿"), anchor, "typed"))
    }

    @Test fun cancelledDeniedUnavailableEmptyFailedAndTooLongDoNotProduceText() {
        val gate = DictationGate()
        for (phase in listOf(DictationPhase.CANCELLED, DictationPhase.DENIED, DictationPhase.UNAVAILABLE, DictationPhase.FAILED)) {
            val t = gate.begin(anchor)!!
            assertNull(gate.accept(DictationResult(t.id, phase, "must not insert"), anchor, "original"))
            assertEquals(phase, gate.phase.value)
        }
        val empty = gate.begin(anchor)!!
        assertNull(gate.accept(DictationResult(empty.id, DictationPhase.EDITABLE, " "), anchor, "original"))
        assertEquals(DictationPhase.NO_MATCH, gate.phase.value)
        val long = gate.begin(anchor)!!
        assertNull(gate.accept(DictationResult(long.id, DictationPhase.EDITABLE, "я".repeat(VOICE_DRAFT_MAX)), anchor, "original"))
        assertEquals(DictationPhase.TOO_LONG, gate.phase.value)
    }

    @Test fun oldIdCancellationAndDifferentLocaleRouteSessionAccountOrRevisionCannotResurrectText() {
        val gate = DictationGate()
        val old = gate.begin(anchor)!!; gate.cancel()
        val new = gate.begin(anchor)!!
        assertNull(gate.accept(DictationResult(old.id, DictationPhase.EDITABLE, "old"), anchor, ""))
        assertEquals(new, gate.pending)
        assertEquals("new", gate.accept(DictationResult(new.id, DictationPhase.EDITABLE, "new"), anchor, ""))
        for (changed in listOf(anchor.copy(locale = HomeLocale.EN), anchor.copy(revision = 8),
            anchor.copy(epoch = 10), anchor.copy(conversation = null),
            anchor.copy(binding = voiceBinding(voiceProof(session = "new-same-account-session"))),
            anchor.copy(scope = voiceBinding(voiceProof("fixture-b")).scope))) {
            val ticket = gate.begin(anchor)!!
            assertNull(gate.accept(DictationResult(ticket.id, DictationPhase.EDITABLE, "stale"), changed, ""))
            assertEquals(DictationPhase.INTERRUPTED, gate.phase.value)
        }
    }

    @Test fun recognizedDraftIsEditableRestoresOnlySameBindingAndSendIsExplicit() = runTest {
        val home = FixtureHome(); val store = MemoryVoiceDraftStore(); val journal = MemoryJournal()
        val proof = voiceProof(); val owner = voiceBinding(proof)
        val w = Workspace(journal, voiceDraftStore = store)
        val gateway = PrincipalGateway(home.gateway("fixture-a"), proof)
        w.connect(gateway, owner); voiceSelect(w); w.editDraft("typed before")
        val anchor = w.dictationAnchor(HomeLocale.RU)!!
        assertTrue(w.beginDictation(anchor))
        assertTrue(store.read()!!.interrupted)
        w.finishDictation(anchor, "распознано")
        assertEquals("typed before\nраспознано", w.state.value.draft)
        w.editDraft("отредактировано")
        assertEquals("отредактировано", store.read()!!.text)
        assertEquals(0, home.sends)
        val restored = Workspace(journal, voiceDraftStore = store)
        restored.connect(gateway, owner)
        assertEquals(VoiceDraftStatus.RESTORED, restored.state.value.voiceDraftStatus)
        assertEquals("отредактировано", restored.state.value.draft)
        assertNull(restored.state.value.selectedConversation); assertFalse(restored.state.value.canSend)
        voiceSelect(restored)
        restored.setMediaPending(restored.currentEpoch(), true); restored.send()
        assertEquals(0, home.sends); assertNotNull(store.read())
        restored.setMediaPending(restored.currentEpoch(), false)
        restored.send(); assertEquals(1, home.sends); assertNull(store.read())
        val cold = Workspace(journal, voiceDraftStore = store); cold.connect(gateway, owner)
        assertEquals("", cold.state.value.draft); assertEquals(1, home.sends)
    }

    @Test fun lostSendReceiptCannotRestoreOrAutomaticallyReplaySpentVoiceDraft() = runTest {
        val home = FixtureHome(); val store = MemoryVoiceDraftStore(); val journal = MemoryJournal()
        val proof = voiceProof(); val owner = voiceBinding(proof); val base = home.gateway("fixture-a")
        val lost = object : MobileGateway by base {
            override suspend fun send(message: OutboundMessage): ChatRun {
                base.send(message); throw IOException("synthetic response lost")
            }
        }
        val w = Workspace(journal, voiceDraftStore = store)
        w.connect(PrincipalGateway(lost, proof), owner); voiceSelect(w)
        val t = w.dictationAnchor(HomeLocale.EN)!!; w.beginDictation(t); w.finishDictation(t, "one voice draft")
        w.send()
        assertEquals(Notice.SEND_NOT_CONFIRMED, w.state.value.notice)
        assertEquals(1, home.sends); assertNull(store.read()); assertEquals(1, journal.ids(owner.scope).size)
        val cold = Workspace(journal, voiceDraftStore = store)
        cold.connect(PrincipalGateway(base, proof), owner)
        assertEquals("", cold.state.value.draft); assertEquals(1, home.sends)
        assertEquals("one voice draft", cold.state.value.history.single().message)
        assertTrue(cold.state.value.unresolved.isEmpty())
    }

    @Test fun interruptedDialogRestoresOnlyBaseTextAndNoOldCallbackAcrossRestart() = runTest {
        val home = FixtureHome(); val store = MemoryVoiceDraftStore(); val proof = voiceProof(); val binding = voiceBinding(proof)
        val base = PrincipalGateway(home.gateway("fixture-a"), proof)
        val w = Workspace(MemoryJournal(), voiceDraftStore = store); w.connect(base, binding)
        w.editDraft("base only"); val anchor = w.dictationAnchor(HomeLocale.RU)!!; w.beginDictation(anchor)
        val prior = DictationGate().begin(anchor)!!
        val cold = Workspace(MemoryJournal(), voiceDraftStore = store); cold.connect(base, binding)
        assertEquals(VoiceDraftStatus.INTERRUPTED, cold.state.value.voiceDraftStatus)
        assertEquals("base only", cold.state.value.draft); assertFalse(store.read()!!.interrupted)
        assertNull(DictationGate().accept(DictationResult(prior.id, DictationPhase.EDITABLE, "late"), cold.dictationAnchor(HomeLocale.RU), "base only"))
        assertEquals(0, home.sends)
    }

    @Test fun sameUserDifferentSessionOtherAccountAndDefinitiveColdLogoutPurgeRecord() = runTest {
        val home = FixtureHome(); val store = MemoryVoiceDraftStore()
        val first = voiceProof(); val owner = voiceBinding(first)
        for (replacement in listOf(voiceProof(session = "replacement"), voiceProof("fixture-b"))) {
            store.write(VoiceDraftRecord(owner, "private unsent", HomeLocale.RU, false))
            val cold = Workspace(MemoryJournal(), voiceDraftStore = store)
            cold.connect(PrincipalGateway(home.gateway(replacement.username), replacement), voiceBinding(replacement))
            assertEquals("", cold.state.value.draft); assertNull(store.read())
        }
        store.write(VoiceDraftRecord(owner, "cold revoked", HomeLocale.RU, false))
        Workspace(MemoryJournal(), voiceDraftStore = store).purgeVoiceDraft(owner.scope)
        assertNull(store.read())
    }

    @Test fun sameTextAfterEditsOrRetargetStillInvalidatesOldDictation() = runTest {
        val home = FixtureHome(); val w = Workspace(MemoryJournal()); w.connect(home.gateway("fixture-a")); voiceSelect(w)
        w.editDraft("before")
        val anchor = w.dictationAnchor(HomeLocale.RU)!!; w.beginDictation(anchor)
        w.editDraft("edited"); w.editDraft("before")
        w.finishDictation(anchor, "late")
        assertEquals("before", w.state.value.draft)
        val fresh = w.dictationAnchor(HomeLocale.RU)!!
        w.loadConversations(); w.selectDevice(w.state.value.devices.single()); w.selectConversation(w.state.value.conversations.single())
        assertNotEquals(fresh, w.dictationAnchor(HomeLocale.RU))
        w.finishDictation(fresh, "old route"); assertEquals("before", w.state.value.draft); assertEquals(0, home.sends)
    }

    @Test fun staleDraftCannotBeSpentWhenDurableClearingFails() = runTest {
        val memory = MemoryVoiceDraftStore(); var failing = false
        val store = object : VoiceDraftStore by memory {
            override fun write(record: VoiceDraftRecord?) { if (failing) throw IOException("disk busy"); memory.write(record) }
            override fun erase() = !failing && memory.erase()
        }
        val home = FixtureHome(); val journal = MemoryJournal(); val w = Workspace(journal, voiceDraftStore = store)
        val proof = voiceProof(); val binding = voiceBinding(proof)
        w.connect(PrincipalGateway(home.gateway("fixture-a"), proof), binding); voiceSelect(w)
        val t = w.dictationAnchor(HomeLocale.RU)!!; w.beginDictation(t); w.finishDictation(t, "keep local")
        failing = true; w.send()
        assertEquals(0, home.sends); assertEquals("keep local", w.state.value.draft)
        assertEquals(VoiceDraftStatus.NOT_SAVED, w.state.value.voiceDraftStatus); assertTrue(journal.ids(binding.scope).isEmpty())
        failing = false; w.send(); assertEquals(1, home.sends); assertNull(memory.read())
    }
}

class VoiceSavedAnswerTest {
    @Test fun terminalHistoryAndOpenedDetailReadSameExactAnswerWithoutSendOrDraftMutation() = runTest {
        val home = FixtureHome(); val proof = voiceProof(); val binding = voiceBinding(proof)
        val w = Workspace(MemoryJournal()); w.connect(PrincipalGateway(home.gateway(proof.username), proof), binding)
        val row = voiceCompleted(w); w.editDraft("unsent")
        val ticket = w.answerTicket(row.id, AnswerSurface.HISTORY, HomeLocale.RU)!!
        assertEquals(row.reply, w.readAnswerForSpeech(ticket)); assertEquals(1, home.savedResultReads)
        assertEquals("unsent", w.state.value.draft)
        w.openSavedResult(binding.scope, ticket.target)
        assertFalse(w.matchesAnswer(ticket))
        val detail = w.answerTicket(row.id, AnswerSurface.DETAIL, HomeLocale.EN)!!
        assertEquals(row.reply, w.readAnswerForSpeech(detail))
        w.closeSavedResult(); assertFalse(w.matchesAnswer(detail)); assertEquals(3, home.savedResultReads); assertEquals(1, home.sends)
    }
    @Test fun changedBodyEvenWithSameReceiptMissingOrOfflineCannotBeSpoken() = runTest {
        val home = FixtureHome(); val base = home.gateway("fixture-a"); val w = Workspace(MemoryJournal())
        var fake = 0
        val gateway = object : MobileGateway by base {
            override suspend fun savedChat(target: TaskObservation): ChatRun {
                if (fake == 2) throw IOException("offline")
                if (fake == 3) throw HttpFailure(404)
                return base.savedChat(target).let { if (fake == 1) it.copy(reply = "not the same body") else it }
            }
        }
        w.connect(gateway); val row = voiceCompleted(w); val t = w.answerTicket(row.id, AnswerSurface.HISTORY, HomeLocale.EN)!!
        for (f in 1..3) { fake = f; assertNull(w.readAnswerForSpeech(t)); assertEquals(Notice.READ_UNAVAILABLE, w.state.value.notice) }
        fake = 0; assertEquals(row.reply, w.readAnswerForSpeech(t)); assertEquals(1, home.sends)
    }
    @Test fun pendingOrUnprovenOrForeignReceiptCannotMakePlaybackTicket() = runTest {
        val home = FixtureHome(); val w = Workspace(MemoryJournal()); w.connect(home.gateway("fixture-a")); voiceSelect(w)
        w.editDraft("pending"); w.send(); val row = w.state.value.history.single()
        assertNull(w.answerTicket(row.id, AnswerSurface.HISTORY, HomeLocale.RU)); assertEquals(0, home.savedResultReads)
        assertNull(w.answerTicket("f".repeat(32), AnswerSurface.HISTORY, HomeLocale.RU))
        w.readResult(row.id); w.readResult(row.id)
        val t = w.answerTicket(row.id, AnswerSurface.HISTORY, HomeLocale.RU)!!
        assertNull(w.readAnswerForSpeech(t.copy(target = t.target.copy(receipt = "0".repeat(64)))))
        assertEquals(0, home.savedResultReads)
    }
    @Test fun postBodyRevocationAndBindingChangeWithholdExactReply() = runTest {
        val home = FixtureHome(); val base = home.gateway("fixture-a")
        for (mode in 0..1) {
            var read = false
            val gateway = object : MobileGateway by base {
                override suspend fun account(): AccountView {
                    if (read && mode == 0) throw AccessLost()
                    return base.account().let { if (read) it.copy(journalScope = "f".repeat(64)) else it }
                }
                override suspend fun savedChat(target: TaskObservation) = base.savedChat(target).also { read = true }
            }
            val w = Workspace(MemoryJournal()); w.connect(gateway)
            val row = if (mode == 0) voiceCompleted(w) else w.state.value.history.single()
            val t = w.answerTicket(row.id, AnswerSurface.HISTORY, HomeLocale.RU)!!
            assertNull(w.readAnswerForSpeech(t)); assertNull(w.state.value.account)
            assertEquals(Notice.SIGN_IN_REQUIRED, w.state.value.notice)
        }
        assertEquals(1, home.sends)
    }
    @Test fun delayedBodyAfterSwitchCannotSpeakOrReopenAnyResult() = runTest {
        val home = FixtureHome(); val base = home.gateway("fixture-a")
        val arrived = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        val gateway = object : MobileGateway by base {
            override suspend fun savedChat(target: TaskObservation): ChatRun {
                val row = base.savedChat(target); arrived.complete(Unit); release.await(); return row
            }
        }
        val w = Workspace(MemoryJournal()); w.connect(gateway); val row = voiceCompleted(w)
        val ticket = w.answerTicket(row.id, AnswerSurface.HISTORY, HomeLocale.EN)!!
        val loading = launch { assertNull(w.readAnswerForSpeech(ticket)) }
        arrived.await(); w.connect(home.gateway("fixture-b")); release.complete(Unit); loading.join()
        assertEquals("fixture-b", w.state.value.account!!.username); assertFalse(w.matchesAnswer(ticket))
        assertEquals(1, home.sends); assertEquals(1, home.savedResultReads)
    }
}
