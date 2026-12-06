package com.luch.mobile

import android.app.Dialog
import android.content.res.Configuration
import android.os.SystemClock
import android.view.Gravity
import android.view.MotionEvent
import android.view.WindowManager
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextLayoutResult
import androidx.lifecycle.ViewModelProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

internal class NativeConversationTestApplication : NativeVoiceTestApplication() {
    var manyChoices = false
    val first = Conversation("device-fixture-a", "chatgpt", "conversation-fixture-a")
    val other = Conversation("second-fixture-a", "claude", "travel-fixture-a")
    override fun createHome() = FixtureHome(conversationOptions = { account ->
        val device = Device("device-$account", "Home device")
        val travel = Device("second-$account", "Travel device")
        linkedMapOf(device to (listOf(Conversation(device.id, "chatgpt", "conversation-$account")) +
            if (manyChoices) (1..9).map { Conversation(device.id, "chatgpt", "conversation-$account-$it") } else emptyList()),
            travel to listOf(Conversation(travel.id, "claude", "travel-$account")))
    })
}

private fun modalWindow(): Dialog = NativeTestWindows.dialog() ?: error("Actual native Dialog window absent")
private fun assertNativeModal(dialog: Dialog) {
    val params = dialog.window!!.attributes
    assertEquals(0, params.flags and WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL)
    assertEquals(0, params.flags and WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE)
    assertTrue(params.flags and WindowManager.LayoutParams.FLAG_DIM_BEHIND != 0)
    assertEquals(.30f, params.dimAmount, .001f)
    assertEquals(Gravity.CENTER, params.gravity)
}
/** Deliver the Android outside-window event to its current modal window, not directly to the
 * covered Activity (which would bypass the real window manager and be an invalid physical test). */
