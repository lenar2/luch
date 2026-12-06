package com.luch.mobile

import android.content.ClipboardManager
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Rule
import org.junit.Test
import org.junit.Assert.assertEquals
import org.junit.runner.RunWith

/** Native instrumented user flow, run on an Android device/emulator, not required by JVM tests. */
@RunWith(AndroidJUnit4::class)
class MobileUiAcceptance {
    @get:Rule val compose = createAndroidComposeRule<FixtureActivity>()

    private fun waitForText(text: String) {
        compose.waitUntil(20_000) { compose.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty() }
    }
    private fun waitForEnabled(text: String) {
        compose.waitUntil(20_000) { compose.onAllNodes(hasText(text) and isEnabled()).fetchSemanticsNodes().isNotEmpty() }
    }

    @Test fun nativeChatToSavedResultThenAccountIsolation() {
        waitForEnabled("Choose conversation")
        compose.onNodeWithText("Choose conversation").performClick()
        waitForEnabled("ChatGPT conversation")
        compose.onNodeWithText("ChatGPT conversation").performClick()
        compose.onNodeWithTag("composer").performTextInput("Native acceptance")
        compose.onNodeWithTag("send").assertIsEnabled().performClick()
        repeat(2) {
            if (compose.onAllNodesWithText("Read result").fetchSemanticsNodes().isNotEmpty())
                compose.onNodeWithText("Read result").performClick()
        }
        waitForText("Fixture result for: Native acceptance")
        compose.onNodeWithText("Saved answer").assertIsDisplayed()
        compose.onNodeWithText("Copy").assertIsEnabled().performClick()
        waitForText("Copied")
        compose.runOnIdle {
            assertEquals("Fixture result for: Native acceptance", compose.activity.getSystemService(ClipboardManager::class.java)
                .primaryClip!!.getItemAt(0).text.toString())
        }
        compose.onNodeWithTag("nav-tasks").performClick()
        waitForEnabled("Read saved file")
        compose.onNodeWithText("Read saved file").performClick()
        waitForText("fixture-result.txt")
        compose.onNodeWithText("Save").assertIsEnabled()
        compose.onNodeWithText("Share").assertIsEnabled()
        compose.onNodeWithTag("profile").performClick()
        compose.onNodeWithText("Fixture B").performClick()
        compose.onNodeWithText("Fixture B").assertIsSelected()
        compose.onNodeWithTag("nav-chat").performClick()
        waitForEnabled("Choose conversation")
        compose.onNodeWithText("Fixture result for: Native acceptance").assertDoesNotExist()
        compose.onNodeWithTag("send").assertIsNotEnabled()
    }

}
