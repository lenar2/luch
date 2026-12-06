package com.luch.mobile

import android.app.Activity
import android.app.Application
import android.content.Intent
import android.net.Uri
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
import androidx.core.content.FileProvider
import androidx.core.content.IntentCompat
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.runBlocking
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

internal class NativeArtifactTestApplication : Application(), SessionFixtureEnvironment {
    val samples by lazy { fixtureArtifactSamples(this) }
    val home by lazy { FixtureHome(FixtureNativeTasks(), samples) }
    val grants = MemoryFixtureGrants()
    override val authority by lazy { FixtureAuthority(grants, home) }
    override val vault by lazy { EncryptedSessionVault(File(noBackupFilesDir, "m6-auth/session.bin"), JcaSessionKeys(), packageName) }
    val journal get() = FileArtifactJournal(File(noBackupFilesDir, "saved-artifact-v6/selection.json"))
    fun signedIn(): StoredSession = runBlocking {
        val verifier = AuthSecret("v".repeat(43)); val start = NativeStart("s".repeat(43), pkce(verifier),
            HomeSelection(MobileDestination.TASKS, HomeLocale.RU))
        val result = ReturnPolicy(FIXTURE_RETURN).parse(authority.approve(start, "fixture-a"))!!
        val credential = authority.exchange(NativeExchange(start.state, result.code!!, verifier))
        val proof = (authority.inspect(credential) as AuthorityCheck.Verified).proof
        StoredSession(credential, proof).also { vault.write(AuthDisk(start.selection, proof.principal, it)) }
    }
}

@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
abstract class NativeArtifactHarness {
    internal val app get() = ApplicationProvider.getApplicationContext<NativeArtifactTestApplication>()
    private fun root(view: View): ViewRootForTest? {
        if (view is ViewRootForTest) return view
        if (view is ViewGroup) for (i in 0 until view.childCount) root(view.getChildAt(i))?.let { return it }
        return null
    }
    private fun tree(node: SemanticsNode): List<SemanticsNode> = listOf(node) + node.children.flatMap(::tree)
    private fun shows(node: SemanticsNode, value: String) = node.config.getOrNull(SemanticsProperties.Text)?.any { it.text == value } == true
    protected inner class Ui(private val activity: Activity) {
        val decor = activity.window.decorView
        fun advance() {
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
            decor.measure(View.MeasureSpec.makeMeasureSpec(411, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(1000, View.MeasureSpec.EXACTLY))
            decor.layout(0, 0, 411, 1000); root(decor)?.measureAndLayoutForTest()
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
        }
        fun nodes() = root(decor)?.let { tree(it.semanticsOwner.rootSemanticsNode) }.orEmpty()
        fun shown(value: String) = nodes().any { shows(it, value) }
        fun tag(value: String) = nodes().any { it.config.getOrNull(SemanticsProperties.TestTag) == value }
        fun waitFor(label: String, predicate: () -> Boolean) {
            val until = System.nanoTime() + 10_000_000_000L
            while (System.nanoTime() < until) { advance(); if (predicate()) return; Thread.sleep(5) }
            assertTrue("native artifact UI missing $label; visible=" +
                nodes().mapNotNull { n -> n.config.getOrNull(SemanticsProperties.Text)?.joinToString { x -> x.text } }, predicate())
        }
        private fun action(predicate: (SemanticsNode) -> Boolean) = nodes().firstOrNull { it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
            it.config.getOrNull(SemanticsProperties.Disabled) == null && tree(it).any(predicate) }
        fun click(value: String) {
            waitFor(value) { action { shows(it, value) } != null }
            assertTrue(action { shows(it, value) }!!.config[SemanticsActions.OnClick].action!!.invoke()); advance()
        }
        fun clickTag(value: String) {
            waitFor(value) { action { it.config.getOrNull(SemanticsProperties.TestTag) == value } != null }
            assertTrue(action { it.config.getOrNull(SemanticsProperties.TestTag) == value }!!.config[SemanticsActions.OnClick].action!!.invoke()); advance()
        }
        fun scroll(index: Int) {
            waitFor("task list scroll") { nodes().any { it.config.getOrNull(SemanticsActions.ScrollToIndex)?.action != null } }
            val node = nodes().first { it.config.getOrNull(SemanticsActions.ScrollToIndex)?.action != null }
            assertTrue(node.config[SemanticsActions.ScrollToIndex].action!!.invoke(index)); advance()
        }
        fun nextIntent(): Intent? = shadowOf(activity).nextStartedActivity ?: shadowOf(app).nextStartedActivity
        fun chooser(): Intent {
            var result: Intent? = null
            waitFor("system chooser") { result = nextIntent(); result != null }
            assertEquals(Intent.ACTION_CHOOSER, result!!.action)
            return IntentCompat.getParcelableExtra(result!!, Intent.EXTRA_INTENT, Intent::class.java)!!
        }
    }
    internal fun verifyBytes(intent: Intent, action: String, sample: FixtureArtifactSample): Uri {
        assertEquals(action, intent.action); assertEquals(sample.format.mime, intent.type)
        val uri = if (action == Intent.ACTION_VIEW) intent.data!! else IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java)!!
        assertEquals("content", uri.scheme); assertEquals(uri, intent.clipData!!.getItemAt(0).uri)
        assertEquals(Intent.FLAG_GRANT_READ_URI_PERMISSION, intent.flags and
            (Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION or Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION))
        assertArrayEquals(sample.data, app.contentResolver.openInputStream(uri)!!.use { it.readBytes() })
        return uri
    }
}

