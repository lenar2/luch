package com.luch.mobile

import kotlinx.serialization.json.*
import java.io.File

/** A projection of admitted Home reads, not a push message, executable task, or new server record. */
internal enum class ResultKind { CHAT, NATIVE }
internal enum class ObservedPhase { UNRESOLVED, COMPLETED, CANCELLED }

internal data class TaskObservation(
    val kind: ResultKind, val id: String, val phase: ObservedPhase,
    val carrier: String? = null, val receipt: String? = null, val file: Boolean = false,
) {
    init {
        require(if (kind == ResultKind.CHAT) REQUEST_ID.matches(id) && carrier != null &&
            CHAT_JOB_ID.matches(carrier) && phase != ObservedPhase.CANCELLED && !file &&
            (if (phase == ObservedPhase.COMPLETED) receipt != null && RECEIPT.matches(receipt) else receipt == null)
        else NATIVE_JOB_ID.matches(id) && id == id.lowercase() && carrier == null && receipt == null &&
            (!file || phase == ObservedPhase.COMPLETED))
    }
    val terminal get() = phase != ObservedPhase.UNRESOLVED
    val destination get() = if (kind == ResultKind.CHAT) MobileDestination.CHAT else MobileDestination.TASKS
    val key get() = kind to id
    fun matches(row: ChatRun) = kind == ResultKind.CHAT && terminal && row.isProven &&
        row.id == id && row.carrierId == carrier && row.receipt == receipt
}

internal fun ChatRun.taskObservation(): TaskObservation? {
    if (!REQUEST_ID.matches(id) || carrierId == null || !CHAT_JOB_ID.matches(carrierId)) return null
    return if (isProven) TaskObservation(ResultKind.CHAT, id, ObservedPhase.COMPLETED, carrierId, receipt)
    else if (canReadResult) TaskObservation(ResultKind.CHAT, id, ObservedPhase.UNRESOLVED, carrierId)
    else null
}

internal fun TaskEntry.taskObservation(): TaskObservation? {
    if (freshness == TaskFreshness.RECEIPT && phase == NativeTaskPhase.CANCELLED &&
        memo?.cancel?.receipt?.let { it.jobId == id && it.outcomeUnknown != true &&
            (it.kind == CancelKind.CANCELLED || it.kind == CancelKind.ALREADY_DONE && it.error == "CANCELLED_BY_USER") } == true)
        return TaskObservation(ResultKind.NATIVE, id, ObservedPhase.CANCELLED)
    if (freshness != TaskFreshness.CURRENT) return null
    val job = row ?: return null
    if (job.id != id || !NATIVE_JOB_ID.matches(id) || id != id.lowercase()) return null
    return when {
        job.state == "DONE" && phase == NativeTaskPhase.COMPLETED && !job.outcomeUnknown && job.error.isNullOrEmpty() ->
            TaskObservation(ResultKind.NATIVE, id, ObservedPhase.COMPLETED, file = mayReadFile)
        job.state == "DONE" && phase == NativeTaskPhase.CANCELLED && !job.outcomeUnknown ->
            TaskObservation(ResultKind.NATIVE, id, ObservedPhase.CANCELLED)
        job.state in setOf("PENDING", "CLAIMED") ->
            TaskObservation(ResultKind.NATIVE, id, ObservedPhase.UNRESOLVED)
        else -> null // absence, conflict, failed/unknown DONE and cached receipts are not completion evidence
    }
}

/** No raw session ID, bearer, display name, message, reply, file name or bytes in this local journal. */
internal data class NoticeBinding(val scope: String, val session: String) {
    init { require(RECEIPT.matches(scope) && RECEIPT.matches(session)) }
    companion object {
        fun verified(proof: SessionProof): NoticeBinding? = proof.mediaScope?.let {
            NoticeBinding(it.key, sha256("luch-task-notice-v5\u0000${it.key}\u0000${proof.sessionId}".encodeToByteArray()))
        }
    }
}

