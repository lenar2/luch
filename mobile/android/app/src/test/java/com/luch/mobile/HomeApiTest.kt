package com.luch.mobile

import kotlinx.coroutines.*
import kotlinx.serialization.json.*
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.SocketPolicy
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test
import java.net.InetAddress
import java.util.concurrent.TimeUnit

class HomeApiTest {
    private val id = "a".repeat(32)
    private val carrier = "a348b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
    private val route = Conversation("device-a", "chatgpt", "thread-a")
    private fun json(body: String, status: Int = 200) = MockResponse().setResponseCode(status)
        .setHeader("Content-Type", "application/json; charset=utf-8").setBody(body)
    private fun MockWebServer.account(sameAccount: Boolean = true) {
        enqueue(json("""{"ok":true,"authenticated":true,"username":"fixture-a","csrf":"csrf-fixture"}"""))
        val names = listOf("device_list", "chat_bridge_status", "chat_bridge_threads", "chat_bridge_send",
            "chat_bridge_result", "job_list", "job_status")
        val tools = names.joinToString(",") { """{"name":"$it","available":true}""" }
        enqueue(json("""{"configured":true,"linked":true,"session_ready":true,"connection":{"same_account":$sameAccount},"catalog":{"tools":[$tools]}}"""))
    }
    private fun row(state: String = "pending", job: String = carrier, receipt: String = "b".repeat(64), request: String = id) =
        """{"id":"$request","device":"device-a","provider":"chatgpt","thread":"thread-a","message":"hello","state":"$state","created":123,"job_id":"$job","reply":"answer","receipt":"$receipt"}"""

    private fun test(block: suspend (MockWebServer, HomeApi) -> Unit) = runBlocking {
        MockWebServer().use { server ->
            server.start(InetAddress.getByName("127.0.0.1"), 0)
            val base = server.url("/").newBuilder().host("127.0.0.1").build()
            block(server, HomeApi(HomeHttpTransport.loopbackFixture(base, OkHttpClient())))
        }
    }

    @Test fun actualHttpPathsFieldsAndSnapshotProof() = test { server, api ->
        server.account()
        val a = api.account()
        assertTrue(a.coreReady && a.capabilities.chat)
        assertFalse(a.capabilities.streaming || a.capabilities.mediaUpload)
        server.enqueue(json("""{"ok":true,"devices":[{"id":"device-a","name":"A"}]}"""))
        assertEquals(Device("device-a", "A"), api.devices().single())
        server.enqueue(json("""{"ok":true,"ready":true,"threads":[{"provider":"chatgpt","thread":"thread-a"}]}"""))
        assertEquals(route, api.conversations("device-a").single())
        server.enqueue(json("""{"ok":true,"job":${row()}}"""))
        val pending = api.send(OutboundMessage(id, route, "hello"))
        assertEquals(ChatPhase.PENDING, pending.phase)
        assertNull(pending.reply) // partial text is not a proven result
        server.enqueue(json("""{"ok":true,"job":${row("done")}}"""))
        assertTrue(api.result(pending).isProven)
        server.enqueue(json("""{"ok":true,"jobs":[${row("done")}]}"""))
        assertTrue(api.history().single().isProven)
        val requests = (1..7).map { server.takeRequest(1, TimeUnit.SECONDS)!! }
        assertEquals(listOf("/home/api/state", "/home/api/core", "/home/api/core/chats/options", "/home/api/core/chats/options",
            "/home/api/core/chats/send", "/home/api/core/chats/result", "/home/api/core/chats"), requests.map { it.path })
        val send = requests[4]
        assertEquals("POST", send.method)
        assertEquals("https://luch.lenarsalimov.ru", send.getHeader("Origin"))
        assertEquals("csrf-fixture", send.getHeader("X-LUCH-CSRF"))
        val payload = Json.parseToJsonElement(send.body.readUtf8()).jsonObject
        assertEquals(setOf("id", "deviceId", "provider", "thread", "message"), payload.keys)
        assertEquals(id, payload["id"]!!.jsonPrimitive.content)
        assertEquals(id, Json.parseToJsonElement(requests[5].body.readUtf8()).jsonObject["id"]!!.jsonPrimitive.content)
    }

