package com.luch.mobile

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test

class StreamProjectionTest {
    @Test fun sharedJsonFixtureIsConsumedByActualReducer() {
        val fixture = javaClass.classLoader!!.getResourceAsStream("stream-v1-fixture.json")!!.bufferedReader().use { it.readText() }
        val root = Json.parseToJsonElement(fixture).jsonObject
        val initial = root["initial"]!!.jsonObject
        var state = StreamState(initial["epoch"]!!.jsonPrimitive.long, initial["run"]!!.jsonPrimitive.content)
        for (step in root["steps"]!!.jsonArray.map { it.jsonObject }) {
            step["event"]?.jsonObject?.let { e ->
                val next = reduceStream(state, StreamEvent(e["epoch"]!!.jsonPrimitive.long, e["run"]!!.jsonPrimitive.content,
                    e["seq"]!!.jsonPrimitive.long, e["delta"]!!.jsonPrimitive.content,
                    e["phase"]?.jsonPrimitive?.content?.let(StreamPhase::valueOf) ?: StreamPhase.RUNNING,
                    e["receipt"]?.jsonPrimitive?.content))
                assertEquals(step["decision"]!!.jsonPrimitive.content, next.decision.name)
                state = next.state
            }
            step["snapshot"]?.jsonObject?.let { snapshot ->
                state = reconcileStream(state, StreamState(snapshot["epoch"]!!.jsonPrimitive.long,
                    snapshot["run"]!!.jsonPrimitive.content, snapshot["cursor"]!!.jsonPrimitive.long,
                    snapshot["text"]!!.jsonPrimitive.content))
            }
            assertEquals(step["text"]!!.jsonPrimitive.content, state.text)
            assertEquals(step["cursor"]!!.jsonPrimitive.long, state.cursor)
        }
        assertEquals(StreamPhase.DONE, state.phase)
        assertEquals("a".repeat(64), state.receipt)
    }

    @Test fun noReceiptOrForeignSnapshotCannotComplete() {
        val base = StreamState(1, "run")
        val bad = reduceStream(base, StreamEvent(1, "run", 1, phase = StreamPhase.DONE))
        assertEquals(StreamDecision.RECONCILE, bad.decision)
        assertEquals(base, reconcileStream(base, StreamState(2, "run", 4, "foreign")))
        assertEquals(base, reconcileStream(base, StreamState(1, "run", 4, "unverified", StreamPhase.DONE)))
        val done = StreamState(1, "run", 4, "final", StreamPhase.DONE, "a".repeat(64))
        assertEquals(done, reconcileStream(done, StreamState(1, "run", 5, "final", receipt = done.receipt)))
        assertEquals(done, reconcileStream(done, done.copy(cursor = 5, text = "different")))
    }
}