internal data class NoticeRecord(val binding: NoticeBinding, val observation: TaskObservation,
                                 val token: String? = null, val conflict: Boolean = false,
                                 val alerted: Boolean = token != null) {
    init {
        require(token == null || REQUEST_ID.matches(token) && observation.terminal && !conflict && alerted)
        require(!alerted || observation.terminal)
    }
    val key get() = binding.scope to observation.key
}
internal data class NoticeDisk(val active: NoticeBinding? = null, val records: List<NoticeRecord> = emptyList()) {
    val tokens get() = records.mapNotNull { it.token?.takeIf { _ -> it.binding == active } }.toSet()
}

/** Bounded metadata only. Never evict a dedupe marker and re-alert an old terminal task. */
private const val NOTICE_LIMIT = 4096
private const val NOTICE_BYTES = 3 * 1024 * 1024
private fun NoticeDisk.checked() = also {
    require(records.size <= NOTICE_LIMIT && records.map(NoticeRecord::key).distinct().size == records.size)
    val tokens = records.mapNotNull(NoticeRecord::token)
    require(tokens.distinct().size == tokens.size && records.none { it.token != null && it.binding != active })
}
internal interface NoticeJournal {
    fun read(): NoticeDisk
    fun replace(expected: NoticeDisk, next: NoticeDisk): Boolean
}
internal class MemoryNoticeJournal : NoticeJournal {
    private var disk = NoticeDisk()
    @Synchronized override fun read() = disk
    @Synchronized override fun replace(expected: NoticeDisk, next: NoticeDisk): Boolean {
        if (disk != expected) return false
        disk = next.checked(); return true
    }
}
internal class FileNoticeJournal(private val path: File) : NoticeJournal {
    override fun read(): NoticeDisk = synchronized(lock) {
        if (!path.exists()) return@synchronized NoticeDisk()
        require(path.isFile && path.length() in 1..NOTICE_BYTES.toLong())
        val obj = Json.parseToJsonElement(path.readText()).jsonObject
        require(obj.keys == setOf("version", "active", "records") && obj["version"] == JsonPrimitive(1))
        val active = obj.getValue("active").takeUnless { it == JsonNull }?.jsonObject?.binding()
        NoticeDisk(active, obj.getValue("records").jsonArray.map { it.jsonObject.record() }).checked()
    }
    override fun replace(expected: NoticeDisk, next: NoticeDisk): Boolean = synchronized(lock) {
        if (read() != expected) return@synchronized false
        val value = next.checked()
        if (value == expected) return@synchronized true
        val data = buildJsonObject {
            put("version", 1); put("active", value.active?.json() ?: JsonNull)
            put("records", buildJsonArray { value.records.forEach { add(it.json()) } })
        }.toString()
        require(data.encodeToByteArray().size <= NOTICE_BYTES)
        check(path.parentFile!!.isDirectory || path.parentFile!!.mkdirs())
        writeMediaAtomic(path, data)
        read() == value
    }
    companion object { private val lock = Any() }
}

private fun NoticeBinding.json() = buildJsonObject { put("scope", scope); put("session", session) }
private fun NoticeRecord.json() = buildJsonObject {
    put("binding", binding.json()); put("kind", observation.kind.name); put("id", observation.id)
    put("phase", observation.phase.name); put("carrier", observation.carrier?.let(::JsonPrimitive) ?: JsonNull)
    put("receipt", observation.receipt?.let(::JsonPrimitive) ?: JsonNull); put("file", observation.file)
    put("token", token?.let(::JsonPrimitive) ?: JsonNull); put("conflict", conflict); put("alerted", alerted)
}
private fun JsonObject.stringValue(name: String) = getValue(name).jsonPrimitive.also { require(it.isString) }.content
private fun JsonObject.nullString(name: String) = getValue(name).takeUnless { it == JsonNull }?.let { stringValue(name) }
private fun JsonObject.boolValue(name: String) = getValue(name).jsonPrimitive.also { require(!it.isString) }.boolean
private fun JsonObject.binding(): NoticeBinding {
    require(keys == setOf("scope", "session"))
    return NoticeBinding(stringValue("scope"), stringValue("session"))
}
private fun JsonObject.record(): NoticeRecord {
    require(keys == setOf("binding", "kind", "id", "phase", "carrier", "receipt", "file", "token", "conflict", "alerted"))
    return NoticeRecord(getValue("binding").jsonObject.binding(), TaskObservation(ResultKind.valueOf(stringValue("kind")),
        stringValue("id"), ObservedPhase.valueOf(stringValue("phase")), nullString("carrier"), nullString("receipt"),
        boolValue("file")), nullString("token"), boolValue("conflict"), boolValue("alerted"))
}

