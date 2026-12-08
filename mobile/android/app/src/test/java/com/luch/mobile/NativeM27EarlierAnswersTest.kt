package com.luch.mobile

import android.content.Context
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeM27EarlierAnswersTest : NativeM27AnswerHarness() {
    @Test fun matchingTimestampsRevealExactOwnedTitlesAndWithholdRevokedResults() {
        requireFixture("coincident")
        val saved = app.signedIn("fixture-a", HomeSelection(MobileDestination.TASKS, HomeLocale.EN))
        val wire = M24HomeTransport('a')
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        var held: M24HomeTransport.Gate? = null
        try {
            val ui = Ui(parent.get(), 900, 1000)
            val model = model(ui)
            ready(ui, model, "fixture-a")
            val prefs = app.getSharedPreferences("opaque-pending-ids", Context.MODE_PRIVATE)
            val scope = saved.proof.scopeKey
            val originals = setOf(old22, old26)
            assertTrue(prefs.edit().putStringSet(scope, originals)
                .putStringSet("admitted:$scope", originals.zip(listOf(exactCarrier(22), exactCarrier(26)))
                    .map { "${it.first}:${it.second}" }.toSet()).commit())
            attach(ui, model, wire, saved.proof)
            val initiallyVerified = model.workspace.state.value.history.filter { it.id in originals }
            assertEquals(2, initiallyVerified.size)
            val timestamp = initiallyVerified.map(ChatRun::createdSeconds).distinct().single()
            val recorded = prefs.getString("completed-chat:$scope", null)!!
            assertTrue(originals.all { it in recorded })
            assertFalse(recorded.contains("M25 a"))
            val pending = (1..20).map { "a" + it.toString(16).padStart(31, '0') }.toSet()
            assertTrue(prefs.edit().putStringSet(scope, pending).commit())
            fun exactReads(since: Int) = wire.requests.drop(since)
                .filter { it.first == "home/api/core/chats/result" }.mapNotNull { it.second }
            fun refreshAtFullBudget() {
                val before = wire.requests.size
                clickLive(ui, "refresh-workspace")
                await(ui, "fresh history and twenty pending reads") {
                    wire.requests.drop(before).any { it.first == "home/api/core/chats" } &&
                        exactReads(before).size == 20 && !model.workspace.state.value.busy
                }
                assertEquals(pending, exactReads(before).toSet())
                val state = model.workspace.state.value
                assertEquals(originals, state.earlierSavedChats.map(RecoveredChatReference::id).toSet())
                assertEquals(setOf(timestamp), state.earlierSavedChats.map(RecoveredChatReference::createdSeconds).toSet())
                assertTrue(state.history.none { it.id in originals })
                assertEquals(recorded, prefs.getString("completed-chat:$scope", null))
            }
            fun historyHeadingIndex(): Int = model.workspace.state.value.chatRecoveryIds.let {
                if (it.isEmpty()) 0 else it.size + 1
            }
            fun earlierIndex() = historyHeadingIndex() + model.workspace.state.value.history.size + 2
            val groupAction = "history-read-earlier-$timestamp"
            fun reachGroup() = reachHistory(ui, groupAction, earlierIndex())
            refreshAtFullBudget()
            val beforeAction = wire.requests.size
            frame(ui)
            val baseIndex = earlierIndex()
            val list = ui.nodes().first { it.config.getOrNull(androidx.compose.ui.semantics.SemanticsActions.ScrollToIndex)?.action != null }
            assertTrue(list.config[androidx.compose.ui.semantics.SemanticsActions.ScrollToIndex].action!!.invoke(baseIndex))
            repeat(6) { frame(ui) }
            if (ui.tag(groupAction) == null) {
                val labels = originals.toList().mapIndexed { index, id ->
                    val tag = "history-open-reference-$id"
                    reachHistory(ui, tag, baseIndex + index)
                    ui.tag(tag)!!.config[SemanticsProperties.Text].single().text
                }
                assertEquals(listOf("Open saved answer", "Open saved answer"), labels)
                assertTrue(exactReads(beforeAction).isEmpty())
                println("M27_COLLISION_BEFORE timestampsEqual=true pendingReads=20 ambiguousLabels=$labels exactReadOnDisplay=0 sends=0")
                noDispatch(wire)
                rasterLive(ui, "m27-earlier-ambiguous")
                fail("same-timestamp references have identical controls before the owned reads")
            }

            reachGroup()
            assertTrue(ui.shown("Read 2 saved answers"))
            assertTrue(exactReads(beforeAction).isEmpty())
            rasterLive(ui, "m27-earlier-same-time")
            val first = model.workspace.state.value.earlierSavedChats.first().id
            val gate = wire.hold("home/api/core/chats/result", first, ignoreCancellation = false)
            held = gate
            clickLive(ui, groupAction)
            await(ui, "explicit earlier read in progress") { gate.arrived.get() && ui.shown("Reading saved answers…") }
            assertTrue(model.workspace.state.value.history.none { it.id in originals })
            gate.release.complete(Unit)
            await(ui, "both verified earlier titles in ordinary History") {
                model.workspace.state.value.history.count { it.id in originals } == 2 &&
                    !model.workspace.state.value.busy
            }
            rasterLive(ui, "m27-earlier-verified-titles")
            await(ui, "both verified open buttons in the actual viewport") {
                originals.all { id ->
                    ui.tag("history-open-answer-$id")?.let { node ->
                        node.boundsInRoot.height + .5f >= node.size.height && node.size.height > 0 &&
                            node.boundsInRoot.top >= 0f && node.boundsInRoot.bottom <= ui.height.toFloat()
                    } == true
                }
            }
            println("M27_VIEWPORT " + originals.map { id ->
                val node = ui.tag("history-open-answer-$id")!!
                "${node.size.height}px at ${node.boundsInRoot.top}–${node.boundsInRoot.bottom}"
            })
            assertTrue(ui.shown("M25 a original 22"))
            assertTrue(ui.shown("M25 a original 26"))
            assertEquals(originals, exactReads(beforeAction).toSet())
            assertEquals(2, exactReads(beforeAction).size)
            assertEquals(recorded, prefs.getString("completed-chat:$scope", null))
            assertEquals(pending, prefs.getStringSet(scope, emptySet()))
            for ((id, number) in listOf(old22 to 22, old26 to 26)) {
                val rows = model.workspace.state.value.history.sortedByDescending(ChatRun::createdSeconds)
                val tag = "history-open-answer-$id"
                reachHistory(ui, tag, historyHeadingIndex() + 1 + rows.indexOfFirst { it.id == id })
                assertTrue(ui.shown("M25 a original $number"))
                clickLive(ui, tag)
                await(ui, "open exact original $number by its verified title") {
                    model.workspace.state.value.openedResult?.let {
                        it.phase == ResultViewPhase.CHAT && it.target.id == id && it.chat?.reply == "M25 a verified original $number" &&
                            it.target.carrier == exactCarrier(number)
                    } == true && !model.workspace.state.value.busy
                }
                parent.get().onBackPressedDispatcher.onBackPressed()
                await(ui, "back to ordinary History") { model.workspace.state.value.openedResult == null }
            }
            println("M27_COLLISION_AFTER timestampsEqual=true pendingReads=20 explicitOwnedReads=2 distinctTitles=2 visibleOpenButtons=2 exactOpens=2 sends=0")

            refreshAtFullBudget()
            reachGroup()
            wire.timeoutId = old22
            val limited = wire.requests.size
            clickLive(ui, groupAction)
            await(ui, "partial read reports honest unavailability") {
                ui.shown("Could not read all saved answers. Try again.") &&
                    model.workspace.state.value.history.any { it.id == old26 } && !model.workspace.state.value.busy
            }
            assertEquals(originals, exactReads(limited).toSet())
            assertEquals(listOf(old22), model.workspace.state.value.earlierSavedChats.map(RecoveredChatReference::id))
            assertTrue(model.workspace.state.value.history.none { it.id == old22 })
            wire.timeoutId = null

            refreshAtFullBudget()
            reachGroup()
            val last = model.workspace.state.value.earlierSavedChats.last().id
            val revoked = wire.hold("home/api/core/chats/result", last, ignoreCancellation = true)
            held = revoked
            clickLive(ui, groupAction)
            await(ui, "second exact body held after verified prefix") { revoked.arrived.get() }
            assertTrue(app.grants.remove(sha256(saved.credential.value.encodeToByteArray())))
            CoroutineScope(Dispatchers.Main).launch { model.session.check() }
            await(ui, "revoked owner detached") { model.workspace.state.value.account == null }
            revoked.release.complete(Unit)
            await(ui, "late exact body returned after revoke") { revoked.released.get() }
            assertTrue(model.workspace.state.value.history.isEmpty())
            assertTrue(model.workspace.state.value.earlierSavedChats.isEmpty())
            assertNull(model.workspace.state.value.openedResult)
            assertNull(prefs.getString("completed-chat:$scope", null))
            noDispatch(wire)
            println("M27_COLLISION_FENCES partialResultHonest=true revokedPrefixAndLateBodyHidden=true sends=0")
        } finally { held?.release?.complete(Unit); parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}
