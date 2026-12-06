package com.luch.mobile

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Canvas
import android.net.Uri
import android.os.Looper
import android.provider.Settings
import android.view.View
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.InternalComposeUiApi
import androidx.compose.ui.semantics.getOrNull
import androidx.lifecycle.ViewModelProvider
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.IOException
import java.time.Duration
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.atomic.AtomicBoolean

private fun rid(owner: Char, digit: Char) = owner.toString().repeat(31) + digit
private fun carrier(owner: Char, digit: Char) = "$owner${digit}68b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
private fun nativeTask(owner: Char, digit: Char) = carrier(owner, digit)

/** Read-only test transport around the existing actual loopback Home handlers.
 * The delay occurs after the real HTTP response body. Test-only gates record
 * parent cancellation separately from deliberately late delivery. No Send/cancel. */
internal class M24HomeTransport(owner: Char) : HomeTransport {
    val url = requireNotNull(System.getenv("LUCH_TEST_HOME_URL")).toHttpUrl()
    private val cookie = Cookie.Builder().name("luch_home_sid").value(owner.toString().repeat(48))
        .hostOnlyDomain("127.0.0.1").path("/home").build()
    private val base = HomeHttpTransport.loopbackFixture(url, OkHttpClient.Builder().cookieJar(object : CookieJar {
        override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) = Unit
        override fun loadForRequest(url: HttpUrl) = if (cookie.matches(url)) listOf(cookie) else emptyList()
    }).build())
    val requests = CopyOnWriteArrayList<Pair<String, String?>>()
    var timeoutId: String? = null
    data class Gate(val path: String, val id: String?, val ignoreCancellation: Boolean, val fail: Boolean) {
        val started = AtomicBoolean(); val arrived = AtomicBoolean(); val released = AtomicBoolean()
        val cancelledCaller = AtomicBoolean()
        val release = CompletableDeferred<Unit>()
    }
    @Volatile private var next: Gate? = null
    fun hold(path: String, id: String? = null, ignoreCancellation: Boolean = false, fail: Boolean = false): Gate =
        Gate(path, id, ignoreCancellation, fail).also { check(next == null); next = it }

    override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse {
        require(path !in setOf("home/api/core/chats/send", "home/api/core/native-jobs/cancel")) { "M24 read-only test" }
        val id = json?.decodeToString()?.let { Regex("\"id\"\\s*:\\s*\"([a-f0-9]{32})\"").find(it)?.groupValues?.get(1) }
        requests += path to id
        if (path == "home/api/core/chats/result" && id != null && id == timeoutId)
            throw IOException("M24 synthetic interrupted response")
        val held = next?.takeIf { it.path == path && (it.id == null || it.id == id) }
        if (held == null) return base.exchange(path, json, csrf, limit)
        next = null; held.started.set(true)
        val caller = currentCoroutineContext()[Job]
        // Force a late callback boundary in this isolated test only; the user-facing
        // app still uses the normal cancellable OkHttp transport.
        val response = withContext(NonCancellable) {
            base.exchange(path, json, csrf, limit).also {
                held.arrived.set(true)
                held.release.await()
            }
        }
        held.cancelledCaller.set(caller?.isCancelled == true)
        held.released.set(true)
        if (!held.ignoreCancellation && held.cancelledCaller.get()) throw CancellationException("Caller disposed during native read")
        if (held.fail) throw IOException("M24 synthetic lost result response")
        return response
    }
}