internal data class NoticeReservation(val token: String, val observation: TaskObservation)
internal data class NoticeProjection(val disk: NoticeDisk, val reservations: List<NoticeReservation>, val ready: Boolean)

/** At most one OS presentation attempt per actual observed terminal transition. */
internal class NoticeBook(private val journal: NoticeJournal, private val newToken: () -> String = ::requestId) {
    fun activate(binding: NoticeBinding?, permitted: Boolean): NoticeDisk {
        val before = journal.read()
        val after = NoticeDisk(binding, before.records.map { record ->
            if (record.token != null && (!permitted || record.binding != binding)) record.copy(token = null) else record
        })
        check(after == before || journal.replace(before, after))
        return after
    }

    fun accept(binding: NoticeBinding, observations: List<TaskObservation>, permitted: Boolean): NoticeProjection? {
        val before = journal.read()
        if (before.active != binding) return null // a late observation may never reactivate a previous session
        val byKey = LinkedHashMap(before.records.map {
            if (!permitted && it.token != null) it.copy(token = null) else it
        }.associateBy(NoticeRecord::key))
        val posted = mutableListOf<NoticeReservation>()
        var ready = true
        val batchChatCarriers = observations.mapNotNull { it.carrier?.lowercase() }.toSet()
        fun terminalRecord(observation: TaskObservation, old: NoticeRecord?): NoticeRecord {
            // A Home chat request and its exact Core carrier may appear in both recent lists.
            // Prefer a verified saved reply; never alert a second time for that same execution.
            val nativeAlias = observation.carrier?.let { byKey[binding.scope to (ResultKind.NATIVE to it.lowercase())] }
            val knownChatCarrier = observation.kind == ResultKind.NATIVE &&
                (observation.id in batchChatCarriers || byKey.values.any {
                    it.binding.scope == binding.scope && it.observation.carrier?.lowercase() == observation.id
                })
            val transfer = nativeAlias?.takeIf { it.binding == binding && it.token != null && !it.conflict &&
                it.observation.phase == ObservedPhase.COMPLETED && !it.observation.file }?.token
            if (permitted && transfer != null) {
                val alias = checkNotNull(nativeAlias)
                byKey[alias.key] = alias.copy(token = null)
                // If reserved in this exact batch, present the richer target; otherwise the existing OS
                // notification is unchanged and its opaque tap now reads the verified reply for the same carrier.
                val index = posted.indexOfFirst { it.token == transfer }
                if (index >= 0) posted[index] = NoticeReservation(transfer, observation)
                return NoticeRecord(binding, observation, transfer)
            }
            val token = if (permitted && old?.binding == binding && !knownChatCarrier && nativeAlias?.alerted != true) newToken() else null
            if (token != null) {
                require(REQUEST_ID.matches(token) && byKey.values.none { it.token == token })
                posted.add(NoticeReservation(token, observation))
            }
            return NoticeRecord(binding, observation, token, alerted = token != null || nativeAlias?.alerted == true)
        }
        for (observation in observations) {
            val key = binding.scope to observation.key
            val old = byKey[key]
            if (old == null) {
                // Initial terminal history is baseline, never a burst of old notifications.
                if (byKey.size >= NOTICE_LIMIT) { ready = false; continue }
                byKey[key] = if (observation.terminal) terminalRecord(observation, null) else NoticeRecord(binding, observation)
                continue
            }
            if (old.conflict) continue
            if (old.observation.carrier != observation.carrier ||
                old.observation.terminal && observation.terminal && old.observation != observation) {
                byKey[key] = old.copy(token = null, conflict = true)
                posted.removeAll { it.token == old.token }
                continue
            }
            if (old.observation.terminal) continue // never regress to a stale unresolved snapshot or alert twice
            if (!observation.terminal) {
                byKey[key] = NoticeRecord(binding, observation)
                continue
            }
            // Reserve durably BEFORE notify(); a lost OS receipt/process death never resurrects the alert.
            byKey[key] = terminalRecord(observation, old)
        }
        val after = NoticeDisk(binding, byKey.values.toList())
        check(after == before || journal.replace(before, after))
        return NoticeProjection(after, posted, ready)
    }

