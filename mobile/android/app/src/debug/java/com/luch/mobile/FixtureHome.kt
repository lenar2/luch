package com.luch.mobile

import android.content.SharedPreferences
import kotlinx.serialization.json.*
import java.util.UUID

/** Fixed synthetic jobs in the same debug Home fixture, not a local production task engine. */
internal class FixtureNativeTasks(private val preferences: SharedPreferences? = null) {
    enum class Phase { PENDING, CLAIMED, DONE, CANCELLED }
    private val memory = mutableMapOf<String, Phase>()
    fun ids(account: String): List<String> {
        require(account in setOf("fixture-a", "fixture-b"))
        val suffix = account.last()
        return listOf("${suffix}148b9b6-bb07-4d58-ae8a-5e378c7cc2e6", "${suffix}248b9b6-bb07-4d58-ae8a-5e378c7cc2e6")
    }
    private fun phase(id: String, index: Int): Phase = preferences?.getString(id, null)?.let { Phase.valueOf(it) }
        ?: memory[id] ?: if (index == 0) Phase.PENDING else Phase.CLAIMED
    @Synchronized fun rows(account: String): List<CoreJob> = ids(account).mapIndexed { index, id ->
        val phase = phase(id, index)
        CoreJob(id, if (index == 0) "device_list" else "files_read", "device-$account",
            if (phase == Phase.CANCELLED) "DONE" else phase.name, if (phase == Phase.CANCELLED) "CANCELLED_BY_USER" else null, false)
    }
    @Synchronized fun cancel(account: String, id: String): Pair<Int, JsonObject> {
        val row = rows(account).firstOrNull { it.id == id }
            ?: return 404 to buildJsonObject { put("ok", false); put("error", "JOB_NOT_FOUND") }
        if (row.state == "CLAIMED") return 409 to buildJsonObject {
            put("ok", false); put("error", "JOB_ALREADY_CLAIMED"); put("job", buildJsonObject {
                put("id", id); put("state", "CLAIMED"); put("outcomeUnknown", false); put("retryAllowed", false)
            })
        }
        val cancelled = row.state == "PENDING"
        if (cancelled) {
            if (preferences != null && !preferences.edit().putString(id, Phase.CANCELLED.name).commit())
                return 503 to buildJsonObject { put("ok", false); put("error", "CANCEL_UNAVAILABLE") }
            memory[id] = Phase.CANCELLED
        }
        return 200 to buildJsonObject {
            put("ok", true); put(if (cancelled) "cancelled" else "alreadyDone", true)
            put("job", buildJsonObject { put("id", id); put("state", "DONE"); if (cancelled || row.error == "CANCELLED_BY_USER") put("error", "CANCELLED_BY_USER") })
        }
    }
}

