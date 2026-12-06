package com.luch.mobile

import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.serialization.json.*
import okhttp3.Authenticator
import okhttp3.Call
import okhttp3.Callback
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.Response
import okhttp3.MediaType
import okhttp3.MediaType.Companion.toMediaType
import okio.BufferedSink
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.URLDecoder
import java.nio.charset.StandardCharsets
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/** Existing owner-admitted origins only. A native session must be bound to exactly one. */
internal enum class HomeOrigin(val url: String) {
    CANONICAL("https://luchone.com"), LEGACY("https://luch.lenarsalimov.ru")
}
internal const val HOME_BODY_MAX = 2048 // actual PR35 Home server.py MAX_BODY
internal const val ARTIFACT_MAX = 2 * 1024 * 1024 // actual native_file_result.py
internal const val HOME_CALL_TIMEOUT_MILLIS = 85_000L // existing total Home wire timeout
private const val JSON_MAX = 4 * 1024 * 1024

internal data class WireResponse(val status: Int, val headers: Map<String, String>, val bytes: ByteArray) {
    fun header(name: String): String? = headers.entries.firstOrNull { it.key.equals(name, true) }?.value
}

internal interface HomeTransport {
    suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse
}

internal class AccessLost : IOException("Home session or Core connection is unavailable")
internal class HttpFailure(val status: Int) : IOException("Home HTTP $status")
internal class ProtocolFailure : IOException("Home returned an unrecognized response")

/**
 * A transport for an already-authorized, per-session Home HTTP client.
 * The existing account owner must provide that client via a supported native auth flow.
 * No login token, cookie extraction, production request or second origin is implemented in M1.
 */
internal class HomeHttpTransport private constructor(base: HttpUrl, sessionClient: OkHttpClient, private val origin: HomeOrigin) : HomeTransport {
    private val root = base
    private val client = sessionClient.newBuilder()
        .retryOnConnectionFailure(false)
        .followRedirects(false).followSslRedirects(false)
        .authenticator(Authenticator.NONE).proxyAuthenticator(Authenticator.NONE)
        .connectTimeout(15, TimeUnit.SECONDS).readTimeout(65, TimeUnit.SECONDS)
        .callTimeout(HOME_CALL_TIMEOUT_MILLIS, TimeUnit.MILLISECONDS).build()

    companion object {
        fun authorized(client: OkHttpClient, origin: HomeOrigin) = HomeHttpTransport("${origin.url}/".toHttpUrl(), client, origin)
        // Only JVM acceptance uses a literal loopback origin. Not a setting exposed by the app.
        internal fun loopbackFixture(url: HttpUrl, client: OkHttpClient, origin: HomeOrigin = HomeOrigin.LEGACY): HomeHttpTransport {
            require(url.scheme == "http" && url.host == "127.0.0.1" &&
                url.encodedPath == "/" && url.query == null && url.fragment == null &&
                url.username.isEmpty() && url.password.isEmpty())
            return HomeHttpTransport(url, client, origin)
        }
    }

