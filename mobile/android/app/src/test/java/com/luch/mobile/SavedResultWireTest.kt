package com.luch.mobile

import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.*
import org.junit.Test
import java.net.InetAddress
import java.util.concurrent.TimeUnit

class SavedResultWireTest {
    private val target = chatObservation(ObservedPhase.COMPLETED)
    private fun json(body: String, status: Int = 200) = MockResponse().setResponseCode(status)
        .setHeader("Content-Type", "application/json").setBody(body)
    private fun row(id: String = target.id, carrier: String = target.carrier!!, receipt: String = target.receipt!!,
                    state: String = "done") = """{"ok":true,"job":{"id":"$id","device":"device-a","provider":"chatgpt","thread":"thread-a","message":"synthetic","state":"$state","created":123,"job_id":"$carrier","reply":"saved reply","receipt":"$receipt"}}"""
    private fun test(block: suspend (MockWebServer, HomeApi) -> Unit) = runBlocking {
        MockWebServer().use { server ->
            server.start(InetAddress.getByName("127.0.0.1"), 0)
            val base = server.url("/").newBuilder().host("127.0.0.1").build()
            server.enqueue(json("""{"ok":true,"authenticated":true,"username":"fixture-a","csrf":"fixture-csrf"}"""))
            // Catalog can be empty: the already-completed row does not require the executor to be online.
            server.enqueue(json("""{"configured":true,"linked":true,"session_ready":true,"connection":{"same_account":true},"catalog":{"tools":[]}}"""))
            val api = HomeApi(HomeHttpTransport.loopbackFixture(base, OkHttpClient(), HomeOrigin.CANONICAL))
            assertTrue(api.account().coreReady)
            block(server, api)
        }
    }
    @Test fun savedChatUsesOnlyExistingResultPostAndExactIdCanonicalOriginAndCsrf() = test { server, api ->
        server.enqueue(json(row()))
        assertEquals("saved reply", api.savedChat(target).reply)
        val requests = (1..3).map { server.takeRequest(1, TimeUnit.SECONDS)!! }
        assertEquals(listOf("/home/api/state", "/home/api/core", "/home/api/core/chats/result"), requests.map { it.path })
        assertEquals("POST", requests.last().method)
        assertEquals("""{"id":"${target.id}"}""", requests.last().body.readUtf8())
        assertEquals("https://luchone.com", requests.last().getHeader("Origin"))
        assertEquals("fixture-csrf", requests.last().getHeader("X-LUCH-CSRF"))
    }
    @Test fun changedCarrierReceiptHomeIdOrUnprovedTerminalCannotOpenASavedResult() = test { server, api ->
        for (invalid in listOf(row(id = "f".repeat(32)), row(carrier = TASK_B), row(receipt = "f".repeat(64)),
            row(receipt = "not-a-receipt"), row(state = "pending"))) {
            server.enqueue(json(invalid))
            try { api.savedChat(target); fail("accepted unrelated result") } catch (_: ProtocolFailure) { }
        }
        assertEquals(7, server.requestCount)
    }
    @Test fun resultMissingOfflineOrRevokedNeverRetriesPostOrSwitchesToAnotherOrigin() = test { server, api ->
        server.enqueue(json("""{"ok":false}""", 404))
        try { api.savedChat(target); fail("missing result") } catch (x: HttpFailure) { assertEquals(404, x.status) }
        server.enqueue(json("""{"ok":false}""", 503).setHeader("Retry-After", "0"))
        try { api.savedChat(target); fail("unexpected retry") } catch (x: HttpFailure) { assertEquals(503, x.status) }
        assertEquals(4, server.requestCount)
        server.enqueue(json("""{"ok":false}""", 403))
        try { api.savedChat(target); fail("revoked session") } catch (_: AccessLost) { }
        try { api.savedChat(target); fail("already invalidated") } catch (_: AccessLost) { }
        assertEquals(5, server.requestCount)
    }
}
