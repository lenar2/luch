package com.luch.mobile

import org.junit.Assert.*
import org.junit.Test

class FirstIntentReviewTest {
    private fun owner(locale: HomeLocale = HomeLocale.RU, section: MobileDestination = MobileDestination.CHAT,
                      epoch: Long = 7, stage: SessionStage = SessionStage.GUEST) =
        firstIntentEntryOwner(NativeSessionState(stage, HomeSelection(section, locale)), WorkspaceState(epoch = epoch))!!
    private val original = "  Сохранить моё задание\n\nExact draft 🌿  "

    @Test fun deliberateBlankFillAndIdenticalExampleReviewOnlyAreOneShotForEachLocale() {
        for (locale in HomeLocale.entries) {
            val o = owner(locale); val draft = FirstIntentDraft()
            val example = firstUseCopy(locale).example
            draft.chooseExample(o, "", o)
            val first = draft.exampleReview.value!!
            assertEquals(example, draft.text.value); assertNull(draft.exampleRequest.value)
            assertEquals(example, first.example); assertTrue(draft.reviewCurrent(first, o))
            draft.chooseExample(o, example, o)
            val second = draft.exampleReview.value!!
            assertNotSame(first, second); assertEquals(first.revision, second.revision) // no text rewrite
            assertFalse(draft.finishReview(first, o)); assertSame(second, draft.exampleReview.value)
            assertTrue(draft.finishReview(second, o)); assertNull(draft.exampleReview.value)
            assertFalse(draft.finishReview(second, o)); assertEquals(example, draft.text.value)
            draft.edit(" \n\t "); draft.chooseExample(o, " \n\t ", o)
            assertTrue(draft.reviewCurrent(draft.exampleReview.value!!, o))
        }
    }

    @Test fun confirmationDoesNotMoveViewportUntilMatchingReplacementAndCancelIsNoOp() {
        val o = owner(); val draft = FirstIntentDraft()
        draft.edit(original); draft.chooseExample(o, original, o)
        val cancelled = draft.exampleRequest.value!!
        assertNull(draft.exampleReview.value); assertEquals(original, draft.text.value)
        draft.dismissExample(cancelled); assertNull(draft.exampleReview.value)
        assertFalse(draft.replaceExample(cancelled, o)); assertEquals(original, draft.text.value)
        draft.chooseExample(o, original, o); val current = draft.exampleRequest.value!!
        assertFalse(draft.replaceExample(cancelled, o)); assertNull(draft.exampleReview.value)
        assertTrue(draft.replaceExample(current, o))
        val review = draft.exampleReview.value!!
        assertTrue(draft.reviewCurrent(review, o)); assertEquals(firstUseCopy(HomeLocale.RU).example, draft.text.value)
        assertFalse(draft.replaceExample(current, o)); assertSame(review, draft.exampleReview.value)
        assertTrue(draft.finishReview(review, o)); assertFalse(draft.reviewCurrent(review, o))
    }

    @Test fun newEditAndContextChangeFenceLatePresentationIncludingEditAwayAndBack() {
        val o = owner(); val draft = FirstIntentDraft(); draft.chooseExample(o, "", o)
        val old = draft.exampleReview.value!!; val sample = draft.text.value
        draft.edit(original); draft.edit(sample)
        assertNull(draft.exampleReview.value); assertFalse(draft.finishReview(old, o))
        for (changed in listOf(owner(HomeLocale.EN), owner(section = MobileDestination.TASKS), owner(epoch = 8),
            owner(stage = SessionStage.SIGN_IN_REQUIRED), null)) {
            draft.chooseExample(o, sample, o); val review = draft.exampleReview.value!!
            assertFalse(draft.reviewCurrent(review, changed)); assertFalse(draft.finishReview(review, changed))
            draft.reconcileExample(changed); assertNull(draft.exampleReview.value)
            assertFalse(draft.finishReview(review, o)); assertEquals(sample, draft.text.value)
            draft.chooseExample(o, sample, changed); assertNull(draft.exampleReview.value)
        }
        draft.chooseExample(o, sample, o)
        val start = NativeStart("s".repeat(43), "a".repeat(43), o.session.selection)
        val beforeSignIn = draft.exampleReview.value!!
        draft.started(start); assertNull(draft.exampleReview.value); assertFalse(draft.finishReview(beforeSignIn, o))
        draft.cancel(); assertEquals(sample, draft.text.value)
        draft.chooseExample(o, sample, o); val beforeClear = draft.exampleReview.value!!
        draft.clear(); assertNull(draft.exampleReview.value); assertFalse(draft.finishReview(beforeClear, o))
    }
}