    @Test fun opaqueRecoveryReadsOnlyOriginalIdAndRejectsDifferentResponseId() = test { server, api ->
        server.account(); api.account()
        val admitting = row("admitting").replace("\"job_id\":\"$carrier\"", "\"job_id\":null")
        server.enqueue(json("""{"ok":true,"job":$admitting}"""))
        val saved = api.recoverChat(id)
        assertEquals(id,saved.id); assertEquals(ChatPhase.ADMITTING,saved.phase); assertNull(saved.carrierId)
        server.enqueue(json("""{"ok":true,"job":${row(request = "b".repeat(32))}}"""))
        try { api.recoverChat(id); fail("another request identity accepted") } catch (_: ProtocolFailure) { }
        server.enqueue(json("""{"ok":false}""",404))
        try { api.recoverChat(id); fail("missing request fabricated") } catch (x: HttpFailure) { assertEquals(404,x.status) }
        val calls=(1..5).map { server.takeRequest(1,TimeUnit.SECONDS)!! }
        assertEquals(listOf("/home/api/state","/home/api/core") + List(3){"/home/api/core/chats/result"},calls.map{it.path})
        calls.drop(2).forEach {
            assertEquals("POST",it.method)
            assertEquals(setOf("id"),Json.parseToJsonElement(it.body.readUtf8()).jsonObject.keys)
        }
    }

    @Test fun http503NeverReplaysThePostEvenWithRetryAfterZero() = test { server, api ->
        server.account(); api.account()
        server.enqueue(json("""{"ok":false}""", 503).setHeader("Retry-After", "0"))
        server.enqueue(json("""{"ok":true,"job":${row()}}""")) // would succeed if incorrectly replayed
        try { api.send(OutboundMessage(id, route, "hello")); fail("unexpected success") }
        catch (e: HttpFailure) { assertEquals(503, e.status) }
        assertEquals(3, server.requestCount)
    }

    @Test fun redirectNeverForwardsAccountOrSubmission() = test { server, api ->
        server.account(); api.account()
        server.enqueue(MockResponse().setResponseCode(307).setHeader("Location", server.url("/other").toString()))
        server.enqueue(json("""{"ok":true,"job":${row()}}"""))
        try { api.send(OutboundMessage(id, route, "hello")); fail("redirect followed") }
        catch (e: HttpFailure) { assertEquals(307, e.status) }
        assertEquals(3, server.requestCount)
    }

    @Test fun cancelledSendDoesNotReplay() = test { server, api ->
        server.account(); api.account()
        server.enqueue(MockResponse().setSocketPolicy(SocketPolicy.NO_RESPONSE))
        coroutineScope {
            val call = launch(Dispatchers.Default) { api.send(OutboundMessage(id, route, "hello")) }
            assertNotNull(server.takeRequest(1, TimeUnit.SECONDS))
            assertNotNull(server.takeRequest(1, TimeUnit.SECONDS))
            assertNotNull(server.takeRequest(4, TimeUnit.SECONDS))
            withTimeout(3_000) { call.cancelAndJoin() }
        }
        assertEquals(3, server.requestCount)
    }

    @Test fun wrongRequestOrCarrierCannotBecomeResult() = test { server, api ->
        server.account(); api.account()
        server.enqueue(json("""{"ok":true,"job":${row(request = "b".repeat(32))}}"""))
        try { api.send(OutboundMessage(id, route, "hello")); fail("wrong request") } catch (_: ProtocolFailure) {}
        server.enqueue(json("""{"ok":true,"job":${row()}}"""))
        val p = api.send(OutboundMessage(id, route, "hello"))
        server.enqueue(json("""{"ok":true,"job":${row("done", job = "b348b9b6-bb07-4d58-ae8a-5e378c7cc2e6")}}"""))
        try { api.result(p); fail("wrong carrier") } catch (_: ProtocolFailure) {}
    }

