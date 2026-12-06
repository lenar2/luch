package com.luch.mobile

import android.app.Activity
import android.app.Application
import android.content.Intent
import android.os.Looper
import android.speech.RecognizerIntent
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

internal open class NativeVoiceTestApplication : Application(), SessionFixtureEnvironment, VoiceFixtureEnvironment {
    protected open fun createHome() = FixtureHome()
    val home by lazy { createHome() }
    val grants = MemoryFixtureGrants()
    override val authority by lazy { FixtureAuthority(grants, home) }
    override val vault by lazy { EncryptedSessionVault(File(noBackupFilesDir, "m7-test-auth/session.bin"), JcaSessionKeys(), packageName) }
    override val voiceDraftStore by lazy { EncryptedVoiceDraft(File(noBackupFilesDir, "m7-test-voice/draft.bin"), JcaSessionKeys(), packageName) }
    val outputs = mutableListOf<RecordedSpeechOutput>()
    override fun speechOutput() = RecordedSpeechOutput().also { outputs += it }
    fun signedIn(owner: String, selection: HomeSelection): StoredSession = runBlocking {
        val verifier = AuthSecret("v".repeat(43)); val start = NativeStart("s".repeat(43), pkce(verifier), selection)
        val result = ReturnPolicy(FIXTURE_RETURN).parse(authority.approve(start, owner))!!
        val credential = authority.exchange(NativeExchange(start.state, result.code!!, verifier))
        val proof = (authority.inspect(credential) as AuthorityCheck.Verified).proof
        StoredSession(credential, proof).also { vault.write(AuthDisk(selection, proof.principal, it)) }
    }
}

@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
abstract class VoiceComposeHarness {
    internal val app get() = ApplicationProvider.getApplicationContext<NativeVoiceTestApplication>()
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
        fun edited() = nodes().firstOrNull { it.config.getOrNull(SemanticsActions.SetText)?.action != null }
            ?.config?.getOrNull(SemanticsProperties.EditableText)?.text
        fun waitFor(label: String, predicate: () -> Boolean) {
            val until = System.nanoTime() + 8_000_000_000L
            while (System.nanoTime() < until) { advance(); if (predicate()) return; Thread.sleep(5) }
            assertTrue("native voice UI missing $label; visible=" +
                nodes().mapNotNull { it.config.getOrNull(SemanticsProperties.Text)?.joinToString { x -> x.text } }, predicate())
        }
        fun action(value: String) = nodes().firstOrNull { it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
            it.config.getOrNull(SemanticsProperties.Disabled) == null && tree(it).any { n -> shows(n, value) } }
        fun click(value: String) {
            waitFor(value) { action(value) != null }; assertTrue(action(value)!!.config[SemanticsActions.OnClick].action!!.invoke()); advance()
        }
        fun edit(text: String) {
            waitFor("composer") { edited() != null }
            assertTrue(nodes().first { it.config.getOrNull(SemanticsActions.SetText)?.action != null }
                .config[SemanticsActions.SetText].action!!.invoke(AnnotatedString(text)))
            advance()
        }
        fun selectRu() {
            click("Выбрать чат"); click("Чат ChatGPT")
        }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class)
