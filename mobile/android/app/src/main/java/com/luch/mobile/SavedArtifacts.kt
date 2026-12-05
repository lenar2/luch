package com.luch.mobile

import kotlinx.serialization.json.*
import java.io.File

/** The current Home route verifies the Core byte receipt server-side; this is a LOCAL equality stamp,
 * not a new server attestation or a filename/MIME claim. No result bytes or filenames on disk. */
internal data class ArtifactStamp(val bytes: Int, val sha: String, val nameSha: String) {
    init { require(bytes in 0..ARTIFACT_MAX && RECEIPT.matches(sha) && RECEIPT.matches(nameSha)) }
    companion object {
        fun of(file: Artifact) = ArtifactStamp(file.size, file.localSha256, sha256(file.filename.encodeToByteArray()))
    }
}
internal data class ArtifactMemo(val jobId: String, val stamp: ArtifactStamp? = null) {
    init { require(NATIVE_JOB_ID.matches(jobId) && jobId == jobId.lowercase()) }
    fun matches(file: Artifact) = file.jobId == jobId && (stamp == null || stamp == ArtifactStamp.of(file))
}
internal data class ArtifactResume(val binding: NoticeBinding, val memo: ArtifactMemo)

/** Exactly one last explicitly selected file identity. It is not a cache of result content. */
internal interface ArtifactJournal {
    fun read(): ArtifactResume?
    fun replace(expected: ArtifactResume?, next: ArtifactResume?): Boolean
}
internal class MemoryArtifactJournal : ArtifactJournal {
    private var value: ArtifactResume? = null
    @Synchronized override fun read() = value
    @Synchronized override fun replace(expected: ArtifactResume?, next: ArtifactResume?): Boolean {
        if (value != expected) return false
        value = next; return true
    }
}
internal class FileArtifactJournal(private val path: File) : ArtifactJournal {
    override fun read(): ArtifactResume? = synchronized(lock) {
        if (!path.exists()) return@synchronized null
        require(path.isFile && path.length() in 1..2048)
        val obj = Json.parseToJsonElement(path.readText()).jsonObject
        require(obj.keys == setOf("version", "scope", "session", "id", "stamp") && obj["version"] == JsonPrimitive(1))
        fun JsonObject.string(key: String) = getValue(key).jsonPrimitive.also { require(it.isString) }.content
        val binding = NoticeBinding(obj.string("scope"), obj.string("session"))
        val stamp = obj.getValue("stamp").takeUnless { it == JsonNull }?.jsonObject?.let {
            require(it.keys == setOf("bytes", "sha", "nameSha") && !it.getValue("bytes").jsonPrimitive.isString)
            ArtifactStamp(it.getValue("bytes").jsonPrimitive.int, it.string("sha"), it.string("nameSha"))
        }
        ArtifactResume(binding, ArtifactMemo(obj.string("id"), stamp))
    }
    override fun replace(expected: ArtifactResume?, next: ArtifactResume?): Boolean = synchronized(lock) {
        if (read() != expected) return@synchronized false
        if (expected == next) return@synchronized true
        if (next == null) return@synchronized !path.exists() || path.delete()
        val json = buildJsonObject {
            put("version", 1); put("scope", next.binding.scope); put("session", next.binding.session)
            put("id", next.memo.jobId)
            put("stamp", next.memo.stamp?.let { buildJsonObject {
                put("bytes", it.bytes); put("sha", it.sha); put("nameSha", it.nameSha)
            } } ?: JsonNull)
        }.toString()
        check(path.parentFile!!.isDirectory || path.parentFile!!.mkdirs())
        writeMediaAtomic(path, json)
        read() == next
    }
    companion object { private val lock = Any() }
}

internal data class ArtifactTicket(val epoch: Long, val scope: String, val binding: NoticeBinding?,
                                   val artifact: Artifact) {
    val stamp = ArtifactStamp.of(artifact)
    /** Safe to call from a bounded IO copy: only the thread-safe published snapshot is inspected. */
    fun matches(state: WorkspaceState) = state.epoch == epoch && state.account?.journalScope == scope &&
        state.account.coreReady && state.account.capabilities.artifactRead && state.artifact === artifact
}

internal enum class ArtifactFormat(val mime: String, val suffix: String) {
    PNG("image/png", "png"),
    PDF("application/pdf", "pdf"),
    TEXT("text/plain", "txt"),
    DOCX("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
    XLSX("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
    PPTX("application/vnd.openxmlformats-officedocument.presentationml.presentation", "pptx"),
    UNKNOWN("application/octet-stream", "bin"),
}
