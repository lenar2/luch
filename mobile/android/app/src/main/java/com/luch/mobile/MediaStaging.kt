package com.luch.mobile

import kotlinx.serialization.json.*
import java.io.Closeable
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest

/** Stable opaque scope from an already verified account/binding, never a Home display name. */
internal data class MediaScope(val key: String) {
    init { require(RECEIPT.matches(key)) }
    companion object {
        // M2 executable is offline. The future real auth adapter must supply a verified binding.
        fun fixture(account: String): MediaScope {
            require(account in setOf("fixture-a", "fixture-b"))
            return MediaScope(sha256("luch-mobile-fixture-v2:$account".encodeToByteArray()))
        }
    }
}

/** Observed A31/A32 bounds, used for the local fixture only; not a new product/API limit. */
internal data class MediaLimits(val files: Int = 6, val bytes: Long = 20L * 1024 * 1024) {
    init { require(files in 1..6 && bytes in 1..20L * 1024 * 1024) }
}

internal enum class MediaOrigin { PHOTO_PICKER, DOCUMENT_PICKER, SHARE, CAMERA_PHOTO, CAMERA_VIDEO }
internal enum class StagePhase { COPYING, READY, INTERRUPTED, CANCELLED, PERMISSION_DENIED, UNAVAILABLE, SIZE_LIMIT, SIZE_MISMATCH, CORRUPT }
internal enum class StageReject { TOO_MANY, BUSY, STORE_UNAVAILABLE }

internal fun mediaName(raw: String): String = raw
    .filter { !it.isISOControl() && it !in "/\\\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069" }
    .trim().take(180).ifBlank { "Selected file" }
internal fun mediaMime(raw: String?): String =
    raw?.takeIf { Regex("[A-Za-z0-9][A-Za-z0-9.+_-]{0,126}/[A-Za-z0-9][A-Za-z0-9.+_-]{0,126}").matches(it) }
        ?.lowercase() ?: "application/octet-stream"

internal data class MediaMetadata(
    val name: String, val mime: String, val expectedBytes: Long?, val origin: MediaOrigin,
) {
    init {
        require(name == mediaName(name) && mime == mediaMime(mime))
        require(expectedBytes == null || expectedBytes >= 0)
    }
}

/** The URI (if any) lives only inside this selection's opener, not in the durable journal. */
internal data class SelectedMedia(val meta: MediaMetadata, val open: (CopyControl) -> InputStream)

internal data class MediaByteRef(val scopeKey: String, val id: String, val bytes: Long, val sha256: String) {
    init {
        require(RECEIPT.matches(scopeKey) && REQUEST_ID.matches(id) && bytes >= 0 && RECEIPT.matches(sha256))
    }
}
internal data class StagedMedia(
    val id: String, val scopeKey: String, val meta: MediaMetadata, val phase: StagePhase,
    val createdMillis: Long, val ordinal: Long, val bytes: Long? = null, val sha256: String? = null,
) {
    val ref: MediaByteRef? get() =
        if (phase == StagePhase.READY && bytes != null && sha256 != null) MediaByteRef(scopeKey, id, bytes, sha256) else null
}
internal data class CopyProgress(val id: String, val read: Long, val expected: Long?, val bound: Long)
internal sealed interface StageResult {
    data class Saved(val item: StagedMedia) : StageResult
    data class Rejected(val reason: StageReject) : StageResult
}

internal class CopyStopped : IOException("Selection copy cancelled")
private class StageLimit : IOException()
private class StageMismatch : IOException()

/** Cancel the provider open/read as well as preventing final commit. Close callbacks run off UI. */
internal class CopyControl {
    private val lock = Any()
    @Volatile private var stopped = false
    private var committing = false
    private val hooks = linkedSetOf<() -> Unit>()
    val cancelled get() = stopped
    fun check() { if (stopped) throw CopyStopped() }
    fun onCancel(action: () -> Unit): Closeable {
        val now = synchronized(lock) { if (stopped) true else { hooks.add(action); false } }
        if (now) runCatching { action() }
        return Closeable { synchronized(lock) { hooks.remove(action) } }
    }
    /** Synchronously fence completion; caller may run returned close callbacks on an IO dispatcher. */
    fun requestCancel(): () -> Unit {
        val callbacks = synchronized(lock) {
            if (committing) return {}
            stopped = true
            hooks.toList().also { hooks.clear() }
        }
        return { callbacks.forEach { runCatching { it() } } }
    }
    fun cancel() = requestCancel().invoke()
    fun beginCommit() = synchronized(lock) {
        check()
        committing = true
    }
}

