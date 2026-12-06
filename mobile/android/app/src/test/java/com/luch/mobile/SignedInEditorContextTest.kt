package com.luch.mobile

import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

/** Local UI actor. Only a destination change spends the editor anchor, not its contents. */
class SignedInEditorContextTest {
    @Test fun consecutiveLiveEditsKeepContextAndManageExactUnsentRecord() = runTest {
        val home = FixtureHome(); val gateway = home.gateway("fixture-a")
        val binding = NoticeBinding(gateway.account().journalScope, "b".repeat(64))
        val store = CountingDraftStore(); val pending = MemoryJournal()
        val w = Workspace(pending, voiceDraftStore = store)
        w.connect(gateway, binding)
        val dictation = w.dictationAnchor(HomeLocale.RU)!!
        assertTrue(w.beginDictation(dictation)); w.finishDictation(dictation, "Synthetic local seed")
        val current = w.state.value.signedInEditorAnchor(HomeLocale.RU)!!
        val initialRevision = w.state.value.composerRevision
        val edits = listOf("  Мой текст\nи", "  Мой текст\nи\u0306", "  Мой текст\nй🌿\n ", "", "  Final exact 🧑‍💻\n")
        for (text in edits) {
            assertTrue(w.editSignedInDraft(current, text))
            assertEquals(text, w.state.value.draft)
            assertEquals(current, w.state.value.signedInEditorAnchor(HomeLocale.RU))
        }
        assertTrue(w.state.value.composerRevision > initialRevision)
        // After the explicit clear the store might no longer be managed. Verify exact
        // ordinary text in the live workspace regardless; no task/provider mutation.
        assertTrue(pending.ids(binding.scope).isEmpty()); assertEquals(0, home.sends)
        w.refresh()
        assertEquals(current, w.state.value.signedInEditorAnchor(HomeLocale.RU))
        assertEquals(edits.last(), w.state.value.draft)
    }

    @Test fun routeAndExplicitPageOrLocaleRoundTripRejectOldEditorWithoutJournalWrite() = runTest {
        val device = Device("device-fixture-a", "Home device")
        val first = Conversation(device.id, "chatgpt", "conversation-fixture-a")
        val other = Conversation(device.id, "chatgpt", "conversation-fixture-a-2")
        val home = FixtureHome(conversationOptions = { linkedMapOf(device to listOf(first, other)) })
        val gateway = home.gateway("fixture-a")
        val binding = NoticeBinding(gateway.account().journalScope, "c".repeat(64))
        val store = CountingDraftStore(); val w = Workspace(MemoryJournal(), voiceDraftStore = store)
        w.connect(gateway, binding)
        val unselected = w.state.value.signedInEditorAnchor(HomeLocale.EN)!!
        w.loadConversations(); w.selectDevice(device)
        // Merely browsing the chooser doesn't change the committed editor destination.
        assertEquals(unselected, w.state.value.signedInEditorAnchor(HomeLocale.EN))
        w.selectConversation(first)
        val old = w.state.value.signedInEditorAnchor(HomeLocale.EN)!!
        val voice = w.dictationAnchor(HomeLocale.EN)!!
        assertTrue(w.beginDictation(voice)); w.finishDictation(voice, "Synthetic local seed")
        val draft = "  Exact text\nСтрока 🌿\n"
        assertTrue(w.editSignedInDraft(old, draft))
        assertEquals(draft, store.read()!!.text)
        val record = store.read(); val writes = store.writes; val erases = store.erases
        fun reject(anchor: SignedInEditorAnchor) {
            val before = w.state.value
            assertFalse(w.editSignedInDraft(anchor, "Synthetic old input"))
            assertEquals(before, w.state.value); assertEquals(record, store.read())
            assertEquals(writes, store.writes); assertEquals(erases, store.erases)
        }
        reject(unselected)
        w.selectConversation(other); reject(old)
        w.selectConversation(first); reject(old)
        val returned = w.state.value.signedInEditorAnchor(HomeLocale.EN)!!
        assertEquals(old.conversation, returned.conversation); assertNotEquals(old, returned)
        w.advanceComposerContext(); w.advanceComposerContext()
        reject(returned)
        val fresh = w.state.value.signedInEditorAnchor(HomeLocale.EN)!!
        assertTrue(w.editSignedInDraft(fresh, "$draft!")); assertEquals("$draft!", store.read()!!.text)
        assertEquals(0, home.sends)
    }

    @Test fun disconnectAndNewOwnerNeverReusePriorEditorContext() = runTest {
        val home = FixtureHome(); val w = Workspace(MemoryJournal())
        w.connect(home.gateway("fixture-a"))
        val old = w.state.value.signedInEditorAnchor(HomeLocale.RU)!!
        w.disconnect(); assertNull(w.state.value.signedInEditorAnchor(HomeLocale.RU))
        assertFalse(w.editSignedInDraft(old, "Synthetic old input"))
        w.connect(home.gateway("fixture-a"))
        val restored = w.state.value.signedInEditorAnchor(HomeLocale.RU)!!
        assertEquals(old.scope, restored.scope); assertNotEquals(old.epoch, restored.epoch)
        assertFalse(w.editSignedInDraft(old, "Synthetic old input"))
        assertTrue(w.editSignedInDraft(restored, "A's local draft"))
        w.connect(home.gateway("fixture-b"))
        val current = w.state.value.signedInEditorAnchor(HomeLocale.RU)!!
        assertNotEquals(old.scope, current.scope)
        assertTrue(w.editSignedInDraft(current, "B's exact local text 🌿"))
        val before = w.state.value
        assertFalse(w.editSignedInDraft(restored, "Synthetic stale input")); assertEquals(before, w.state.value)
        assertEquals(0, home.sends)
    }

    @Test fun localEditorDoesNotRequireProviderCapabilityOrNewGrant() = runTest {
        val home = FixtureHome(); val base = home.gateway("fixture-a")
        val unbound = object : MobileGateway by base {
            override suspend fun account() = base.account().copy(coreReady = false, capabilities = Capabilities())
        }
        val w = Workspace(MemoryJournal()); w.connect(unbound)
        val anchor = w.state.value.signedInEditorAnchor(HomeLocale.EN)!!
        assertTrue(w.editSignedInDraft(anchor, "  Local draft only 🌿\n"))
        assertEquals("  Local draft only 🌿\n", w.state.value.draft)
        assertFalse(w.state.value.canSend); assertEquals(0, home.sends)
    }

    private class CountingDraftStore : VoiceDraftStore {
        private var value: VoiceDraftRecord? = null
        var writes = 0; private set
        var erases = 0; private set
        override fun read() = value
        override fun write(record: VoiceDraftRecord?) { writes++; value = record }
        override fun erase(): Boolean { erases++; value = null; return true }
    }
}