    @Test fun unprovenDoneIsUnknownNotCompleted() = test { server, api ->
        server.account(); api.account()
        server.enqueue(json("""{"ok":true,"jobs":[${row("done", receipt = "invalid")}]}"""))
        val run = api.history().single()
        assertEquals(ChatPhase.UNKNOWN, run.phase)
        assertNull(run.reply)
        assertFalse(run.isProven)
    }

    @Test fun artifactExactBytesAndUnicodeName() = test { server, api ->
        server.account(); api.account()
        val bytes = byteArrayOf(0, 1, -1, 23)
        server.enqueue(MockResponse().setHeader("Content-Type", "application/octet-stream")
            .setHeader("Content-Disposition", "attachment; filename=\"safe.bin\"; filename*=UTF-8''%D0%A4%D0%B0%D0%B9%D0%BB.bin")
            .setBody(Buffer().write(bytes)))
        val artifact = api.artifact(carrier)
        assertArrayEquals(bytes, artifact.bytes())
        assertEquals("Файл.bin", artifact.filename)
        val copy = artifact.bytes(); copy[0] = 9
        assertArrayEquals(bytes, artifact.bytes())
    }

    @Test fun artifactDeniedOrNotAnAttachment() = test { server, api ->
        server.account(); api.account()
        server.enqueue(json("""{"ok":false}""", 404))
        try { api.artifact(carrier); fail("not an owned artifact") } catch (e: HttpFailure) { assertEquals(404, e.status) }
        server.enqueue(MockResponse().setHeader("Content-Type", "application/octet-stream").setBody("no disposition"))
        try { api.artifact(carrier); fail("not attachment") } catch (_: ProtocolFailure) {}
        server.enqueue(MockResponse().setHeader("Content-Type", "application/octet-stream")
            .setHeader("Content-Disposition", "attachment; filename=\"x\"").setBody(Buffer().write(ByteArray(ARTIFACT_MAX + 1))))
        try { api.artifact(carrier); fail("oversized") } catch (_: ProtocolFailure) {}
    }

    @Test fun differentCoreAccountHasNoCapabilities() = test { server, api ->
        server.account(sameAccount = false)
        val a = api.account()
        assertTrue(a.differentCoreAccount)
        assertFalse(a.coreReady || a.capabilities.chat || a.capabilities.artifactRead)
        try { api.send(OutboundMessage(id, route, "hello")); fail("send should not be admitted") } catch (_: IllegalArgumentException) {}
        assertEquals(2, server.requestCount)
    }

    @Test fun accountIdentityChangeIsNotSilentlyAccepted() = test { server, api ->
        server.account(); api.account()
        server.enqueue(json("""{"ok":true,"authenticated":true,"username":"fixture-b","csrf":"new"}"""))
        try { api.account(); fail("session changed") } catch (_: AccessLost) {}
        assertEquals(3, server.requestCount)
    }

    @Test fun safeNamesAndContentUris() {
        assertEquals("artifact.bin", attachmentName("attachment; filename=\"../../escape.bin\""))
        assertEquals("safe.bin", attachmentName("attachment; filename=\"safe.bin\"; filename*=UTF-8''%2Fetc%2Fbad"))
        assertEquals("safe.bin", attachmentName("attachment; filename=\"safe.bin\"; filename*=UTF-8''a%E2%80%AEtxt"))
        assertTrue(isLocalContentUri("content://com.example.provider/document/1"))
        assertFalse(isLocalContentUri("file:///data/private"))
        assertFalse(isLocalContentUri("https://example.com/file"))
        assertFalse(isLocalContentUri("content://user@provider/a"))
    }
}
