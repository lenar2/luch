package com.luch.mobile

import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test
import java.net.InetAddress
import java.util.concurrent.TimeUnit

class ArtifactWireTest {
    private val sample = sharedArtifactSamples().single { it.key == "png" }
    private fun response() = MockResponse().setHeader("Content-Type", "application/octet-stream")
        .setHeader("Content-Disposition", "attachment; filename=\"${sample.filename}\"").setBody(Buffer().write(sample.data))
    private fun json(body: String) = MockResponse().setHeader("Content-Type", "application/json").setBody(body)
    private fun test(block: suspend (MockWebServer, HomeApi) -> Unit) = runBlocking {
        MockWebServer().use { server ->
            server.start(InetAddress.getByName("127.0.0.1"), 0)
            server.enqueue(json("""{"ok":true,"authenticated":true,"username":"fixture-a","csrf":"fixture-csrf"}"""))
            server.enqueue(json("""{"configured":true,"linked":true,"session_ready":true,"connection":{"same_account":true},"catalog":{"tools":[{"name":"job_status","available":true}]}}"""))
            val base = server.url("/").newBuilder().host("127.0.0.1").build()
            val api = HomeApi(HomeHttpTransport.loopbackFixture(base, OkHttpClient(), HomeOrigin.CANONICAL))
            assertTrue(api.account().capabilities.artifactRead); block(server, api)
        }
    }
    @Test fun onlyExistingDownloadRouteWithCurrentCsrfNoPreviewQueryAndExactBytes() = test { server, api ->
        server.enqueue(response())
        val result = api.artifact(sample.id("fixture-a"))
        assertArrayEquals(sample.data, result.bytes()); assertEquals(sample.filename, result.filename)
        repeat(2) { assertNotNull(server.takeRequest(1, TimeUnit.SECONDS)) }
        val req = server.takeRequest(1, TimeUnit.SECONDS)!!
        assertEquals("GET", req.method); assertEquals("/home/api/core/artifacts/${sample.id("fixture-a")}", req.path)
        assertEquals("fixture-csrf", req.getHeader("X-LUCH-CSRF")); assertEquals("application/octet-stream", req.getHeader("Accept"))
    }
    @Test fun optionalCompatibleHashHeaderIsVerifiedNeverAssumedOrFabricated() = test { server, api ->
        server.enqueue(response().setHeader("X-LUCH-Artifact-SHA256", sha256(sample.data)))
        assertEquals(sha256(sample.data), api.artifact(sample.id("fixture-a")).localSha256)
        server.enqueue(response().setHeader("X-LUCH-Artifact-SHA256", "0".repeat(64)))
        try { api.artifact(sample.id("fixture-a")); fail("mismatched hash") } catch (_: ProtocolFailure) { }
        server.enqueue(response().setHeader("Content-Type", "image/png"))
        try { api.artifact(sample.id("fixture-a")); fail("unadmitted preview route") } catch (_: ProtocolFailure) { }
        assertEquals(5, server.requestCount)
    }
    @Test fun shortOrMismatchedTransportLengthNotAcceptedAsCompleteArtifact() = runBlocking {
        val fixture = FixtureHome(); val source = fixture.gateway("fixture-a")
        // Test the parsed wire contract independently of OkHttp's own bounded body validation.
        val api = HomeApi(object : HomeTransport {
            override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse {
                return when (path) {
                    "home/api/state" -> WireResponse(200, mapOf("Content-Type" to "application/json"),
                        """{"ok":true,"authenticated":true,"username":"fixture-a","csrf":"fixture-csrf"}""".encodeToByteArray())
                    "home/api/core" -> WireResponse(200, mapOf("Content-Type" to "application/json"),
                        """{"configured":true,"linked":true,"session_ready":true,"connection":{"same_account":true},"catalog":{"tools":[{"name":"job_status","available":true}]}}""".encodeToByteArray())
                    else -> WireResponse(200, mapOf("Content-Type" to "application/octet-stream",
                        "Content-Disposition" to "attachment; filename=\"fixture-image.png\"", "Content-Length" to "999"), sample.data)
                }
            }
        })
        api.account()
        try { api.artifact(sample.id("fixture-a")); fail("incomplete body") } catch (_: ProtocolFailure) { }
        assertTrue(source.account().coreReady)
    }
}
