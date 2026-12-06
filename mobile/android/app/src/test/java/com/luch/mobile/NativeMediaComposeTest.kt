package com.luch.mobile

import android.content.Context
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
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.io.File
import java.time.Duration

// Separate API 35 sandbox for M2; M1's original native UI acceptance remains on API 34.
@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class NativeMediaComposeTest {
    private fun root(view: View): ViewRootForTest? {
        if (view is ViewRootForTest) return view
        if (view is ViewGroup) for (i in 0 until view.childCount) root(view.getChildAt(i))?.let { return it }
        return null
    }

    @Test fun incomingShareStagesActualBytesBlocksSendAndRestoresOnlySameAccount() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val localRoot = File(context.noBackupFilesDir, "mobile-media-m2")
        localRoot.deleteRecursively()
        val c = Robolectric.buildActivity(FixtureActivity::class.java).setup()
        var prepared: PreparedShare? = null
        try {
            val decor = c.get().window.decorView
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
            fun nodes() = tree(NativeTestWindows.activeRoot(decor)!!.semanticsOwner.rootSemanticsNode)
            fun text(node: SemanticsNode, value: String, contains: Boolean = false) =
                node.config.getOrNull(SemanticsProperties.Text)?.any { if (contains) it.text.contains(value) else it.text == value } == true
            fun shown(value: String, contains: Boolean = false) = nodes().any { text(it, value, contains) }
            fun waitFor(condition: () -> Boolean) {
                val end = System.nanoTime() + 5_000_000_000L
                do {
                    advance()
                    if (condition()) return
                    Thread.sleep(5)
                } while (System.nanoTime() < end)
                assertTrue("native fixture semantics did not settle", condition())
            }
            fun action(value: String): SemanticsNode? = nodes().firstOrNull {
                it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
                    tree(it).any { n -> text(n, value) || n.config.getOrNull(SemanticsProperties.ContentDescription)?.contains(value) == true }
            }
            fun enabled(value: String) = action(value)?.let { it.config.getOrNull(SemanticsProperties.Disabled) == null } == true
            fun click(value: String) {
                waitFor { enabled(value) }
                assertTrue(action(value)!!.config[SemanticsActions.OnClick].action!!.invoke())
                advance()
            }
            advance()
            click("Choose conversation"); click("ChatGPT conversation")
            val composer = nodes().first { it.config.getOrNull(SemanticsActions.SetText)?.action != null }
            composer.config[SemanticsActions.SetText].action!!.invoke(AnnotatedString("Use selected document"))
            waitFor { enabled("Send") }
            val bytes = byteArrayOf(0, 1, -1, 42)
            refreshFixtureProvider(context)
            prepared = prepareArtifactShare(context, Artifact("a348b9b6-bb07-4d58-ae8a-5e378c7cc2e6", "M2-selected.pdf", bytes))
            c.newIntent(prepared!!.intent)
            click("Add to draft")
            waitFor { enabled("Review files") && !enabled("Send") &&
                runCatching { MediaStageStore(localRoot).recover(MediaScope.fixture("fixture-a")).single().ref != null }.getOrDefault(false) }
            assertFalse(enabled("Send"))
            click("Review files")
            waitFor { shown("M2-selected.pdf") && shown("Saved on this device", true) }
            assertTrue(shown("Files are saved on this device. Sending attachments isn’t available yet. Remove them to send text."))
            click("Back to draft")
            val ref = MediaStageStore(localRoot).recover(MediaScope.fixture("fixture-a")).single().ref!!
            assertEquals(sha256(bytes), ref.sha256)
            click("Account"); click("Fixture B")
            waitFor { action("Fixture B")?.config?.getOrNull(SemanticsProperties.Selected) == true }
            click("Chat")
            waitFor { !shown("M2-selected.pdf") && !enabled("Review files") }
            assertTrue(MediaStageStore(localRoot).recover(MediaScope.fixture("fixture-b")).isEmpty())
            click("Account"); click("Fixture A"); click("Chat")
            click("Review files")
            waitFor { shown("M2-selected.pdf") && shown("Saved on this device", true) }
            click("Remove")
            waitFor { NativeTestWindows.dialog() == null && !enabled("Review files") &&
                !shown("M2-selected.pdf") && MediaStageStore(localRoot).recover(MediaScope.fixture("fixture-a")).isEmpty() }
        } finally {
            prepared?.discard()
            c.pause().stop().destroy()
            localRoot.deleteRecursively()
        }
    }
}
