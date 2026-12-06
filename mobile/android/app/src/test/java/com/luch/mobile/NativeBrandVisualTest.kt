package com.luch.mobile

import android.app.Activity
import android.content.ClipboardManager
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.net.Uri
import android.os.Looper
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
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
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.time.Duration

/** Actual native Compose/Activity layout and Android native-graphics raster, not an HTML mock. */
@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
abstract class BrandVisualHarness {
    internal val app get() = ApplicationProvider.getApplicationContext<NativeVoiceTestApplication>()
    private fun root(view: View): ViewRootForTest? {
        if (view is ViewRootForTest) return view
        if (view is ViewGroup) for (i in 0 until view.childCount) root(view.getChildAt(i))?.let { return it }
        return null
    }
    private fun tree(node: SemanticsNode): List<SemanticsNode> = listOf(node) + node.children.flatMap(::tree)
    protected inner class Ui(val activity: Activity, val width: Int, val height: Int) {
        val decor = activity.window.decorView
        fun advance() {
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
            decor.measure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY))
            decor.layout(0, 0, width, height); root(decor)?.measureAndLayoutForTest()
            NativeTestWindows.layoutDialog(width, height)
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
        }
        fun nodes() = NativeTestWindows.activeRoot(decor)?.let { tree(it.semanticsOwner.rootSemanticsNode) }.orEmpty()
        fun backgroundNodes() = root(decor)?.let { tree(it.semanticsOwner.rootSemanticsNode) }.orEmpty()
        fun tag(name: String) = nodes().firstOrNull { it.config.getOrNull(SemanticsProperties.TestTag) == name }
        fun shown(value: String) = nodes().any { n -> n.config.getOrNull(SemanticsProperties.Text)?.any { it.text == value } == true }
        fun editable(name: String) = tag(name)?.config?.getOrNull(SemanticsProperties.EditableText)?.text
        fun waitFor(label: String, condition: () -> Boolean) {
            val until = System.nanoTime() + 10_000_000_000
            while (System.nanoTime() < until) { advance(); if (condition()) return; Thread.sleep(5) }
            assertTrue("native $label missing; text=" + nodes().mapNotNull { it.config.getOrNull(SemanticsProperties.Text)?.joinToString() }, condition())
        }
        private fun action(predicate: (SemanticsNode) -> Boolean) = nodes().firstOrNull {
            it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
                it.config.getOrNull(SemanticsProperties.Disabled) == null && tree(it).any(predicate)
        }
        fun clickTag(name: String) {
            fun target() = action { it.config.getOrNull(SemanticsProperties.TestTag) == name }
            waitFor(name) { target() != null }
            assertTrue(target()!!.config[SemanticsActions.OnClick].action!!.invoke()); advance()
        }
        fun clickText(value: String) {
            fun target() = action { n -> n.config.getOrNull(SemanticsProperties.Text)?.any { it.text == value } == true }
            waitFor(value) { target() != null }
            assertTrue(target()!!.config[SemanticsActions.OnClick].action!!.invoke()); advance()
        }
        fun edit(name: String, value: String) {
            waitFor(name) { tag(name)?.config?.getOrNull(SemanticsActions.SetText)?.action != null }
            assertTrue(tag(name)!!.config[SemanticsActions.SetText].action!!.invoke(AnnotatedString(value))); advance()
        }
        fun scrollBy(y: Float) {
            val scroll = nodes().firstOrNull { it.config.getOrNull(SemanticsActions.ScrollBy)?.action != null }
            assertNotNull(scroll); scroll!!.config[SemanticsActions.ScrollBy].action!!.invoke(0f, y); advance()
        }
        fun scrollToHistoryIndex(index: Int) {
            val n = tag("history") ?: error("No history list")
            assertTrue(n.config[SemanticsActions.ScrollToIndex].action!!.invoke(index)); advance()
        }
        fun raster(name: String) {
            advance()
            val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
            try {
                val canvas = Canvas(bitmap)
                decor.draw(canvas)
                val dialog = NativeTestWindows.dialog()?.window
                // Host render of the real two Android windows. The window manager's dim and
                // centered positioning are composited using its actual flags/dimAmount, not a
                // mock chooser, and are separate from physical display capture.
                if (dialog != null) {
                    assertTrue(dialog.attributes.flags and WindowManager.LayoutParams.FLAG_DIM_BEHIND != 0)
                    canvas.drawColor(Color.argb((dialog.attributes.dimAmount * 255).toInt(), 0, 0, 0))
                    val view = dialog.decorView
                    canvas.save(); canvas.translate((width - view.width) / 2f, (height - view.height) / 2f)
                    view.draw(canvas); canvas.restore()
                }
                val pixels = IntArray(width * height)
                bitmap.getPixels(pixels, 0, width, 0, 0, width, height)
                val distinct = pixels.toSet().size
                assertTrue("native screen must actually render, colors=$distinct", distinct > 150)
                val paper = android.graphics.Color.rgb(243, 247, 245)
                if (dialog == null) assertTrue("actual Pearl R6 pixels", pixels.count { it == paper } > width * height / 30)
                else assertTrue("real white modal panel pixels", pixels.count { it == Color.WHITE } > width * height / 30)
                (System.getenv("LUCH_M18_VISUAL_DIR") ?: System.getenv("LUCH_M17_VISUAL_DIR") ?: System.getenv("LUCH_M16_VISUAL_DIR") ?: System.getenv("LUCH_M15_VISUAL_DIR") ?: System.getenv("LUCH_M14_VISUAL_DIR") ?: System.getenv("LUCH_M13_VISUAL_DIR") ?: System.getenv("LUCH_M12_VISUAL_DIR") ?: System.getenv("LUCH_M11_VISUAL_DIR") ?: System.getenv("LUCH_M10_VISUAL_DIR") ?: System.getenv("LUCH_M9_VISUAL_DIR") ?: System.getenv("LUCH_M8_VISUAL_DIR"))?.let { dir ->
                    val folder = File(dir); check(folder.isDirectory || folder.mkdirs())
                    File(folder, "$name.png").outputStream().use { assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
                }
            } finally { bitmap.recycle() }
        }
        fun assertWithin(name: String) {
            val bounds = tag(name)?.boundsInRoot ?: error("No $name node")
            assertTrue("$name left ${bounds.left}", bounds.left >= -.5f)
            assertTrue("$name right ${bounds.right}", bounds.right <= width + .5f)
            assertTrue("$name width", bounds.width > 0)
        }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w390dp-h844dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeFirstUseBrandTest : BrandVisualHarness() {
    @Test fun freshFirstIntentExistingGuestHandoffCancelThenVerifiedChatHistoryAndExactAnswerReopen() {
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 390, 844)
            ui.waitFor("first use") { ui.shown("What can LUCH do for you?") && ui.tag("first-intent-editor") != null }
            assertNotNull(ui.tag("luch-full-wordmark"))
            assertNull(ui.tag("nav-chat")); assertNull(ui.tag("nav-tasks")); assertNull(ui.tag("send"))
            ui.assertWithin("first-intent-editor"); ui.raster("m8-first-en-390x844")
            ui.clickTag("first-intent-example")
            assertEquals(firstUseCopy(HomeLocale.EN).example, ui.editable("first-intent-editor"))
            assertEquals(0, app.home.sends)
            ui.edit("first-intent-editor", "Inspect a public document")
            ui.clickTag("guest-web-entry")
            val web = shadowOf(parent.get()).nextStartedActivity!!
            assertEquals(Intent.ACTION_VIEW, web.action); assertEquals("https://luchone.com/", web.dataString)
            assertEquals("Inspect a public document", app.getSystemService(ClipboardManager::class.java).primaryClip!!.getItemAt(0).text)
            assertNull(web.getStringExtra(Intent.EXTRA_TEXT)); assertEquals(0, app.home.sends)
            ui.clickTag("web-sign-in")
            assertEquals(existingWebSignIn(HomeLocale.EN).toString(), shadowOf(parent.get()).nextStartedActivity!!.dataString)
            assertNull(app.vault.read().saved)
            ui.scrollBy(610f)
            ui.clickTag("fixture-sign-in")
            val old = shadowOf(parent.get()).nextStartedActivityForResult!!
            val start = parseFixtureStart(old.intent)!!
            shadowOf(parent.get()).callOnActivityResult(old.requestCode, Activity.RESULT_OK,
                Intent().setData(Uri.parse(app.authority.deny(start.state))))
            ui.waitFor("cancel preserves draft") { ui.editable("first-intent-editor") == "Inspect a public document" }
            ui.scrollBy(750f); ui.clickTag("fixture-sign-in")
            val fresh = shadowOf(parent.get()).nextStartedActivityForResult!!
            val choice = parseFixtureStart(fresh.intent)!!
            shadowOf(parent.get()).callOnActivityResult(fresh.requestCode, Activity.RESULT_OK,
                Intent().setData(Uri.parse(app.authority.approve(choice, "fixture-a"))))
            ui.waitFor("same intent in verified chat") { ui.editable("composer") == "Inspect a public document" }
            assertEquals(0, app.home.sends)
            assertNotNull(ui.tag("nav-chat")); assertNotNull(ui.tag("nav-tasks")); assertNotNull(ui.tag("profile"))
            ui.clickTag("conversation-chooser"); ui.waitFor("available real fixture conversation choices") { ui.tag("conversation-sheet") != null }
            ui.waitFor("exact one ready conversation") { ui.shown("ChatGPT conversation") }
            ui.raster("m8-conversation-sheet-en-390x844")
            ui.clickText("ChatGPT conversation")
            assertEquals(0, app.home.sends); assertEquals("Inspect a public document", ui.editable("composer"))
            ui.raster("m8-chat-draft-en-390x844")
            ui.clickTag("send")
            ui.clickText("Read result"); ui.clickText("Read result")
            val answer = "Fixture result for: Inspect a public document"
            ui.waitFor("saved answer") { ui.shown(answer) }; assertEquals(1, app.home.sends)
            ui.clickTag("nav-tasks"); ui.clickText("Open saved answer")
            ui.waitFor("existing saved detail") { ui.tag("saved-chat-reply") != null && ui.shown(answer) }
            assertEquals(1, app.home.savedResultReads); assertEquals(1, app.home.sends)
            val id = app.home.gateway("fixture-a").let { kotlinx.coroutines.runBlocking { it.account(); it.history().single().id } }
            assertFalse(ui.shown(id)); ui.raster("m8-saved-answer-en-390x844")
            ui.clickTag("saved-result-identity"); ui.waitFor("exact optional receipt") { ui.shown(id) }
            ui.clickText("Close"); ui.clickText("Open saved answer")
            ui.waitFor("same saved answer again") { ui.shown(answer) && app.home.savedResultReads == 2 }
            assertEquals(1, app.home.sends)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeCompactBrandTest : BrandVisualHarness() {
    @Test fun actualCompactRussianFirstUseScalesAndScrollsAtTwoHundredPercent() {
        val config = Configuration(app.resources.configuration).apply {
            fontScale = 2f
            uiMode = (uiMode and Configuration.UI_MODE_NIGHT_MASK.inv()) or Configuration.UI_MODE_NIGHT_YES
        }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        app.vault.write(AuthDisk(selection = HomeSelection(locale = HomeLocale.RU)))
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            var ui = Ui(parent.get(), 320, 720)
            ui.waitFor("Russian 200% welcome") { ui.shown("Что поручим LUCH?") }
            assertEquals(2f, parent.get().resources.configuration.fontScale)
            ui.assertWithin("first-intent-heading"); ui.assertWithin("first-intent-editor")
            assertNull(ui.tag("nav-chat")); ui.raster("m8-first-ru-320x720-font200")
            ui.scrollBy(450f)
            ui.waitFor("scrollable example") { ui.tag("first-intent-example") != null }
            ui.clickTag("first-intent-example"); assertEquals(firstUseCopy(HomeLocale.RU).example, ui.editable("first-intent-editor"))
            assertEquals(0, app.home.sends)
            parent.pause().stop().destroy()
            app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
            parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
            ui = Ui(parent.get(), 320, 720)
            ui.waitFor("compact signed-in editor") { ui.tag("composer") != null && ui.tag("nav-chat") != null }
            ui.edit("composer", "Намерение для проверки")
            ui.assertWithin("unified-composer"); ui.assertWithin("send"); ui.assertWithin("conversation-chooser")
            assertTrue(ui.tag("send")!!.boundsInRoot.bottom <= 720.5f)
            ui.raster("m8-chat-ru-320x720-font200-night")
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeTabletBrandTest : BrandVisualHarness() {
    @Test fun actualWideLayoutHasOnlyTwoDestinationsInRailAndRetainsDraftAcrossProfileAndHistory() {
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 900, 1000)
            ui.waitFor("tablet chat") { ui.tag("nav-chat") != null && ui.tag("composer") != null }
            assertNotNull(ui.tag("nav-tasks")); assertNull(ui.tag("nav-account"))
            assertEquals(1, ui.nodes().count { it.config.getOrNull(SemanticsProperties.TestTag) == "luch-full-wordmark" })
            assertTrue(ui.tag("nav-chat")!!.boundsInRoot.right < ui.tag("composer")!!.boundsInRoot.left)
            ui.edit("composer", "Сохранённое намерение")
            ui.raster("m8-chat-ru-tablet-900x1000")
            ui.clickTag("nav-tasks"); ui.waitFor("history") { ui.shown("Задачи и файлы") }
            ui.clickTag("nav-chat"); ui.waitFor("same local editor") { ui.editable("composer") == "Сохранённое намерение" }
            ui.clickTag("profile"); ui.waitFor("profile") { ui.shown("fixture-a") }
            ui.clickTag("nav-chat"); assertEquals("Сохранённое намерение", ui.editable("composer"))
            assertEquals(0, app.home.sends)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w390dp-h844dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeHistoryFollowTest : BrandVisualHarness() {
    @Test fun anActualOlderReadingPositionSurvivesNewSavedRowAndNavigationUntilExplicitJump() {
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val gateway = app.home.gateway("fixture-a")
        val route = Conversation("device-fixture-a", "chatgpt", "conversation-fixture-a")
        suspend fun completed(text: String) {
            val row = gateway.send(OutboundMessage(requestId(), route, text))
            val pending = gateway.result(row)
            gateway.result(pending)
        }
        kotlinx.coroutines.runBlocking {
            gateway.account(); gateway.devices(); gateway.conversations(route.deviceId)
            repeat(8) { completed("Older message ${it + 1} — " + "synthetic text ".repeat(10)) }
        }
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 390, 844)
            ui.waitFor("chat history restored") { ui.tag("history") != null && ui.nodes().any { it.config.getOrNull(SemanticsProperties.Text)?.any { t -> t.text.startsWith("Older message 8") } == true } }
            ui.scrollToHistoryIndex(0)
            ui.waitFor("reading older content") { ui.nodes().any { it.config.getOrNull(SemanticsProperties.Text)?.any { t -> t.text.startsWith("Older message 1") } == true } && ui.tag("jump-latest") != null }
            kotlinx.coroutines.runBlocking { completed("New independently saved answer") }
            ui.clickTag("refresh-workspace")
            ui.waitFor("no automatic jump") { ui.nodes().any { it.config.getOrNull(SemanticsProperties.Text)?.any { t -> t.text.startsWith("Older message 1") } == true } && ui.tag("jump-latest") != null }
            ui.clickTag("nav-tasks"); ui.clickTag("nav-chat")
            ui.waitFor("same older reading position") { ui.nodes().any { it.config.getOrNull(SemanticsProperties.Text)?.any { t -> t.text.startsWith("Older message 1") } == true } }
            ui.clickTag("jump-latest")
            ui.waitFor("explicit latest") { ui.shown("New independently saved answer") }
            assertEquals(9, app.home.sends) // only the independently seeded synthetic messages
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}