    override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse =
        suspendCancellableCoroutine { continuation ->
            require(path.startsWith("home/api/") && !path.contains("..") &&
                !path.contains('?') && !path.contains('#') && !path.contains('\\'))
            val url = root.newBuilder().addPathSegments(path).build()
            val request = Request.Builder().url(url).header("Cache-Control", "no-store")
                .header("Accept", if (path.startsWith("home/api/core/artifacts/")) "application/octet-stream" else "application/json")
            if (json != null) {
                require(json.size <= HOME_BODY_MAX && !csrf.isNullOrBlank())
                // One-shot also forbids OkHttp follow-up replay of a POST on HTTP 503/Retry-After.
                val body = object : RequestBody() {
                    override fun contentType(): MediaType = "application/json; charset=utf-8".toMediaType()
                    override fun contentLength() = json.size.toLong()
                    override fun isOneShot() = true
                    override fun writeTo(sink: BufferedSink) { sink.write(json) }
                }
                request.header("Origin", origin.url).header("X-LUCH-CSRF", csrf).post(body)
            } else if (path.startsWith("home/api/core/artifacts/") && !csrf.isNullOrBlank())
                // Existing GET accepts its current session. A37 also admits this optional same-session header.
                request.header("X-LUCH-CSRF", csrf)
            val call = client.newCall(request.build())
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) {
                    if (continuation.isActive) continuation.resumeWithException(e)
                }
                override fun onResponse(call: Call, response: Response) {
                    try {
                        val wire = response.use { readWire(it, limit) }
                        if (continuation.isActive) continuation.resume(wire)
                    } catch (e: Exception) {
                        if (continuation.isActive) continuation.resumeWithException(e)
                    }
                }
            })
        }

    private fun readWire(response: Response, limit: Int): WireResponse {
                val body = response.body ?: throw ProtocolFailure()
                val declared = body.contentLength()
                if (declared > limit) throw ProtocolFailure()
                val out = ByteArrayOutputStream()
                body.byteStream().use { stream ->
                    val buffer = ByteArray(8192)
                    while (true) {
                        val read = stream.read(buffer)
                        if (read == -1) break
                        if (out.size().toLong() + read > limit) throw ProtocolFailure()
                        out.write(buffer, 0, read)
                    }
                }
                if (declared >= 0 && declared != out.size().toLong()) throw ProtocolFailure()
        return WireResponse(response.code, response.headers.names().associateWith { response.header(it).orEmpty() }, out.toByteArray())
    }
}

internal interface MobileGateway {
    suspend fun account(): AccountView
    suspend fun devices(): List<Device>
    suspend fun conversations(deviceId: String): List<Conversation>
    suspend fun history(): List<ChatRun>
    suspend fun send(message: OutboundMessage): ChatRun
    suspend fun result(previous: ChatRun): ChatRun
    // Exact read of an opaque request already in the local recovery journal.
    // This is the existing Home chat_result route, not a submit or a new API.
    suspend fun recoverChat(id: String): ChatRun
    // Same Home result read, including terminal rows outside the bounded recent history.
    suspend fun savedChat(target: TaskObservation): ChatRun
    suspend fun jobs(): JobsPage
    suspend fun cancelWaitingJob(jobId: String): CancelReceipt = CancelReceipt(jobId, CancelKind.UNAVAILABLE)
    suspend fun artifact(jobId: String): Artifact
}

private fun JsonObject.string(key: String) = (get(key) as? JsonPrimitive)?.takeIf { it.isString }?.content
private fun JsonObject.flag(key: String) = (get(key) as? JsonPrimitive)?.takeUnless { it.isString }?.booleanOrNull == true
private fun JsonObject.optionalFlag(key: String): Boolean? {
    val value = get(key) ?: return null
    return (value as? JsonPrimitive)?.takeUnless { it.isString }?.booleanOrNull ?: throw ProtocolFailure()
}
private fun JsonObject.jobNumber(key: String): Long? {
    if (!containsKey(key)) return null
    return number(key)?.takeIf { it in 0..9007199254740991L } ?: throw ProtocolFailure()
}
private fun JsonObject.number(key: String) = (get(key) as? JsonPrimitive)?.takeUnless { it.isString }?.longOrNull
private fun JsonObject.obj(key: String) = get(key) as? JsonObject ?: throw ProtocolFailure()
private fun JsonObject.rows(key: String) = (get(key) as? JsonArray ?: throw ProtocolFailure()).map {
    it as? JsonObject ?: throw ProtocolFailure()
}
private fun JsonObject.required(key: String) = string(key) ?: throw ProtocolFailure()
private fun jsonObject(vararg fields: Pair<String, String>) = buildJsonObject { fields.forEach { (k, v) -> put(k, v) } }
private fun JsonObject.encoded() = toString().toByteArray(StandardCharsets.UTF_8)