// Each actual Activity scenario has its own JVM fork, preserving M5's Compose test isolation.
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeArtifactTestApplication::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeArtifactComposeTest : NativeArtifactHarness() {
    @Test fun actualNativePngPreviewExplicitOpenShareAndColdReopenSameVerifiedFileThenDocument() {
        val saved = app.signedIn()
        val png = app.samples.single { it.key == "png" }
        val docx = app.samples.single { it.key == "docx" }
        val pdf = app.samples.single { it.key == "pdf" }
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            var ui = Ui(parent.get())
            ui.waitFor("saved task list") { ui.shown("Задачи и файлы") }; ui.scroll(4)
            ui.clickTag("read-artifact-${png.id("fixture-a")}")
            ui.waitFor("native PNG preview") { ui.shown(png.filename) && ui.tag("artifact-preview-image") }
            assertEquals(1, app.home.artifactReads); assertNull(ui.nextIntent())
            assertTrue(File(app.cacheDir, "mobile-exports").listFiles().orEmpty().isEmpty())
            ui.click("Открыть в приложении"); val open = verifyBytes(ui.chooser(), Intent.ACTION_VIEW, png)
            ui.click("Поделиться"); val share = verifyBytes(ui.chooser(), Intent.ACTION_SEND, png)
            assertNotEquals(open, share); assertEquals(1, app.home.artifactReads); assertEquals(0, app.home.sends)
            val selected = app.journal.read()!!
            assertEquals(png.id("fixture-a"), selected.memo.jobId); assertEquals(sha256(png.data), selected.memo.stamp!!.sha)
            parent.pause().stop().destroy()
            parent = Robolectric.buildActivity(SessionActivity::class.java).setup(); ui = Ui(parent.get())
            ui.waitFor("recovery panel") { ui.shown("Ранее выбранный файл") }
            assertFalse(ui.shown(png.id("fixture-a")))
            ui.clickTag("remembered-file-details"); ui.waitFor("exact reopened identity") { ui.shown(png.id("fixture-a")) }
            assertTrue(runCatching { app.contentResolver.openInputStream(open)!!.use { it.readBytes() } }.isFailure)
            assertTrue(runCatching { app.contentResolver.openInputStream(share)!!.use { it.readBytes() } }.isFailure)
            assertEquals(1, app.home.artifactReads); assertNull(ui.nextIntent())
            ui.click("Открыть сохранённый файл")
            ui.waitFor("same saved PNG after restart") { ui.shown(png.filename) && ui.tag("artifact-preview-image") }
            assertEquals(selected, app.journal.read()); assertEquals(saved.proof, app.vault.read().saved!!.proof)
            assertEquals(HomeSelection(MobileDestination.TASKS, HomeLocale.RU), app.vault.read().selection)
            assertEquals(2, app.home.artifactReads); assertEquals(1, app.authority.exchangeCount)
            ui.click("Закрыть"); ui.waitFor("recovered recent list") { ui.shown("Задачи и файлы") }
            ui.scroll(7); ui.clickTag("read-artifact-${docx.id("fixture-a")}")
            ui.waitFor("document text preview") { ui.shown(docx.filename) && ui.shown("Verified synthetic document — Пример\nSecond paragraph") }
            assertEquals(3, app.home.artifactReads); assertEquals(0, app.home.sends); assertNull(ui.nextIntent())
            ui.click("Закрыть"); ui.waitFor("recent list retains the prior reading position") {
                ui.tag("read-artifact-${docx.id("fixture-a")}")
            }
            ui.scroll(6); ui.clickTag("read-artifact-${pdf.id("fixture-a")}")
            ui.waitFor("native PDF or honest platform fallback") {
                ui.shown(pdf.filename) && (ui.tag("artifact-preview-image") || ui.tag("artifact-preview-unavailable"))
            }
            assertNull(ui.nextIntent())
            ui.click("Открыть в приложении"); verifyBytes(ui.chooser(), Intent.ACTION_VIEW, pdf)
            assertEquals(4, app.home.artifactReads); assertEquals(0, app.home.sends)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); clearLocalExports(app) }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeArtifactTestApplication::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeArtifactRevocationComposeTest : NativeArtifactHarness() {
    @Test fun actualRevokedSessionAfterPreviewFencesNewShareAndDeletesPreviouslyPreparedOwnUri() {
        val saved = app.signedIn(); val png = app.samples.single { it.key == "png" }
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get()); ui.waitFor("tasks") { ui.shown("Задачи и файлы") }; ui.scroll(4)
            ui.clickTag("read-artifact-${png.id("fixture-a")}")
            ui.waitFor("PNG preview") { ui.tag("artifact-preview-image") }
            ui.click("Поделиться"); val old = verifyBytes(ui.chooser(), Intent.ACTION_SEND, png)
            assertTrue(app.grants.remove(sha256(saved.credential.value.encodeToByteArray())))
            ui.click("Поделиться")
            ui.waitFor("revoked session") { ui.shown("Тестовый вход") }
            assertFalse(ui.shown(png.filename)); assertNull(ui.nextIntent()); assertNull(app.journal.read())
            assertTrue(runCatching { app.contentResolver.openInputStream(old)!!.use { it.readBytes() } }.isFailure)
            assertTrue(File(app.cacheDir, "mobile-exports").listFiles().orEmpty().isEmpty())
            assertEquals(1, app.home.artifactReads); assertEquals(0, app.home.sends)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); clearLocalExports(app) }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeArtifactTestApplication::class)
