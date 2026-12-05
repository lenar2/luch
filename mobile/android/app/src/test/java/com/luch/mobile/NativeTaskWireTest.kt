package com.luch.mobile

import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.*
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.*
import org.junit.Test
import java.net.InetAddress
import java.util.concurrent.TimeUnit

class NativeTaskWireTest {
    private val sources = """{"companion":{"available":true,"partial":false},"transport_router":{"available":false,"partial":true},"direct_agent_relay":{"available":true,"partial":false}}"""
    private fun response(body: String, status: Int = 200) = MockResponse().setResponseCode(status)
        .setHeader("Content-Type", "application/json; charset=utf-8").setBody(body)
    private fun row(state: String = "PENDING", id: String = TASK_A) = """{"id":"$id","tool":"device_list","deviceId":"owned-device","state":"$state","listingSource":"companion","createdAt":1234,"attempts":0,"retryAllowed":false}"""
    private fun page(rows: String = row(), cancel: String = "true", src: String = sources) = """{"ok":true,"jobs":[$rows],"partial":false,"sources":$src,"canCancel":$cancel}"""
    private fun test(block: suspend (MockWebServer, HomeApi) -> Unit) = runBlocking {
        MockWebServer().use { server ->
            server.start(InetAddress.getByName("127.0.0.1"), 0)
            val base = server.url("/").newBuilder().host("127.0.0.1").build()
            server.enqueue(response("""{"ok":true,"authenticated":true,"username":"fixture-a","csrf":"csrf-m4"}"""))
            server.enqueue(response("""{"configured":true,"linked":true,"session_ready":true,"connection":{"same_account":true},"catalog":{"tools":[{"name":"job_list","available":true},{"name":"job_status","available":true},{"name":"job_cancel","available":true}]}}"""))
            val api = HomeApi(HomeHttpTransport.loopbackFixture(base, OkHttpClient(), HomeOrigin.CANONICAL)); api.account()
            block(server, api)
        }
    }

    @Test fun exactExistingListAndCancelBodyCurrentCanonicalOriginAndOnePost() = test { server, api ->
        server.enqueue(response(page())); val jobs = api.jobs()
        assertTrue(jobs.canCancel && jobs.partial); assertEquals(1234L, jobs.jobs.single().createdAt); assertEquals(false, jobs.jobs.single().retryAllowed)
        server.enqueue(response("""{"ok":true,"cancelled":true,"job":{"id":"$TASK_A","state":"DONE","error":"CANCELLED_BY_USER"}}"""))
        val result = api.cancelWaitingJob(TASK_A)
        assertEquals(CancelReceipt(TASK_A, CancelKind.CANCELLED, "CANCELLED_BY_USER"), result)
        assertEquals(CancelKind.UNAVAILABLE, api.cancelWaitingJob(TASK_A).kind)
        val requests = (1..4).map { server.takeRequest(1, TimeUnit.SECONDS)!! }
        assertEquals("/home/api/core/native-jobs", requests[2].path); assertEquals("GET", requests[2].method)
        val cancel = requests[3]; assertEquals("/home/api/core/native-jobs/cancel", cancel.path); assertEquals("POST", cancel.method)
        assertEquals("https://luchone.com", cancel.getHeader("Origin")); assertEquals("csrf-m4", cancel.getHeader("X-LUCH-CSRF"))
        assertEquals(buildJsonObject { put("jobId", TASK_A) }, Json.parseToJsonElement(cancel.body.readUtf8()))
        assertEquals(4, server.requestCount)
    }

    @Test fun noAdvertisedViewOrUnavailableCompanionPreventsPostEvenWithVisibleId() = test { server, api ->
        server.enqueue(response(page(cancel = "false"))); assertFalse(api.jobs().canCancel)
        assertEquals(CancelKind.UNAVAILABLE, api.cancelWaitingJob(TASK_A).kind)
        server.enqueue(response(page(src = """{"companion":{"available":false,"partial":true}}"""))); assertFalse(api.jobs().canCancel)
        assertEquals(CancelKind.UNAVAILABLE, api.cancelWaitingJob(TASK_A).kind); assertEquals(4, server.requestCount)
    }

    @Test fun canonicalLocalIdentityPreservesExactServerUuidSpellingForCancellation() = test { server, api ->
        val wireId = TASK_A.uppercase()
        server.enqueue(response(page(rows = row(id = wireId)))); assertEquals(TASK_A, api.jobs().jobs.single().id)
        server.enqueue(response("""{"ok":true,"cancelled":true,"job":{"id":"$wireId","state":"DONE","error":"CANCELLED_BY_USER"}}"""))
        assertEquals(CancelReceipt(TASK_A, CancelKind.CANCELLED, "CANCELLED_BY_USER"), api.cancelWaitingJob(TASK_A))
        val sent = (1..4).map { server.takeRequest(1, TimeUnit.SECONDS)!! }.last()
        assertEquals(wireId, Json.parseToJsonElement(sent.body.readUtf8()).jsonObject.getValue("jobId").jsonPrimitive.content)
    }

