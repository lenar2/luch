package com.luch.mobile

import android.content.ClipboardManager
import android.widget.Magnifier
import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.LocalTextToolbar
import androidx.compose.ui.platform.TextToolbar
import androidx.compose.ui.platform.TextToolbarStatus
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.unit.dp
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements

/** Record only the floating menu's callbacks. Compose itself selects the real rendered text and
 * invokes its clipboard handler. No fabricated selected span or simulated clipboard success. */
private class RecordedSelectionToolbar : TextToolbar {
    override var status = TextToolbarStatus.Hidden
        private set
    var copy: (() -> Unit)? = null
        private set
    override fun showMenu(rect: Rect, onCopyRequested: (() -> Unit)?, onPasteRequested: (() -> Unit)?,
                          onCutRequested: (() -> Unit)?, onSelectAllRequested: (() -> Unit)?) {
        status = TextToolbarStatus.Shown; copy = onCopyRequested
        assertNull(onPasteRequested); assertNull(onCutRequested)
    }
    override fun hide() { status = TextToolbarStatus.Hidden; copy = null }
}

/** Host Android has no hardware-backed Magnifier popup Surface. Suppress only that decorative
 * system lens; Compose's selection, gestures, menu callbacks, gate and ClipboardManager stay real. */
@Implements(Magnifier::class)
class SurfaceLessReplyMagnifier {
    @Implementation fun show(sourceCenterX: Float, sourceCenterY: Float) = Unit
    @Implementation fun show(sourceCenterX: Float, sourceCenterY: Float, magnifierCenterX: Float, magnifierCenterY: Float) = Unit
    @Implementation fun update() = Unit
    @Implementation fun dismiss() = Unit
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w390dp-h844dp-port-mdpi",
    shadows = [SurfaceLessReplyMagnifier::class])
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeSavedReplySelectionTest {
    @get:Rule val compose = createAndroidComposeRule<ComponentActivity>()

    @Test fun longPressOfRealNativeReplyRoutesSelectedWordThroughFreshGateBeforeClipboardWrite() {
        val answer = "Exact\nSaved text 🌿"
        val ticket = answerVoiceTicket(answer, HomeLocale.EN)
        val exports = AnswerExportGate { it == ticket }
        var request: AnswerExportRequest? = null
        val toolbar = RecordedSelectionToolbar()
        val activity = compose.activity
        val clipboard = activity.getSystemService(ClipboardManager::class.java)
        compose.runOnIdle {
            writeSensitiveText(activity, "untouched")
        }
        compose.setContent {
            LuchTheme {
                CompositionLocalProvider(LocalTextToolbar provides toolbar) {
                    Box(Modifier.fillMaxSize().padding(40.dp)) {
                        SelectableSavedReplyText(ticket, answer, Modifier.testTag("selected-reply")) { t, action, selected ->
                            request = exports.begin(t, action, selected)
                        }
                    }
                }
            }
        }
        compose.onNodeWithTag("selected-reply").performTouchInput { longClick(position = Offset(12f, 10f)) }
        compose.waitUntil(5_000) { toolbar.copy != null }
        compose.runOnIdle {
            assertNull(request); assertEquals("untouched", clipboard.primaryClip!!.getItemAt(0).text)
            toolbar.copy!!.invoke()
            assertEquals("Exact", request?.selection)
            assertEquals(AnswerExportPhase.VERIFYING, exports.state.value.phase)
            assertEquals("untouched", clipboard.primaryClip!!.getItemAt(0).text)
            exports.finish(request!!, answer) { action, selected -> deliverSavedAnswer(activity, action, selected) }
            assertEquals("Exact", clipboard.primaryClip!!.getItemAt(0).text)
            assertEquals(AnswerExportPhase.COPIED, exports.state.value.phase)
        }
    }
}
