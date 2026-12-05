package com.luch.mobile

import kotlinx.serialization.json.*
import java.io.File

/** A server summary is not a result receipt. DONE with outcomeUnknown is never a proven result. */
internal enum class NativeTaskPhase { WAITING, DISPATCHED, COMPLETED, CANCELLED, UNAVAILABLE, UNKNOWN, FINISHED }
internal enum class TaskFreshness { CURRENT, RECEIPT, NOT_VISIBLE, UNAVAILABLE, CONFLICT }
internal enum class TaskReadback { NONE, WAITING, DISPATCHED, TERMINAL }
internal enum class TaskReadState { NOT_READ, CURRENT, UNAVAILABLE }

internal fun CoreJob.taskPhase(): NativeTaskPhase = when {
    outcomeUnknown -> NativeTaskPhase.UNKNOWN
    state == "DONE" && error == "CANCELLED_BY_USER" -> NativeTaskPhase.CANCELLED
    !error.isNullOrEmpty() -> NativeTaskPhase.UNAVAILABLE
    state == "DONE" -> NativeTaskPhase.COMPLETED
    state == "CLAIMED" -> NativeTaskPhase.DISPATCHED
    state == "PENDING" -> NativeTaskPhase.WAITING
    else -> NativeTaskPhase.UNKNOWN
}

internal data class CancelMark(val intentId: String, val receipt: CancelReceipt? = null, val readback: TaskReadback = TaskReadback.NONE) {
    init { require(REQUEST_ID.matches(intentId)) }
}

/** Only opaque native ID, coarse observed state and bounded cancellation evidence. No task text or result bytes. */
internal data class TaskMemo(val id: String, val phase: NativeTaskPhase, val terminal: Boolean, val cancel: CancelMark? = null) {
    init {
        require(NATIVE_JOB_ID.matches(id) && id == id.lowercase())
        require(terminal || phase !in setOf(NativeTaskPhase.COMPLETED, NativeTaskPhase.CANCELLED, NativeTaskPhase.FINISHED))
        require(cancel?.receipt == null || cancel.receipt.jobId == id)
    }
}

internal data class TaskEntry(val id: String, val row: CoreJob?, val phase: NativeTaskPhase, val freshness: TaskFreshness,
                              val memo: TaskMemo?, val cancelling: Boolean = false) {
    val mayCancel get() = freshness == TaskFreshness.CURRENT && phase == NativeTaskPhase.WAITING &&
        row?.mayCancelWaiting == true && memo != null && !memo.terminal && !cancelling &&
        (memo.cancel == null || memo.cancel.readback == TaskReadback.WAITING)
    val mayReadFile get() = freshness == TaskFreshness.CURRENT && phase == NativeTaskPhase.COMPLETED && row?.mayReadFile == true
}

internal data class NativeTasksState(val entries: List<TaskEntry> = emptyList(), val readState: TaskReadState = TaskReadState.NOT_READ,
                                     val partial: Boolean = false, val canCancel: Boolean = false, val journalReady: Boolean = true,
                                     val failures: Int = 0) {
    fun mayCancel(entry: TaskEntry) = canCancel && journalReady && entry.mayCancel
    val activelyTracking get() = entries.any {
        it.cancelling || it.freshness == TaskFreshness.CONFLICT ||
            it.phase in setOf(NativeTaskPhase.WAITING, NativeTaskPhase.DISPATCHED, NativeTaskPhase.UNKNOWN, NativeTaskPhase.FINISHED)
    }
    // Foreground-only single-flight snapshot reads. Slow idle refresh discovers work started on another device.
    val pollDelayMillis get() = if (failures > 0) (5_000L shl failures.coerceAtMost(3)).coerceAtMost(30_000L)
        else if (activelyTracking) 5_000L else 15_000L
}

private const val TASK_LIMIT = 256
private const val TASK_BYTES = 192 * 1024
private fun validTaskScope(scope: String) { require(RECEIPT.matches(scope)) }
private fun checkedMemos(values: List<TaskMemo>): List<TaskMemo> = values.also {
    require(it.size <= TASK_LIMIT && it.map(TaskMemo::id).distinct().size == it.size)
}