    @Test fun onlyWaitingCurrentOwnedRowIsEligibleNotClaimedDoneOrForeign() = test { server, api ->
        server.enqueue(response(page(rows = row("CLAIMED") + "," + row("DONE", TASK_B)))); api.jobs()
        for (id in listOf(TASK_A, TASK_B, TASK_ACTIVE)) assertEquals(CancelKind.UNAVAILABLE, api.cancelWaitingJob(id).kind)
        assertEquals(3, server.requestCount)
    }

    @Test fun existingAlreadyDoneAndClaimedRacesPreserveDistinctReceiptTypes() = test { server, api ->
        server.enqueue(response(page())); api.jobs()
        server.enqueue(response("""{"ok":true,"alreadyDone":true,"job":{"id":"$TASK_A","state":"DONE"}}"""))
        assertEquals(CancelKind.ALREADY_DONE, api.cancelWaitingJob(TASK_A).kind)
        server.enqueue(response(page())); api.jobs()
        server.enqueue(response("""{"ok":false,"error":"JOB_ALREADY_CLAIMED","job":{"id":"$TASK_A","state":"CLAIMED","outcomeUnknown":true,"retryAllowed":false}}""", 409))
        val receipt = api.cancelWaitingJob(TASK_A); assertEquals(CancelKind.CLAIMED, receipt.kind); assertEquals(true, receipt.outcomeUnknown); assertEquals(false, receipt.retryAllowed)
    }

    @Test fun missingUnavailableAndUnconfirmedReceiptsDoNotBecomeCancellation() = test { server, api ->
        for ((status, error, expected) in listOf(Triple(404, "JOB_NOT_FOUND", CancelKind.NOT_FOUND), Triple(503, "CANCEL_UNAVAILABLE", CancelKind.UNAVAILABLE), Triple(503, "CANCEL_UNCONFIRMED", CancelKind.UNCONFIRMED))) {
            server.enqueue(response(page())); api.jobs(); server.enqueue(response("""{"ok":false,"error":"$error"}""", status))
            assertEquals(expected, api.cancelWaitingJob(TASK_A).kind)
        }
    }

    @Test fun malformedForeignAndContradictoryCancelResponsesRemainUnknown() = test { server, api ->
        val bad = listOf(
            """{"ok":true,"cancelled":true,"job":{"id":"$TASK_B","state":"DONE"}}""",
            """{"ok":true,"cancelled":true,"alreadyDone":true,"job":{"id":"$TASK_A","state":"DONE"}}""",
            """{"ok":true,"cancelled":"true","job":{"id":"$TASK_A","state":"DONE"}}""",
            """{"ok":true,"cancelled":true,"job":{"id":"$TASK_A","state":"CLAIMED"}}""",
            """{"ok":true,"cancelled":true,"job":{"id":"$TASK_A","state":"DONE","error":"JOB_FAILED"}}""",
            """{"ok":true,"job":{"id":"$TASK_A","state":"DONE"}}"""
        )
        for (payload in bad) { server.enqueue(response(page())); api.jobs(); server.enqueue(response(payload)); assertEquals(CancelKind.UNCONFIRMED, api.cancelWaitingJob(TASK_A).kind) }
    }

    @Test fun cancel503RetryAfterAndRedirectNeverReplaysMutation() = test { server, api ->
        server.enqueue(response(page())); api.jobs()
        server.enqueue(response("""{"ok":false,"error":"CANCEL_UNCONFIRMED"}""", 503).setHeader("Retry-After", "0"))
        assertEquals(CancelKind.UNCONFIRMED, api.cancelWaitingJob(TASK_A).kind); assertEquals(4, server.requestCount)
        server.enqueue(response(page())); api.jobs()
        server.enqueue(MockResponse().setResponseCode(307).setHeader("Location", server.url("/other").toString()))
        assertEquals(CancelKind.UNCONFIRMED, api.cancelWaitingJob(TASK_A).kind); assertEquals(6, server.requestCount)
    }

    @Test fun invalidSnapshotClearsPreviousCancellationAdmissionAndDuplicateCaseIdentityIsRejected() = test { server, api ->
        server.enqueue(response(page())); api.jobs()
        server.enqueue(response(page(rows = row() + "," + row(id = TASK_A.uppercase()))))
        try { api.jobs(); fail("duplicate UUID admitted") } catch (_: ProtocolFailure) {}
        assertEquals(CancelKind.UNAVAILABLE, api.cancelWaitingJob(TASK_A).kind)
        assertEquals(4, server.requestCount)
        server.enqueue(response(page(cancel = "\"true\""))); try { api.jobs(); fail("invalid capability") } catch (_: ProtocolFailure) {}
        assertEquals(CancelKind.UNAVAILABLE, api.cancelWaitingJob(TASK_A).kind)
    }

    @Test fun sessionLossOnCancellationFencesFurtherMutation() = test { server, api ->
        server.enqueue(response(page())); api.jobs()
        server.enqueue(response("""{"ok":false,"error":"CORE_BINDING_REQUIRED"}""", 403))
        try { api.cancelWaitingJob(TASK_A); fail("lost authority accepted") } catch (_: AccessLost) {}
        assertEquals(CancelKind.UNAVAILABLE, api.cancelWaitingJob(TASK_A).kind); assertEquals(4, server.requestCount)
    }
}
