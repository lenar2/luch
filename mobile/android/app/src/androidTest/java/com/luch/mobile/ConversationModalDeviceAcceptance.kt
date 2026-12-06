package com.luch.mobile

import android.os.SystemClock
import android.view.KeyEvent
import android.view.MotionEvent
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** Actual device-only routing of a physical-coordinate tap to the native modal window manager.
 * Compiled separately; workstation fixtures do not certify physical Android keyboard/TalkBack. */
@RunWith(AndroidJUnit4::class)
class ConversationModalDeviceAcceptance {
    @get:Rule val compose = createAndroidComposeRule<FixtureActivity>()

    @Test fun outsideTapOnCoveredHistoryDismissesOnlyModalThenBackPreservesExactDraft() {
        compose.waitUntil(20_000) { compose.onAllNodes(hasTestTag("conversation-chooser") and isEnabled()).fetchSemanticsNodes().isNotEmpty() }
        val history = compose.onNodeWithTag("nav-tasks").fetchSemanticsNode().boundsInWindow.center
        val offset = IntArray(2)
        compose.runOnIdle { compose.activity.window.decorView.getLocationOnScreen(offset) }
        val draft = "Unsent exact native draft"
        compose.onNodeWithTag("composer").performTextInput(draft)
        compose.onNodeWithTag("conversation-chooser").performClick()
        compose.onNodeWithTag("conversation-sheet").assertExists()
        compose.onNodeWithTag("nav-tasks").assertDoesNotExist()
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val down = SystemClock.uptimeMillis()
        for (action in listOf(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP)) {
            MotionEvent.obtain(down, SystemClock.uptimeMillis(), action, history.x + offset[0], history.y + offset[1], 0).also {
                try { instrumentation.sendPointerSync(it) } finally { it.recycle() }
            }
        }
        compose.waitUntil(20_000) { compose.onAllNodesWithTag("conversation-sheet").fetchSemanticsNodes().isEmpty() }
        compose.onNodeWithTag("nav-chat").assertIsSelected()
        compose.onNodeWithTag("composer").assertTextContains(draft)
        compose.onNodeWithTag("conversation-chooser").performClick()
        instrumentation.sendKeyDownUpSync(KeyEvent.KEYCODE_BACK)
        compose.onNodeWithTag("conversation-sheet").assertDoesNotExist()
        compose.onNodeWithTag("nav-chat").assertIsSelected()
        compose.onNodeWithTag("composer").assertTextContains(draft)
        compose.onNodeWithTag("send").assertIsNotEnabled() // no route selected or task submitted
    }
}
