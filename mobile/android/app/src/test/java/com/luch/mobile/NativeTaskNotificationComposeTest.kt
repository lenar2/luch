package com.luch.mobile

import android.Manifest
import android.app.Activity
import android.app.Application
import android.app.Notification
import android.app.NotificationManager
import android.content.Intent
import android.content.pm.PackageManager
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

internal class NativeNoticeTestApplication : Application(), SessionFixtureEnvironment {
    val taskFixture by lazy { getSharedPreferences("m5-native-notice-fixture", MODE_PRIVATE) }
    val home by lazy { FixtureHome(FixtureNativeTasks(taskFixture)) }
    val grants = MemoryFixtureGrants()
    override val authority by lazy { FixtureAuthority(grants, home) }
    override val vault by lazy { EncryptedSessionVault(File(noBackupFilesDir, "m5-auth/session.bin"), JcaSessionKeys(), packageName) }
    val journal get() = FileNoticeJournal(File(noBackupFilesDir, "task-notices-v5/observations.json"))
    val manager get() = getSystemService(NotificationManager::class.java)
    fun signedIn(owner: String, selection: HomeSelection): StoredSession = runBlocking {
        val verifier = AuthSecret("v".repeat(43)); val start = NativeStart("s".repeat(43), pkce(verifier), selection)
        val result = ReturnPolicy(FIXTURE_RETURN).parse(authority.approve(start, owner))!!
        val credential = authority.exchange(NativeExchange(start.state, result.code!!, verifier))
        val proof = (authority.inspect(credential) as AuthorityCheck.Verified).proof
        StoredSession(credential, proof).also { vault.write(AuthDisk(selection, proof.principal, it)) }
    }
    fun noticeIntent(): Intent {
        val n = manager.activeNotifications.single { it.tag.startsWith(TASK_NOTICE_TAG) }.notification
        n.contentIntent.send()
        return shadowOf(this).nextStartedActivity ?: error("No actual PendingIntent delivery")
    }
}

@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
abstract class NativeNoticeComposeHarness {
    internal val app get() = ApplicationProvider.getApplicationContext<NativeNoticeTestApplication>()
    private fun root(view: View): ViewRootForTest? {
        if (view is ViewRootForTest) return view
        if (view is ViewGroup) for (i in 0 until view.childCount) root(view.getChildAt(i))?.let { return it }
        return null
    }
    private fun tree(node: SemanticsNode): List<SemanticsNode> = listOf(node) + node.children.flatMap(::tree)
    private fun shows(node: SemanticsNode, value: String) =
        node.config.getOrNull(SemanticsProperties.Text)?.any { it.text == value } == true ||
            node.config.getOrNull(SemanticsProperties.ContentDescription)?.contains(value) == true
    protected inner class Ui(activity: Activity) {
        val decor = activity.window.decorView
        fun advance() {
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
            decor.measure(View.MeasureSpec.makeMeasureSpec(411, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(1000, View.MeasureSpec.EXACTLY))
            decor.layout(0, 0, 411, 1000); root(decor)?.measureAndLayoutForTest()
            NativeTestWindows.layoutDialog(411, 1000)
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
        }
        fun nodes() = NativeTestWindows.activeRoot(decor)?.let { tree(it.semanticsOwner.rootSemanticsNode) }.orEmpty()
        fun shown(value: String) = nodes().any { shows(it, value) }
        fun waitFor(label: String, predicate: () -> Boolean) {
            val until = System.nanoTime() + 8_000_000_000L
            while (System.nanoTime() < until) { advance(); if (predicate()) return; Thread.sleep(5) }
            assertTrue("native notification UI missing $label; visible=" +
                nodes().mapNotNull { it.config.getOrNull(SemanticsProperties.Text)?.joinToString { x -> x.text } }, predicate())
        }
        fun action(value: String) = nodes().firstOrNull { it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
            it.config.getOrNull(SemanticsProperties.Disabled) == null && tree(it).any { n -> shows(n, value) } }
        fun click(value: String) {
            waitFor(value) { action(value) != null }; assertTrue(action(value)!!.config[SemanticsActions.OnClick].action!!.invoke()); advance()
        }
        fun clickTag(tag: String) {
            fun target() = nodes().firstOrNull { it.config.getOrNull(SemanticsProperties.TestTag) == tag &&
                it.config.getOrNull(SemanticsActions.OnClick)?.action != null }
            waitFor(tag) { target() != null }; assertTrue(target()!!.config[SemanticsActions.OnClick].action!!.invoke()); advance()
        }
    }
    protected fun allow() { shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS); shadowOf(app.manager).setNotificationsEnabled(true) }
    protected fun activeObserved() = runCatching { app.journal.read().records.any {
        it.observation.id == TASK_ACTIVE && it.observation.phase == ObservedPhase.UNRESOLVED
    } }.getOrDefault(false)
    protected fun externalComplete() { assertTrue(app.taskFixture.edit().putString(TASK_ACTIVE, FixtureNativeTasks.Phase.DONE.name).commit()) }
    protected fun ownNotices() = app.manager.activeNotifications.filter { it.tag.startsWith(TASK_NOTICE_TAG) }
}