internal fun OutboundMessage.wireBody(): ByteArray {
    require(REQUEST_ID.matches(id) && message.isNotBlank())
    return jsonObject("id" to id, "deviceId" to conversation.deviceId, "provider" to conversation.provider,
        "thread" to conversation.thread, "message" to message).encoded()
}

/** The exact PR35 Home wire, not a new mobile API. */
internal class HomeApi(private val transport: HomeTransport) : MobileGateway {
    private var identity: Pair<String, String>? = null // username + CSRF; memory only
    private var available = Capabilities()
    private var cancellable = emptyMap<String, String>() // canonical local UUID -> exact current wire spelling
    private var invalidated = false

    private fun invalidate() { identity = null; available = Capabilities(); cancellable = emptyMap(); invalidated = true }
    private fun lost(): Nothing { invalidate(); throw AccessLost() }

    private fun decode(response: WireResponse): JsonObject {
        val ctype = response.header("Content-Type")?.substringBefore(';')?.trim()
        if (ctype != "application/json" || response.bytes.size > JSON_MAX) throw ProtocolFailure()
        return try { Json.parseToJsonElement(response.bytes.toString(StandardCharsets.UTF_8)) as? JsonObject }
        catch (_: Exception) { null } ?: throw ProtocolFailure()
    }

    private suspend fun call(path: String, body: JsonObject? = null, requiresSession: Boolean = true): JsonObject {
        if (invalidated) throw AccessLost()
        val csrf = if (requiresSession) identity?.second ?: throw AccessLost() else null
        val response = transport.exchange("home/api/$path", body?.encoded(), csrf, JSON_MAX)
        if (response.status == 401 || response.status == 403) lost()
        if (response.status !in 200..299) throw HttpFailure(response.status)
        val result = decode(response)
        if (result["ok"] == JsonPrimitive(false)) throw ProtocolFailure()
        return result
    }

    /** Existing session-scoped Home logout. The admitted native-session owner supplies this same client.
     *  Never substitutes a global Core revoke or a browser cookie; local identity is lost even if the receipt is not. */
    suspend fun logout() {
        try { if (!call("logout", buildJsonObject {}).flag("ok")) throw ProtocolFailure() }
        finally { invalidate() }
    }

    override suspend fun account(): AccountView {
        cancellable = emptyMap()
        val state = call("state", requiresSession = false)
        if (!state.flag("authenticated")) lost()
        val snapshot = state.required("username") to state.required("csrf")
        if (snapshot.first.isBlank() || snapshot.second.isBlank()) throw ProtocolFailure()
        if (identity != null && identity != snapshot) lost()
        identity = snapshot
        val core = call("core")
        val mismatch = (core["connection"] as? JsonObject)?.get("same_account") == JsonPrimitive(false)
        val ready = core.flag("session_ready") && !mismatch
        val tools = if (ready) (core["catalog"] as? JsonObject)?.rows("tools")
            ?.filter { it.flag("available") }?.map { it.required("name") }?.toSet().orEmpty() else emptySet()
        available = Capabilities(
            chat = tools.containsAll(setOf("device_list", "chat_bridge_status", "chat_bridge_threads", "chat_bridge_send")),
            resultRead = "chat_bridge_result" in tools,
            jobList = "job_list" in tools,
            artifactRead = "job_status" in tools,
        )
        return AccountView(snapshot.first, sha256(snapshot.first.toByteArray(StandardCharsets.UTF_8)), ready, mismatch, available)
    }

    override suspend fun devices(): List<Device> {
        require(available.chat)
        return call("core/chats/options", buildJsonObject {}).rows("devices").map {
            val id = it.required("id")
            if (id.isBlank()) throw ProtocolFailure()
            Device(id, it.required("name"))
        }.distinctBy { it.id }
    }