internal interface NativeTaskJournal {
    fun read(scope: String): List<TaskMemo>
    /** Atomic compare-and-write against the complete previous scope record. */
    fun replace(scope: String, expected: List<TaskMemo>, next: List<TaskMemo>): Boolean
}

internal class MemoryTaskJournal : NativeTaskJournal {
    private val values = mutableMapOf<String, List<TaskMemo>>()
    @Synchronized override fun read(scope: String): List<TaskMemo> { validTaskScope(scope); return values[scope].orEmpty().toList() }
    @Synchronized override fun replace(scope: String, expected: List<TaskMemo>, next: List<TaskMemo>): Boolean {
        if (read(scope) != expected) return false
        values[scope] = checkedMemos(next).toList(); return true
    }
}

/** App-private, non-backed-up opaque recovery journal; no local shadow history/backend. */
internal class FileTaskJournal(private val directory: File) : NativeTaskJournal {
    private fun path(scope: String): File { validTaskScope(scope); return File(directory, "$scope.json") }
    override fun read(scope: String): List<TaskMemo> = synchronized(lock) {
        val file = path(scope)
        if (!file.exists()) return@synchronized emptyList()
        require(file.isFile && file.length() in 1..TASK_BYTES.toLong())
        val json = Json.parseToJsonElement(file.readText()).jsonObject
        require(json.keys == setOf("version", "memos") && json["version"] == JsonPrimitive(1))
        checkedMemos(json.getValue("memos").jsonArray.map { it.jsonObject.memo() })
    }
    override fun replace(scope: String, expected: List<TaskMemo>, next: List<TaskMemo>): Boolean = synchronized(lock) {
        if (read(scope) != expected) return@synchronized false
        val checked = checkedMemos(next)
        if (checked == expected) return@synchronized true
        val data = buildJsonObject { put("version", 1); put("memos", buildJsonArray { checked.forEach { add(it.json()) } }) }.toString()
        require(data.encodeToByteArray().size <= TASK_BYTES)
        check(directory.isDirectory || directory.mkdirs())
        writeMediaAtomic(path(scope), data)
        // Verify the exact durable commit, not a successful write() alone.
        read(scope) == checked
    }
    companion object { private val lock = Any() }
}

private fun TaskMemo.json() = buildJsonObject {
    put("id", id); put("phase", phase.name); put("terminal", terminal)
    put("cancel", cancel?.let { mark -> buildJsonObject {
        put("intentId", mark.intentId); put("readback", mark.readback.name)
        put("receipt", mark.receipt?.let { r -> buildJsonObject {
            put("kind", r.kind.name); put("error", r.error?.let(::JsonPrimitive) ?: JsonNull)
            put("outcomeUnknown", r.outcomeUnknown?.let(::JsonPrimitive) ?: JsonNull)
            put("retryAllowed", r.retryAllowed?.let(::JsonPrimitive) ?: JsonNull)
        } } ?: JsonNull)
    } } ?: JsonNull)
}
private fun JsonObject.text(name: String): String = getValue(name).jsonPrimitive.also { require(it.isString) }.content
private fun JsonObject.boolean(name: String): Boolean = getValue(name).jsonPrimitive.also { require(!it.isString) }.boolean
private fun JsonObject.nullableText(name: String) = if (getValue(name) == JsonNull) null else text(name)
private fun JsonObject.nullableBoolean(name: String) = if (getValue(name) == JsonNull) null else boolean(name)
private fun JsonObject.memo(): TaskMemo {
    require(keys == setOf("id", "phase", "terminal", "cancel"))
    val id = text("id")
    val cancel = getValue("cancel").takeUnless { it == JsonNull }?.jsonObject?.let { mark ->
        require(mark.keys == setOf("intentId", "readback", "receipt"))
        val receipt = mark.getValue("receipt").takeUnless { it == JsonNull }?.jsonObject?.let { r ->
            require(r.keys == setOf("kind", "error", "outcomeUnknown", "retryAllowed"))
            val error = r.nullableText("error")
            require(error == null || error in setOf("", "CANCELLED_BY_USER", "DEVICE_REVOKED", "TIMEOUT_BEFORE_CLAIM", "RESOURCE_GRANT_REVOKED_BEFORE_CLAIM", "JOB_FAILED"))
            CancelReceipt(id, CancelKind.valueOf(r.text("kind")), error, r.nullableBoolean("outcomeUnknown"), r.nullableBoolean("retryAllowed"))
        }
        CancelMark(mark.text("intentId"), receipt, TaskReadback.valueOf(mark.text("readback")))
    }
    return TaskMemo(id, NativeTaskPhase.valueOf(text("phase")), boolean("terminal"), cancel)
}

