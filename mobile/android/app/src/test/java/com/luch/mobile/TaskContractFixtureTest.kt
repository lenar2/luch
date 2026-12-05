package com.luch.mobile

import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test

/** Execute the shared response vectors through the same actual wire adapter and local reducer. */
class TaskContractFixtureTest {
    @Test fun exactSharedTaskSummaryAndCancellationVectors() = runBlocking {
        val source = javaClass.classLoader!!.getResourceAsStream("tasks-v4-fixture.json")!!.bufferedReader().use { it.readText() }
        val root = Json.parseToJsonElement(source).jsonObject
        fun JsonObject.string(key: String) = getValue(key).jsonPrimitive.content
        val waitingId = root.string("waitingId")
        for (case in root.getValue("cancelCases").jsonArray.map { it.jsonObject }) {
            var mutations = 0
            fun wire(status: Int, json: String) = WireResponse(status, mapOf("Content-Type" to "application/json"), json.encodeToByteArray())
            val api = HomeApi(object : HomeTransport {
                override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse = when (path) {
                    "home/api/state" -> wire(200, """{"ok":true,"authenticated":true,"username":"fixture-a","csrf":"fixture"}""")
                    "home/api/core" -> wire(200, """{"session_ready":true,"connection":{"same_account":true},"catalog":{"tools":[{"name":"job_list","available":true}]}}""")
                    root.string("listPath") -> wire(200, root.getValue("page").toString())
                    root.string("cancelPath") -> {
                        mutations++; assertEquals("fixture", csrf)
                        assertEquals(buildJsonObject { put("jobId", waitingId) }, Json.parseToJsonElement(json!!.decodeToString()))
                        wire(case.getValue("status").jsonPrimitive.int, case.getValue("body").toString())
                    }
                    else -> error("unexpected fixture route")
                }
            })
            val scope = api.account().journalScope
            val page = api.jobs(); assertTrue(page.partial && page.canCancel)
            val journal = MemoryTaskJournal(); val recovery = TaskRecovery(journal)
            val initial = recovery.accept(scope, recovery.readBefore(scope), page)
            assertEquals(root.getValue("expectedPhases").jsonArray.map { it.jsonPrimitive.content }, initial.entries.map { it.phase.name })
            val entry = initial.entries.single { it.id == waitingId }
            val started = recovery.begin(scope, entry)!!
            val receipt = api.cancelWaitingJob(waitingId)
            assertEquals(case.string("kind"), receipt.kind.name)
            val result = recovery.received(scope, recovery.sending(initial, started), started, receipt).entries.single { it.id == waitingId }
            assertEquals(case.string("phase"), result.phase.name); assertFalse(result.mayCancel)
            assertEquals(1, mutations)
        }
    }
}