    override suspend fun conversations(deviceId: String): List<Conversation> {
        require(available.chat && deviceId.isNotBlank())
        val response = call("core/chats/options", jsonObject("deviceId" to deviceId))
        if (!response.flag("ready")) return emptyList()
        return response.rows("threads").map { route(deviceId, it) }.distinct()
    }

    private fun route(deviceId: String, row: JsonObject): Conversation =
        try { Conversation(deviceId, row.required("provider"), row.required("thread")) }
        catch (_: IllegalArgumentException) { throw ProtocolFailure() }

    private fun chat(row: JsonObject): ChatRun {
        val id = row.required("id")
        if (!REQUEST_ID.matches(id)) throw ProtocolFailure()
        val c = route(row.required("device"), row)
        val phase = when (row.required("state")) {
            "admitting" -> ChatPhase.ADMITTING
            "pending" -> ChatPhase.PENDING
            "done" -> ChatPhase.DONE
            "unknown" -> ChatPhase.UNKNOWN
            else -> throw ProtocolFailure()
        }
        val carrier = row.string("job_id")
        if (carrier != null && !CHAT_JOB_ID.matches(carrier)) throw ProtocolFailure()
        if (phase == ChatPhase.PENDING && carrier == null) throw ProtocolFailure()
        val reply = row.string("reply")
        val receipt = row.string("receipt")
        val proven = phase == ChatPhase.DONE && !reply.isNullOrBlank() && receipt != null && RECEIPT.matches(receipt) && carrier != null
        return ChatRun(id, c, row.required("message"), if (phase == ChatPhase.DONE && !proven) ChatPhase.UNKNOWN else phase,
            row.number("created")?.takeIf { it >= 0 } ?: throw ProtocolFailure(), carrier,
            if (proven) reply else null, if (proven) receipt else null)
    }

    override suspend fun history(): List<ChatRun> = call("core/chats").rows("jobs").map(::chat).also {
        if (it.map(ChatRun::id).distinct().size != it.size) throw ProtocolFailure()
    }

    override suspend fun send(message: OutboundMessage): ChatRun {
        require(available.chat && message.wireBody().size <= HOME_BODY_MAX)
        val payload = Json.parseToJsonElement(message.wireBody().toString(StandardCharsets.UTF_8)).jsonObject
        val run = chat(call("core/chats/send", payload).obj("job"))
        if (run.id != message.id || run.conversation != message.conversation || run.message != message.message) throw ProtocolFailure()
        return run
    }

    override suspend fun result(previous: ChatRun): ChatRun {
        require(available.resultRead && previous.canReadResult && REQUEST_ID.matches(previous.id))
        val run = chat(call("core/chats/result", jsonObject("id" to previous.id)).obj("job"))
        if (run.id != previous.id || run.conversation != previous.conversation ||
            run.message != previous.message || run.carrierId != previous.carrierId) throw ProtocolFailure()
        return run
    }

    override suspend fun recoverChat(id: String): ChatRun {
        require(available.resultRead && REQUEST_ID.matches(id))
        val run = chat(call("core/chats/result", jsonObject("id" to id)).obj("job"))
        if (run.id != id) throw ProtocolFailure()
        return run
    }

    override suspend fun savedChat(target: TaskObservation): ChatRun {
        require(target.kind == ResultKind.CHAT && target.terminal)
        // Existing chat_result returns an already-terminal row directly from Home's owned history;
        // a pending/unknown row can only cause a status read, never chat_bridge_send.
        val run = chat(call("core/chats/result", jsonObject("id" to target.id)).obj("job"))
        if (!target.matches(run)) throw ProtocolFailure()
        return run
    }

