package com.luch.mobile

import org.junit.Assert.*
import org.junit.Test

class FirstIntentEditorPresentationTest {
    private fun owner(locale: HomeLocale = HomeLocale.RU, epoch: Long = 7) =
        firstIntentEntryOwner(NativeSessionState(SessionStage.GUEST, HomeSelection(MobileDestination.CHAT, locale)), WorkspaceState(epoch = epoch))!!
    private val original = "  Сохранить моё задание\n\nExact draft 🌿  "

    @Test fun onlySuccessfulConfirmedReplacementStartsOneFreshInnerEditor() {
        for (locale in HomeLocale.entries) {
            val owner = owner(locale); val draft = FirstIntentDraft()
            val sample = firstUseCopy(locale).example
            draft.edit(original); draft.chooseExample(owner, original, owner)
            val request = draft.exampleRequest.value!!
            assertEquals(0L, draft.editorGeneration.value)
            assertTrue(draft.replaceExample(request, owner))
            val review = draft.exampleReview.value!!
            assertEquals(1L, draft.editorGeneration.value); assertEquals(1L, review.editorGeneration)
            assertFalse(draft.replaceExample(request, owner)); assertEquals(1L, draft.editorGeneration.value)
            assertTrue(draft.finishReview(review, owner)); assertEquals(1L, draft.editorGeneration.value)
            draft.chooseExample(owner, sample, owner)
            assertEquals(1L, draft.exampleReview.value!!.editorGeneration)
            draft.edit("$sample!"); draft.edit(original)
            assertEquals(1L, draft.editorGeneration.value)
            draft.chooseExample(owner, original, owner)
            assertTrue(draft.replaceExample(draft.exampleRequest.value!!, owner))
            assertEquals(2L, draft.editorGeneration.value)
        }
    }

    @Test fun cancelledStaleAndForeignReplacementCannotChangeEditorIdentityOrExactDraft() {
        val o = owner(); val draft = FirstIntentDraft(); draft.edit(original)
        draft.chooseExample(o, original, o); val dismissed = draft.exampleRequest.value!!
        draft.dismissExample(dismissed)
        assertFalse(draft.replaceExample(dismissed, o)); assertEquals(original, draft.text.value)
        for (other in listOf(owner(epoch = 8), owner(HomeLocale.EN), null)) {
            draft.chooseExample(o, original, o)
            assertFalse(draft.replaceExample(draft.exampleRequest.value!!, other))
            assertEquals(0L, draft.editorGeneration.value); assertEquals(original, draft.text.value)
            assertNull(draft.exampleReview.value)
        }
        draft.chooseExample(o, original, o); val edited = draft.exampleRequest.value!!
        draft.edit("$original!"); draft.edit(original)
        assertFalse(draft.replaceExample(edited, o)); assertEquals(0L, draft.editorGeneration.value)
        assertEquals(original, draft.text.value)
    }

    @Test fun blankFillReviewAcknowledgementAndOrdinaryEditsNeverResetTheRetainedEditor() {
        val owner = owner(); val draft = FirstIntentDraft()
        draft.edit("  \n"); draft.chooseExample(owner, draft.text.value, owner)
        val review = draft.exampleReview.value!!
        assertEquals(0L, review.editorGeneration); assertTrue(draft.finishReview(review, owner))
        draft.chooseExample(owner, draft.text.value, owner)
        assertEquals(0L, draft.exampleReview.value!!.editorGeneration)
        draft.edit(original); draft.cancel(); assertEquals(original, draft.text.value)
        draft.clear(); assertEquals("", draft.text.value); assertEquals(0L, draft.editorGeneration.value)
    }
}