/** One UI dispatcher, epoch-fenced by Workspace. Journal CAS also prevents two recreated clients consuming the same intent. */
internal class TaskRecovery(private val journal: NativeTaskJournal) {
    fun readBefore(scope: String): List<TaskMemo>? = runCatching { journal.read(scope) }.getOrNull()

    fun unavailable(scope: String, previous: NativeTasksState): NativeTasksState {
        val loaded = readBefore(scope)
        val saved = loaded.orEmpty().associateBy { it.id }
        val prior = previous.entries.associateBy { it.id }
        val entries = (saved.keys + prior.keys).map { id ->
            val memo = saved[id] ?: prior[id]?.memo
            TaskEntry(id, prior[id]?.row, if (memo?.terminal == true) memo.phase else NativeTaskPhase.UNKNOWN,
                TaskFreshness.UNAVAILABLE, memo)
        }
        return NativeTasksState(entries, TaskReadState.UNAVAILABLE, partial = true, journalReady = loaded != null,
            failures = (previous.failures + 1).coerceAtMost(3))
    }

    private fun terminalConflict(old: TaskMemo, row: CoreJob, phase: NativeTaskPhase): Boolean = old.terminal &&
        (row.state != "DONE" || old.phase !in setOf(NativeTaskPhase.UNKNOWN, NativeTaskPhase.FINISHED) && old.phase != phase)

    fun accept(scope: String, before: List<TaskMemo>?, page: JobsPage): NativeTasksState {
        val loaded = readBefore(scope)
        val old = loaded.orEmpty().associateBy { it.id }
        val started = before.orEmpty().associateBy { it.id }
        val next = LinkedHashMap(old)
        val seen = page.jobs.map { it.id }.toSet()
        var ready = loaded != null && before != null
        val entries = page.jobs.map { row ->
            val phase = row.taskPhase()
            val previous = old[row.id]
            if (previous != null && terminalConflict(previous, row, phase))
                return@map TaskEntry(row.id, row, NativeTaskPhase.UNKNOWN, TaskFreshness.CONFLICT, previous)
            var memo = previous
            if (row.state != "DONE" || row.outcomeUnknown || previous != null) {
                if (previous == null && next.size >= TASK_LIMIT) {
                    // Bound local metadata: never evict a running or uncertain identity to admit another.
                    val evict = next.values.firstOrNull { it.terminal && it.phase !in setOf(NativeTaskPhase.UNKNOWN, NativeTaskPhase.FINISHED) && it.id !in seen }
                    if (evict != null) next.remove(evict.id) else ready = false
                }
                if (previous != null || next.size < TASK_LIMIT) {
                    val attempt = previous?.cancel
                    val readback = when {
                        row.mayCancelWaiting -> TaskReadback.WAITING
                        row.state == "CLAIMED" -> TaskReadback.DISPATCHED
                        row.state == "DONE" -> TaskReadback.TERMINAL
                        else -> TaskReadback.NONE
                    }
                    // Only a list begun after this exact local attempt can permit an explicit retry.
                    val reconciled = attempt?.let {
                        if (before != null && started[row.id]?.cancel == it) it.copy(readback = readback)
                        else it.copy(readback = TaskReadback.NONE)
                    }
                    memo = TaskMemo(row.id, phase, row.state == "DONE", reconciled)
                    next[row.id] = memo
                }
            }
            TaskEntry(row.id, row, phase, TaskFreshness.CURRENT, memo)
        }.toMutableList()
        next.values.filter { it.id !in seen }.forEach { memo ->
            // Even a non-partial recent list is bounded, so absence does not prove a task is gone or cancelled.
            entries += TaskEntry(memo.id, null, if (memo.terminal) memo.phase else NativeTaskPhase.UNKNOWN, TaskFreshness.NOT_VISIBLE, memo)
        }
        if (loaded == null || !runCatching { journal.replace(scope, loaded, next.values.toList()) }.getOrDefault(false)) ready = false
        return NativeTasksState(entries, TaskReadState.CURRENT, page.partial, page.canCancel, ready)
    }

