package com.luch.mobile

import kotlinx.coroutines.CancellationException
import kotlinx.serialization.json.*
import java.io.File
import java.io.IOException
import java.io.InputStream

/** Normalized client/fixture semantics, NOT an HTTP API or an admitted production endpoint. */
internal data class MediaIntent(val scope: MediaScope, val id: String, val items: List<MediaByteRef>) {
    init {
        require(REQUEST_ID.matches(id))
        require(items.isNotEmpty() && items.size <= 6 && items.all { it.scopeKey == scope.key })
        require(items.map { it.id }.distinct().size == items.size)
        require(items.all { it.bytes <= 20L * 1024 * 1024 } && items.sumOf { it.bytes } <= 20L * 1024 * 1024)
    }
    val totalBytes get() = items.sumOf { it.bytes }
    // Order is user-selected order. File names/URIs are not stored in the transfer journal.
    val manifestSha256 get() = sha256(buildJsonObject {
        put("schema", "luch.mobile.media-manifest-fixture.v1"); put("scope", scope.key); put("id", id)
        put("items", buildJsonArray { items.forEach { add(it.toJson()) } })
    }.toString().encodeToByteArray())
}
private fun MediaByteRef.toJson() = buildJsonObject { put("id", id); put("bytes", bytes); put("sha256", sha256) }
private fun refFromJson(scope: MediaScope, j: JsonObject) = MediaByteRef(scope.key, j.mString("id"), j.mLong("bytes"), j.mString("sha256"))

internal data class MediaRemoteRef(val localId: String, val bytes: Long, val sha256: String, val reference: String)
internal data class MediaReceipt(
    val scopeKey: String, val transferId: String, val manifestSha256: String,
    val files: List<MediaRemoteRef>, val receiptSha256: String,
) {
    fun matches(intent: MediaIntent): Boolean {
        if (scopeKey != intent.scope.key || transferId != intent.id || manifestSha256 != intent.manifestSha256 ||
            !RECEIPT.matches(receiptSha256) || files.size != intent.items.size ||
            files.map { it.localId }.distinct().size != files.size || files.map { it.reference }.distinct().size != files.size)
            return false
        val byId = files.associateBy { it.localId }
        return intent.items.all { local ->
            val remote = byId[local.id]
            remote != null && remote.bytes == local.bytes && remote.sha256 == local.sha256 &&
                Regex("[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}").matches(remote.reference)
        }
    }
}
internal enum class TransferPhase { SUBMITTING, UNKNOWN, COMMITTED }
internal data class TransferRecord(val intent: MediaIntent, val phase: TransferPhase, val receipt: MediaReceipt? = null)
internal sealed interface TransferStatus {
    data class Confirmed(val receipt: MediaReceipt) : TransferStatus
    data object Missing : TransferStatus // Not proof of no effect.
    data object Unavailable : TransferStatus
    data object Denied : TransferStatus
}

/**
 * Port for an already admitted common account-scoped media transport. M2 only uses
 * this in synthetic tests. HomeApi.capabilities.mediaUpload remains false.
 * No production URL, wire adapter, provider or local upload server is invented.
 */
internal interface MediaTransferPort {
    fun admitted(scope: MediaScope): Boolean
    suspend fun submit(intent: MediaIntent, open: (MediaByteRef) -> InputStream, onBytes: (Long) -> Unit): MediaReceipt
    suspend fun status(scope: MediaScope, transferId: String, manifestSha256: String): TransferStatus
}

