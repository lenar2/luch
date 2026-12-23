package com.luch.mobile

import android.graphics.Bitmap
import android.graphics.Canvas
import android.net.Uri
import android.os.Looper
import android.view.View
import android.view.ViewGroup
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.ViewRootForTest
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.unit.Density
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.time.Duration

@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk=[35],qualifiers="w390dp-h844dp-port-mdpi")
class MobileHomeTest {
    private fun root(v:View):ViewRootForTest? {
        if(v is ViewRootForTest)return v
        if(v is ViewGroup) for(i in 0 until v.childCount)root(v.getChildAt(i))?.let{return it}
        return null
    }
    private fun tree(n:SemanticsNode):List<SemanticsNode> = listOf(n)+n.children.flatMap(::tree)
    @Test fun shareIsIdempotentAfterAnInterruptedWrite() {
        val link="https://maps.app.goo.gl/example"
        val combined=mergeSharedDraft("Route",link)
        assertEquals("Route\n$link",combined)
        assertEquals(combined,mergeSharedDraft(combined,link))
        assertEquals(link,mergeSharedDraft("",link))
    }
    @Test fun pagesRequireSameOwnerAndConsistentVersions() {
        val row=GoalRow("one","Trip","VERIFIED","Bag","telegram","1")
        val view=HomeFeed("ready","mine","demo",listOf(row),cursor="A",filesAvailable=false)
        val next=view.copy(rows=listOf(row,row.copy(id="two")),cursor="B")
        val full=view.append(next)
        assertEquals(listOf("one","two"),full.rows.map { it.id })
        assertFalse(full.filesAvailable)
        assertEquals("conflict",full.append(view).status)
        assertEquals("conflict",view.append(next.copy(rows=listOf(row.copy(version="2")))).status)
        assertEquals("changed",view.append(next.copy(user="another")).status)
        assertEquals("changed",view.append(next.copy(scope="elsewhere")).status)
        assertTrue(view.append(HomeFeed("guest")).rows.isEmpty())
    }
    @Test fun exactOrigin() {
        assertTrue(homeOrigin(Uri.parse("https://luchone.com/home/")))
        listOf("https://luchone.com.evil","https://name@luchone.com","http://luchone.com","https://luchone.com:123")
            .forEach { assertFalse(homeOrigin(Uri.parse(it))) }
    }
    @Test fun removeSavedResultOnDeleteAndRejectStaleReappearance() {
        val old=GoalRow("old","Trip","VERIFIED","ticket","telegram","1")
        val page=HomeFeed("ready","mine","demo",listOf(old),cursor="A")
        val removed=page.append(page.copy(rows=emptyList(),cursor="B",removed=setOf("old")))
        assertTrue(removed.rows.isEmpty())
        assertEquals("conflict",removed.append(page.copy(cursor="C")).status)
    }
    @Test fun shareTakesExplicitMapOnlyOnce() {
        val link="https://maps.app.goo.gl/example"
        val send=android.content.Intent(android.content.Intent.ACTION_SEND).apply {
            type="text/uri-list"
            clipData=android.content.ClipData.newRawUri("Map",Uri.parse(link))
            putExtra(android.content.Intent.EXTRA_TEXT,"Встреча\n$link")
        }
        assertEquals("Встреча\n$link",sharedContent(send))
        send.removeExtra(android.content.Intent.EXTRA_TEXT)
        assertEquals(link,sharedContent(send))
        send.clipData=android.content.ClipData.newRawUri("Map",Uri.parse("geo:51.1,13.2"))
        assertEquals("geo:51.1,13.2",sharedContent(send))
        send.clipData=android.content.ClipData.newRawUri("Map",Uri.parse("http://example.com/map"))
        assertEquals("http://example.com/map",sharedContent(send))
        for (u in listOf("file:///private.txt","content://other/b","https://user@example.com/")) {
            send.clipData=android.content.ClipData.newRawUri("Map",Uri.parse(u))
            assertNull(sharedContent(send))
        }
    }

