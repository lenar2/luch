package com.luch.mobile

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import org.junit.Assert.*
import org.junit.Test
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.junit.runner.RunWith

internal abstract class NativeM26HistoryHarness : NativeM24Harness() {
    private fun original(owner: Char, number: Int) = owner + number.toString(16).padStart(31, '0')
    private fun carrier(owner: Char, number: Int) =
        "${owner}5f00000-bb07-4d58-ae8a-${number.toString(16).padStart(12, '0')}"
    private fun answer(owner: Char, number: Int) = "M25 $owner verified original $number"
    private fun ChatRun.isOriginal(owner: Char, number: Int) =
        id == original(owner, number) && isProven && carrierId == carrier(owner, number) &&
            message == "M25 $owner original $number" && reply == answer(owner, number) &&
            receipt == sha256(answer(owner, number).encodeToByteArray())

    private val pending get() = app.getSharedPreferences("opaque-pending-ids", Context.MODE_PRIVATE)

    private fun seed(owner: Char, scope: String) {
        // Original 22 has a known admission. Original 26 represents a lost admission response.
        assertTrue(pending.edit().putStringSet(scope, setOf(original(owner, 22), original(owner, 26)))
            .putStringSet("admitted:$scope", setOf("${original(owner, 22)}:${carrier(owner, 22)}")).commit())
    }

    private fun historyRows(model: SessionViewModel) = model.workspace.state.value.history

    private fun reachAnswer(ui: Ui, model: SessionViewModel, id: String) {
        val state = model.workspace.state.value
        val position = state.history.sortedByDescending(ChatRun::createdSeconds).indexOfFirst { it.id == id }
        assertTrue("ordinary History has the original row", position >= 0)
        val tag = "history-open-answer-$id"
        fun visible() = ui.tag(tag)?.let { node ->
            node.boundsInRoot.width > 0f && node.boundsInRoot.height > 0f && node.boundsInRoot.top >= 0f &&
                node.boundsInRoot.bottom <= ui.height.toFloat() &&
                node.config.getOrNull(SemanticsProperties.Disabled) == null
        } == true
        frame(ui)
        if (!visible()) {
            val list = ui.nodes().first { it.config.getOrNull(SemanticsActions.ScrollToIndex)?.action != null }
            val recoveryItems = if (state.chatRecoveryIds.isEmpty()) 0 else 1 + state.chatRecoveryIds.size
            assertTrue(list.config[SemanticsActions.ScrollToIndex].action!!.invoke(recoveryItems + 1 + position))
            repeat(5) { frame(ui) }
            repeat(6) { if (!visible()) scrollLive(ui, 120f) }
        }
        await(ui, "visible saved answer button $tag") { visible() }
    }

    private fun verifyOpen(ui: Ui, model: SessionViewModel, wire: M24HomeTransport, owner: Char, number: Int) {
        val id = original(owner, number)
        reachAnswer(ui, model, id)
        assertTrue("original message identifies its row in ordinary History", ui.shown("M25 $owner original $number"))
        val before = wire.requests.count { it.first == "home/api/core/chats/result" && it.second == id }
        clickLive(ui, "history-open-answer-$id")
        await(ui, "original saved reply $owner/$number") {
            model.workspace.state.value.openedResult?.let {
                it.phase == ResultViewPhase.CHAT && it.target.id == id && it.chat?.isOriginal(owner, number) == true
            } == true && !model.workspace.state.value.busy
        }
        assertEquals(before + 1, wire.requests.count { it.first == "home/api/core/chats/result" && it.second == id })
        val state = model.workspace.state.value.openedResult!!
        assertEquals(carrier(owner, number), state.target.carrier)
        frame(ui)
        assertNotNull(ui.tag("saved-result-detail"))
    }

    private fun returnToHistory(ui: Ui, model: SessionViewModel) {
        (ui.activity as SessionActivity).onBackPressedDispatcher.onBackPressed()
        await(ui, "ordinary History after native Back") {
            model.workspace.state.value.openedResult == null &&
                model.session.state.value.selection.section == MobileDestination.TASKS
        }
        settled(ui, model)
    }

