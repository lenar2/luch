package com.luch.mobile

import kotlinx.coroutines.runBlocking
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test

class ExactHomeConversationChoiceTest {
    @Test fun exactExistingHomeOptionReadsRestoreOnlySameExplicitConnectionNoNewTask() = runBlocking {
        val raw = System.getenv("LUCH_TEST_HOME_URL")
        assumeTrue("Set LUCH_TEST_HOME_URL from exact fixture runner", raw != null)
        val paths = mutableListOf<String>()
        fun api(owner: Char): HomeApi {
            val url = raw!!.toHttpUrl()
            val cookie = Cookie.Builder().name("luch_home_sid").value(owner.toString().repeat(48)).hostOnlyDomain("127.0.0.1").path("/home").build()
            val base = HomeHttpTransport.loopbackFixture(url, OkHttpClient.Builder().cookieJar(object : CookieJar {
                override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) = Unit
                override fun loadForRequest(url: HttpUrl) = if (cookie.matches(url)) listOf(cookie) else emptyList()
            }).build())
            return HomeApi(object : HomeTransport by base {
                override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse {
                    paths += "$owner:$path"; return base.exchange(path, json, csrf, limit)
                }
            })
        }
        val proof = voiceProof("fixture-1"); val binding = voiceBinding(proof)
        val store = MemoryConversationChoiceStore()
        val first = Workspace(MemoryJournal(), conversationChoices = store)
        first.connect(PrincipalGateway(api('1'), proof), binding)
        assertNull(first.state.value.selectedConversation); voiceSelect(first)
        val selected = first.state.value.selectedConversation!!
        assertEquals(Conversation("device-1", "chatgpt", "thread-1"), selected)
        val second = Workspace(MemoryJournal(), conversationChoices = store)
        second.connect(PrincipalGateway(api('1'), proof), binding)
        assertEquals(selected, second.state.value.selectedConversation); assertFalse(second.state.value.canSend)
        val other = voiceProof("fixture-2")
        val switched = Workspace(MemoryJournal(), conversationChoices = store)
        switched.connect(PrincipalGateway(api('2'), other), voiceBinding(other))
        assertNull(switched.state.value.selectedConversation); assertNull(store.read())
        assertTrue(paths.none { it.endsWith("/send") || it.endsWith("/cancel") || it.endsWith("/result") })
        assertEquals(4, paths.count { it == "1:home/api/core/chats/options" })
        assertEquals(0, paths.count { it == "2:home/api/core/chats/options" })
    }
}