    @Test fun connectedButBlocked() {
        val controller=Robolectric.buildActivity(ComponentActivity::class.java).setup()
        try {
            val activity=controller.get()
            var feed by mutableStateOf(HomeFeed("guest"))
            var scale by mutableFloatStateOf(1f)
            var draft by mutableStateOf("")
            var section by mutableIntStateOf(0)
            var route=""
            var sends=0
            var pages=0
            var reads=0
            activity.setContent {
                CompositionLocalProvider(LocalDensity provides Density(1f,scale)) {
                    LuchTheme {
                        HomeScreen(true,feed,draft,{draft=it},false,false,section,{section=it},null,
                            {route=it},{},{reads++},{sends++},null,{},"",{pages++},false,{})
                    }
                }
            }
            val decor=activity.window.decorView
            fun frame(w:Int,h:Int,name:String=""):List<SemanticsNode> {
                repeat(4) {
                    shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
                    decor.measure(View.MeasureSpec.makeMeasureSpec(w,View.MeasureSpec.EXACTLY),
                        View.MeasureSpec.makeMeasureSpec(h,View.MeasureSpec.EXACTLY))
                    decor.layout(0,0,w,h)
                    root(decor)?.measureAndLayoutForTest()
                }
                val output=System.getenv("LUCH_MOBILE_VISUAL_DIR")
                if(output!=null && name.isNotEmpty()){
                    val map=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888)
                    decor.draw(Canvas(map))
                    File(output).mkdirs()
                    File(output,"$name.png").outputStream().use { map.compress(Bitmap.CompressFormat.PNG,100,it) }
                    map.recycle()
                }
                return tree(requireNotNull(root(decor)).semanticsOwner.rootSemanticsNode)
            }
            fun List<SemanticsNode>.tag(name:String)=first{it.config.getOrNull(SemanticsProperties.TestTag)==name}
            feed=HomeFeed("ready","mine","demo",canSend=false,telegram=true)
            val phone=frame(390,844,"core-390")
            val primary=phone.tag("primary")
            assertFalse(primary.config.contains(SemanticsProperties.Disabled))
            assertTrue(primary.config[SemanticsActions.OnClick].action!!.invoke())
            assertEquals(1,reads)
            assertTrue(phone.tag("goal").config[SemanticsActions.SetText].action!!.invoke(AnnotatedString("Собрать список")))
            assertEquals("Собрать список",draft)
            val wide=frame(900,920,"core-900")
            assertTrue(wide.tag("primary").boundsInRoot.height>=48f)
            scale=2f
            val small=frame(320,740,"core-320-200")
            assertTrue(small.tag("primary").boundsInRoot.width>0)
            assertEquals(0,sends)
            assertEquals("",route)
        } finally {controller.pause().stop().destroy()}
    }

    @Test fun phoneTabletAndLargeText() {
        val controller=Robolectric.buildActivity(ComponentActivity::class.java).setup()
        try {
            val activity=controller.get()
            var feed by mutableStateOf(HomeFeed("guest"))
            var scale by mutableFloatStateOf(1f)
            var draft by mutableStateOf("")
            var section by mutableIntStateOf(0)
            var route=""
            var sends=0
            var pages=0
            activity.setContent {
                CompositionLocalProvider(LocalDensity provides Density(1f,scale)) {
                    LuchTheme {
                        HomeScreen(true,feed,draft,{draft=it},false,false,section,{section=it},null,
                            {route=it},{},{},{sends++},null,{},"",{pages++},false,{})
                    }
                }
            }
            val decor=activity.window.decorView
            fun frame(w:Int,h:Int,name:String=""):List<SemanticsNode> {
                repeat(4) {
                    shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
                    decor.measure(View.MeasureSpec.makeMeasureSpec(w,View.MeasureSpec.EXACTLY),
                        View.MeasureSpec.makeMeasureSpec(h,View.MeasureSpec.EXACTLY))
                    decor.layout(0,0,w,h)
                    root(decor)?.measureAndLayoutForTest()
                }
                val output=System.getenv("LUCH_MOBILE_VISUAL_DIR")
                if(output!=null && name.isNotEmpty()){
                    val map=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888)
                    decor.draw(Canvas(map))
                    File(output).mkdirs()
                    File(output,"$name.png").outputStream().use { map.compress(Bitmap.CompressFormat.PNG,100,it) }
                    map.recycle()
                }
                return tree(requireNotNull(root(decor)).semanticsOwner.rootSemanticsNode)
            }
            fun List<SemanticsNode>.tag(name:String)=first{it.config.getOrNull(SemanticsProperties.TestTag)==name}
            val phone=frame(390,844,"guest-390")
            assertTrue(phone.tag("primary").boundsInRoot.height>=48f)
            val share="Маршрут\nhttps://maps.app.goo.gl/example"
            assertTrue(phone.tag("goal").config[SemanticsActions.SetText].action!!.invoke(AnnotatedString(share)))
            assertEquals(share,draft)
            frame(900,1000,"draft-900")
            scale=2f
            val large=frame(320,720,"draft-320-200")
            assertTrue(large.tag("goal").boundsInRoot.width>0)
            assertEquals(0,sends)
            scale=1f
            val go=frame(390,844).tag("primary")
            assertTrue(go.config[SemanticsActions.OnClick].action!!.invoke())
            assertEquals("/ru/",route)
            assertEquals(0,sends)
            feed=HomeFeed("ready","fixture","demo",listOf(
                GoalRow("42763bc7-38dc-4c62-974f-bb46708335e7","Составить список для поездки","VERIFIED","Паспорт, билеты, зарядка","telegram")
            ),true,true)
            section=1
            val history=frame(390,844,"history-390-synthetic")
            assertTrue(history.any{n->n.config.getOrNull(SemanticsProperties.Text)?.any{it.text.contains("Паспорт")}==true})
            feed=feed.copy(cursor="opaque")
            val earlier=frame(390,844).tag("older")
            assertTrue(earlier.config[SemanticsActions.OnClick].action!!.invoke())
            assertEquals(1,pages)
            assertEquals(0,sends)
            feed=HomeFeed("offline")
            val offline=frame(390,844,"offline-390")
            assertFalse(offline.any{n->n.config.getOrNull(SemanticsProperties.Text)?.any{it.text.contains("Паспорт")}==true})
        } finally {controller.pause().stop().destroy()}
    }
}