    protected fun historyContinuity(width: Int, height: Int, locale: HomeLocale, scale: Float, checkIsolation: Boolean) {
        requireFixture("fairness")
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = scale },
            app.resources.displayMetrics)
        shadowOf(app).denyPermissions(Manifest.permission.POST_NOTIFICATIONS)
        val saved = app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, locale))
        val scope = saved.proof.scopeKey
        val numbers = listOf(22, 26)
        val originals = numbers.map { original('a', it) }.toSet()
        val recent = (101..120).map { original('a', it) }
        val draft = if (locale == HomeLocale.RU) "  Продолжим 🪴\nНовый черновик\n" else "  Next thought 🪴\nExact draft\n"
        val wire = M24HomeTransport('a')
        val coldWire = M24HomeTransport('a')
        val otherWire = M24HomeTransport('b')
        var gate: M24HomeTransport.Gate? = null
        var controller = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            var ui = Ui(controller.get(), width, height)
            var model = model(ui)
            ready(ui, model, "fixture-a")
            seed('a', scope)
            attach(ui, model, wire, saved.proof)
            selectRoute(ui, model)
            seedDraft(ui, model, locale, draft)
            val draftFile = java.io.File(app.noBackupFilesDir, "m7-test-voice/draft.bin")
            val draftBytes = draftFile.readBytes()
            fun assertDraftReady() {
                val state = model.workspace.state.value
                assertEquals(draft, state.draft)
                assertEquals(draft, app.voiceDraftStore.read()!!.text)
                assertArrayEquals(draftBytes, draftFile.readBytes())
                assertTrue("terminal retirement must release the composer", state.canSend)
                assertTrue(state.unresolved.isEmpty())
                assertTrue(state.chatRecoveryIds.isEmpty())
                assertTrue(pending.getStringSet(scope, emptySet()).orEmpty().isEmpty())
                assertTrue(pending.getStringSet("admitted:$scope", emptySet()).orEmpty().isEmpty())
            }
            fun assertRecent() {
                assertEquals(recent, historyRows(model).map(ChatRun::id).filter { it !in originals })
            }
            assertDraftReady()
            assertRecent()
            clickLive(ui, "nav-tasks")
            settled(ui, model)
            for (number in numbers) {
                verifyOpen(ui, model, wire, 'a', number)
                returnToHistory(ui, model)
            }
            val opens = wire.requests.count { it.first == "home/api/core/chats" }
            clickLive(ui, "refresh-workspace")
            await(ui, "ordinary History refresh completed") {
                wire.requests.count { it.first == "home/api/core/chats" } > opens && !model.workspace.state.value.busy
            }
            assertDraftReady()
            assertRecent()
            val afterRefresh = originals.intersect(historyRows(model).map(ChatRun::id).toSet())
            for (number in numbers.filter { original('a', it) in afterRefresh }) {
                verifyOpen(ui, model, wire, 'a', number)
                if (number == 26) rasterLive(ui, "m26-${locale.wire}-refresh-exact-answer")
                returnToHistory(ui, model)
            }
            val exchangeCount = app.authority.exchangeCount
            controller.pause().stop().destroy()
            controller = Robolectric.buildActivity(SessionActivity::class.java).setup()
            ui = Ui(controller.get(), width, height)
            model = model(ui)
            ready(ui, model, "fixture-a")
            assertEquals(MobileDestination.TASKS, model.session.state.value.selection.section)
            assertEquals(locale, model.session.state.value.selection.locale)
            attach(ui, model, coldWire, saved.proof)
            assertEquals(exchangeCount, app.authority.exchangeCount)
            assertDraftReady()
            assertRecent()
            val afterCold = originals.intersect(historyRows(model).map(ChatRun::id).toSet())
            for (number in numbers.filter { original('a', it) in afterCold }) {
                verifyOpen(ui, model, coldWire, 'a', number)
                if (number == 22) rasterLive(ui, "m26-${locale.wire}-cold-exact-answer")
                returnToHistory(ui, model)
            }
            println("M26_NATIVE locale=$locale fontScale=$scale recent=${recent.size} " +
                "afterRefresh=$afterRefresh afterCold=$afterCold exactDraft=true pending=0 canSend=true exchanges=$exchangeCount")

            if (checkIsolation) {
                model.signOut()
                await(ui, "owner A signed out") {
                    model.session.state.value.stage == SessionStage.GUEST && model.workspace.state.value.account == null
                }
                val start = model.session.start()!!
                model.returned(Intent().setData(Uri.parse(app.authority.approve(start, "fixture-b"))))
                ready(ui, model, "fixture-b")
                val b = app.vault.read().saved!!
                seed('b', b.proof.scopeKey)
                attach(ui, model, otherWire, b.proof)
                assertTrue(historyRows(model).all { it.id.startsWith('b') })
                assertTrue(otherWire.requests.none { it.second in originals })
                verifyOpen(ui, model, otherWire, 'b', 26)
                returnToHistory(ui, model)
                val older = original('b', 22)
                reachAnswer(ui, model, older)
                val held = otherWire.hold("home/api/core/chats/result", older, ignoreCancellation = true)
                gate = held
                clickLive(ui, "history-open-answer-$older")
                await(ui, "saved B reply body held before UI admission") { held.arrived.get() }
                assertTrue(app.grants.remove(sha256(b.credential.value.encodeToByteArray())))
                CoroutineScope(Dispatchers.Main).launch { model.session.check() }
                await(ui, "revoked owner detached") {
                    model.workspace.state.value.account == null && model.session.state.value.stage == SessionStage.SIGN_IN_REQUIRED
                }
                held.release.complete(Unit)
                await(ui, "late real fixture body returned after revocation") { held.released.get() }
                assertNull(model.workspace.state.value.openedResult)
                assertTrue(historyRows(model).isEmpty())
                assertFalse(ui.shown(answer('b', 22)))
                println("M26_NATIVE_ISOLATION ownerBOnly=true revokedLateAnswerHidden=true sends=0")
            }
            noDispatch(wire, coldWire, otherWire)
            assertEquals("older original 22/26 are discoverable after ordinary History refresh", originals, afterRefresh)
            assertEquals("older original 22/26 are discoverable after cold reopen", originals, afterCold)
        } finally {
            gate?.release?.complete(Unit)
            controller.pause().stop().destroy()
            app.vault.erase()
            app.voiceDraftStore.erase()
        }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeM26EnglishHistoryTest : NativeM26HistoryHarness() {
    @Test fun ordinaryHistoryReopensExactRecoveredResultsAndFencesRevocation() =
        historyContinuity(900, 1000, HomeLocale.EN, 1f, checkIsolation = true)
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeM26RussianHistoryTest : NativeM26HistoryHarness() {
    @Test fun ordinaryHistoryReopensBothOriginalsWithTwoHundredPercentText() =
        historyContinuity(320, 720, HomeLocale.RU, 2f, checkIsolation = false)
}