@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
internal abstract class NativeM24Harness : BrandVisualHarness() {
    protected fun requireFixture(mode: String) {
        assumeTrue("Set LUCH_M24_FIXTURE_MODE=$mode with the matching fresh loopback fixture",
            System.getenv("LUCH_M24_FIXTURE_MODE") == mode && System.getenv("LUCH_TEST_HOME_URL") != null)
    }
    @Before fun reducedMotion() {
        // The host exercises the actual Android reduced-motion setting; a held
        // response must not make the test driver wait on endless indicator frames.
        Settings.Global.putFloat(app.contentResolver,Settings.Global.ANIMATOR_DURATION_SCALE,0f)
    }
    protected fun model(ui: Ui) = ViewModelProvider(ui.activity as SessionActivity)[SessionViewModel::class.java]
    protected fun trace(message: String) {
        println("M24_NATIVE $message")
        System.getenv("LUCH_M18_VISUAL_DIR")?.let {
            val dir=java.io.File(it); check(dir.isDirectory||dir.mkdirs())
            java.io.File(dir,"m24-native-progress.log").appendText(message+"\n")
        }
    }
    // Drive bounded main-looper frames and actual Compose measure/layout, including
    // when a deliberately delayed HTTP response owns the busy indicator.
    protected fun frame(ui: Ui) {
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(16))
        // Lazy content needs the explicit host measure while settled. Avoid forcing
        // synchronous layout on the two continuously animated progress bars during
        // a deliberately held wire call; the looper still runs the actual recomposition.
        if (model(ui).workspace.state.value.busy) return
        ui.decor.measure(View.MeasureSpec.makeMeasureSpec(ui.width, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(ui.height, View.MeasureSpec.EXACTLY))
        ui.decor.layout(0,0,ui.width,ui.height)
        NativeTestWindows.root(ui.decor)?.measureAndLayoutForTest()
        NativeTestWindows.dialog()?.window?.decorView?.let { dialog ->
            dialog.measure(View.MeasureSpec.makeMeasureSpec(ui.width, View.MeasureSpec.AT_MOST),
                View.MeasureSpec.makeMeasureSpec(ui.height, View.MeasureSpec.AT_MOST))
            dialog.layout(0,0,dialog.measuredWidth,dialog.measuredHeight)
            NativeTestWindows.root(dialog)?.measureAndLayoutForTest()
        }
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(16))
    }
    protected fun await(ui: Ui, label: String, condition: () -> Boolean) {
        trace("wait $label")
        val until=System.nanoTime()+12_000_000_000L
        while(System.nanoTime()<until) {
            if(condition()) { trace("ok $label"); return }
            frame(ui)
            Thread.sleep(5)
        }
        assertTrue("native M24 missing $label; current tags="+ui.nodes().mapNotNull{it.config.getOrNull(SemanticsProperties.TestTag)},condition())
    }
    protected fun clickLive(ui: Ui, tag: String) {
        await(ui,"enabled $tag") {
            ui.tag(tag)?.let { it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
                it.config.getOrNull(SemanticsProperties.Disabled) == null } == true
        }
        assertTrue(ui.tag(tag)!!.config[SemanticsActions.OnClick].action!!.invoke())
        frame(ui)
    }
    protected fun ready(ui: Ui, model: SessionViewModel, owner: String) {
        await(ui,"verified $owner workspace") {
            model.session.state.value.stage == SessionStage.SIGNED_IN &&
                model.workspace.state.value.account?.username == owner &&
                !model.workspace.state.value.busy && !model.media.state.value.busy
        }
    }
    /** Test-only injection of the real loopback wire into the same signed-in native
     * attachment method. The SessionActivity/vault/Compose/navigation remain actual. */
    protected fun attach(ui: Ui, model: SessionViewModel, transport: M24HomeTransport, proof: SessionProof) {
        val attached = AtomicBoolean()
        var accepted = false
        CoroutineScope(Dispatchers.Main).launch {
            accepted = model.attachSession(proof, PrincipalGateway(HomeApi(transport), proof))
            attached.set(true)
        }
        await(ui,"existing Home attachment") { attached.get() }
        assertTrue(accepted)
        ready(ui, model, proof.username)
    }
    protected fun settled(ui: Ui, model: SessionViewModel) {
        await(ui,"settled workspace") { !model.workspace.state.value.busy }
        frame(ui)
    }
    protected fun selectRoute(ui: Ui, model: SessionViewModel) {
        if (model.workspace.state.value.selectedConversation != null) return
        clickLive(ui,"conversation-chooser")
        // The existing dialog is laid out once the read has settled.
        await(ui,"chooser read") { !model.workspace.state.value.busy }
        frame(ui)
        clickLive(ui,"choose-conversation-chatgpt-0")
        await(ui,"exact route") { NativeTestWindows.dialog() == null && model.workspace.state.value.selectedConversation != null }
        frame(ui)
    }
    protected fun openAnswer(ui: Ui, model: SessionViewModel, id: String) {
        settled(ui, model)
        assertTrue(model.workspace.state.value.history.any{it.id==id && it.isProven})
        await(ui,"saved answer row $id") { ui.tag("history-open-answer-$id") != null }
        clickLive(ui,"history-open-answer-$id")
        await(ui,"selected exact $id") { model.workspace.state.value.openedResult?.target?.id == id }
    }
    protected fun close(ui: Ui, model: SessionViewModel) {
        fun hasClose(node: SemanticsNode): Boolean =
            node.config.getOrNull(SemanticsProperties.Text)?.any { it.text == "Close" } == true || node.children.any(::hasClose)
        fun button() = ui.nodes().firstOrNull { it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
            it.config.getOrNull(SemanticsProperties.Disabled) == null && hasClose(it) }
        await(ui,"close detail") { button() != null }
        assertTrue(button()!!.config[SemanticsActions.OnClick].action!!.invoke())
        await(ui,"back to history") { model.workspace.state.value.openedResult == null }
    }
    protected fun scrollLive(ui: Ui, delta: Float) {
        val scroll = ui.nodes().firstOrNull { it.config.getOrNull(SemanticsActions.ScrollBy)?.action != null }
        assertNotNull(scroll)
        scroll!!.config[SemanticsActions.ScrollBy].action!!.invoke(0f,delta)
        repeat(5) { frame(ui) }
    }
    protected fun rasterLive(ui: Ui, name: String) {
        repeat(4) { frame(ui) }
        val bitmap = Bitmap.createBitmap(ui.width,ui.height,Bitmap.Config.ARGB_8888)
        try {
            ui.decor.draw(Canvas(bitmap))
            val px = IntArray(ui.width*ui.height)
            bitmap.getPixels(px,0,ui.width,0,0,ui.width,ui.height)
            assertTrue(px.toSet().size>150)
            assertTrue(px.count { it == android.graphics.Color.rgb(243,247,245) } > px.size/30)
            System.getenv("LUCH_M18_VISUAL_DIR")?.let {
                val folder=java.io.File(it); check(folder.isDirectory||folder.mkdirs())
                java.io.File(folder,"$name.png").outputStream().use { out -> assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG,100,out)) }
            }
        } finally { bitmap.recycle() }
    }
    protected fun noDispatch(vararg transport: M24HomeTransport) {
        assertEquals(0, app.home.sends)
        transport.forEach { t ->
            assertTrue(t.requests.none { (path, _) -> path in setOf("home/api/core/chats/send", "home/api/core/native-jobs/cancel") })
        }
    }
    protected fun seedDraft(ui: Ui, model: SessionViewModel, locale: HomeLocale, text: String) {
        val anchor = model.workspace.dictationAnchor(locale)!!
        assertTrue(model.workspace.beginDictation(anchor))
        model.workspace.finishDictation(anchor, "Synthetic local draft seed")
        ui.waitFor("managed draft seed") { ui.editable("composer") == "Synthetic local draft seed" }
        ui.edit("composer", text)
        assertEquals(text, app.voiceDraftStore.read()!!.text)
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeM24ResultSelectionTest : NativeM24Harness() {
    @Test fun delayedSameTaskReadNavigationAndTimeoutDoNotReplaceCurrentlySelectedResult() {
        requireFixture("callbacks")
        val saved = app.signedIn("fixture-a", HomeSelection(MobileDestination.TASKS, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val transport = M24HomeTransport('a'); val gates = mutableListOf<M24HomeTransport.Gate>()
        try {
            val ui = Ui(parent.get(), 900, 1000); val model = model(ui)
            ready(ui, model, "fixture-a"); attach(ui, model, transport, saved.proof)
            val id = rid('a', '4'); val other = rid('a', '3')
            val selected = transport.hold("home/api/core/chats/result", id).also { gates += it }
            openAnswer(ui, model, id)
            await(ui,"actual saved response captured") { selected.arrived.get() }
            await(ui,"real list-to-detail transition") { ui.tag("saved-result-detail") != null }
            assertEquals(id, model.workspace.state.value.openedResult!!.target.id)
            selected.release.complete(Unit)
            settled(ui, model)
            assertTrue(selected.released.get())
            val positive = model.workspace.state.value.openedResult?.phase == ResultViewPhase.CHAT
            println("M24_SELECTED_READ id=$id callerCancelled=${selected.cancelledCaller.get()} phase=${model.workspace.state.value.openedResult?.phase} sends=0")
            rasterLive(ui,"m24-selected-slow-read-en-tablet")
            // Continue the remaining controls even on the unchanged failing M22.
            if (!positive) {
                clickLive(ui,"saved-result-read-again")
                await(ui,"existing explicit same-id retry") { model.workspace.state.value.openedResult?.phase == ResultViewPhase.CHAT && !model.workspace.state.value.busy }
            }
            assertEquals("M24 a second verified saved answer", model.workspace.state.value.openedResult!!.chat!!.reply)
            close(ui, model)

            val outgoing = transport.hold("home/api/core/chats/result", other, ignoreCancellation = true).also { gates += it }
            settled(ui,model)
            await(ui,"outgoing old row") { ui.tag("history-open-answer-$other") != null }
            val retainedOpen = ui.tag("history-open-answer-$other")!!.config[SemanticsActions.OnClick].action!!
            openAnswer(ui, model, other)
            await(ui,"old actual response captured") { outgoing.arrived.get() }
            clickLive(ui,"nav-chat")
            await(ui,"actual Chat destination") { model.session.state.value.selection.section == MobileDestination.CHAT && model.workspace.state.value.openedResult == null }
            clickLive(ui,"nav-tasks")
            await(ui,"returned History") { model.session.state.value.selection.section == MobileDestination.TASKS && model.workspace.state.value.openedResult == null }
            assertTrue(model.workspace.state.value.history.any { it.id == id })
            clickLive(ui,"nav-chat")
            await(ui,"second Chat presentation") { ui.tag("composer") != null }
            // Return the actual old body only after the Chat→History→Chat round trip.
            outgoing.release.complete(Unit)
            settled(ui, model)
            assertTrue(outgoing.released.get())
            assertNull(model.workspace.state.value.openedResult)
            val priorReads=transport.requests.count { it.first.endsWith("/result") }
            retainedOpen.invoke()
            repeat(5) { frame(ui) }
            assertEquals(priorReads,transport.requests.count { it.first.endsWith("/result") })
            assertNull(model.workspace.state.value.openedResult)
            selectRoute(ui, model)
            rasterLive(ui,"m24-nav-late-result-current-chat")
            clickLive(ui,"nav-tasks")
            val timeout = transport.hold("home/api/core/chats/result", other, fail = true).also { gates += it }
            openAnswer(ui, model, other)
            await(ui,"timeout control body") { timeout.arrived.get() }
            timeout.release.complete(Unit); settled(ui, model)
            assertEquals(other, model.workspace.state.value.openedResult!!.target.id)
            assertEquals(ResultViewPhase.UNAVAILABLE, model.workspace.state.value.openedResult!!.phase)
            assertNull(model.workspace.state.value.openedResult!!.chat)
            rasterLive(ui,"m24-timeout-same-id-unavailable")
            clickLive(ui,"saved-result-read-again")
            await(ui,"positive exact same-task retry") { model.workspace.state.value.openedResult?.phase == ResultViewPhase.CHAT && !model.workspace.state.value.busy }
            assertEquals(other, model.workspace.state.value.openedResult!!.chat!!.id)
            assertEquals("M24 a first verified saved answer", model.workspace.state.value.openedResult!!.chat!!.reply)
            rasterLive(ui,"m24-timeout-same-id-recovered")
            noDispatch(transport)
            assertTrue("the actual history selection must survive its own list-to-detail transition and accept a delayed exact same-task result", positive)
        } finally { gates.forEach { it.release.complete(Unit) }; parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeM24AccountTaskFenceTest : NativeM24Harness() {
    @Test fun oldActualTaskStatusCannotReplaceNewAccountSelectedTaskOrItsBusyState() {
        requireFixture("callbacks")
        val saved = app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val a = M24HomeTransport('a'); val b = M24HomeTransport('b'); val gates = mutableListOf<M24HomeTransport.Gate>()
        try {
            val ui = Ui(parent.get(), 900, 1000); val model = model(ui)
            ready(ui, model, "fixture-a"); attach(ui, model, a, saved.proof)
            val aIds = model.workspace.state.value.nativeTasks.entries.map { it.id }.toSet()
            assertEquals(setOf(nativeTask('a','8'),nativeTask('a','9')), aIds)
            val old = a.hold("home/api/core/native-jobs", ignoreCancellation = true).also { gates += it }
            // Drive the same real Workspace poll with a stable synthetic caller, so the
            // deliberately ignored cancellation can actually arrive after A is detached.
            CoroutineScope(Dispatchers.Main).launch { model.workspace.refreshTasks() }
            await(ui,"actual A foreground poll body captured") { old.arrived.get() }
            model.chooseVoiceAware(HomeSelection(MobileDestination.TASKS,HomeLocale.EN))
            await(ui,"A History presentation") { model.session.state.value.selection.section == MobileDestination.TASKS }
            model.signOut()
            await(ui,"signed-out UI") { ui.tag("first-intent-editor") != null && model.workspace.state.value.account == null }
            val start = model.session.start()!!
            model.returned(Intent().setData(Uri.parse(app.authority.approve(start, "fixture-b"))))
            ready(ui, model, "fixture-b")
            val proof = app.vault.read().saved!!.proof
            attach(ui, model, b, proof)
            if (model.session.state.value.selection.section != MobileDestination.TASKS) clickLive(ui,"nav-tasks")
            settled(ui, model)
            val bIds = setOf(nativeTask('b','8'),nativeTask('b','9'))
            assertEquals(bIds, model.workspace.state.value.nativeTasks.entries.map { it.id }.toSet())
            val target = nativeTask('b','8')
            repeat(6) { if (ui.tag("open-saved-task-$target") == null) scrollLive(ui,360f) }
            settled(ui,model)
            val newer = b.hold("home/api/core/native-jobs", ignoreCancellation = true).also { gates += it }
            clickLive(ui,"open-saved-task-$target")
            await(ui,"actual B selection status body captured") { newer.arrived.get() }
            assertEquals(target, model.workspace.state.value.openedResult!!.target.id)
            old.release.complete(Unit)
            await(ui,"late A body returned") { old.released.get() }
            assertTrue(model.workspace.state.value.busy)
            assertEquals(target, model.workspace.state.value.openedResult!!.target.id)
            assertEquals(bIds, model.workspace.state.value.nativeTasks.entries.map { it.id }.toSet())
            assertEquals("fixture-b", model.workspace.state.value.account!!.username)
            newer.release.complete(Unit); settled(ui, model)
            val result = model.workspace.state.value.openedResult!!
            println("M24_ACCOUNT_FENCE oldCallerCancelled=${old.cancelledCaller.get()} oldReleased=${old.released.get()} oldIds=$aIds currentIds=$bIds currentTarget=${result.target.id} phase=${result.phase} sends=0")
            assertEquals(target, result.target.id)
            // Explicit existing retry is a positive control on the original M22 as well.
            if (result.phase != ResultViewPhase.STATUS) {
                clickLive(ui,"saved-result-read-again")
                await(ui,"exact B saved status") { model.workspace.state.value.openedResult?.phase == ResultViewPhase.STATUS && !model.workspace.state.value.busy }
            }
            assertEquals(target, model.workspace.state.value.openedResult!!.target.id)
            assertEquals(NativeTaskPhase.COMPLETED, model.workspace.state.value.openedResult!!.status)
            assertEquals(bIds, model.workspace.state.value.nativeTasks.entries.map { it.id }.toSet())
            assertTrue(model.workspace.state.value.history.all { it.id.startsWith('b') })
            rasterLive(ui,"m24-account-b-current-status")
            noDispatch(a,b)
        } finally { gates.forEach { it.release.complete(Unit) }; parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeM24PendingIdentityTest : NativeM24Harness() {
    @Test fun interruptedAdmissionAndPreviouslyAdmittedIdSurviveActualRecentTwentyRolloverAndColdReopen() {
        requireFixture("identity")
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        val saved = app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val pending = rid('a','1'); val admitting = rid('a','2')
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val first = M24HomeTransport('a'); val coldWire = M24HomeTransport('a')
        val prefs = app.getSharedPreferences("opaque-pending-ids", Context.MODE_PRIVATE)
        try {
            var ui = Ui(parent.get(),900,1000); var model = model(ui)
            ready(ui, model, "fixture-a")
            // This is the existing durable opaque marker left by an interrupted response.
            // Server rows are seeded in real isolated SQLite, not a Send simulation.
            assertTrue(prefs.edit().putStringSet(saved.proof.scopeKey,setOf(pending,admitting)).commit())
            attach(ui, model, first, saved.proof)
            val initial = model.workspace.state.value
            assertEquals(ChatPhase.PENDING,initial.history.single{it.id==pending}.phase)
            assertEquals(carrier('a','1'),initial.history.single{it.id==pending}.carrierId)
            assertEquals(ChatPhase.ADMITTING,initial.history.single{it.id==admitting}.phase)
            selectRoute(ui,model)
            val text = "  Новый точный черновик 🌿\nKeep this text\n"
            seedDraft(ui,model,HomeLocale.RU,text)
            val journalBytes = java.io.File(app.noBackupFilesDir,"m7-test-voice/draft.bin").readBytes()
            val initialUnresolved = model.workspace.state.value.unresolved
            val initialSend = model.workspace.state.value.canSend
            val initialIds = prefs.getStringSet(saved.proof.scopeKey, emptySet()).orEmpty().toSet()
            println("M24_ADMISSION_INITIAL unresolved=$initialUnresolved opaqueIds=$initialIds canSend=$initialSend originalPending=$pending admitting=$admitting")
            ui.raster("m24-admitting-initial")

            // Actual fixture inserted twenty newer rows during first job_list;
            // the next real history reads its real ORDER BY ... LIMIT 20.
            first.timeoutId = pending
            clickLive(ui,"refresh-workspace")
            await(ui,"actual bounded recent window") { !model.workspace.state.value.busy && model.workspace.state.value.history.any { it.message.startsWith("M24 newer") } }
            val after = model.workspace.state.value
            println("M24_ROLLOVER historyRows=${after.history.size} originalVisible=${after.history.any{it.id==pending}} admittingVisible=${after.history.any{it.id==admitting}} opaqueIds=${prefs.getStringSet(saved.proof.scopeKey,emptySet())} unresolved=${after.unresolved} canSend=${after.canSend} readIds=${first.requests.filter{it.first.endsWith("/result")}.map{it.second}}")
            assertEquals(text,after.draft)
            assertArrayEquals(journalBytes,java.io.File(app.noBackupFilesDir,"m7-test-voice/draft.bin").readBytes())
            val afterIds=prefs.getStringSet(saved.proof.scopeKey,emptySet()).orEmpty().toSet()
            ui.raster("m24-bounded-history-timeout")
            if (pending in afterIds) {
                // The recovered opaque row is a real, accessible History action,
                // not a fabricated message or uploaded/sent status.
                clickLive(ui,"nav-tasks"); settled(ui,model)
                await(ui,"original missing ID recovery control") { ui.tag("recover-chat-$pending") != null }
                assertTrue(ui.shown("Текущий статус недоступен. Проверка исходного запроса не отправит его повторно."))
                ui.raster("m24-ru-history-recovery-200")
                val count=first.requests.count{it.first.endsWith("/result") && it.second==pending}
                clickLive(ui,"recover-chat-$pending")
                settled(ui,model)
                assertEquals(count+1,first.requests.count{it.first.endsWith("/result") && it.second==pending})
                assertTrue(pending in prefs.getStringSet(saved.proof.scopeKey,emptySet()).orEmpty())
                clickLive(ui,"nav-chat"); settled(ui,model)
                assertEquals(text,model.workspace.state.value.draft)
                assertArrayEquals(journalBytes,java.io.File(app.noBackupFilesDir,"m7-test-voice/draft.bin").readBytes())
            }
            parent.pause().stop().destroy()
            parent=Robolectric.buildActivity(SessionActivity::class.java).setup()
            ui=Ui(parent.get(),900,1000); model=model(ui)
            ready(ui,model,"fixture-a"); attach(ui,model,coldWire,saved.proof)
            selectRoute(ui,model)
            val cold=model.workspace.state.value
            val original=cold.history.singleOrNull{it.id==pending}
            println("M24_COLD original=${original?.phase} carrier=${original?.carrierId} admitting=${cold.history.singleOrNull{it.id==admitting}?.phase} unresolved=${cold.unresolved} canSend=${cold.canSend} exactDraft=${cold.draft==text} opaqueIds=${prefs.getStringSet(saved.proof.scopeKey,emptySet())}")
            assertEquals(text,cold.draft); assertArrayEquals(journalBytes,java.io.File(app.noBackupFilesDir,"m7-test-voice/draft.bin").readBytes())
            ui.raster("m24-cold-resume")
            // Independent direct owned read demonstrates original remains in actual
            // Home even when absent from the bounded history, without any Send.
            if(original == null) {
                val raw=coldWire.exchangeForTest(pending,"fixture-csrf-a")
                assertEquals(200,raw.status); assertTrue(raw.bytes.decodeToString().contains(pending))
            }
            assertTrue("an interrupted admission must remain unresolved until actual admission evidence",admitting in initialUnresolved)
            assertFalse("uncertain admission must not enable text Send",initialSend)
            assertTrue("original admitted request must survive timeout in the existing opaque journal",pending in afterIds)
            assertNotNull("cold exact Home readback must recover original admitted request outside recent twenty",original)
            assertEquals(carrier('a','1'),original!!.carrierId)
            assertTrue(admitting in cold.unresolved); assertFalse(cold.canSend)
            if (!original.isProven) {
                val index=cold.visibleHistory.indexOfFirst{it.id==pending}
                assertTrue(index>=0)
                ui.scrollToHistoryIndex(index)
                clickLive(ui,"chat-check-answer-$pending")
                await(ui,"verified original terminal reply") { !model.workspace.state.value.busy &&
                    model.workspace.state.value.history.singleOrNull{it.id==pending}?.isProven==true }
            }
            val terminal=model.workspace.state.value.history.single{it.id==pending}
            assertEquals(carrier('a','1'),terminal.carrierId)
            assertEquals("Exact Home fixture answer: M24 a pending original",terminal.reply)
            assertFalse(pending in prefs.getStringSet(saved.proof.scopeKey,emptySet()).orEmpty())
            assertTrue(admitting in model.workspace.state.value.unresolved)
            assertFalse(model.workspace.state.value.canSend)
            assertEquals(text,model.workspace.state.value.draft)
            assertArrayEquals(journalBytes,java.io.File(app.noBackupFilesDir,"m7-test-voice/draft.bin").readBytes())
            ui.raster("m24-original-terminal-readback-ru")
            noDispatch(first,coldWire)
        } finally { parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

// Run a direct read on the same real loopback transport from a background coroutine
// while the host main looper stays free; no arbitrary production URL is accepted.
private fun M24HomeTransport.exchangeForTest(id: String, csrf: String): WireResponse =
    kotlinx.coroutines.runBlocking(Dispatchers.IO) { exchange("home/api/core/chats/result","""{"id":"$id"}""".encodeToByteArray(),csrf,16384) }