    fun resolve(binding: NoticeBinding, token: String): TaskObservation? {
        if (!REQUEST_ID.matches(token)) return null
        val saved = journal.read()
        if (saved.active != binding) return null
        return saved.records.singleOrNull { it.binding == binding && it.token == token && !it.conflict }?.observation
    }

    fun suppress(binding: NoticeBinding, token: String) {
        val before = journal.read()
        if (before.active != binding) return
        val after = before.copy(records = before.records.map {
            if (it.binding == binding && it.token == token) it.copy(token = null) else it
        })
        check(after == before || journal.replace(before, after))
    }
}

internal interface TaskNoticePlatform {
    fun permitted(locale: HomeLocale): Boolean
    fun post(reservation: NoticeReservation, locale: HomeLocale): Boolean
    /** Reconcile only this feature's OS notifications, never another app/channel. */
    fun cancelExcept(tokens: Set<String>)
    fun dismiss(token: String)
}
internal data class NoticeAccess(val permitted: Boolean = false, val journalReady: Boolean = true)

/** Runs with the existing verified-session lifecycle; never schedules or reads a task itself. */
internal class TaskNoticeCoordinator(private val book: NoticeBook, private val platform: TaskNoticePlatform) {
    private fun allowed(locale: HomeLocale) = runCatching { platform.permitted(locale) }.getOrDefault(false)
    fun activate(binding: NoticeBinding?, locale: HomeLocale): NoticeAccess {
        val allowed = allowed(locale)
        return try {
            val disk = book.activate(binding, allowed)
            platform.cancelExcept(disk.tokens)
            NoticeAccess(allowed, true)
        } catch (_: Exception) {
            runCatching { platform.cancelExcept(emptySet()) }
            NoticeAccess(allowed, false)
        }
    }
    fun observe(binding: NoticeBinding, observations: List<TaskObservation>, locale: HomeLocale): NoticeAccess {
        val access = NoticeAccess(allowed(locale))
        return try {
            val accepted = book.accept(binding, observations, access.permitted) ?: return access.copy(journalReady = false)
            platform.cancelExcept(accepted.disk.tokens)
            for (reservation in accepted.reservations) {
                if (book.resolve(binding, reservation.token) != reservation.observation) continue
                if (!runCatching { platform.post(reservation, locale) }.getOrDefault(false)) {
                    book.suppress(binding, reservation.token)
                    runCatching { platform.dismiss(reservation.token) }
                }
            }
            access.copy(journalReady = accepted.ready)
        } catch (_: Exception) {
            runCatching { platform.cancelExcept(emptySet()) }
            access.copy(journalReady = false)
        }
    }
    fun resolve(binding: NoticeBinding, token: String): TaskObservation? = runCatching { book.resolve(binding, token) }.getOrNull()
    fun dismiss(token: String) { runCatching { platform.dismiss(token) } }
}

internal enum class ResultViewPhase { READING, CHAT, FILE, STATUS, UNAVAILABLE }
internal data class SavedResultView(val target: TaskObservation, val phase: ResultViewPhase = ResultViewPhase.READING,
                                    val chat: ChatRun? = null, val status: NativeTaskPhase? = null)