private fun outside(dialog: Dialog) {
    val now = SystemClock.uptimeMillis()
    val event = MotionEvent.obtain(now, now, MotionEvent.ACTION_OUTSIDE, -24f, -24f, 0)
    try { dialog.dispatchTouchEvent(event) } finally { event.recycle() }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeConversationTestApplication::class, qualifiers = "w390dp-h844dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeConversationModalTest : BrandVisualHarness() {
    @Test fun actualModalBlocksWholeShellAndStaleActionsBackOutsideAndExplicitChoicePreserveDraft() {
        val fixture = app as NativeConversationTestApplication
        fixture.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 390, 844)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            val draft = "Keep this exact draft\nПереключение 🌿"
            ui.edit("composer", draft); ui.clickTag("conversation-chooser")
            ui.waitFor("two actual fixture devices") { ui.tag("choose-device-device-fixture-a") != null && ui.tag("choose-device-second-fixture-a") != null }
            assertNull(model.workspace.state.value.selectedConversation)
            ui.clickTag("choose-device-device-fixture-a"); ui.clickTag("choose-conversation-chatgpt-0")
            ui.waitFor("first explicit committed route") { NativeTestWindows.dialog() == null && model.workspace.state.value.selectedConversation == fixture.first }
            val store = PrivateConversationChoiceStore(File(activity.noBackupFilesDir, "last-conversation-v8/choice.json"))
            assertEquals(fixture.first, store.read()!!.route)
            assertEquals(draft, ui.editable("composer"))
            val targetTags = listOf("nav-chat", "nav-tasks", "profile", "locale-switch", "refresh-workspace", "send", "attach-content", "voice-dictate")
            val oldActions = targetTags.associateWith { tag -> ui.tag(tag)!!.config[SemanticsActions.OnClick].action!! }
            val oldEdit = ui.tag("composer")!!.config[SemanticsActions.SetText].action!!
            ui.tag("composer")!!.config.getOrNull(SemanticsActions.RequestFocus)?.action?.invoke()
            ui.advance()
            ui.clickTag("conversation-chooser")
            ui.waitFor("exact current route in actual modal") { ui.tag("choose-conversation-chatgpt-0")?.config?.getOrNull(SemanticsProperties.Selected) == true }
            val dialog = modalWindow(); assertNativeModal(dialog)
            ui.waitFor("initial modal focus") { ui.tag("close-conversation-sheet")?.config?.getOrNull(SemanticsProperties.Focused) == true }
            assertTrue(ui.nodes().any { it.config.getOrNull(SemanticsProperties.IsDialog) != null })
            assertTrue(ui.backgroundNodes().any { it.config.getOrNull(SemanticsProperties.InvisibleToUser) != null })
            for (tag in targetTags + "composer") assertNull("background $tag in modal accessibility tree", ui.tag(tag))
            val inspectors = fixture.authority.inspectCount
            oldActions.values.forEach { it.invoke() }; oldEdit(AnnotatedString("must not replace")); ui.advance()
            assertSame(dialog, modalWindow())
            assertEquals(HomeSelection(MobileDestination.CHAT, HomeLocale.EN), model.session.state.value.selection)
            assertEquals(inspectors, fixture.authority.inspectCount); assertEquals(0, fixture.home.sends)
            assertEquals(draft, model.workspace.state.value.draft); assertEquals(fixture.first, model.workspace.state.value.selectedConversation)
            ui.raster("m10-chooser-en-390x844")
            ui.clickTag("choose-device-second-fixture-a"); ui.waitFor("browsed alternate route") { ui.tag("choose-conversation-claude-0") != null }
            val oldChoice = ui.tag("choose-conversation-claude-0")!!.config[SemanticsActions.OnClick].action!!
            assertEquals(fixture.first, model.workspace.state.value.selectedConversation)
            ui.clickTag("close-conversation-sheet")
            ui.waitFor("cancel returned to original draft") { NativeTestWindows.dialog() == null && ui.editable("composer") == draft }
            assertEquals(fixture.first, model.workspace.state.value.selectedConversation); assertEquals(fixture.first, store.read()!!.route)
            ui.waitFor("return focus to chooser, not editor") { ui.tag("conversation-chooser")?.config?.getOrNull(SemanticsProperties.Focused) == true }
            assertNotEquals(true, ui.tag("composer")!!.config.getOrNull(SemanticsProperties.Focused))

            ui.clickTag("conversation-chooser"); ui.waitFor("fresh opening") { ui.tag("choose-conversation-chatgpt-0") != null }
            oldChoice.invoke(); ui.advance(); assertEquals(fixture.first, model.workspace.state.value.selectedConversation)
            val second = modalWindow(); val oldClose = ui.tag("close-conversation-sheet")!!.config[SemanticsActions.OnClick].action!!
            outside(second); ui.waitFor("native outside dismissal") { NativeTestWindows.dialog() == null }
            assertEquals(HomeSelection(MobileDestination.CHAT, HomeLocale.EN), model.session.state.value.selection)
            assertEquals(draft, ui.editable("composer")); assertEquals(fixture.first, store.read()!!.route)

            ui.clickTag("conversation-chooser"); ui.waitFor("third opening") { ui.tag("choose-conversation-chatgpt-0") != null }
            oldClose.invoke(); ui.advance(); assertNotNull(NativeTestWindows.dialog()) // stale dismiss cannot close newer modal
            modalWindow().onBackPressed(); ui.waitFor("native Back dismissal") { NativeTestWindows.dialog() == null }
            assertEquals(draft, ui.editable("composer")); assertEquals(fixture.first, model.workspace.state.value.selectedConversation)
            ui.clickTag("conversation-chooser"); ui.clickTag("choose-device-second-fixture-a"); ui.clickTag("choose-conversation-claude-0")
            ui.waitFor("only explicit alternate route committed") { NativeTestWindows.dialog() == null && model.workspace.state.value.selectedConversation == fixture.other }
            assertEquals(draft, ui.editable("composer")); assertEquals(fixture.other, store.read()!!.route)
            assertEquals(0, fixture.home.sends); assertEquals(1, fixture.authority.exchangeCount)
        } finally { parent.pause().stop().destroy(); fixture.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeConversationTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeCompactConversationModalTest : BrandVisualHarness() {
    @Test fun actualRussianModalAtTwoHundredPercentScrollsToLongListWithoutClippingOrSend() {
        val fixture = app as NativeConversationTestApplication; fixture.manyChoices = true
        val config = Configuration(app.resources.configuration).apply { fontScale = 2f }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        fixture.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 320, 720); val model = ViewModelProvider(parent.get())[SessionViewModel::class.java]
            assertEquals(2f, parent.get().resources.configuration.fontScale)
            val draft = "Точный черновик 🌿"; ui.edit("composer", draft); ui.clickTag("conversation-chooser")
            ui.clickTag("choose-device-device-fixture-a")
            ui.waitFor("Russian 200% list") { ui.tag("choose-conversation-chatgpt-0") != null }
            assertNativeModal(modalWindow())
            ui.assertWithin("conversation-sheet"); ui.assertWithin("conversation-chooser-heading"); ui.assertWithin("close-conversation-sheet")
            val layout = mutableListOf<TextLayoutResult>()
            assertTrue(ui.tag("conversation-chooser-heading")!!.config[SemanticsActions.GetTextLayoutResult].action!!.invoke(layout))
            assertFalse(layout.single().hasVisualOverflow)
            ui.raster("m10-chooser-ru-320x720-font200")
            val list = ui.tag("conversation-choices-list")!!
            val scroll = list.config[SemanticsActions.ScrollToIndex].action!!
            assertTrue(scroll.invoke(12)); ui.waitFor("last route reachable") { ui.tag("choose-conversation-chatgpt-9") != null }
            ui.assertWithin("choose-conversation-chatgpt-9"); ui.raster("m10-chooser-ru-320x720-font200-scrolled")
            ui.clickTag("choose-conversation-chatgpt-9")
            ui.waitFor("explicit last chat") { NativeTestWindows.dialog() == null }
            assertEquals("conversation-fixture-a-9", model.workspace.state.value.selectedConversation!!.thread)
            assertEquals(draft, ui.editable("composer")); assertEquals(0, fixture.home.sends)
        } finally { parent.pause().stop().destroy(); fixture.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeConversationTestApplication::class, qualifiers = "w900dp-h1000dp-land-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeTabletConversationModalTest : BrandVisualHarness() {
    @Test fun actualTabletDialogCentersAtBoundedWidthAndCoversEntireRailAndShell() {
        val fixture = app as NativeConversationTestApplication
        fixture.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 900, 1000); val model = ViewModelProvider(parent.get())[SessionViewModel::class.java]
            ui.edit("composer", "Планшетный черновик")
            val rail = ui.tag("nav-tasks")!!.config[SemanticsActions.OnClick].action!!
            ui.clickTag("conversation-chooser"); ui.clickTag("choose-device-device-fixture-a")
            ui.waitFor("tablet modal choices") { ui.tag("choose-conversation-chatgpt-0") != null }
            val dialog = modalWindow(); assertNativeModal(dialog)
            assertTrue(ui.tag("conversation-sheet")!!.boundsInRoot.width in 480f..560.5f)
            assertNull(ui.tag("nav-tasks")); assertNull(ui.tag("profile")); assertNull(ui.tag("locale-switch"))
            rail.invoke(); ui.advance(); assertEquals(MobileDestination.CHAT, model.session.state.value.selection.section)
            ui.raster("m10-chooser-ru-tablet-900x1000")
            outside(dialog); ui.waitFor("outside rail tap dismissed only dialog") { NativeTestWindows.dialog() == null }
            assertEquals(MobileDestination.CHAT, model.session.state.value.selection.section)
            assertEquals("Планшетный черновик", ui.editable("composer")); assertNull(model.workspace.state.value.selectedConversation)
            assertEquals(0, fixture.home.sends)
        } finally { parent.pause().stop().destroy(); fixture.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeConversationTestApplication::class, qualifiers = "w390dp-h844dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeConversationRevocationTest : BrandVisualHarness() {
    @Test fun actualRevokedAccountClosesModalAndOldChoiceCannotEnterDifferentSession() {
        val fixture = app as NativeConversationTestApplication
        val saved = fixture.signedIn("fixture-a", HomeSelection())
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            var ui = Ui(parent.get(), 390, 844); val model = ViewModelProvider(parent.get())[SessionViewModel::class.java]
            ui.edit("composer", "Only A draft"); ui.clickTag("conversation-chooser"); ui.clickTag("choose-device-device-fixture-a")
            ui.waitFor("A choice") { ui.tag("choose-conversation-chatgpt-0") != null }
            val old = ui.tag("choose-conversation-chatgpt-0")!!.config[SemanticsActions.OnClick].action!!
            fixture.grants.remove(sha256(saved.credential.value.encodeToByteArray())); model.foreground()
            ui.waitFor("actual revocation closes dialog and hides A") { NativeTestWindows.dialog() == null && ui.tag("first-intent-editor") != null }
            old.invoke(); ui.advance(); assertNull(model.workspace.state.value.selectedConversation)
            assertNull(model.workspace.state.value.account); assertFalse(ui.shown("Only A draft"))
            parent.pause().stop().destroy()
            fixture.signedIn("fixture-b", HomeSelection(locale = HomeLocale.RU))
            parent = Robolectric.buildActivity(SessionActivity::class.java).setup(); ui = Ui(parent.get(), 390, 844)
            val next = ViewModelProvider(parent.get())[SessionViewModel::class.java]
            ui.waitFor("B own fresh editor") { ui.tag("composer") != null }
            assertEquals("", ui.editable("composer")); assertEquals("fixture-b", next.workspace.state.value.account!!.username)
            ui.clickTag("conversation-chooser"); ui.clickTag("choose-device-device-fixture-b")
            ui.waitFor("B own choices") { ui.tag("choose-conversation-chatgpt-0") != null }
            old.invoke(); ui.advance(); assertNull(next.workspace.state.value.selectedConversation); assertNotNull(NativeTestWindows.dialog())
            ui.clickTag("choose-conversation-chatgpt-0")
            ui.waitFor("B explicit own choice") { NativeTestWindows.dialog() == null }
            assertEquals("conversation-fixture-b", next.workspace.state.value.selectedConversation!!.thread)
            assertEquals(0, fixture.home.sends)
        } finally { parent.pause().stop().destroy(); fixture.vault.erase() }
    }
}
