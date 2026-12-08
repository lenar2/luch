package com.luch.mobile

import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.net.Proxy

/** Real Kotlin Workspace + HomeApi over the unchanged M25 loopback HTTP/SQLite fixture. */
internal class ChatHistoryContinuityTest {
    private fun id(owner: Char, number: Int) = owner + number.toString(16).padStart(31, '0')
    private fun carrier(owner: Char, number: Int) =
        "${owner}5f00000-bb07-4d58-ae8a-${number.toString(16).padStart(12, '0')}"

    private class Wire(url: HttpUrl, owner: Char) : HomeTransport {
        private val cookie = Cookie.Builder().name("luch_home_sid").value(owner.toString().repeat(48))
            .hostOnlyDomain("127.0.0.1").path("/home").build()
        private val wire = HomeHttpTransport.loopbackFixture(url, OkHttpClient.Builder().proxy(Proxy.NO_PROXY)
            .cookieJar(object : CookieJar {
                override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) = Unit
                override fun loadForRequest(url: HttpUrl) = if (cookie.matches(url)) listOf(cookie) else emptyList()
            }).build())
        val requests = mutableListOf<Pair<String, String?>>()
        var lastStatus = 0
            private set
        private val csrf = "fixture-csrf-$owner"

        override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse {
            check(path !in setOf("home/api/core/chats/send", "home/api/core/native-jobs/cancel"))
            val id = json?.let { Json.parseToJsonElement(it.decodeToString()).jsonObject["id"]?.jsonPrimitive?.content }
            requests += path to id
            return wire.exchange(path, json, csrf, limit).also { lastStatus = it.status }
        }

        suspend fun revoke() = exchange("home/api/core/revoke", "{}".encodeToByteArray(), csrf, 2048).status
    }

    @Test fun ordinaryRefreshAndColdWorkspaceCanOpenBothOlderResultsWithoutReplay() = runBlocking {
        val url = System.getenv("LUCH_TEST_HOME_URL")
        assumeTrue("The exact Home fairness fixture is required",
            System.getenv("LUCH_M24_FIXTURE_MODE") == "fairness" && url != null)
        val wire = Wire(requireNotNull(url).toHttpUrl(), 'a')
        val otherWire = Wire(url.toHttpUrl(), 'b')
        val a = HomeApi(wire)
        val b = HomeApi(otherWire)
        val scope = a.account().journalScope
        val otherScope = b.account().journalScope
        assertNotEquals(scope, otherScope)
        val journal = MemoryJournal()
        val original22 = id('a', 22)
        val original26 = id('a', 26)
        val originals = setOf(original22, original26)
        assertTrue(journal.admit(scope, original22, carrier('a', 22)))
        assertTrue(journal.add(scope, original26))
        val recent = (101..120).map { id('a', it) }
        assertEquals(recent, a.history().map(ChatRun::id))

        val binding = NoticeBinding(scope, "a".repeat(64))
        val draftStore = MemoryVoiceDraftStore()
        val choices = MemoryConversationChoiceStore()
        fun workspace() = Workspace(journal, voiceDraftStore = draftStore, conversationChoices = choices)
        val live = workspace()
        live.connect(a, binding)
        live.loadConversations()
        live.selectDevice(live.state.value.devices.single())
        live.selectConversation(live.state.value.conversations.first())
        val exactDraft = "  Сохранить черновик 🌿\nExact draft\n"
        val anchor = live.dictationAnchor(HomeLocale.RU)!!
        assertTrue(live.beginDictation(anchor))
        live.finishDictation(anchor, "Seed")
        live.editDraft(exactDraft)
        fun assertComposer(view: Workspace) {
            val s = view.state.value
            assertTrue(s.canSend)
            assertEquals(exactDraft, s.draft)
            assertTrue(s.unresolved.isEmpty())
            assertTrue(s.chatRecoveryIds.isEmpty())
            assertTrue(journal.ids(scope).isEmpty())
        }
        suspend fun discover(view: Workspace): Set<String> {
            val rows = view.state.value.history
            assertEquals(recent, rows.filterNot { it.id in originals }.map(ChatRun::id))
            return rows.filter { it.id in originals }.map { row ->
                val target = row.taskObservation()!!
                assertTrue(view.openSavedResult(scope, target))
                val opened = view.state.value.openedResult!!
                assertEquals(ResultViewPhase.CHAT, opened.phase)
                assertEquals(row, opened.chat)
                val number = if (row.id == original22) 22 else 26
                assertEquals(carrier('a', number), row.carrierId)
                assertEquals("M25 a verified original $number", row.reply)
                view.closeSavedResult()
                row.id
            }.toSet()
        }
        assertComposer(live)
        assertEquals(originals, discover(live))
        live.refresh()
        assertComposer(live)
        val afterRefresh = discover(live)
        val cold = workspace()
        cold.connect(HomeApi(wire), binding)
        assertComposer(cold)
        val afterCold = discover(cold)

        // Confirm that absence from the bounded list is not deletion from the fixture.
        // These explicit test controls are outside the ordinary History path measured above.
        assertEquals(original26, a.recoverChat(original26).id)
        assertEquals(carrier('a', 22), a.recoverChat(original22).carrierId)
        assertEquals(404, runCatching { b.recoverChat(original22) }.exceptionOrNull().let { (it as HttpFailure).status })
        val other = workspace()
        other.connect(b)
        assertTrue(other.state.value.history.all { it.id.startsWith('b') })
        assertTrue(otherWire.requests.filter { it.first == "home/api/core/chats/result" }.single().second == original22)
        assertEquals(200, wire.revoke())
        assertTrue(runCatching { a.recoverChat(original22) }.exceptionOrNull() is AccessLost)
        assertEquals(403, wire.lastStatus)
        cold.refresh()
        assertTrue(cold.state.value.history.isEmpty())
        assertNull(cold.state.value.openedResult)
        assertTrue(b.recoverChat(id('b', 26)).isProven)
        assertTrue((wire.requests + otherWire.requests).none { it.first.endsWith("/send") || it.first.endsWith("/cancel") })
        println("M26_HTTP_KOTLIN recent=${recent.size} afterRefresh=$afterRefresh afterCold=$afterCold " +
            "exactServerRead=200 foreign=404 revoked=403 BstillOwned=true sends=0 pendingAfterTerminal=0")
        assertEquals("older original 22/26 survive the ordinary History refresh", originals, afterRefresh)
        assertEquals("older original 22/26 survive a fresh Workspace", originals, afterCold)
    }
}
