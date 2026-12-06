package com.luch.mobile

import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

/** Local UI actor/real existing fixture contract: no network or new task is part of a fill. */
class SignedInExampleContractTest {
    @Test fun liveBlankAndRevisionAreBothRequiredAndOnlyFreshLocalizedFillChangesText() = runTest {
        val fixture = FixtureHome(); val journal = MemoryJournal(); val w = Workspace(journal)
        w.connect(fixture.gateway("fixture-a"))
        val original = w.state.value.signedInExampleAnchor(HomeLocale.RU)!!
        val text = "  Мой текст\nExact Unicode 🌿\n"
        w.editDraft(text)
        val typed = w.state.value
        assertNull(typed.signedInExampleAnchor(HomeLocale.RU))
        assertFalse(w.fillSignedInExample(original)); assertEquals(typed, w.state.value)
        w.editDraft("")
        val cleared = w.state.value
        assertTrue(cleared.composerRevision > original.revision)
        assertFalse(w.fillSignedInExample(original)); assertEquals(cleared, w.state.value)
        val current = cleared.signedInExampleAnchor(HomeLocale.RU)!!
        assertTrue(w.fillSignedInExample(current)); assertEquals(firstUseCopy(HomeLocale.RU).example, w.state.value.draft)
        val filled = w.state.value
        assertFalse(w.fillSignedInExample(current)); assertEquals(filled, w.state.value)
        assertTrue(journal.ids(filled.account!!.journalScope).isEmpty()); assertEquals(0, fixture.sends)
    }

    @Test fun ownerRouteAndExplicitContextRoundTripsDoNotRecreateAnEarlierBlankAction() = runTest {
        val fixture = FixtureHome(); val w = Workspace(MemoryJournal())
        w.connect(fixture.gateway("fixture-a"))
        val unselected = w.state.value.signedInExampleAnchor(HomeLocale.EN)!!
        w.loadConversations(); w.selectDevice(w.state.value.devices.single()); w.selectConversation(w.state.value.conversations.single())
        val selected = w.state.value
        assertFalse(w.fillSignedInExample(unselected)); assertEquals(selected, w.state.value)
        val oldContext = selected.signedInExampleAnchor(HomeLocale.EN)!!
        // The same blank text and route after an explicit locale/page round trip do not
        // have the same action stamp, and a new observed blank action remains usable.
        w.advanceComposerContext(); w.advanceComposerContext()
        val returned = w.state.value
        assertEquals(selected.draft, returned.draft); assertEquals(selected.selectedConversation, returned.selectedConversation)
        assertFalse(w.fillSignedInExample(oldContext)); assertEquals(returned, w.state.value)
        val oldA = returned.signedInExampleAnchor(HomeLocale.EN)!!
        w.disconnect(); assertNull(w.state.value.signedInExampleAnchor(HomeLocale.EN)); assertFalse(w.fillSignedInExample(oldA))
        w.connect(fixture.gateway("fixture-b"))
        val b = w.state.value
        assertNotEquals(oldA.scope, b.account!!.journalScope)
        assertFalse(w.fillSignedInExample(oldA)); assertEquals(b, w.state.value)
        assertTrue(w.fillSignedInExample(b.signedInExampleAnchor(HomeLocale.EN)!!))
        assertEquals(firstUseCopy(HomeLocale.EN).example, w.state.value.draft); assertEquals(0, fixture.sends)
    }

    @Test fun rejectedOldActionDoesNotWriteOrEraseAnExistingManagedUnsentRecord() = runTest {
        val fixture = FixtureHome(); val gateway = fixture.gateway("fixture-a")
        val binding = NoticeBinding(gateway.account().journalScope, "b".repeat(64))
        val store = CountingDraftStore(); val journal = MemoryJournal()
        val w = Workspace(journal, voiceDraftStore = store)
        w.connect(gateway, binding)
        val old = w.state.value.signedInExampleAnchor(HomeLocale.EN)!!
        val dictation = w.dictationAnchor(HomeLocale.EN)!!
        assertTrue(w.beginDictation(dictation)); w.finishDictation(dictation, "Synthetic local voice text")
        w.editDraft("  My exact local edit\nСтрока 🌿\n")
        val before = w.state.value; val prior = store.read(); val writes = store.writes; val erases = store.erases
        assertEquals(before.draft, prior!!.text); assertEquals(binding, prior.binding)
        assertFalse(w.fillSignedInExample(old)); assertEquals(before, w.state.value)
        assertEquals(prior, store.read()); assertEquals(writes, store.writes); assertEquals(erases, store.erases)
        assertTrue(journal.ids(binding.scope).isEmpty()); assertEquals(0, fixture.sends)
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