// One native Activity scenario per class / JVM fork, as in the previous M1–M4 Compose suites.
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeNoticeTestApplication::class)
class NativeTaskNotificationComposeTest : NativeNoticeComposeHarness() {
    @Test fun observedNativeFileCompletionPostsOneSystemNoticeColdTapRestoresResultInRuExistingSection() {
        allow()
        val saved = app.signedIn("fixture-a", HomeSelection(MobileDestination.TASKS, HomeLocale.RU))
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            var ui = Ui(parent.get())
            ui.waitFor("first dispatched observation") { activeObserved() }
            assertTrue(ownNotices().isEmpty()); externalComplete()
            ui.waitFor("actual system notification") { ownNotices().size == 1 }
            val notification = ownNotices().single().notification
            assertEquals("Luch · Задача завершена", notification.extras.getCharSequence(Notification.EXTRA_TITLE).toString())
            val target = app.journal.read().records.single { it.token != null }
            assertEquals(TASK_ACTIVE, target.observation.id); assertTrue(target.observation.file)
            ui.click("Аккаунт")
            assertEquals(HomeSelection(MobileDestination.ACCOUNT, HomeLocale.RU), app.vault.read().selection)
            val tap = app.noticeIntent(); assertEquals(target.token, taskNoticeToken(tap))
            parent.pause().stop().destroy()
            parent = Robolectric.buildActivity(SessionActivity::class.java, tap).setup(); ui = Ui(parent.get())
            ui.waitFor("direct verified file") { ui.shown("Сохранённый результат") && ui.shown("fixture-saved-task.txt") }
            assertFalse(ui.shown(TASK_ACTIVE))
            ui.clickTag("saved-result-identity"); ui.waitFor("exact notification identity") { ui.shown(TASK_ACTIVE) }
            assertEquals(saved.proof, app.vault.read().saved!!.proof)
            assertEquals(HomeSelection(MobileDestination.TASKS, HomeLocale.RU), app.vault.read().selection)
            assertEquals(1, app.home.artifactReads); assertEquals(0, app.home.sends); assertEquals(1, app.authority.exchangeCount)
            assertTrue(ownNotices().isEmpty()); ui.click("Закрыть")
            ui.waitFor("recent status again") { ui.shown("Задачи и файлы") }
            ui.click("Проверить статус"); assertTrue(ownNotices().isEmpty())
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeNoticeTestApplication::class)
class NativeTaskNoticeRevocationComposeTest : NativeNoticeComposeHarness() {
    @Test fun oldNotificationAfterRevocationOrAccountSwitchCannotReadAnyResultOrReuseLocaleRouting() {
        allow()
        val saved = app.signedIn("fixture-a", HomeSelection(MobileDestination.TASKS, HomeLocale.RU))
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            var ui = Ui(parent.get()); ui.waitFor("first dispatched observation") { activeObserved() }
            externalComplete(); ui.waitFor("notification") { ownNotices().size == 1 }
            val tap = app.noticeIntent()
            assertTrue(app.grants.remove(sha256(saved.credential.value.encodeToByteArray())))
            parent.newIntent(tap)
            ui.waitFor("revoked and stale") { ui.shown("Тестовый вход") && ui.shown("Это уведомление недоступно для подтверждённой сессии.") }
            assertNull(app.vault.read().saved); assertTrue(ownNotices().isEmpty()); assertNull(app.journal.read().active)
            assertEquals(0, app.home.artifactReads)
            parent.pause().stop().destroy()
            val second = app.signedIn("fixture-b", HomeSelection(MobileDestination.ACCOUNT, HomeLocale.EN))
            parent = Robolectric.buildActivity(SessionActivity::class.java, tap).setup(); ui = Ui(parent.get())
            ui.waitFor("different verified account, stale notification") {
                ui.shown("fixture-b") && ui.shown("This notification is no longer available for the verified session.")
            }
            assertFalse(ui.shown(TASK_ACTIVE)); assertFalse(ui.shown("fixture-saved-task.txt"))
            assertEquals(HomeSelection(MobileDestination.ACCOUNT, HomeLocale.EN), app.vault.read().selection)
            assertEquals(second.proof, app.vault.read().saved!!.proof)
            assertEquals(0, app.home.artifactReads); assertEquals(0, app.home.sends)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeNoticeTestApplication::class)
class NativeTaskNoticePermissionComposeTest : NativeNoticeComposeHarness() {
    @Test fun permissionDenialThroughAccountUiSuppressesTransitionNoBackfillThenFutureCancellationNotifiesStatusOnly() {
        shadowOf(app).denyPermissions(Manifest.permission.POST_NOTIFICATIONS)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.ACCOUNT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get())
            ui.waitFor("disabled permission visible") { ui.shown("Системные уведомления выключены") }
            assertNull(shadowOf(parent.get()).lastRequestedPermission) // no permission prompt on launch
            ui.click("Включить")
            val request = shadowOf(parent.get()).lastRequestedPermission
            assertArrayEquals(arrayOf(Manifest.permission.POST_NOTIFICATIONS), request.requestedPermissions)
            parent.get().onRequestPermissionsResult(request.requestCode, request.requestedPermissions, intArrayOf(PackageManager.PERMISSION_DENIED))
            ui.click("История"); ui.waitFor("observed running") { activeObserved() }
            externalComplete()
            ui.waitFor("completion observed while denied") { app.journal.read().records.any { it.observation.id == TASK_ACTIVE && it.observation.terminal } }
            assertTrue(ownNotices().isEmpty())
            allow(); parent.pause().resume()
            ui.click("Аккаунт"); ui.waitFor("enabled system permission") { ui.shown("Системные уведомления включены") }
            ui.click("История"); ui.click("Проверить статус"); assertTrue(ownNotices().isEmpty()) // no old alert
            ui.click("Отменить задание в очереди")
            ui.waitFor("future confirmed cancellation notification") { ownNotices().size == 1 }
            parent.newIntent(app.noticeIntent())
            ui.waitFor("cancelled status detail") { ui.shown("Сохранённый результат") && ui.shown("Отменено") }
            ui.clickTag("saved-result-identity"); ui.waitFor("exact cancellation identity") { ui.shown(TASK_A) }
            assertEquals(0, app.home.artifactReads); assertEquals(0, app.home.sends)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}

@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeNoticeTestApplication::class)
class NativeChatNoticeComposeTest : NativeNoticeComposeHarness() {
    @Test fun actualChatResultNoticeOpensExactSavedReplyFromAccountTabWithoutNewMessage() {
        allow()
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get()); ui.click("Choose conversation"); ui.click("ChatGPT conversation")
            val composer = ui.nodes().first { it.config.getOrNull(SemanticsActions.SetText)?.action != null }
            assertTrue(composer.config[SemanticsActions.SetText].action!!.invoke(AnnotatedString("M5 saved chat")))
            ui.click("Send")
            ui.waitFor("observed exact chat final") { ownNotices().size == 1 && ui.shown("Fixture result for: M5 saved chat") }
            assertEquals("Luch · Reply saved", ownNotices().single().notification.extras.getCharSequence(Notification.EXTRA_TITLE).toString())
            val saved = app.journal.read().records.single { it.token != null }.observation
            assertEquals(ResultKind.CHAT, saved.kind); assertNotNull(saved.carrier); assertNotNull(saved.receipt)
            ui.click("Account"); parent.newIntent(app.noticeIntent())
            ui.waitFor("saved reply detail") { ui.shown("Saved result") && ui.shown("Fixture result for: M5 saved chat") }
            ui.clickTag("saved-result-identity"); ui.waitFor("exact saved chat identity") { ui.shown(saved.id) }
            assertEquals(HomeSelection(MobileDestination.CHAT, HomeLocale.EN), app.vault.read().selection)
            assertEquals(1, app.home.sends); assertEquals(1, app.home.savedResultReads); assertTrue(ownNotices().isEmpty())
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}
