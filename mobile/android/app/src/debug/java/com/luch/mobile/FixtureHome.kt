package com.luch.mobile

import kotlinx.serialization.json.*
import java.util.UUID

/** Offline fixture of existing Home responses, compiled only into the M1 debug application. */
internal class FixtureHome {
    private data class Row(
        val id: String, val device: String, val provider: String, val thread: String, val message: String,
        val carrier: String, var phase: String = "pending", var reads: Int = 0,
    )
    private val rows = mutableMapOf<String, MutableList<Row>>()
    private val toolNames = listOf("device_list", "chat_bridge_status", "chat_bridge_threads",
        "chat_bridge_send", "chat_bridge_result", "job_list", "job_status")
    private val files = mapOf("fixture-a" to "a348b9b6-bb07-4d58-ae8a-5e378c7cc2e6",
        "fixture-b" to "b348b9b6-bb07-4d58-ae8a-5e378c7cc2e6")

    fun gateway(account: String): MobileGateway {
        require(account in files)
        val device = "device-$account"
        val thread = "conversation-$account"
        val csrfToken = "fixture-csrf-$account"
        val history = rows.getOrPut(account) { mutableListOf() }
        fun obj(fields: JsonObjectBuilder.() -> Unit) = buildJsonObject(fields)
        fun response(payload: JsonObject, status: Int = 200) = WireResponse(status,
            mapOf("Content-Type" to "application/json"), payload.toString().encodeToByteArray())
        fun error(status: Int) = response(obj { put("ok", false) }, status)
        fun row(r: Row) = obj {
            put("id", r.id); put("device", r.device); put("provider", r.provider); put("thread", r.thread)
            put("message", r.message); put("state", r.phase); put("created", 1_767_000_000L + history.indexOf(r))
            put("job_id", r.carrier)
            if (r.phase == "done") {
                val reply = "Fixture result for: ${r.message}"
                put("reply", reply); put("receipt", sha256(reply.encodeToByteArray()))
            } else { put("reply", JsonNull); put("receipt", JsonNull) }
        }
        return HomeApi(object : HomeTransport {
            override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse {
                // Deterministic local wire responses. Actual I/O latency and cancellation are
                // exercised separately by HomeHttpTransport, not artificially simulated here.
                if (path != "home/api/state" && csrf != csrfToken) return error(403)
                val body = json?.let { Json.parseToJsonElement(it.decodeToString()).jsonObject }
                fun get(key: String) = body?.get(key)?.jsonPrimitive?.content
                return when (path) {
                    "home/api/state" -> response(obj {
                        put("ok", true); put("authenticated", true); put("username", account); put("csrf", csrfToken)
                    })
                    "home/api/core" -> response(obj {
                        put("configured", true); put("linked", true); put("session_ready", true)
                        put("connection", obj { put("same_account", true) })
                        put("catalog", obj { put("tools", buildJsonArray {
                            toolNames.forEach { add(obj { put("name", it); put("available", true) }) }
                        }) })
                    })
                    "home/api/core/chats" -> response(obj {
                        put("ok", true); put("jobs", buildJsonArray { history.takeLast(20).forEach { add(row(it)) } })
                    })
                    "home/api/core/chats/options" -> if (body?.isEmpty() == true) {
                        response(obj {
                            put("ok", true); put("devices", buildJsonArray {
                                add(obj { put("id", device); put("name", "Fixture device") })
                            })
                        })
                    } else if (get("deviceId") == device) {
                        response(obj {
                            put("ok", true); put("ready", true); put("threads", buildJsonArray {
                                add(obj { put("provider", "chatgpt"); put("thread", thread) })
                            })
                        })
                    } else error(403)
                    "home/api/core/chats/send" -> {
                        val id = get("id"); val text = get("message")
                        if (id == null || text.isNullOrBlank() || get("deviceId") != device ||
                            get("provider") != "chatgpt" || get("thread") != thread ||
                            !REQUEST_ID.matches(id)) return error(400)
                        val old = history.firstOrNull { it.id == id }
                        if (old != null && old.message != text) return error(409)
                        val admitted = old ?: Row(id, device, "chatgpt", thread, text, UUID.randomUUID().toString()).also { history.add(it) }
                        response(obj { put("ok", true); put("job", row(admitted)) })
                    }
                    "home/api/core/chats/result" -> {
                        val run = history.firstOrNull { it.id == get("id") } ?: return error(404)
                        run.reads++
                        if (run.reads >= 2) run.phase = "done"
                        response(obj { put("ok", true); put("job", row(run)) })
                    }
                    "home/api/core/native-jobs" -> response(obj {
                        put("ok", true); put("partial", false)
                        put("jobs", buildJsonArray { add(obj {
                            put("id", files.getValue(account)); put("tool", "files_read"); put("deviceId", device)
                            put("state", "DONE"); put("listingSource", "companion")
                        }) })
                    })
                    "home/api/core/artifacts/${files.getValue(account)}" -> WireResponse(200,
                        mapOf("Content-Type" to "application/octet-stream",
                            "Content-Disposition" to "attachment; filename=\"fixture-result.txt\""),
                        "Synthetic artifact for $account\n".encodeToByteArray())
                    else -> error(404)
                }
            }
        })
    }
}
