package com.luch.mobile

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Rule
import org.junit.Test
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
        waitForEnabled("Load conversations")
        compose.onNodeWithText("Load conversations").performClick()
        waitForEnabled("Fixture device")
        compose.onNodeWithText("Fixture device").performClick()
        waitForEnabled("chatgpt · conversation-fixture-a")
        compose.onNodeWithText("chatgpt · conversation-fixture-a").performClick()
        compose.onNodeWithTag("composer").performTextInput("Native acceptance")
        compose.onNodeWithTag("send").assertIsEnabled().performClick()
        repeat(2) {
            if (compose.onAllNodesWithText("Read result").fetchSemanticsNodes().isNotEmpty())
                compose.onNodeWithText("Read result").performClick()
        }
        waitForText("Fixture result for: Native acceptance")
        compose.onNodeWithText("Saved fixture receipt").assertIsDisplayed()
        compose.onNodeWithText("Tasks").performClick()
        waitForEnabled("Read saved file")
        compose.onNodeWithText("Read saved file").performClick()
        waitForText("fixture-result.txt")
        compose.onNodeWithText("Save").assertIsEnabled()
        compose.onNodeWithText("Share").assertIsEnabled()
        compose.onNodeWithText("Account").performClick()
        compose.onNodeWithText("Fixture B").performClick()
        compose.onNodeWithText("Chat").performClick()
        waitForEnabled("Load conversations")
        compose.onNodeWithText("fixture-b").assertIsDisplayed()
        compose.onNodeWithText("Fixture result for: Native acceptance").assertDoesNotExist()
        compose.onNodeWithTag("send").assertIsNotEnabled()
    }

}
