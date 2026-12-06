package com.luch.mobile

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

class BrandNavigationContractTest {
    @Test fun firstUseUsesExactCanonicalBrowserEntriesLanguageAndOnlyEditableExamples() {
        assertEquals("https://luchone.com/", existingGuestEntry(HomeLocale.EN).toString())
        assertEquals("https://luchone.com/ru/", existingGuestEntry(HomeLocale.RU).toString())
        assertEquals("https://luchone.com/browser-bridge-v1/oauth/consent?entry=home&lang=ru", existingWebSignIn(HomeLocale.RU).toString())
        assertEquals("https://luchone.com/home/guest-browser/?lang=en", existingGuestBrowser(HomeLocale.EN).toString())
        assertEquals("What can LUCH do for you?", firstUseCopy(HomeLocale.EN).question)
        assertEquals("Что поручим LUCH?", firstUseCopy(HomeLocale.RU).question)
        assertTrue(firstUseCopy(HomeLocale.RU).example.contains("Не загружай никаких личных файлов"))
        assertTrue(firstUseCopy(HomeLocale.EN).example.contains("Do not upload personal files"))
        assertEquals(550, LuchBrand.principal.weight)
    }

    @Test fun initiallyTypedIntentTransfersOnlyMatchingVerifiedAttemptAndNeverAfterCancellationOrDuplicate() {
        val draft = FirstIntentDraft()
        val old = NativeStart("s".repeat(43), "a".repeat(43), HomeSelection())
        val next = NativeStart("x".repeat(43), "b".repeat(43), HomeSelection(locale = HomeLocale.RU))
        draft.edit("one local intent"); draft.started(old)
        assertNull(draft.returned(old.state, false)); assertEquals("one local intent", draft.text.value)
        draft.started(next)
        assertNull(draft.returned(old.state, true)); assertEquals("one local intent", draft.text.value)
        assertEquals("one local intent", draft.returned(next.state, true))
        assertNull(draft.returned(next.state, true)); assertEquals("", draft.text.value)
        draft.edit("another"); draft.started(old); draft.cancel(); assertNull(draft.returned(old.state, true))
        assertEquals("another", draft.text.value); draft.clear(); assertEquals("", draft.text.value)
    }

    @Test fun lastRouteRestoredOnlyAfterExistingReadbackAndNeverDispatches() = runTest {
        val home = FixtureHome(); val proof = voiceProof(); val binding = voiceBinding(proof)
        val store = MemoryConversationChoiceStore()
        val g = PrincipalGateway(home.gateway(proof.username), proof)
        val first = Workspace(MemoryJournal(), conversationChoices = store)
        first.connect(g, binding); assertNull(first.state.value.selectedConversation); assertNull(store.read())
        voiceSelect(first)
        val selected = first.state.value.selectedConversation!!
        assertEquals(ConversationChoice(binding, selected), store.read())
        first.editDraft("unsent"); first.loadConversations()
        assertEquals(selected, first.state.value.selectedConversation) // browsing, not silently retargeting
        assertEquals("unsent", first.state.value.draft); assertEquals(0, home.sends)
        val cold = Workspace(MemoryJournal(), conversationChoices = store)
        cold.connect(g, binding); assertEquals(selected, cold.state.value.selectedConversation)
        assertFalse(cold.state.value.canSend); assertEquals(0, home.sends)
        cold.purgeConversationChoice(binding.scope); assertNull(store.read())
    }

    @Test fun missingRouteSameProviderNewThreadUnavailableAndWrongSessionDoNotPickAnother() = runTest {
        val home = FixtureHome(); val proof = voiceProof(); val owner = voiceBinding(proof)
        val base = PrincipalGateway(home.gateway(proof.username), proof)
        val store = MemoryConversationChoiceStore(); val first = Workspace(MemoryJournal(), conversationChoices = store)
        first.connect(base, owner); voiceSelect(first)
        val saved = store.read()!!
        val different = object : MobileGateway by base {
            override suspend fun conversations(deviceId: String) = listOf(saved.route.copy(thread = "another-thread"))
        }
        val gone = Workspace(MemoryJournal(), conversationChoices = store); gone.connect(different, owner)
        assertNull(gone.state.value.selectedConversation); assertEquals("another-thread", gone.state.value.conversations.single().thread)
        val offline = object : MobileGateway by base {
            override suspend fun devices(): List<Device> = throw IOException("offline fixture")
        }
        val unavailable = Workspace(MemoryJournal(), conversationChoices = store); unavailable.connect(offline, owner)
        assertNull(unavailable.state.value.selectedConversation); assertFalse(unavailable.state.value.conversationRemembered)
        val replacement = voiceProof(session = "different-verifiable-session")
        val cold = Workspace(MemoryJournal(), conversationChoices = store)
        cold.connect(PrincipalGateway(home.gateway(replacement.username), replacement), voiceBinding(replacement))
        assertNull(cold.state.value.selectedConversation); assertNull(store.read()); assertEquals(0, home.sends)
    }

    @Test fun delayedRestoreAfterAccountSwitchOrPostBodyRevocationNeverRevealsOldRoute() = runTest {
        val home = FixtureHome(); val proof = voiceProof(); val owner = voiceBinding(proof)
        val base = PrincipalGateway(home.gateway(proof.username), proof)
        val store = MemoryConversationChoiceStore(); val initial = Workspace(MemoryJournal(), conversationChoices = store)
        initial.connect(base, owner); voiceSelect(initial)
        val saved = store.read()!!
        val seen = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        val slow = object : MobileGateway by base {
            override suspend fun conversations(deviceId: String): List<Conversation> {
                val data = base.conversations(deviceId); seen.complete(Unit); release.await(); return data
            }
        }
        val w = Workspace(MemoryJournal(), conversationChoices = store)
        val loading = launch { w.connect(slow, owner) }; seen.await()
        val other = voiceProof("fixture-b")
        w.connect(PrincipalGateway(home.gateway(other.username), other), voiceBinding(other))
        release.complete(Unit); loading.join()
        assertEquals("fixture-b", w.state.value.account!!.username); assertNull(w.state.value.selectedConversation)
        assertEquals(0, home.sends)
        store.write(saved); var revoked = false
        val revokes = object : MobileGateway by base {
            override suspend fun conversations(deviceId: String) = base.conversations(deviceId).also { revoked = true }
            override suspend fun account(): AccountView { if (revoked) throw AccessLost(); return base.account() }
        }
        val denied = Workspace(MemoryJournal(), conversationChoices = store); denied.connect(revokes, owner)
        assertNull(denied.state.value.account); assertNull(denied.state.value.selectedConversation)
    }

    @Test fun scrollFollowsFirstOrDeliberateRouteOnlyAndDoesNotInterruptOlderReading() {
        assertTrue(shouldFollowHistory(null, "start", false, false))
        assertTrue(shouldFollowHistory("a", "b", false, true))
        assertFalse(shouldFollowHistory("a", "b", false, false))
        assertFalse(shouldFollowHistory("a", "a", false, true))
        assertTrue(shouldFollowHistory("a", "b", true, false))
    }
}