    /** Persist the cancellation intent before any request; a failed/duplicate CAS means no POST. */
    fun begin(scope: String, entry: TaskEntry): TaskMemo? = runCatching {
        if (!entry.mayCancel) return null
        val old = journal.read(scope)
        val previous = old.singleOrNull { it.id == entry.id } ?: return null
        if (previous != entry.memo || previous.terminal) return null
        val next = previous.copy(cancel = CancelMark(requestId()))
        if (journal.replace(scope, old, old.map { if (it.id == next.id) next else it })) next else null
    }.getOrNull()

    fun sending(state: NativeTasksState, started: TaskMemo) = state.copy(entries = state.entries.map {
        if (it.id == started.id) it.copy(memo = started, cancelling = true) else it
    })

    fun received(scope: String, state: NativeTasksState, started: TaskMemo, raw: CancelReceipt): NativeTasksState {
        val receipt = raw.takeIf { it.jobId == started.id && (it.kind != CancelKind.CANCELLED ||
            (it.outcomeUnknown != true && (it.error.isNullOrEmpty() || it.error == "CANCELLED_BY_USER"))) }
            ?: CancelReceipt(started.id, CancelKind.UNCONFIRMED)
        val evidence = when (receipt.kind) {
            CancelKind.CANCELLED -> NativeTaskPhase.CANCELLED to true
            CancelKind.ALREADY_DONE -> (if (receipt.error == "CANCELLED_BY_USER" && receipt.outcomeUnknown != true) NativeTaskPhase.CANCELLED
                else if (receipt.outcomeUnknown == true) NativeTaskPhase.UNKNOWN else NativeTaskPhase.FINISHED) to true
            CancelKind.CLAIMED -> (if (receipt.outcomeUnknown == true) NativeTaskPhase.UNKNOWN else NativeTaskPhase.DISPATCHED) to false
            else -> NativeTaskPhase.UNKNOWN to false
        }
        val proposed = started.copy(phase = evidence.first, terminal = evidence.second,
            cancel = started.cancel!!.copy(receipt = receipt, readback = TaskReadback.NONE))
        val committed = runCatching {
            val current = journal.read(scope)
            val existing = current.singleOrNull { it.id == started.id } ?: return@runCatching null
            if (existing.cancel?.intentId != started.cancel.intentId || existing.cancel.receipt != null) return@runCatching null
            // If another current read already saw a terminal status, never replace it with a weaker/late receipt.
            val next = if (existing.terminal && !(existing.phase in setOf(NativeTaskPhase.UNKNOWN, NativeTaskPhase.FINISHED) && proposed.terminal))
                existing.copy(cancel = proposed.cancel) else proposed
            if (journal.replace(scope, current, current.map { if (it.id == started.id) next else it })) next else null
        }.getOrNull()
        val effective = committed ?: proposed
        val conflict = effective.terminal && proposed.terminal &&
            effective.phase !in setOf(NativeTaskPhase.UNKNOWN, NativeTaskPhase.FINISHED) &&
            proposed.phase !in setOf(NativeTaskPhase.UNKNOWN, NativeTaskPhase.FINISHED) && effective.phase != proposed.phase
        val freshness = if (conflict) TaskFreshness.CONFLICT else when (receipt.kind) {
            CancelKind.NOT_FOUND -> TaskFreshness.NOT_VISIBLE
            CancelKind.UNAVAILABLE, CancelKind.UNCONFIRMED -> TaskFreshness.UNAVAILABLE
            else -> TaskFreshness.RECEIPT
        }
        return state.copy(journalReady = state.journalReady && committed != null, entries = state.entries.map {
            if (it.id == started.id) it.copy(row = if (receipt.kind == CancelKind.NOT_FOUND) null else it.row,
                phase = if (conflict) NativeTaskPhase.UNKNOWN else effective.phase, freshness = freshness, memo = effective, cancelling = false) else it
        })
    }
}
