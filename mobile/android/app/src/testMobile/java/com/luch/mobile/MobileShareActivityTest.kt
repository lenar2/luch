package com.luch.mobile

import android.content.Intent
import android.os.Looper
import android.view.View
import android.view.ViewGroup
import androidx.compose.runtime.snapshots.Snapshot
import androidx.compose.ui.InternalComposeUiApi
import androidx.compose.ui.platform.ViewRootForTest
import androidx.compose.ui.semantics.*
import java.time.Duration
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.shadows.ShadowDialog

/** Exercise the real Activity and its native confirmation sheet. Robolectric
 * replaces WebView. This test never loads a remote account or sends a task. */
@OptIn(InternalComposeUiApi::class, androidx.compose.ui.ExperimentalComposeUiApi::class)
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk=[35],qualifiers="en-rUS-w390dp-h844dp-port-mdpi")
class MobileShareActivityTest {
    private fun root(view:View):ViewRootForTest? {
        if(view is ViewRootForTest) return view
        if(view is ViewGroup) for(i in 0 until view.childCount) root(view.getChildAt(i))?.let { return it }
        return null
    }
    private fun contents(decor:View):List<SemanticsNode> {
        repeat(4) {
            Snapshot.sendApplyNotifications()
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
            decor.measure(View.MeasureSpec.makeMeasureSpec(390,View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(844,View.MeasureSpec.EXACTLY))
            decor.layout(0,0,390,844)
            root(decor)?.measureAndLayoutForTest()
        }
        fun tree(n:SemanticsNode):List<SemanticsNode> = listOf(n)+n.children.flatMap(::tree)
        return tree(requireNotNull(root(decor)).semanticsOwner.rootSemanticsNode)
    }
    @Test fun explicitShareCanBeCancelledAndReopenedWithoutDuplicatingTheDraft() {
        val map="geo:51.1,13.2"
        fun share()=Intent(Intent.ACTION_SEND).setType("text/uri-list").putExtra(Intent.EXTRA_TEXT,map)
        val controller=Robolectric.buildActivity(MobileActivity::class.java,share()).setup()
        try {
            val activity=controller.get()
            fun draft()=contents(activity.window.decorView)
                .single { it.config.getOrNull(SemanticsProperties.TestTag)=="goal" }
                .config[SemanticsProperties.EditableText].text
            fun choose(text:String) {
                val window=requireNotNull(ShadowDialog.getLatestDialog().window)
                val nodes=contents(window.decorView)
                fun labelled(n:SemanticsNode,label:String) =
                    n.config.getOrNull(SemanticsProperties.Text)?.any { it.text==label }==true
                assertTrue(nodes.any { labelled(it,map) })
                val button=nodes.single { labelled(it,text) && it.config.contains(SemanticsActions.OnClick) }
                assertTrue(button.config[SemanticsActions.OnClick].action!!.invoke())
            }
            assertEquals("",draft())
            choose("Cancel")
            assertEquals("",draft())
            repeat(2) { index ->
                controller.newIntent(share())
                assertEquals(if(index==0) "" else map,draft())
                choose("Add")
                assertEquals(map,draft())
                assertEquals(Intent.ACTION_MAIN,activity.intent.action)
            }
        } finally { controller.pause().stop().destroy() }
    }
}
