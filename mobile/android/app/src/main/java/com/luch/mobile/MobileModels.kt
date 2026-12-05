package com.luch.mobile

import java.security.MessageDigest
import java.util.UUID

internal val REQUEST_ID = Regex("[a-f0-9]{32}")
internal val NATIVE_JOB_ID = Regex("[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-4[a-fA-F0-9]{3}-[89aAbB][a-fA-F0-9]{3}-[a-fA-F0-9]{12}")
internal val CHAT_JOB_ID = Regex("[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}")
internal val RECEIPT = Regex("[a-f0-9]{64}")
internal val THREAD = Regex("[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
internal fun requestId() = UUID.randomUUID().toString().replace("-", "")
internal fun sha256(bytes: ByteArray) = MessageDigest.getInstance("SHA-256")
    .digest(bytes).joinToString("") { "%02x".format(it.toInt() and 0xff) }

data class Device(val id: String, val label: String)
data class Conversation(val deviceId: String, val provider: String, val thread: String) {
    init {
        require(deviceId.isNotBlank())
        require(provider in setOf("chatgpt", "claude") && THREAD.matches(thread))
    }
}

enum class ChatPhase { ADMITTING, PENDING, DONE, UNKNOWN }

/** Home request ID and Core carrier UUID are intentionally distinct. */
data class ChatRun(
    val id: String,
    val conversation: Conversation,
    val message: String,
    val phase: ChatPhase,
    val createdSeconds: Long,
    val carrierId: String?,
    val reply: String?,
    val receipt: String?,
) {
    val canReadResult get() = carrierId != null && phase in setOf(ChatPhase.PENDING, ChatPhase.UNKNOWN)
    val isProven get() = phase == ChatPhase.DONE && !reply.isNullOrBlank() &&
        receipt != null && RECEIPT.matches(receipt)
}

data class OutboundMessage(val id: String, val conversation: Conversation, val message: String)
data class CoreJob(
    val id: String, val tool: String, val deviceId: String, val state: String,
    val error: String?, val outcomeUnknown: Boolean,
    val retryAllowed: Boolean? = null,
    val createdAt: Long? = null, val claimedAt: Long? = null, val leaseUntil: Long? = null,
    val attempts: Long? = null, val completedAt: Long? = null,
) {
    // The row is an alias, not a byte receipt. Only the authenticated artifact GET verifies bytes.
    val mayReadFile get() = tool == "files_read" && state == "DONE" &&
        error.isNullOrEmpty() && !outcomeUnknown
    val mayCancelWaiting get() = state == "PENDING" && error.isNullOrEmpty() && !outcomeUnknown
}
data class JobSource(val available: Boolean, val partial: Boolean)
data class JobsPage(val jobs: List<CoreJob>, val partial: Boolean, val canCancel: Boolean = false,
                    val sources: Map<String, JobSource> = emptyMap())

/** Existing Home's bounded job_cancel response, never an action-replay or an artifact receipt. */
internal enum class CancelKind { CANCELLED, ALREADY_DONE, CLAIMED, NOT_FOUND, UNAVAILABLE, UNCONFIRMED }
internal data class CancelReceipt(val jobId: String, val kind: CancelKind, val error: String? = null,
                                  val outcomeUnknown: Boolean? = null, val retryAllowed: Boolean? = null) {
    init { require(NATIVE_JOB_ID.matches(jobId)) }
}

data class Capabilities(
    val chat: Boolean = false,
    val resultRead: Boolean = false,
    val jobList: Boolean = false,
    val artifactRead: Boolean = false,
) {
    // The observed Home API is snapshot based. No fabricated token stream or upload endpoint.
    val streaming = false
    val mediaUpload = false
}

data class AccountView(
    val username: String,
    // A local Home-name hash for the opaque pending-ID journal, NOT an issuer subject or grant.
    val journalScope: String,
    val coreReady: Boolean,
    val differentCoreAccount: Boolean,
    val capabilities: Capabilities,
)

class Artifact internal constructor(
    val jobId: String,
    val filename: String,
    bytes: ByteArray,
) {
    init { require(NATIVE_JOB_ID.matches(jobId) && safeArtifactName(filename) && bytes.size <= ARTIFACT_MAX) }
    private val data = bytes.copyOf()
    val size: Int get() = data.size
    // A local checksum of returned bytes; not a new server attestation.
    val localSha256 = sha256(data)
    fun bytes() = data.copyOf()
}

enum class MediaKind { PHOTO, VIDEO, AUDIO, DOCUMENT }

/** Only selected local content; never serialized in the Home send request. */
data class LocalAttachment(val uri: String, val name: String, val mime: String, val size: Long?) {
    init {
        require(isLocalContentUri(uri))
        require(name.isNotBlank())
    }
    val kind get() = when (mime.substringBefore('/')) {
        "image" -> MediaKind.PHOTO
        "video" -> MediaKind.VIDEO
        "audio" -> MediaKind.AUDIO
        else -> MediaKind.DOCUMENT
    }
}

internal fun isLocalContentUri(value: String): Boolean = try {
    val uri = java.net.URI(value)
    uri.scheme == "content" && !uri.rawAuthority.isNullOrBlank() &&
        uri.rawUserInfo == null && uri.rawFragment == null
} catch (_: Exception) { false }