    override suspend fun jobs(): JobsPage {
        require(available.jobList)
        cancellable = emptyMap()
        val x = call("core/native-jobs")
        val partial = x["partial"] as? JsonPrimitive ?: throw ProtocolFailure()
        val wireIds = mutableMapOf<String, String>()
        val rows = x.rows("jobs").map {
            val wireId = it.required("id")
            val id = wireId.lowercase()
            val state = it.required("state")
            if (!NATIVE_JOB_ID.matches(id) || state !in setOf("PENDING", "CLAIMED", "DONE") ||
                it.required("listingSource") != "companion") throw ProtocolFailure()
            if (wireIds.put(id, wireId) != null) throw ProtocolFailure()
            val tool = it.required("tool"); val device = it.required("deviceId")
            if (!Regex("[A-Za-z0-9_.-]{1,128}").matches(tool) || !Regex("[A-Za-z0-9_.:-]{1,512}").matches(device)) throw ProtocolFailure()
            CoreJob(id, tool, device, state, jobError(it), it.optionalFlag("outcomeUnknown") == true, it.optionalFlag("retryAllowed"),
                it.jobNumber("createdAt"), it.jobNumber("claimedAt"), it.jobNumber("leaseUntil"), it.jobNumber("attempts"), it.jobNumber("completedAt"))
        }
        if (partial.isString || partial.booleanOrNull == null || rows.map { it.id }.distinct().size != rows.size) throw ProtocolFailure()
        val sources = (x["sources"] as? JsonObject)?.mapValues { (name, value) ->
            if (name !in setOf("companion", "transport_router", "direct_agent_relay")) throw ProtocolFailure()
            val obj = value as? JsonObject ?: throw ProtocolFailure()
            JobSource(obj.optionalFlag("available") ?: throw ProtocolFailure(), obj.optionalFlag("partial") ?: false)
        }.orEmpty()
        // A missing/unavailable companion catalogue never enables a mutation; a partial list still owns its visible rows.
        val canCancel = x.optionalFlag("canCancel") == true && sources["companion"]?.available == true
        if (canCancel) cancellable = rows.filter(CoreJob::mayCancelWaiting).associate { it.id to wireIds.getValue(it.id) }
        return JobsPage(rows, partial.boolean || sources.values.any { !it.available || it.partial }, canCancel, sources)
    }

    private fun jobError(row: JsonObject): String? {
        if (!row.containsKey("error")) return null
        val error = row.string("error") ?: throw ProtocolFailure()
        return if (error in setOf("", "CANCELLED_BY_USER", "DEVICE_REVOKED", "TIMEOUT_BEFORE_CLAIM",
                "RESOURCE_GRANT_REVOKED_BEFORE_CLAIM", "JOB_FAILED")) error else "JOB_FAILED"
    }

    override suspend fun cancelWaitingJob(jobId: String): CancelReceipt {
        require(NATIVE_JOB_ID.matches(jobId))
        val id = jobId.lowercase()
        // Exact current list admission, consumed before the single POST. No retry/follow-up/redirect.
        val wireId = cancellable[id]
        if (!available.jobList || wireId == null) return CancelReceipt(id, CancelKind.UNAVAILABLE)
        cancellable = cancellable - id
        val csrf = identity?.second ?: throw AccessLost()
        val response = transport.exchange("home/api/core/native-jobs/cancel", jsonObject("jobId" to wireId).encoded(), csrf, JSON_MAX)
        if (response.status == 401 || response.status == 403) lost()
        if (response.status !in setOf(200, 409, 404, 503)) return CancelReceipt(id, CancelKind.UNCONFIRMED)
        val body = try { decode(response) } catch (_: ProtocolFailure) { return CancelReceipt(id, CancelKind.UNCONFIRMED) }
        val unknown = CancelReceipt(id, CancelKind.UNCONFIRMED)
        return try {
            when (response.status) {
                404 -> if (body["ok"] == JsonPrimitive(false) && body.string("error") == "JOB_NOT_FOUND") CancelReceipt(id, CancelKind.NOT_FOUND) else unknown
                503 -> if (body["ok"] == JsonPrimitive(false) && body.string("error") == "CANCEL_UNAVAILABLE") CancelReceipt(id, CancelKind.UNAVAILABLE) else unknown
                200, 409 -> {
                    val job = body.obj("job")
                    if (job.string("id") != wireId) return unknown
                    val state = job.required("state")
                    val error = jobError(job)
                    val outcome = job.optionalFlag("outcomeUnknown")
                    val retry = job.optionalFlag("retryAllowed")
                    if (response.status == 409) {
                        if (body["ok"] != JsonPrimitive(false) || body.string("error") != "JOB_ALREADY_CLAIMED" || state != "CLAIMED") unknown
                        else CancelReceipt(id, CancelKind.CLAIMED, error, outcome, retry)
                    } else {
                        val cancelled = body.optionalFlag("cancelled") == true
                        val alreadyDone = body.optionalFlag("alreadyDone") == true
                        if (body["ok"] != JsonPrimitive(true) || state != "DONE" || cancelled == alreadyDone ||
                            (cancelled && (!error.isNullOrEmpty() && error != "CANCELLED_BY_USER" || outcome == true))) unknown
                        else CancelReceipt(id, if (cancelled) CancelKind.CANCELLED else CancelKind.ALREADY_DONE, error, outcome, retry)
                    }
                }
                else -> unknown
            }
        } catch (_: ProtocolFailure) { unknown }
    }

