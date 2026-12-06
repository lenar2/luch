package com.luch.mobile

import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
import android.os.Looper
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.IOException
import java.time.Duration
import java.util.concurrent.atomic.AtomicBoolean

private const val M25_COUNT = 26
private fun original(owner: Char, index: Int) = owner + index.toString(16).padStart(31, '0')
private fun originalCarrier(owner: Char, index: Int) = "${owner}5f00000-bb07-4d58-ae8a-${index.toString(16).padStart(12, '0')}"
private fun originals(owner: Char) = (1..M25_COUNT).map { original(owner,it) }
private fun reply(owner: Char, index: Int) = "M25 $owner verified original $index"

/** Reuse M24's actual loopback Home transport. Faults happen only after a real
 * owned HTTP response; a held body is cancellable by the actual Workspace budget. */
private class M25Wire(owner: Char) : HomeTransport {
    val base = M24HomeTransport(owner)
    var losses = emptySet<String>()
    var stallId: String? = null
    var stallNext = false
    var heldId: String? = null
        private set
    var heldCancelled = false
        private set
    private var inBatch = false
    val historyCount get() = base.requests.count { it.first == "home/api/core/chats" }

    fun lastBatch(): List<String> {
        val requests = base.requests.toList()
        val start = requests.indexOfLast { it.first == "home/api/core/chats" }
        check(start >= 0)
        return requests.drop(start + 1).takeWhile { it.first != "home/api/core/native-jobs" }
            .filter { it.first == "home/api/core/chats/result" }.mapNotNull { it.second }
    }

    fun prepareStall(id: String? = null) {
        heldId = null; heldCancelled = false; stallId = id; stallNext = id == null
    }