internal fun writeMediaAtomic(file: File, data: String) {
    val temp = File(file.parentFile, "${file.name}.tmp")
    FileOutputStream(temp).use { it.write(data.encodeToByteArray()); it.fd.sync() }
    try {
        Files.move(temp.toPath(), file.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
    } catch (_: AtomicMoveNotSupportedException) {
        Files.move(temp.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING)
    }
}

internal fun mediaJson(file: File): JsonObject {
    // Both journals contain small metadata only. Refuse unbounded/corrupt local metadata.
    require(file.length() in 1..128L * 1024)
    return Json.parseToJsonElement(file.readText()).jsonObject
}
internal fun JsonObject.mString(key: String) = getValue(key).jsonPrimitive.content
internal fun JsonObject.mLong(key: String) = getValue(key).jsonPrimitive.long
internal fun JsonObject.mNullableLong(key: String) = get(key)?.takeUnless { it is JsonNull }?.jsonPrimitive?.long
internal fun JsonObject.mNullableString(key: String) = get(key)?.takeUnless { it is JsonNull }?.jsonPrimitive?.content
private fun digestHex(digest: MessageDigest) = digest.digest().joinToString("") { "%02x".format(it.toInt() and 0xff) }

/**
 * App-private, per-binding selected snapshot store. One in-progress copy per scope.
 * Atomic record before opening source; .part -> byte-exact payload -> READY record.
 * A process interruption cannot promote partial bytes to a valid reference.
 */
internal class MediaStageStore(
    root: File, val limits: MediaLimits = MediaLimits(),
    private val newId: () -> String = ::requestId,
) {
    private val base = root.canonicalFile
    companion object {
        // Multiple Activity/ViewModel instances in the same process share copy ownership.
        private val lock = Any()
        private val active = mutableMapOf<String, CopyControl>()
        private val discard = mutableSetOf<String>()
    }
    private fun scopeDir(scope: MediaScope) = File(base, "${scope.key}/staged")
    private fun purgeMarker(scope: MediaScope) = File(base, "${scope.key}/purge.pending")
    internal fun transferDir(scope: MediaScope) = File(base, "${scope.key}/transfers")
    private fun dir(scope: MediaScope, id: String): File {
        require(REQUEST_ID.matches(id))
        return File(scopeDir(scope), id)
    }
    private fun key(scope: MediaScope, id: String) = dir(scope, id).absolutePath
    private fun payload(folder: File) = File(folder, "payload.bin")
    private fun part(folder: File) = File(folder, "payload.part")
    private fun record(folder: File) = File(folder, "record.json")

    private fun persist(folder: File, item: StagedMedia) = writeMediaAtomic(record(folder), buildJsonObject {
        put("id", item.id); put("scope", item.scopeKey); put("name", item.meta.name); put("mime", item.meta.mime)
        put("origin", item.meta.origin.name); put("expected", item.meta.expectedBytes?.let(::JsonPrimitive) ?: JsonNull)
        put("phase", item.phase.name); put("created", item.createdMillis); put("ordinal", item.ordinal)
        put("bytes", item.bytes?.let(::JsonPrimitive) ?: JsonNull); put("sha256", item.sha256?.let(::JsonPrimitive) ?: JsonNull)
    }.toString())

    private fun parse(scope: MediaScope, folder: File): StagedMedia {
        val j = mediaJson(record(folder))
        val id = j.mString("id")
        require(id == folder.name && REQUEST_ID.matches(id) && j.mString("scope") == scope.key)
        val item = StagedMedia(id, scope.key, MediaMetadata(j.mString("name"), j.mString("mime"), j.mNullableLong("expected"),
            MediaOrigin.valueOf(j.mString("origin"))), StagePhase.valueOf(j.mString("phase")), j.mLong("created"), j.mLong("ordinal"),
            j.mNullableLong("bytes"), j.mNullableString("sha256"))
        require(item.ordinal > 0)
        if (item.phase == StagePhase.READY) require(item.ref?.bytes?.let { it <= limits.bytes } == true)
        else require(item.bytes == null && item.sha256 == null)
        return item
    }

    private fun readRows(scope: MediaScope): List<StagedMedia> = scopeDir(scope).listFiles()
        .orEmpty().filter { it.isDirectory && REQUEST_ID.matches(it.name) }.mapNotNull { folder ->
            try { parse(scope, folder) } catch (_: Exception) {
                // This is an app-owned orphan stage, never a transfer journal or user source.
                if (active[key(scope, folder.name)] == null) folder.deleteRecursively()
                null
            }
        }.sortedWith(compareBy<StagedMedia> { it.ordinal }.thenBy { it.id })

    /** Recover the same completed byte snapshots; no original URI is reopened on startup. */
    fun recover(scope: MediaScope): List<StagedMedia> {
        if (purgeMarker(scope).exists()) purge(scope)
        return synchronized(lock) {
            if (purgeMarker(scope).exists()) throw IOException("Selected media removal pending")
            readRows(scope).map { item ->
            val folder = dir(scope, item.id)
            if (item.phase == StagePhase.COPYING && active[key(scope, item.id)] == null) {
                part(folder).delete(); payload(folder).delete()
                item.copy(phase = StagePhase.INTERRUPTED).also { persist(folder, it) }
            } else if (item.phase == StagePhase.READY && !matches(payload(folder), item.ref!!)) {
                part(folder).delete(); payload(folder).delete()
                item.copy(phase = StagePhase.CORRUPT, bytes = null, sha256 = null).also { persist(folder, it) }
            } else {
                if (item.phase != StagePhase.COPYING) part(folder).delete()
                item
            }
            }
        }
    }
    fun rows(scope: MediaScope): List<StagedMedia> = synchronized(lock) {
        if (purgeMarker(scope).exists()) emptyList() else readRows(scope)
    }

    private fun matches(file: File, ref: MediaByteRef): Boolean {
        if (!file.isFile || file.length() != ref.bytes || ref.bytes > limits.bytes) return false
        return try {
            val digest = MessageDigest.getInstance("SHA-256")
            var size = 0L
            FileInputStream(file).use { input ->
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    val n = input.read(buffer)
                    if (n < 0) break
                    if (n == 0 || size + n > ref.bytes) return false
                    digest.update(buffer, 0, n); size += n
                }
            }
            size == ref.bytes && digestHex(digest) == ref.sha256
        } catch (_: Exception) { false }
    }

    fun stage(scope: MediaScope, source: SelectedMedia, control: CopyControl,
              progress: (CopyProgress) -> Unit = {}): StageResult {
        val id = newId()
        val folder = dir(scope, id)
        val activeKey = key(scope, id)
        var bound = 0L
        var initial = StagedMedia(id, scope.key, source.meta, StagePhase.COPYING, System.currentTimeMillis(), 0)
        try {
            synchronized(lock) {
                if (purgeMarker(scope).exists()) return StageResult.Rejected(StageReject.STORE_UNAVAILABLE)
                val rows = readRows(scope)
                if (rows.size >= limits.files) return StageResult.Rejected(StageReject.TOO_MANY)
                if (active.keys.any { it.startsWith(scopeDir(scope).absolutePath + "/") })
                    return StageResult.Rejected(StageReject.BUSY)
                bound = limits.bytes - rows.sumOf { it.ref?.bytes ?: 0L }
                if (bound < 0 || !folder.mkdirs()) return StageResult.Rejected(StageReject.STORE_UNAVAILABLE)
                initial = initial.copy(ordinal = (rows.maxOfOrNull { it.ordinal } ?: 0L) + 1L)
                persist(folder, initial)
                active[activeKey] = control
            }
        } catch (_: Exception) {
            return StageResult.Rejected(StageReject.STORE_UNAVAILABLE)
        }
        var finished = initial
        try {
            control.check()
            if (source.meta.expectedBytes?.let { it > bound } == true) throw StageLimit()
            var length = 0L
            val digest = MessageDigest.getInstance("SHA-256")
            progress(CopyProgress(id, 0, source.meta.expectedBytes, bound))
            source.open(control).use { input ->
                control.onCancel { input.close() }.use {
                    FileOutputStream(part(folder)).use { output ->
                        val buffer = ByteArray(64 * 1024)
                        while (true) {
                            control.check()
                            // Never write beyond the actual remaining budget, also when size is unknown.
                            val n = input.read(buffer, 0, minOf(buffer.size.toLong(), bound - length + 1).toInt())
                            control.check()
                            if (n < 0) break
                            if (n == 0) throw IOException("Provider returned no bytes")
                            if (length + n > bound) throw StageLimit()
                            output.write(buffer, 0, n); digest.update(buffer, 0, n); length += n
                            progress(CopyProgress(id, length, source.meta.expectedBytes, bound))
                        }
                        if (source.meta.expectedBytes?.let { it != length } == true) throw StageMismatch()
                        if (source.meta.origin in setOf(MediaOrigin.CAMERA_PHOTO, MediaOrigin.CAMERA_VIDEO) && length == 0L)
                            throw StageMismatch()
                        output.fd.sync()
                    }
                }
            }
            synchronized(lock) {
                if (purgeMarker(scope).exists()) throw CopyStopped()
                control.beginCommit()
                if (!part(folder).renameTo(payload(folder))) throw IOException("Commit of selected bytes failed")
                finished = initial.copy(phase = StagePhase.READY, bytes = length, sha256 = digestHex(digest))
                persist(folder, finished)
            }
        } catch (x: Exception) {
            val phase = when {
                control.cancelled || x is CopyStopped -> StagePhase.CANCELLED
                x is SecurityException -> StagePhase.PERMISSION_DENIED
                x is StageLimit -> StagePhase.SIZE_LIMIT
                x is StageMismatch -> StagePhase.SIZE_MISMATCH
                else -> StagePhase.UNAVAILABLE
            }
            synchronized(lock) {
                part(folder).delete(); payload(folder).delete()
                finished = initial.copy(phase = phase)
                try { persist(folder, finished) } catch (_: Exception) { return StageResult.Rejected(StageReject.STORE_UNAVAILABLE) }
            }
        } finally {
            synchronized(lock) {
                active.remove(activeKey)
                if (discard.remove(activeKey)) folder.deleteRecursively()
            }
        }
        return StageResult.Saved(finished)
    }

    fun remove(scope: MediaScope, id: String): Boolean {
        val cancel = synchronized(lock) {
            val path = key(scope, id)
            val copier = active[path]
            if (copier != null) {
                discard.add(path)
                copier.requestCancel()
            } else {
                dir(scope, id).deleteRecursively()
                null
            }
        }
        cancel?.invoke()
        return true
    }
    /** A revoke/disconnect records the deletion intent before asynchronous cleanup. */
    fun markPurge(scope: MediaScope) = synchronized(lock) {
        val marker = purgeMarker(scope)
        if (!marker.exists()) {
            check(marker.parentFile!!.mkdirs() || marker.parentFile!!.isDirectory)
            writeMediaAtomic(marker, "remove selected snapshots")
        }
    }
    fun purge(scope: MediaScope) {
        // Purge only this binding's selected snapshots. Transfer uncertainty records are separate.
        markPurge(scope)
        scopeDir(scope).listFiles().orEmpty().filter { REQUEST_ID.matches(it.name) }.forEach { remove(scope, it.name) }
        synchronized(lock) {
            if (scopeDir(scope).listFiles().orEmpty().none { REQUEST_ID.matches(it.name) } &&
                active.keys.none { it.startsWith(scopeDir(scope).absolutePath + "/") }) purgeMarker(scope).delete()
        }
    }

    fun verified(scope: MediaScope, id: String): MediaByteRef = synchronized(lock) {
        if (purgeMarker(scope).exists()) throw IOException("Selected media removal pending")
        val folder = dir(scope, id)
        val row = parse(scope, folder)
        val ref = row.ref ?: throw IOException("Selected snapshot not ready")
        if (!matches(payload(folder), ref)) throw IOException("Selected snapshot no longer matches")
        ref
    }
    fun open(scope: MediaScope, ref: MediaByteRef): InputStream = synchronized(lock) {
        require(ref.scopeKey == scope.key)
        if (verified(scope, ref.id) != ref) throw IOException("Selected snapshot reference changed")
        FileInputStream(payload(dir(scope, ref.id)))
    }
}
