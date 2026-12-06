package com.luch.mobile

import android.app.Activity
import android.app.Application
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

internal class NativeSessionTestApplication : Application(), SessionFixtureEnvironment {
    val taskFixture by lazy { getSharedPreferences("m4-test-shared-task-fixture", MODE_PRIVATE) }
    override val authority by lazy { FixtureAuthority(MemoryFixtureGrants(), FixtureHome(FixtureNativeTasks(taskFixture))) }
    // Actual encrypted file and atomic persistence, with a JVM JCA key (not a claim of hardware Keystore execution).
    override val vault by lazy { EncryptedSessionVault(File(noBackupFilesDir, "test-native-auth/session.bin"), JcaSessionKeys(), packageName) }
}

@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeSessionTestApplication::class)
class NativeSessionComposeTest {
    private fun root(view: View): ViewRootForTest? {
        if (view is ViewRootForTest) return view
        if (view is ViewGroup) for (i in 0 until view.childCount) root(view.getChildAt(i))?.let { return it }
        return null
    }
    private fun tree(node: SemanticsNode): List<SemanticsNode> = listOf(node) + node.children.flatMap(::tree)
    private fun shows(node: SemanticsNode, value: String) =
        node.config.getOrNull(SemanticsProperties.Text)?.any { it.text == value } == true ||
            node.config.getOrNull(SemanticsProperties.ContentDescription)?.contains(value) == true
    private inner class Ui(activity: Activity) {
        val decor = activity.window.decorView
        fun advance() {
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
            decor.measure(View.MeasureSpec.makeMeasureSpec(411, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(891, View.MeasureSpec.EXACTLY))
            decor.layout(0, 0, 411, 891)
            root(decor)?.measureAndLayoutForTest()
            NativeTestWindows.layoutDialog(411, 891)
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
        }
        fun nodes() = NativeTestWindows.activeRoot(decor)?.let { tree(it.semanticsOwner.rootSemanticsNode) }.orEmpty()
        fun shown(value: String) = nodes().any { shows(it, value) }
        fun waitFor(label: String = "visible state", predicate: () -> Boolean) {
            val until = System.nanoTime() + 6_000_000_000L
            while (System.nanoTime() < until) { advance(); if (predicate()) return; Thread.sleep(5) }
            assertTrue("actual Compose surface did not settle: $label; visible labels=" +
                nodes().mapNotNull { it.config.getOrNull(SemanticsProperties.Text)?.joinToString { text -> text.text } }, predicate())
        }
        fun action(value: String) = nodes().firstOrNull { it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
            it.config.getOrNull(SemanticsProperties.Disabled) == null && tree(it).any { n -> shows(n, value) } }
        fun click(value: String) { waitFor(value) { action(value) != null }; assertTrue(action(value)!!.config[SemanticsActions.OnClick].action!!.invoke()); advance() }
    }

    @Test fun installedSessionSurfaceUsesApprovalActivityResultAndRestoresRuTasksAfterRecreation() {
        val app = ApplicationProvider.getApplicationContext<NativeSessionTestApplication>()
        assertTrue(app.vault.erase())
        val localRoot = File(app.noBackupFilesDir, "mobile-media-m2")
        var prepared: PreparedShare? = null
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            var ui = Ui(parent.get())
            ui.waitFor { ui.shown("Test sign-in") }
            ui.click("History"); ui.click("РУ"); ui.click("Тестовый вход")
            val launch = shadowOf(parent.get()).nextStartedActivityForResult ?: error("No native authorization ActivityResult launch")
            assertEquals(FixtureApprovalActivity::class.java.name, launch.intent.component!!.className)
            assertEquals(setOf("state", "challenge", "section", "locale"), launch.intent.extras!!.keySet())
            val start = parseFixtureStart(launch.intent)!!
            assertEquals(HomeSelection(MobileDestination.TASKS, HomeLocale.RU), start.selection)
            assertNotEquals(app.vault.read().pending!!.verifier.value, start.challenge)
            parent.pause()
            val approval = Robolectric.buildActivity(FixtureApprovalActivity::class.java, launch.intent).setup()
            val result = try {
                val authorize = Ui(approval.get())
                authorize.waitFor { authorize.shown("Тест авторизации") }
                authorize.click("Fixture A")
                val shadow = shadowOf(approval.get())
                assertEquals(Activity.RESULT_OK, shadow.resultCode)
                shadow.resultIntent ?: error("No ActivityResult return")
            } finally { approval.pause().stop().destroy() }
            parent.resume()
            shadowOf(parent.get()).callOnActivityResult(launch.requestCode, Activity.RESULT_OK, result)
            ui.waitFor { ui.shown("Получить файл") }
            assertEquals(1, app.authority.exchangeCount)
            val saved = app.vault.read().saved!!
            assertEquals("fixture-a", saved.proof.username)
            assertEquals(HomeLocale.RU, app.vault.read().selection.locale)
            assertEquals(MobileDestination.TASKS, app.vault.read().selection.section)
            // M1/M2 work is available on the actual M3 launcher, under the verified principal scope.
            ui.click("Чат"); ui.click("Выбрать чат"); ui.click("Чат ChatGPT")
            val composer = ui.nodes().first { it.config.getOrNull(SemanticsActions.SetText)?.action != null }
            assertTrue(composer.config[SemanticsActions.SetText].action!!.invoke(AnnotatedString("M3 same account chat")))
            ui.click("Отправить"); ui.click("Получить ответ"); ui.click("Получить ответ")
            ui.waitFor { ui.shown("Fixture result for: M3 same account chat") }
            refreshFixtureProvider(app)
            val bytes = byteArrayOf(3, 0, -1, 23)
            prepared = prepareArtifactShare(app, Artifact("a348b9b6-bb07-4d58-ae8a-5e378c7cc2e6", "M3-selected.pdf", bytes))
            parent.newIntent(prepared!!.intent); ui.click("В черновик")
            val mediaScope = saved.proof.mediaScope!!
            ui.waitFor { ui.shown("Просмотреть файлы") && runCatching { MediaStageStore(localRoot).recover(mediaScope).single().ref?.sha256 == sha256(bytes) }.getOrDefault(false) }
            ui.click("Просмотреть файлы"); ui.waitFor { ui.shown("M3-selected.pdf") }; ui.click("К черновику")
            ui.click("История")
            // Destroy the actual Activity/ViewModel; construct a new one against the encrypted record.
            parent.pause().stop().destroy()
            parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
            ui = Ui(parent.get())
            ui.waitFor { ui.shown("Получить файл") }
            assertEquals(saved.proof, app.vault.read().saved!!.proof)
            assertEquals(1, app.authority.exchangeCount)
            ui.click("Чат"); ui.waitFor { ui.shown("Просмотреть файлы") && ui.shown("Fixture result for: M3 same account chat") }
            ui.click("Просмотреть файлы"); ui.waitFor { ui.shown("M3-selected.pdf") }; ui.click("К черновику")
            ui.click("Аккаунт"); ui.waitFor { ui.shown("fixture-a") }; ui.click("Выйти")
            ui.waitFor { ui.shown("Тестовый вход") }
            assertNull(app.vault.read().saved); assertFalse(ui.shown("fixture-a")); assertEquals(1, app.authority.logoutCount)
            ui.waitFor { runCatching { MediaStageStore(localRoot).recover(mediaScope).isEmpty() }.getOrDefault(false) }
        } finally {
            prepared?.discard(); parent.pause().stop().destroy(); app.vault.erase()
        }
    }
}
