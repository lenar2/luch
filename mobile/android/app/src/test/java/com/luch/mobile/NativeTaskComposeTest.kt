package com.luch.mobile

import android.app.Activity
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
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.io.File
import java.time.Duration

@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeSessionTestApplication::class)
class NativeTaskComposeTest {
    private fun root(view: View): ViewRootForTest? {
        if (view is ViewRootForTest) return view
        if (view is ViewGroup) for (i in 0 until view.childCount) root(view.getChildAt(i))?.let { return it }
        return null
    }
    private fun tree(node: SemanticsNode): List<SemanticsNode> = listOf(node) + node.children.flatMap(::tree)
    private fun shows(node: SemanticsNode, value: String) = node.config.getOrNull(SemanticsProperties.Text)?.any { it.text == value } == true
    private inner class Ui(activity: Activity) {
        val decor = activity.window.decorView
        fun advance() {
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
            decor.measure(View.MeasureSpec.makeMeasureSpec(411, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(1000, View.MeasureSpec.EXACTLY))
            decor.layout(0, 0, 411, 1000); root(decor)?.measureAndLayoutForTest()
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
        }
        fun nodes() = root(decor)?.let { tree(it.semanticsOwner.rootSemanticsNode) }.orEmpty()
        fun shown(value: String) = nodes().any { shows(it, value) }
        fun waitFor(label: String, predicate: () -> Boolean) {
            val until = System.nanoTime() + 6_000_000_000L
            while (System.nanoTime() < until) { advance(); if (predicate()) return; Thread.sleep(5) }
            assertTrue("native task UI missing $label; visible labels=" + nodes().mapNotNull { it.config.getOrNull(SemanticsProperties.Text)?.joinToString { x -> x.text } }, predicate())
        }
        fun action(value: String) = nodes().firstOrNull { it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
            it.config.getOrNull(SemanticsProperties.Disabled) == null && tree(it).any { n -> shows(n, value) } }
        fun click(value: String) { waitFor(value) { action(value) != null }; assertTrue(action(value)!!.config[SemanticsActions.OnClick].action!!.invoke()); advance() }
        fun clickTag(tag: String) {
            fun target() = nodes().firstOrNull { it.config.getOrNull(SemanticsProperties.TestTag) == tag &&
                it.config.getOrNull(SemanticsActions.OnClick)?.action != null }
            waitFor(tag) { target() != null }; assertTrue(target()!!.config[SemanticsActions.OnClick].action!!.invoke()); advance()
        }
    }

    @Test fun installedSessionLauncherCancelsWaitingNativeTaskAndRestoresSameIdAfterActivityRestart() {
        val app = ApplicationProvider.getApplicationContext<NativeSessionTestApplication>(); assertTrue(app.vault.erase())
        val saved = runBlocking {
            val verifier = AuthSecret("v".repeat(43)); val start = NativeStart("s".repeat(43), pkce(verifier), HomeSelection(MobileDestination.TASKS, HomeLocale.RU))
            val returned = ReturnPolicy(FIXTURE_RETURN).parse(app.authority.approve(start, "fixture-a"))!!
            val credential = app.authority.exchange(NativeExchange(start.state, returned.code!!, verifier))
            val proof = (app.authority.inspect(credential) as AuthorityCheck.Verified).proof
            StoredSession(credential, proof).also { app.vault.write(AuthDisk(start.selection, proof.principal, it)) }
        }
        val journal = FileTaskJournal(File(app.noBackupFilesDir, "native-tasks-v4"))
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            var ui = Ui(parent.get())
            ui.waitFor(TASK_A) { ui.shown("В очереди") && ui.action("Отменить задание в очереди") != null }
            assertFalse(ui.shown(TASK_A))
            ui.clickTag("task-details-$TASK_A"); ui.waitFor("exact task ID") { ui.shown(TASK_A) }
            ui.clickTag("task-details-$TASK_A")
            ui.click("Отменить задание в очереди")
            ui.waitFor("Отменено") { ui.shown("Отменено") }
            val memo = journal.read(saved.proof.scopeKey).single { it.id == TASK_A }
            assertEquals(CancelKind.CANCELLED, memo.cancel!!.receipt!!.kind)
            assertTrue(memo.terminal)
            assertNull(ui.action("Отменить задание в очереди"))
            // External fixture authority changes a dispatched task while this task screen stays visible.
            // No Refresh tap: the foreground snapshot polling must reconcile its original ID.
            assertTrue(app.taskFixture.edit().putString(TASK_ACTIVE, FixtureNativeTasks.Phase.DONE.name).commit())
            ui.waitFor("automatic same-ID status poll") {
                journal.read(saved.proof.scopeKey).single { it.id == TASK_ACTIVE }.phase == NativeTaskPhase.COMPLETED
            }
            parent.pause().stop().destroy(); parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
            ui = Ui(parent.get())
            ui.waitFor("restored same task") { ui.shown("Отменено") }
            ui.clickTag("task-details-$TASK_A"); ui.waitFor("restored exact ID") { ui.shown(TASK_A) }
            assertEquals(memo.cancel.intentId, journal.read(saved.proof.scopeKey).single { it.id == TASK_A }.cancel!!.intentId)
            assertEquals(HomeSelection(MobileDestination.TASKS, HomeLocale.RU), app.vault.read().selection)
            assertEquals(1, app.authority.exchangeCount); assertFalse(ui.shown(TASK_B)); assertNull(ui.action("Отменить задание в очереди"))
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}