/** Offline fixture of the existing Home responses, compiled only into the debug application. */
internal class FixtureHome(private val nativeTasks: FixtureNativeTasks? = null,
                           private val sampleArtifacts: List<FixtureArtifactSample> = emptyList(),
                           private val conversationOptions: ((String) -> Map<Device, List<Conversation>>)? = null) {
    private data class Row(
        val id: String, val device: String, val provider: String, val thread: String, val message: String,
        val carrier: String, var phase: String = "pending", var reads: Int = 0,
    )
    private val rows = mutableMapOf<String, MutableList<Row>>()
    // Synthetic wire tallies used only in local acceptance, no production history or telemetry.
    var sends = 0; private set
    var savedResultReads = 0; private set
    var artifactReads = 0; private set
    private val toolNames = listOf("device_list", "chat_bridge_status", "chat_bridge_threads",
        "chat_bridge_send", "chat_bridge_result", "job_list", "job_status") + if (nativeTasks != null) listOf("job_cancel") else emptyList()
    private val files = mapOf("fixture-a" to "a348b9b6-bb07-4d58-ae8a-5e378c7cc2e6",
        "fixture-b" to "b348b9b6-bb07-4d58-ae8a-5e378c7cc2e6")

    fun gateway(account: String): MobileGateway {
        require(account in files)
        val device = "device-$account"
        val thread = "conversation-$account"
        // Optional synthetic multi-device/route data for native acceptance only. The installed
        // debug fixture keeps its original single route; no real provider or new endpoint.
        fun options() = conversationOptions?.invoke(account) ?: mapOf(Device(device, "Fixture device") to
            listOf(Conversation(device, "chatgpt", thread)))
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
                                options().keys.forEach { choice -> add(obj { put("id", choice.id); put("name", choice.label) }) }
                            })
                        })
                    } else {
                        val routes = options().entries.singleOrNull { it.key.id == get("deviceId") }?.value
                        if (routes == null) error(403) else response(obj {
                            put("ok", true); put("ready", true); put("threads", buildJsonArray {
                                routes.forEach { route -> add(obj { put("provider", route.provider); put("thread", route.thread) }) }
                            })
                        })
                    }
                    "home/api/core/chats/send" -> {
                        val id = get("id"); val text = get("message")
                        val route = options().values.flatten().singleOrNull { it.deviceId == get("deviceId") &&
                            it.provider == get("provider") && it.thread == get("thread") }
                        if (id == null || text.isNullOrBlank() || route == null || !REQUEST_ID.matches(id)) return error(400)
                        val old = history.firstOrNull { it.id == id }
                        if (old != null && old.message != text) return error(409)
                        sends++
                        val admitted = old ?: Row(id, route.deviceId, route.provider, route.thread, text, UUID.randomUUID().toString()).also { history.add(it) }
                        response(obj { put("ok", true); put("job", row(admitted)) })
                    }
                    "home/api/core/chats/result" -> {
                        val run = history.firstOrNull { it.id == get("id") } ?: return error(404)
                        if (run.phase == "done") savedResultReads++
                        run.reads++
                        if (run.reads >= 2) run.phase = "done"
                        response(obj { put("ok", true); put("job", row(run)) })
                    }
                    "home/api/core/native-jobs" -> response(obj {
                        put("ok", true); put("partial", false)
                        put("canCancel", nativeTasks != null)
                        put("sources", obj { for (source in listOf("companion", "transport_router", "direct_agent_relay"))
                            put(source, obj { put("available", true); put("partial", false) }) })
                        put("jobs", buildJsonArray { add(obj {
                            put("id", files.getValue(account)); put("tool", "files_read"); put("deviceId", device)
                            put("state", "DONE"); put("listingSource", "companion")
                        }); nativeTasks?.rows(account)?.forEach { task -> add(obj {
                            put("id", task.id); put("tool", task.tool); put("deviceId", task.deviceId)
                            put("state", task.state); put("listingSource", "companion"); put("outcomeUnknown", task.outcomeUnknown)
                            task.error?.let { put("error", it) }
                        }) }; sampleArtifacts.forEach { sample -> add(obj {
                            put("id", sample.id(account)); put("tool", "files_read"); put("deviceId", device)
                            put("state", "DONE"); put("listingSource", "companion")
                        }) } })
                    })
                    "home/api/core/native-jobs/cancel" -> {
                        val task = get("jobId")
                        if (nativeTasks == null) response(obj { put("ok", false); put("error", "CANCEL_UNAVAILABLE") }, 503)
                        else if (body?.keys != setOf("jobId") || task == null || !NATIVE_JOB_ID.matches(task)) error(400)
                        else nativeTasks.cancel(account, task).let { (status, payload) -> response(payload, status) }
                    }
                    "home/api/core/artifacts/${files.getValue(account)}" -> {
                        artifactReads++
                        WireResponse(200, mapOf("Content-Type" to "application/octet-stream",
                            "Content-Disposition" to "attachment; filename=\"fixture-result.txt\""),
                            "Synthetic artifact for $account\n".encodeToByteArray())
                    }
                    else -> {
                        val id = path.removePrefix("home/api/core/artifacts/")
                        val sample = sampleArtifacts.singleOrNull { it.id(account) == id }
                        if (path == "home/api/core/artifacts/$id" && sample != null) {
                            artifactReads++
                            WireResponse(200, mapOf("Content-Type" to "application/octet-stream",
                                "Content-Disposition" to "attachment; filename=\"${sample.filename}\""), sample.data.copyOf())
                        } else if (path == "home/api/core/artifacts/$id" && nativeTasks?.rows(account)
                                ?.any { it.id == id && it.mayReadFile } == true) {
                            artifactReads++
                            WireResponse(200, mapOf("Content-Type" to "application/octet-stream",
                                "Content-Disposition" to "attachment; filename=\"fixture-saved-task.txt\""),
                                "Synthetic saved task $account\n".encodeToByteArray())
                        } else error(404)
                    }
                }
            }
        })
    }
}