/** Minimal durable reservation/receipt only; no source URI, filename, credentials or message. */
internal class MediaTransferJournal(private val store: MediaStageStore) {
    companion object { private val lock = Any() }
    private fun file(scope: MediaScope, id: String): File {
        require(REQUEST_ID.matches(id))
        return File(store.transferDir(scope), "$id.json")
    }
    private fun recordJson(r: TransferRecord) = buildJsonObject {
        put("id", r.intent.id); put("scope", r.intent.scope.key); put("manifest", r.intent.manifestSha256)
        put("phase", r.phase.name)
        put("items", buildJsonArray { r.intent.items.forEach { add(it.toJson()) } })
        put("receipt", r.receipt?.let { receipt ->
            buildJsonObject {
                put("scope", receipt.scopeKey); put("id", receipt.transferId); put("manifest", receipt.manifestSha256)
                put("proof", receipt.receiptSha256)
                put("files", buildJsonArray {
                    receipt.files.forEach { f -> add(buildJsonObject {
                        put("id", f.localId); put("bytes", f.bytes); put("sha256", f.sha256); put("reference", f.reference)
                    }) }
                })
            }
        } ?: JsonNull)
    }
    private fun persist(r: TransferRecord) {
        val path = file(r.intent.scope, r.intent.id)
        path.parentFile!!.mkdirs()
        writeMediaAtomic(path, recordJson(r).toString())
    }
    private fun parse(scope: MediaScope, f: File): TransferRecord {
        try {
            val j = mediaJson(f)
            require(j.mString("scope") == scope.key && f.name == "${j.mString("id")}.json")
            val intent = MediaIntent(scope, j.mString("id"), j.getValue("items").jsonArray.map { refFromJson(scope, it.jsonObject) })
            require(j.mString("manifest") == intent.manifestSha256)
            val phase = TransferPhase.valueOf(j.mString("phase"))
            val receipt = (j["receipt"] as? JsonObject)?.let { v ->
                MediaReceipt(v.mString("scope"), v.mString("id"), v.mString("manifest"),
                    v.getValue("files").jsonArray.map { it.jsonObject.let { x ->
                        MediaRemoteRef(x.mString("id"), x.mLong("bytes"), x.mString("sha256"), x.mString("reference"))
                    } }, v.mString("proof"))
            }
            require((phase == TransferPhase.COMMITTED) == (receipt != null) && (receipt == null || receipt.matches(intent)))
            return TransferRecord(intent, phase, receipt)
        } catch (_: Exception) {
            // Never ignore a damaged intent ledger and create a second upload.
            throw IOException("Media transfer journal unavailable")
        }
    }
    private fun rowsUnlocked(scope: MediaScope): List<TransferRecord> {
        val directory = store.transferDir(scope)
        if (!directory.exists()) return emptyList()
        return (directory.listFiles() ?: throw IOException("Media transfer journal unavailable"))
            .filter { it.isFile && it.name.endsWith(".json") }.map { parse(scope, it) }
    }
    fun rows(scope: MediaScope): List<TransferRecord> = synchronized(lock) { rowsUnlocked(scope) }
    fun get(scope: MediaScope, id: String): TransferRecord? = synchronized(lock) {
        val f = file(scope, id)
        if (!f.isFile) null else parse(scope, f)
    }
    sealed interface Reservation {
        data class New(val row: TransferRecord) : Reservation
        data class Existing(val row: TransferRecord) : Reservation
    }
    fun reserve(intent: MediaIntent): Reservation = synchronized(lock) {
        val ids = intent.items.map { it.id }.toSet()
        val previous = rowsUnlocked(intent.scope).firstOrNull {
            it.intent.id == intent.id || it.intent.items.any { item -> item.id in ids }
        }
        if (previous != null) return Reservation.Existing(previous)
        val r = TransferRecord(intent, TransferPhase.SUBMITTING)
        persist(r) // Must be durable before a port may see any bytes.
        Reservation.New(r)
    }
    fun unknown(intent: MediaIntent): TransferRecord = synchronized(lock) {
        val old = get(intent.scope, intent.id) ?: throw IOException("Unreserved transfer")
        require(old.intent == intent)
        if (old.phase == TransferPhase.COMMITTED) return old
        old.copy(phase = TransferPhase.UNKNOWN).also(::persist)
    }
    fun complete(intent: MediaIntent, receipt: MediaReceipt): TransferRecord = synchronized(lock) {
        require(receipt.matches(intent))
        val old = get(intent.scope, intent.id) ?: throw IOException("Unreserved transfer")
        require(old.intent == intent)
        if (old.phase == TransferPhase.COMMITTED) {
            require(old.receipt == receipt)
            return old
        }
        old.copy(phase = TransferPhase.COMMITTED, receipt = receipt).also(::persist)
    }
}

internal enum class TransferOutcome { COMMITTED, UNCERTAIN, EXISTING, UNAVAILABLE, INVALID_SELECTION, JOURNAL_UNAVAILABLE }
internal data class TransferAttempt(val outcome: TransferOutcome, val record: TransferRecord? = null)