    override suspend fun artifact(jobId: String): Artifact {
        require(available.artifactRead && NATIVE_JOB_ID.matches(jobId) && identity != null)
        val response = transport.exchange("home/api/core/artifacts/$jobId", null, identity?.second, ARTIFACT_MAX)
        if (response.status == 401 || response.status == 403) lost()
        if (response.status != 200) throw HttpFailure(response.status)
        if (response.header("Content-Type") != "application/octet-stream" || response.bytes.size > ARTIFACT_MAX) throw ProtocolFailure()
        response.header("Content-Length")?.let {
            if (it.toLongOrNull() != response.bytes.size.toLong()) throw ProtocolFailure()
        }
        // The current download route has no required digest header. Verify it if a compatible
        // owner revision supplies one; never synthesize or claim a missing server attestation.
        response.header("X-LUCH-Artifact-SHA256")?.let {
            if (!RECEIPT.matches(it) || it != sha256(response.bytes)) throw ProtocolFailure()
        }
        val disposition = response.header("Content-Disposition") ?: throw ProtocolFailure()
        if (!disposition.substringBefore(';').trim().equals("attachment", ignoreCase = true)) throw ProtocolFailure()
        return Artifact(jobId, attachmentName(disposition), response.bytes)
    }
}

// Home emits a sanitized ASCII filename, optionally a UTF-8 RFC 5987 preferred basename.
internal fun safeArtifactName(value: String): Boolean = value.isNotBlank() && value !in setOf(".", "..") &&
        value.toByteArray(StandardCharsets.UTF_8).size <= 180 &&
        value.codePoints().allMatch { cp ->
            cp in intArrayOf('.'.code, '_'.code, ' '.code, '-'.code) ||
                Character.isLetterOrDigit(cp) || Character.getType(cp) in setOf(
                    Character.NON_SPACING_MARK.toInt(), Character.COMBINING_SPACING_MARK.toInt(),
                    Character.ENCLOSING_MARK.toInt(), Character.LETTER_NUMBER.toInt(), Character.OTHER_NUMBER.toInt())
        }
internal fun attachmentName(disposition: String): String {
    val preferred = Regex("(?i)(?:^|;)[ \\t]*filename\\*=UTF-8''([^;]+)").find(disposition)?.groupValues?.get(1)
        ?.let { try { URLDecoder.decode(it.replace("+", "%2B"), "UTF-8") } catch (_: Exception) { null } }
    val fallback = Regex("(?i)(?:^|;)[ \\t]*filename=\"([^\"]*)\"").find(disposition)?.groupValues?.get(1)
    return listOfNotNull(preferred, fallback).firstOrNull(::safeArtifactName) ?: "artifact.bin"
}
