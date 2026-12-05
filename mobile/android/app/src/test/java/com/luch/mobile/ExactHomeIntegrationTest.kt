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
import java.io.IOException

/** Optional independent integration with exact existing Home source and a synthetic Core. */
class ExactHomeIntegrationTest {
    private fun transport(url: HttpUrl, owner: Char): HomeTransport {
        val cookie = Cookie.Builder().name("luch_home_sid").value(owner.toString().repeat(48))
            .hostOnlyDomain("127.0.0.1").path("/home").build()
        val client = OkHttpClient.Builder().cookieJar(object : CookieJar {
            override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) = Unit
            override fun loadForRequest(url: HttpUrl) = if (cookie.matches(url)) listOf(cookie) else emptyList()
        }).build()
        return HomeHttpTransport.loopbackFixture(url, client)
    }

    @Test fun exactExistingHomeHttpSqliteRecoveryAndOwnedArtifact() = runBlocking {
        val raw = System.getenv("LUCH_TEST_HOME_URL")
        assumeTrue("Set LUCH_TEST_HOME_URL via the exact loopback fixture runner", raw != null)
        val url = raw!!.toHttpUrl()
        val base = transport(url, 'a')
        var sends = 0
        val lostAck = object : HomeTransport by base {
            override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse {
                val response = base.exchange(path, json, csrf, limit)
                if (path == "home/api/core/chats/send") {
                    sends++
                    assertEquals(200, response.status)
                    throw IOException("Fixture lost only the response after actual Home admission")
                }
                return response
            }
        }
        val journal = MemoryJournal()
        val w = Workspace(journal)
        w.connect(HomeApi(lostAck))
        assertEquals("fixture-a", w.state.value.account?.username)
        w.loadConversations(); w.selectDevice(w.state.value.devices.single())
        w.selectConversation(w.state.value.conversations.single())
        w.editDraft("Exact Home M1")
        w.send()
        val rid = w.state.value.unresolved.single()
        assertEquals(1, sends)
        // Fresh mobile instance talks to the same actual Home SQLite history.
        val restored = Workspace(journal)
        val apiA = HomeApi(transport(url, 'a'))
        restored.connect(apiA)
        val row = restored.state.value.history.single { it.id == rid }
        assertEquals(ChatPhase.PENDING, row.phase)
        assertTrue(restored.state.value.unresolved.isEmpty())
        restored.readResult(rid)
        assertEquals(ChatPhase.PENDING, restored.state.value.history.single { it.id == rid }.phase)
        restored.readResult(rid)
        assertEquals("Exact Home fixture answer: Exact Home M1", restored.state.value.history.single { it.id == rid }.reply)
        assertTrue(restored.state.value.history.single { it.id == rid }.isProven)
        val job = restored.state.value.jobs.single()
        restored.readArtifact(job.id)
        val bytes = byteArrayOf(0) + "exact Home fixture file\n".encodeToByteArray() + byteArrayOf(-1)
        assertArrayEquals(bytes, restored.state.value.artifact!!.bytes())
        assertEquals("Отчёт.bin", restored.state.value.artifact!!.filename)

        val apiB = HomeApi(transport(url, 'b'))
        restored.connect(apiB)
        assertTrue(restored.state.value.history.none { it.id == rid })
        assertNull(restored.state.value.artifact)
        assertNotEquals(job.id, restored.state.value.jobs.single().id)
        try { apiB.artifact(job.id); fail("foreign artifact leaked") } catch (e: HttpFailure) { assertEquals(404, e.status) }
        try { apiB.result(row); fail("foreign result leaked") } catch (e: HttpFailure) { assertEquals(404, e.status) }
        assertEquals(1, sends)

        // M3: the actual existing Home logout invalidates just this opaque session. B remains authorized.
        apiA.logout()
        try { HomeApi(transport(url, 'a')).account(); fail("signed-out Home session restored") } catch (_: AccessLost) { }
        assertEquals("fixture-b", apiB.account().username)
        assertTrue(apiB.account().coreReady)
    }
}
