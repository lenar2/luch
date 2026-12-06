package com.luch.mobile

import org.junit.Assert.*
import org.junit.Test

class FirstIntentExampleTest {
    private fun owner(locale: HomeLocale = HomeLocale.RU, section: MobileDestination = MobileDestination.CHAT,
                      epoch: Long = 7, stage: SessionStage = SessionStage.GUEST) =
        firstIntentEntryOwner(NativeSessionState(stage, HomeSelection(section, locale)), WorkspaceState(epoch = epoch))!!
    private val original = "  Сравни условия\n\nMy own request 🌿  \n"

    @Test fun emptyOrWhitespaceFillsOnceIdenticalExampleIsANoOpInEachExplicitLocale() {
        for (locale in HomeLocale.entries) {
            val o = owner(locale); val draft = FirstIntentDraft()
            draft.chooseExample(o, "", o)
            assertEquals(firstUseCopy(locale).example, draft.text.value); assertNull(draft.exampleRequest.value)
            draft.chooseExample(o, draft.text.value, o)
            assertNull(draft.exampleRequest.value); assertEquals(firstUseCopy(locale).example, draft.text.value)
            draft.edit(" \n\t "); draft.chooseExample(o, draft.text.value, o)
            assertEquals(firstUseCopy(locale).example, draft.text.value); assertNull(draft.exampleRequest.value)
        }
    }

    @Test fun meaningfulTextIsBitExactUntilDeliberateCurrentReplacementCancelAndRepeatAreHarmless() {
        val o = owner(); val draft = FirstIntentDraft()
        draft.edit(original); draft.chooseExample(o, original, o)
        val first = draft.exampleRequest.value!!
        assertEquals(original, draft.text.value)
        draft.chooseExample(o, original, o); assertSame(first, draft.exampleRequest.value)
        draft.dismissExample(first); assertNull(draft.exampleRequest.value); assertEquals(original, draft.text.value)
        assertFalse(draft.replaceExample(first, o))
        draft.chooseExample(o, original, o); val next = draft.exampleRequest.value!!
        assertNotSame(first, next)
        draft.dismissExample(first); assertSame(next, draft.exampleRequest.value)
        assertFalse(draft.replaceExample(first, o)); assertEquals(original, draft.text.value)
        assertTrue(draft.replaceExample(next, o)); assertEquals(firstUseCopy(HomeLocale.RU).example, draft.text.value)
        assertNull(draft.exampleRequest.value); assertFalse(draft.replaceExample(next, o))
    }

    @Test fun newerEditIncludingReturnToSameTextAndStaleTriggerCannotBeReplaced() {
        val o = owner(); val draft = FirstIntentDraft()
        draft.edit(original); draft.chooseExample(o, original, o); val old = draft.exampleRequest.value!!
        draft.edit("different"); draft.edit(original)
        assertNull(draft.exampleRequest.value); assertFalse(draft.replaceExample(old, o)); assertEquals(original, draft.text.value)
        draft.chooseExample(o, "", o); assertNull(draft.exampleRequest.value) // cached empty shortcut
        draft.chooseExample(o, original, o); val next = draft.exampleRequest.value!!
        draft.edit("newer — exact\n"); assertFalse(draft.replaceExample(next, o))
        assertEquals("newer — exact\n", draft.text.value)
    }

    @Test fun localeSectionStageEpochAndOwnedWorkspaceInvalidateTheOldChoice() {
        val o = owner(); val draft = FirstIntentDraft()
        for (changed in listOf(owner(HomeLocale.EN), owner(section = MobileDestination.TASKS), owner(epoch = 8),
            owner(stage = SessionStage.SIGN_IN_REQUIRED), null)) {
            draft.edit(original); draft.chooseExample(o, original, o); val request = draft.exampleRequest.value!!
            assertFalse(draft.replaceExample(request, changed)); assertEquals(original, draft.text.value)
            draft.chooseExample(o, original, changed); assertNull(draft.exampleRequest.value)
            draft.chooseExample(o, original, o); val next = draft.exampleRequest.value!!
            draft.reconcileExample(changed); assertNull(draft.exampleRequest.value)
            assertFalse(draft.replaceExample(next, o)); assertEquals(original, draft.text.value)
        }
        val guest = o.session
        val account = AccountView("fixture-a", "scope-a", true, false, Capabilities(chat = true))
        assertNull(firstIntentEntryOwner(guest, WorkspaceState(account = account)))
        assertNull(firstIntentEntryOwner(guest, WorkspaceState(selectedConversation = Conversation("d", "chatgpt", "t"))))
        for (stage in SessionStage.entries - setOf(SessionStage.GUEST, SessionStage.SIGN_IN_REQUIRED))
            assertNull(firstIntentEntryOwner(guest.copy(stage = stage), WorkspaceState()))
    }

    @Test fun loginCancelVerifiedTransferAndAccountClearNeverRevivePendingExample() {
        val o = owner(); val draft = FirstIntentDraft(); draft.edit(original)
        draft.chooseExample(o, original, o); val request = draft.exampleRequest.value!!
        val start = NativeStart("s".repeat(43), "a".repeat(43), o.session.selection)
        draft.started(start); assertNull(draft.exampleRequest.value); assertFalse(draft.replaceExample(request, o))
        draft.cancel(); assertNull(draft.returned(start.state, true)); assertEquals(original, draft.text.value)
        draft.chooseExample(o, original, o); val previous = draft.exampleRequest.value!!
        draft.started(start); assertEquals(original, draft.returned(start.state, true)); assertEquals("", draft.text.value)
        assertFalse(draft.replaceExample(previous, o))
        draft.edit("new account's local draft"); draft.chooseExample(o, draft.text.value, o); val last = draft.exampleRequest.value!!
        draft.clear(); assertEquals("", draft.text.value); assertNull(draft.exampleRequest.value)
        assertFalse(draft.replaceExample(last, o))
    }
}