/** Explicit admission only. After any uncertain submit, recovery is a status READ, not another upload. */
internal class MediaDelivery(
    private val stage: MediaStageStore, private val journal: MediaTransferJournal, private val port: MediaTransferPort,
    private val newId: () -> String = ::requestId,
) {
    private fun active(scope: MediaScope, current: () -> Boolean) = current() &&
        runCatching { port.admitted(scope) }.getOrDefault(false)
    suspend fun explicitUpload(scope: MediaScope, selected: List<String>, current: () -> Boolean,
                               progress: (Long, Long) -> Unit = { _, _ -> }): TransferAttempt {
        if (!active(scope, current)) return TransferAttempt(TransferOutcome.UNAVAILABLE)
        val intent = try {
            if (selected.isEmpty() || selected.size > stage.limits.files || selected.distinct().size != selected.size)
                return TransferAttempt(TransferOutcome.INVALID_SELECTION)
            MediaIntent(scope, newId(), selected.map { stage.verified(scope, it) }).also {
                require(it.totalBytes <= stage.limits.bytes)
            }
        } catch (_: Exception) { return TransferAttempt(TransferOutcome.INVALID_SELECTION) }
        if (!active(scope, current)) return TransferAttempt(TransferOutcome.UNAVAILABLE)
        val reserved = try { journal.reserve(intent) } catch (_: Exception) {
            return TransferAttempt(TransferOutcome.JOURNAL_UNAVAILABLE)
        }
        if (reserved is MediaTransferJournal.Reservation.Existing) {
            // Return status only under the current scope; never re-admit overlapping selected bytes.
            return if (active(scope, current)) TransferAttempt(TransferOutcome.EXISTING, reserved.row)
                else TransferAttempt(TransferOutcome.UNAVAILABLE)
        }
        var sent = 0L
        try {
            if (!active(scope, current)) throw IOException("Media binding changed")
            val receipt = port.submit(intent, { ref ->
                if (!active(scope, current) || ref !in intent.items) throw IOException("Media binding changed")
                stage.open(scope, ref)
            }) { bytes ->
                if (!active(scope, current) || bytes < sent || bytes > intent.totalBytes)
                    throw IOException("Media transfer interrupted")
                sent = bytes
                progress(bytes, intent.totalBytes)
            }
            if (!active(scope, current) || !receipt.matches(intent)) throw IOException("Media receipt unconfirmed")
            val saved = journal.complete(intent, receipt)
            return if (active(scope, current)) TransferAttempt(TransferOutcome.COMMITTED, saved)
                else TransferAttempt(TransferOutcome.UNAVAILABLE)
        } catch (x: CancellationException) {
            runCatching { journal.unknown(intent) }
            throw x
        } catch (_: Exception) {
            // Even local cancellation or a lost ack may follow actual admission.
            val row = runCatching { journal.unknown(intent) }.getOrNull()
            return TransferAttempt(TransferOutcome.UNCERTAIN, if (active(scope, current)) row else null)
        }
    }

    suspend fun reconcile(scope: MediaScope, transferId: String, current: () -> Boolean): TransferAttempt {
        if (!active(scope, current)) return TransferAttempt(TransferOutcome.UNAVAILABLE)
        val old = try { journal.get(scope, transferId) } catch (_: Exception) {
            return TransferAttempt(TransferOutcome.JOURNAL_UNAVAILABLE)
        } ?: return TransferAttempt(TransferOutcome.INVALID_SELECTION)
        if (old.phase == TransferPhase.COMMITTED) return if (active(scope, current)) TransferAttempt(TransferOutcome.COMMITTED, old)
            else TransferAttempt(TransferOutcome.UNAVAILABLE)
        val status = try { port.status(scope, old.intent.id, old.intent.manifestSha256) }
            catch (x: CancellationException) { throw x }
            catch (_: Exception) { TransferStatus.Unavailable }
        if (!active(scope, current)) return TransferAttempt(TransferOutcome.UNAVAILABLE)
        if (status is TransferStatus.Confirmed && status.receipt.matches(old.intent)) {
            return try { TransferAttempt(TransferOutcome.COMMITTED, journal.complete(old.intent, status.receipt)) }
            catch (_: Exception) { TransferAttempt(TransferOutcome.JOURNAL_UNAVAILABLE) }
        }
        return TransferAttempt(TransferOutcome.UNCERTAIN, runCatching { journal.unknown(old.intent) }.getOrNull())
    }
}
