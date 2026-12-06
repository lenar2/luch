package com.luch.mobile

import android.content.Context
import android.content.res.Configuration
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** Positive existing-control witness: no application layout change is needed at 200%. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk=[35],application=NativeVoiceTestApplication::class,qualifiers="w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeM25PhoneReachabilityTest : NativeM24Harness() {
    private fun id(n:Int)="b"+n.toString(16).padStart(31,'0')
    private fun carrier(n:Int)="b5f00000-bb07-4d58-ae8a-${n.toString(16).padStart(12,'0')}"

    @Test fun exactLastOriginalIsIndividuallyReadableAtRussianPhoneTwoHundredPercent() {
        requireFixture("fairness")
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale=2f },app.resources.displayMetrics)
        val saved=app.signedIn("fixture-b",HomeSelection(MobileDestination.TASKS,HomeLocale.RU))
        val parent=Robolectric.buildActivity(SessionActivity::class.java).setup()
        val wire=M24HomeTransport('b')
        try {
            val ui=Ui(parent.get(),320,720);val model=model(ui)
            ready(ui,model,"fixture-b")
            val prefs=app.getSharedPreferences("opaque-pending-ids",Context.MODE_PRIVATE)
            val scope=saved.proof.scopeKey
            val ids=(1..26).map(::id).toSet()
            val admitted=(2..26 step 2).map { "${id(it)}:${carrier(it)}" }.toSet()
            assertTrue(prefs.edit().putStringSet(scope,ids).putStringSet("admitted:$scope",admitted).commit())
            attach(ui,model,wire,saved.proof)
            settled(ui,model)
            val target=id(26)
            val index=model.workspace.state.value.chatRecoveryIds.sorted().indexOf(target)+1
            assertTrue(index>0)
            fun visible(tag:String)=ui.tag(tag)?.let { n -> n.boundsInRoot.width>0 && n.boundsInRoot.height>0 &&
                n.boundsInRoot.top>=0 && n.boundsInRoot.bottom<=ui.height.toFloat() &&
                n.config.getOrNull(SemanticsProperties.Disabled)==null }==true
            fun scrollTo(tag:String) {
                if(!visible(tag)) {
                    val list=ui.nodes().first { it.config.getOrNull(SemanticsActions.ScrollToIndex)?.action!=null }
                    assertTrue(list.config[SemanticsActions.ScrollToIndex].action!!.invoke(index))
                    repeat(5) { frame(ui) }
                    repeat(6) { if(!visible(tag)) scrollLive(ui,140f) }
                }
                await(ui,"phone visible $tag") { visible(tag) }
            }
            scrollTo("recover-chat-details-$target")
            clickLive(ui,"recover-chat-details-$target")
            await(ui,"phone original identity") { ui.shown(target) }
            rasterLive(ui,"m25-ru-320x720-font200-tail-details")
            scrollTo("recover-chat-$target")
            rasterLive(ui,"m25-ru-320x720-font200-tail-check")
            val before=wire.requests.count { it.first=="home/api/core/chats/result" && it.second==target }
            clickLive(ui,"recover-chat-$target");settled(ui,model)
            val row=model.workspace.state.value.history.single { it.id==target }
            assertTrue(row.isProven);assertEquals(carrier(26),row.carrierId)
            assertEquals("M25 b verified original 26",row.reply)
            assertEquals(before+1,wire.requests.count { it.first=="home/api/core/chats/result" && it.second==target })
            assertEquals(ids-target,prefs.getStringSet(scope,emptySet()).orEmpty().toSet())
            noDispatch(wire)
            println("M25_PHONE exact=$target carrier=${row.carrierId} originalMarkers=25 readDelta=1 reachable=true")
        } finally {parent.pause().stop().destroy();app.vault.erase();app.voiceDraftStore.erase()}
    }
}