class NativeVoiceComposeTest : VoiceComposeHarness() {
    @Test fun installedRuComposerUsesSystemActivityThenEditableRestoreExplicitSendAndStopsExactSavedSpeechOnNavigation() {
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            var ui = Ui(parent.get())
            ui.selectRu(); ui.edit("Начало"); ui.click("Диктовать")
            val launched = shadowOf(parent.get()).nextStartedActivityForResult!!
            assertEquals(SystemDictationActivity::class.java.name, launched.intent.component!!.className)
            parent.pause()
            val wrapper = Robolectric.buildActivity(SystemDictationActivity::class.java, launched.intent).setup()
            val returned = try {
                val shadow = shadowOf(wrapper.get())
                val os = shadow.nextStartedActivityForResult!!
                assertEquals(RecognizerIntent.ACTION_RECOGNIZE_SPEECH, os.intent.action)
                assertEquals("ru-RU", os.intent.getStringExtra(RecognizerIntent.EXTRA_LANGUAGE))
                assertFalse(os.intent.getBooleanExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true))
                shadow.callOnActivityResult(os.requestCode, Activity.RESULT_OK,
                    Intent().putStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS, arrayListOf("Распознано", "другая версия")))
                shadow.resultIntent!!
            } finally { wrapper.pause().stop().destroy() }
            parent.resume()
            shadowOf(parent.get()).callOnActivityResult(launched.requestCode, Activity.RESULT_OK, returned)
            ui.waitFor("editable recognized draft") { ui.edited() == "Начало\nРаспознано" }
            assertEquals(0, app.home.sends); assertEquals(0, app.outputs.size)
            ui.edit("Исправленный черновик")
            assertEquals("Исправленный черновик", app.voiceDraftStore.read()!!.text)
            parent.pause().stop().destroy()
            parent = Robolectric.buildActivity(SessionActivity::class.java).setup(); ui = Ui(parent.get())
            ui.waitFor("cold unsent draft") { ui.edited() == "Исправленный черновик" }
            // M8 restores only the explicitly chosen, freshly verified exact last conversation.
            ui.waitFor("verified last route") { ui.shown("ChatGPT · Изменить") && ui.action("Отправить") != null }
            assertEquals(0, app.home.sends)
            ui.click("Отправить"); assertEquals(1, app.home.sends); assertNull(app.voiceDraftStore.read())
            ui.click("Получить ответ"); ui.click("Получить ответ")
            val saved = "Fixture result for: Исправленный черновик"
            ui.waitFor("saved proven reply") { ui.shown(saved) && ui.action("Озвучить") != null }
            ui.click("Озвучить"); ui.waitFor("verified OS engine") { app.outputs.size == 1 }
            val engine = app.outputs.single()
            assertEquals(HomeLocale.RU, engine.locale); assertEquals(1, app.home.savedResultReads)
            assertTrue(engine.utterances.isEmpty()); engine.events.ready(4000)
            val utterance = engine.utterances.single()
            assertEquals(saved, utterance.second); engine.events.start(utterance.first)
            ui.waitFor("actual engine start") { ui.shown("Читаем…") }
            ui.click("История"); assertEquals(1, engine.closed)
            engine.events.done(utterance.first); assertEquals(1, engine.utterances.size)
            ui.click("Чат"); ui.waitFor("no automatic playback") { ui.action("Озвучить") != null }
            assertEquals(1, app.outputs.size); ui.click("Озвучить")
            ui.waitFor("explicit second read") { app.outputs.size == 2 }
            val second = app.outputs.last(); second.events.ready(4000)
            ui.click("Аккаунт"); assertEquals(1, second.closed)
            ui.click("Выйти"); ui.waitFor("signed out") { ui.shown("Тестовый вход") }
            assertEquals(1, app.home.sends); assertNull(app.voiceDraftStore.read()); assertNull(app.vault.read().saved)
        } finally { parent.pause().stop().destroy(); app.voiceDraftStore.erase(); app.vault.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class)
class NativeVoiceRevocationComposeTest : VoiceComposeHarness() {
    @Test fun systemResultAfterRevocationCannotInsertOrPersistAcrossNewAccount() {
        val signed = app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            var ui = Ui(parent.get())
            ui.waitFor("signed in") { ui.action("Dictate") != null }
            ui.click("Dictate")
            val launched = shadowOf(parent.get()).nextStartedActivityForResult!!
            val id = DictationAdmission.active.value!!
            parent.pause()
            assertTrue(app.grants.remove(sha256(signed.credential.value.encodeToByteArray())))
            parent.resume()
            shadowOf(parent.get()).callOnActivityResult(launched.requestCode, Activity.RESULT_OK,
                dictationReturn(DictationResult(id, DictationPhase.EDITABLE, "late old account transcript")))
            ui.waitFor("revoked") { ui.shown("Test sign-in") }
            assertNull(app.voiceDraftStore.read()); assertNull(DictationAdmission.active.value)
            assertEquals(0, app.home.sends); assertEquals(0, app.outputs.size)
            parent.pause().stop().destroy()
            app.signedIn("fixture-b", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
            parent = Robolectric.buildActivity(SessionActivity::class.java).setup(); ui = Ui(parent.get())
            ui.waitFor("other account") { app.vault.read().saved?.proof?.username == "fixture-b" && ui.edited() == "" }
            assertNull(app.voiceDraftStore.read()); assertFalse(ui.shown("late old account transcript")); assertEquals(0, app.home.sends)
        } finally { parent.pause().stop().destroy(); app.voiceDraftStore.erase(); app.vault.erase() }
    }
}