class NativeArtifactSaveFenceComposeTest : NativeArtifactHarness() {
    @Test fun actualDocumentPickerLateCallbackAfterRevocationNeverWritesSelectedUri() {
        val saved = app.signedIn(); val text = app.samples.single { it.key == "text" }
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val target = File(app.cacheDir, "mobile-capture/m6-chosen-destination.txt").apply { parentFile!!.mkdirs(); writeText("keep old bytes") }
        try {
            refreshFixtureProvider(app)
            val uri = FileProvider.getUriForFile(app, "${app.packageName}.exports", target)
            val ui = Ui(parent.get()); ui.waitFor("tasks") { ui.shown("Задачи и файлы") }; ui.scroll(7)
            ui.clickTag("read-artifact-${text.id("fixture-a")}")
            ui.waitFor("text preview") { ui.tag("artifact-preview-text") }
            ui.click("Сохранить")
            val launch = shadowOf(parent.get()).nextStartedActivityForResult ?: error("No actual document picker")
            assertEquals(Intent.ACTION_CREATE_DOCUMENT, launch.intent.action)
            assertEquals("text/plain", launch.intent.type); assertEquals(text.filename, launch.intent.getStringExtra(Intent.EXTRA_TITLE))
            assertTrue(app.grants.remove(sha256(saved.credential.value.encodeToByteArray())))
            parent.pause().resume()
            ui.waitFor("session revoked") { ui.shown("Тестовый вход") }
            shadowOf(parent.get()).callOnActivityResult(launch.requestCode, Activity.RESULT_OK, Intent().setData(uri))
            repeat(3) { ui.advance() }
            assertEquals("keep old bytes", target.readText()); assertNull(app.journal.read()); assertEquals(0, app.home.sends)
        } finally {
            target.delete(); parent.pause().stop().destroy(); app.vault.erase(); clearLocalExports(app)
        }
    }
}
