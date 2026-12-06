package com.luch.mobile

import android.os.Looper
import android.view.View
import android.view.ViewGroup
import androidx.compose.ui.InternalComposeUiApi
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.platform.ViewRootForTest
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.text.AnnotatedString
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import java.time.Duration

/** Drive the real Compose Activity/semantics without the device-only Espresso runner. */
@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
@RunWith(RobolectricTestRunner::class)
class NativeComposeSmokeTest {
    private fun root(view: View): ViewRootForTest? {
        if (view is ViewRootForTest) return view
        if (view is ViewGroup) for (i in 0 until view.childCount) root(view.getChildAt(i))?.let { return it }
        return null
    }

    @Test fun nativeActivityHasWorkingConversationAndTaskSurface() {
        val c = Robolectric.buildActivity(FixtureActivity::class.java).setup()
        try {
            val activity = c.get()
            val decor = activity.window.decorView
            fun advance() {
                shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
                decor.measure(View.MeasureSpec.makeMeasureSpec(411, View.MeasureSpec.EXACTLY),
                    View.MeasureSpec.makeMeasureSpec(891, View.MeasureSpec.EXACTLY))
                decor.layout(0, 0, 411, 891)
                root(decor)?.measureAndLayoutForTest()
                NativeTestWindows.layoutDialog(411, 891)
                shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
            }
            fun tree(node: SemanticsNode): List<SemanticsNode> = listOf(node) + node.children.flatMap(::tree)
            fun nodes(): List<SemanticsNode> {
                val compose = NativeTestWindows.activeRoot(decor) ?: error("Compose native view not created")
                return tree(compose.semanticsOwner.rootSemanticsNode)
            }
            fun has(node: SemanticsNode, text: String) =
                node.config.getOrNull(SemanticsProperties.Text)?.any { it.text == text } == true ||
                    node.config.getOrNull(SemanticsProperties.ContentDescription)?.contains(text) == true
            fun click(text: String) {
                fun available() = nodes().firstOrNull {
                    it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
                        it.config.getOrNull(SemanticsProperties.Disabled) == null && tree(it).any { child -> has(child, text) }
                }
                val until = System.nanoTime() + 5_000_000_000L
                while (available() == null && System.nanoTime() < until) { Thread.sleep(5); advance() }
                val button = available() ?: error("No active Compose action: $text")
                assertTrue(button.config[SemanticsActions.OnClick].action!!.invoke())
                advance()
            }
            advance()
            assertTrue(nodes().any { it.config.getOrNull(SemanticsProperties.TestTag) == "luch-full-wordmark" })
            assertTrue(nodes().any { has(it, "Offline fixture • synthetic data") })
            click("Choose conversation")
            click("ChatGPT conversation")
            val composer = nodes().first {
                it.config.getOrNull(SemanticsActions.SetText)?.action != null
            }
            assertTrue(composer.config[SemanticsActions.SetText].action!!.invoke(AnnotatedString("Native model")))
            advance()
            val until = System.nanoTime() + 5_000_000_000L
            while (nodes().any { has(it, "Send") && it.config.getOrNull(SemanticsProperties.Disabled) != null } &&
                System.nanoTime() < until) { Thread.sleep(5); advance() }
            click("Send")
            click("Read result")
            click("Read result")
            assertTrue(nodes().any { has(it, "Fixture result for: Native model") })
            click("History")
            click("Read saved file")
            assertTrue(nodes().any { has(it, "fixture-result.txt") })
            click("Account")
            click("Fixture B")
            click("Chat")
            assertFalse(nodes().any { has(it, "Fixture result for: Native model") })
        } finally {
            c.pause().stop().destroy()
        }
    }

}