    override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse {
        if (path == "home/api/core/chats") inBatch = true
        if (path == "home/api/core/native-jobs") inBatch = false
        val response = base.exchange(path,json,csrf,limit)
        if (path == "home/api/core/chats/result") {
            val id = json?.decodeToString()?.let { Regex("\"id\"\\s*:\\s*\"([a-f0-9]{32})\"").find(it)?.groupValues?.get(1) }
            if (inBatch && (stallNext || id == stallId)) {
                stallNext = false; stallId = null; heldId = id
                try { delay(HOME_CALL_TIMEOUT_MILLIS * 2) }
                finally { heldCancelled = true }
            }
            if (id != null && id in losses) throw IOException("M25 fixture: actual owned response lost")
        }
        return response
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeM25RecoveryFairnessTest : NativeM24Harness() {
    private fun attachWire(ui: Ui, model: SessionViewModel, wire: M25Wire, proof: SessionProof) {
        val finished = AtomicBoolean(); var attached = false
        CoroutineScope(Dispatchers.Main).launch {
            attached = model.attachSession(proof, PrincipalGateway(HomeApi(wire),proof))
            finished.set(true)
        }
        await(ui,"M25 actual Home attachment") { finished.get() }
        assertTrue(attached)
        ready(ui,model,proof.username)
    }
    private fun seed(owner: Char, scope: String) {
        val prefs = app.getSharedPreferences("opaque-pending-ids",Context.MODE_PRIVATE)
        val admitted = (2..M25_COUNT step 2).map { "${original(owner,it)}:${originalCarrier(owner,it)}" }.toSet()
        assertTrue(prefs.edit().putStringSet(scope,originals(owner).toSet())
            .putStringSet("admitted:$scope",admitted).commit())
    }
    private fun retained(scope: String) = app.getSharedPreferences("opaque-pending-ids",Context.MODE_PRIVATE)
        .getStringSet(scope,emptySet()).orEmpty().toSet()
    private fun cursor(scope: String) = app.getSharedPreferences("opaque-pending-ids",Context.MODE_PRIVATE)
        .getString("recovery-cursor:$scope",null)
    private fun refresh(ui: Ui, model: SessionViewModel, wire: M25Wire) {
        val before = wire.historyCount
        clickLive(ui,"refresh-workspace")
        await(ui,"M25 native refresh dispatched") { wire.historyCount > before }
        await(ui,"M25 refresh finished or actual body held") { wire.heldId != null || !model.workspace.state.value.busy }
        if (wire.heldId != null && !wire.heldCancelled) {
            assertTrue(model.workspace.state.value.busy)
            // Actual Android main-looper virtual time, not an invented timeout result.
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(HOME_CALL_TIMEOUT_MILLIS + 500))
            await(ui,"M25 shared budget cancels held body") { wire.heldCancelled }
        }
        settled(ui,model)
    }
    private fun reach(ui: Ui, tag: String, index: Int) {
        frame(ui)
        fun visible() = ui.tag(tag)?.let { node -> node.boundsInRoot.width > 0f &&
            node.boundsInRoot.height > 0f && node.boundsInRoot.top >= 0f &&
            node.boundsInRoot.bottom <= ui.height.toFloat() &&
            node.config.getOrNull(SemanticsProperties.Disabled) == null } == true
        if (!visible()) {
            val scroll = ui.nodes().first { it.config.getOrNull(SemanticsActions.ScrollToIndex)?.action != null }
            assertTrue(scroll.config[SemanticsActions.ScrollToIndex].action!!.invoke(index))
        }
        await(ui,"native recovery control $tag") { visible() }
    }
    private fun reachMissing(ui: Ui, model: SessionViewModel, id: String) {
        val index = model.workspace.state.value.chatRecoveryIds.sorted().indexOf(id)
        assertTrue("unavailable original remains individually represented",index>=0)
        reach(ui,"recover-chat-$id",index+1)
    }

    @Test fun actualNativeRefreshColdAndManualTailReadNeverStarveOwnedOriginal() {
        requireFixture("fairness")
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f },app.resources.displayMetrics)
        val saved = app.signedIn("fixture-a",HomeSelection(MobileDestination.CHAT,HomeLocale.RU))
        val scope = saved.proof.scopeKey
        val all = originals('a')
        val automatic = original('a',22); val manual = original('a',26)
        val uncertain = original('a',1); val pending = original('a',2)
        var parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val wire = M25Wire('a'); val coldWire = M25Wire('a'); val bWire = M25Wire('b')
        try {
            var ui = Ui(parent.get(),900,1000); var model = model(ui)
            ready(ui,model,"fixture-a")
            seed('a',scope)
            wire.losses = setOf(uncertain,manual)
            attachWire(ui,model,wire,saved.proof)
            val first = wire.lastBatch()
            assertEquals(all.take(20),first)
            assertEquals(all.toSet(),retained(scope))
            assertEquals(ChatPhase.PENDING,model.workspace.state.value.history.single { it.id==pending }.phase)
            assertEquals(originalCarrier('a',2),model.workspace.state.value.history.single { it.id==pending }.carrierId)
            assertTrue(uncertain in model.workspace.state.value.unresolved)
            selectRoute(ui,model)
            val draft = "  M25 точный черновик 🌿\nKeep this original draft\n"
            seedDraft(ui,model,HomeLocale.RU,draft)
            val draftFile = java.io.File(app.noBackupFilesDir,"m7-test-voice/draft.bin")
            val draftBytes = draftFile.readBytes()
            fun unchanged() {
                assertEquals(draft,model.workspace.state.value.draft)
                assertArrayEquals(draftBytes,draftFile.readBytes())
                assertFalse(model.workspace.state.value.canSend)
                assertTrue(uncertain in model.workspace.state.value.unresolved)
                assertTrue(pending in retained(scope))
            }
            unchanged()

            // The later terminal body should survive a different, subsequently stalled body.
            // On unmodified M24 the later body is never requested at all.
            wire.prepareStall(original('a',23))
            refresh(ui,model,wire)
            val second = wire.lastBatch()
            val autoRow = model.workspace.state.value.history.singleOrNull { it.id==automatic }
            val autoRecovered = autoRow?.isProven == true && autoRow.carrierId==originalCarrier('a',22) &&
                autoRow.reply==reply('a',22)
            println("M25_NATIVE_PREFIX first=$first second=$second lateRead=${automatic in second} lateProven=$autoRecovered held=${wire.heldId} heldCancelled=${wire.heldCancelled}")
            assertTrue(second.size<=20)
            unchanged()
            rasterLive(ui,"m25-ru-after-tail-budget")

            // Regardless of rotation, hold the first actual returned body of the next batch
            // until the original 85s aggregate deadline. It must not pin the next cold read.
            wire.prepareStall()
            refresh(ui,model,wire)
            val stalled = requireNotNull(wire.heldId)
            assertTrue(wire.heldCancelled)
            assertEquals(listOf(stalled),wire.lastBatch())
            val beforeCold = retained(scope)
            val savedCursor = cursor(scope)
            unchanged()
            val exchanges = app.authority.exchangeCount
            parent.pause().stop().destroy()
            parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
            ui = Ui(parent.get(),900,1000); model = model(ui)
            ready(ui,model,"fixture-a")
            // The built-in synthetic session restore may attempt local fixture rows first,
            // but no new login or local ID deletion is permitted. Then attach real Home wire.
            assertEquals(exchanges,app.authority.exchangeCount)
            assertEquals(beforeCold,retained(scope))
            val restoredCursor = cursor(scope)
            coldWire.losses = setOf(uncertain,manual)
            attachWire(ui,model,coldWire,saved.proof)
            val cold = coldWire.lastBatch()
            val expectedCold = restoredCursor?.let { last ->
                beforeCold.sorted().firstOrNull { it > last } ?: beforeCold.minOrNull()
            }
            println("M25_NATIVE_COLD timeoutId=$stalled savedCursor=$savedCursor restoredCursor=$restoredCursor expected=$expectedCold read=$cold ids=${retained(scope)} exactDraft=${model.workspace.state.value.draft==draft} exchanges=${app.authority.exchangeCount}")
            assertTrue(cold.size<=20)
            selectRoute(ui,model)
            unchanged()

            // The far-tail individual native control is reachable on both versions.
            clickLive(ui,"nav-tasks"); settled(ui,model)
            reachMissing(ui,model,manual)
            val manualIndex=model.workspace.state.value.chatRecoveryIds.sorted().indexOf(manual)+1
            reach(ui,"recover-chat-details-$manual",manualIndex)
            clickLive(ui,"recover-chat-details-$manual")
            await(ui,"actual visible original ID in Details") { ui.shown(manual) }
            rasterLive(ui,"m25-ru-manual-last-id")
            val beforeManual = retained(scope)
            val cursorBeforeManual=cursor(scope)
            val readsBefore = coldWire.base.requests.count { it.second==manual && it.first=="home/api/core/chats/result" }
            clickLive(ui,"recover-chat-$manual"); settled(ui,model)
            assertEquals(beforeManual,retained(scope))
            assertTrue(manual in model.workspace.state.value.chatRecoveryIds)
            assertEquals(readsBefore+1,coldWire.base.requests.count { it.second==manual && it.first=="home/api/core/chats/result" })
            coldWire.losses = setOf(uncertain)
            reachMissing(ui,model,manual)
            clickLive(ui,"recover-chat-$manual"); settled(ui,model)
            val savedAnswer = model.workspace.state.value.history.single { it.id==manual }
            assertTrue(savedAnswer.isProven)
            assertEquals(originalCarrier('a',26),savedAnswer.carrierId)
            assertEquals(reply('a',26),savedAnswer.reply)
            assertEquals(beforeManual-manual,retained(scope))
            assertEquals(cursorBeforeManual,cursor(scope))
            assertEquals(readsBefore+2,coldWire.base.requests.count { it.second==manual && it.first=="home/api/core/chats/result" })
            val s = model.workspace.state.value
            val answerIndex = (if(s.chatRecoveryIds.isEmpty()) 0 else 1+s.chatRecoveryIds.size) + 1 +
                s.history.sortedByDescending { it.createdSeconds }.indexOfFirst { it.id==manual }
            reach(ui,"history-open-answer-$manual",answerIndex)
            clickLive(ui,"history-open-answer-$manual")
            await(ui,"manual same-ID saved answer") { model.workspace.state.value.openedResult?.phase==ResultViewPhase.CHAT && !model.workspace.state.value.busy }
            assertEquals(manual,model.workspace.state.value.openedResult!!.target.id)
            assertEquals(reply('a',26),model.workspace.state.value.openedResult!!.chat!!.reply)
            rasterLive(ui,"m25-ru-manual-same-id-result")
            assertEquals(draft,model.workspace.state.value.draft)
            assertArrayEquals(draftBytes,draftFile.readBytes())
            println("M25_NATIVE_MANUAL exactId=$manual returnedCarrier=${savedAnswer.carrierId} readDelta=${coldWire.base.requests.count { it.second==manual && it.first=="home/api/core/chats/result" }-readsBefore} reachable=true sends=0")

            val ownA = retained(scope)
            model.signOut()
            await(ui,"M25 synthetic signed-out surface") { model.workspace.state.value.account==null && model.session.state.value.stage==SessionStage.GUEST }
            val start = model.session.start()!!
            model.returned(Intent().setData(Uri.parse(app.authority.approve(start,"fixture-b"))))
            ready(ui,model,"fixture-b")
            val proofB = app.vault.read().saved!!.proof
            seed('b',proofB.scopeKey)
            attachWire(ui,model,bWire,proofB)
            assertEquals(originals('b').take(20),bWire.lastBatch())
            assertEquals(originals('b').toSet(),retained(proofB.scopeKey))
            assertEquals(ownA,retained(scope))
            assertTrue(model.workspace.state.value.history.all { it.id.startsWith('b') })
            println("M25_NATIVE_ACCOUNT A=$scope B=${proofB.scopeKey} Bfirst=${bWire.lastBatch().first()} Aunchanged=true")
            noDispatch(wire.base,coldWire.base,bWire.base)
            // Report the positive/negative controls before the two intended M24 failures.
            assertTrue("M25: later verified terminal must be reached beyond the persistent first 20 and survive the later budget timeout",autoRecovered)
            assertEquals(stalled,savedCursor)
            assertNotNull(restoredCursor)
            assertEquals(expectedCold,cold.firstOrNull())
            assertNotEquals("M25: a timed-out head must not pin cold recovery",stalled,cold.firstOrNull())
        } finally {
            parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase()
        }
    }
}
