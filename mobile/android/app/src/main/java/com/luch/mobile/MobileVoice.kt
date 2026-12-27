package com.luch.mobile

import kotlinx.coroutines.flow.MutableStateFlow
import java.util.UUID

internal const val VOICE_DRAFT_MAX = 64 * 1024 // Local editable text, not the Home wire limit.
internal fun HomeLocale.speechLanguage() = if (this == HomeLocale.RU) "ru-RU" else "en-US"

internal enum class DictationPhase {
    IDLE, LISTENING, EDITABLE, CANCELLED, DENIED, UNAVAILABLE, NO_MATCH, FAILED, TOO_LONG, INTERRUPTED
}
internal enum class VoiceDraftStatus { NONE, RESTORED, INTERRUPTED, NOT_SAVED }
internal data class DictationAnchor(
    val epoch: Long, val scope: String, val binding: NoticeBinding?, val revision: Long,
    val conversation: Conversation?, val locale: HomeLocale,
)
internal data class DictationTicket(val id: String, val anchor: DictationAnchor)
internal data class DictationResult(val id: String, val phase: DictationPhase, val text: String? = null)

/** One user-initiated OS invocation. The private Android intermediary adds our own ID,
 * rather than trusting IDs supplied by an installed recognition service. */
internal class DictationGate(private val id: () -> String = ::requestId) {
    var pending: DictationTicket? = null; private set
    val phase = MutableStateFlow(DictationPhase.IDLE)
    fun begin(anchor: DictationAnchor): DictationTicket? {
        if (pending != null) return null
        return DictationTicket(id(), anchor).also { pending = it; phase.value = DictationPhase.LISTENING }
    }
    fun cancel(status: DictationPhase = DictationPhase.CANCELLED): DictationTicket? =
        pending?.also { pending = null; phase.value = status }
    fun reset() { pending = null; phase.value = DictationPhase.IDLE }

    /** A result is spent before applying any text. Partial/other alternatives are not admissions. */
    fun accept(result: DictationResult, current: DictationAnchor?, draft: String): String? {
        val ticket = pending ?: return null
        if (ticket.id != result.id) return null
        if (result.phase in setOf(DictationPhase.IDLE, DictationPhase.LISTENING)) return null
        pending = null
        if (ticket.anchor != current) { phase.value = DictationPhase.INTERRUPTED; return null }
        val text = result.text
        if (result.phase != DictationPhase.EDITABLE) {
            phase.value = when (result.phase) {
                DictationPhase.CANCELLED, DictationPhase.DENIED, DictationPhase.UNAVAILABLE,
                DictationPhase.NO_MATCH, DictationPhase.FAILED, DictationPhase.TOO_LONG,
                DictationPhase.INTERRUPTED -> result.phase
                else -> DictationPhase.FAILED
            }
            return null
        }
        if (text.isNullOrBlank()) { phase.value = DictationPhase.NO_MATCH; return null }
        // Keep the existing typed text; only the one final candidate is appended. Never truncate.
        if (text.encodeToByteArray().size > VOICE_DRAFT_MAX ||
            listOf(draft, text).filter(String::isNotBlank).joinToString("\n").encodeToByteArray().size > VOICE_DRAFT_MAX) {
            phase.value = DictationPhase.TOO_LONG
            return null
        }
        phase.value = DictationPhase.EDITABLE
        return text
    }
}

internal data class VoiceDraftRecord(
    val binding: NoticeBinding, val text: String, val locale: HomeLocale, val interrupted: Boolean,
) {
    init { require(text.encodeToByteArray().size <= VOICE_DRAFT_MAX && (text.isNotBlank() || interrupted)) }
    override fun toString() = "VoiceDraftRecord(binding=$binding, locale=$locale, interrupted=$interrupted)"
}
internal interface VoiceDraftStore {
    fun read(): VoiceDraftRecord?
    fun write(record: VoiceDraftRecord?)
    fun erase(): Boolean
}
internal class MemoryVoiceDraftStore : VoiceDraftStore {
    private var record: VoiceDraftRecord? = null
    override fun read() = record
    override fun write(record: VoiceDraftRecord?) { this.record = record }
    override fun erase(): Boolean { record = null; return true }
}

/** One local unsent editor, not a message history or outbox. The verified session, not a display
 * username, owns it. A spent send must durably remove this draft before calling the existing send. */
internal class VoiceDraft(private val store: VoiceDraftStore) {
    private var binding: NoticeBinding? = null
    private var managed = false
    private var pending = false
    private var locale = HomeLocale.EN
    fun detach() { binding = null; managed = false; pending = false }
    fun restore(verified: NoticeBinding?): Pair<String, VoiceDraftStatus> {
        detach()
        binding = verified ?: return "" to VoiceDraftStatus.NONE
        return try {
            val saved = store.read() ?: return "" to VoiceDraftStatus.NONE
            if (saved.binding != verified) {
                store.write(null)
                return "" to VoiceDraftStatus.NONE
            }
            locale = saved.locale
            managed = saved.text.isNotBlank()
            // A pending system dialog is never recreated/restarted after process death. Even its
            // old result is not admitted. Keep only the pre-existing unsent text, if any.
            if (saved.interrupted) {
                managed = true
                val persisted = changed(saved.text)
                saved.text to if (persisted == VoiceDraftStatus.NOT_SAVED) persisted else VoiceDraftStatus.INTERRUPTED
            } else saved.text to VoiceDraftStatus.RESTORED
        } catch (_: Exception) {
            managed = true // may contain a stale record; clear it before an explicit send
            "" to VoiceDraftStatus.NOT_SAVED
        }
    }
    fun begin(text: String, language: HomeLocale): VoiceDraftStatus {
        locale = language; managed = true; pending = true
        return changed(text)
    }
    fun finish(text: String): VoiceDraftStatus {
        pending = false
        return changed(text)
    }
    fun changed(text: String): VoiceDraftStatus {
        if (!managed) return VoiceDraftStatus.NONE
        val owner = binding
        if (owner == null) return VoiceDraftStatus.NONE // old non-session M1 acceptance surface
        return try {
            // A manual edit can be larger than Home's current 2 KiB request envelope. Never
            // silently restore a previous value if that edit cannot be kept.
            if (text.encodeToByteArray().size > VOICE_DRAFT_MAX) {
                store.write(null)
                return VoiceDraftStatus.NOT_SAVED
            }
            val next = if (text.isNotBlank() || pending) VoiceDraftRecord(owner, text, locale, pending) else null
            store.write(next)
            if (next == null) managed = false
            VoiceDraftStatus.NONE
        } catch (_: Exception) {
            // If replacement failed, don't silently resurrect the earlier edit. Remove the
            // previous envelope/key when possible; without that receipt the UI says NOT_SAVED.
            runCatching { store.erase() }
            VoiceDraftStatus.NOT_SAVED
        }
    }
    fun consume(): Boolean {
        if (!managed) return true
        if (binding != null && !runCatching { store.write(null); true }.getOrDefault(false) &&
            !runCatching { store.erase() }.getOrDefault(false)) return false
        managed = false; pending = false
        return true
    }
    /** Also used on definitive cold-start session loss; never expose text from a different owner. */
    fun purge(scope: String) {
        try {
            if (store.read()?.binding?.scope == scope && !store.erase()) store.write(null)
        } catch (_: Exception) { runCatching { store.erase() } }
    }
}

internal enum class AnswerSurface { HISTORY, DETAIL }
// Shared playback consumes only a verified digest and a language. The two
// source sets retain their own, non-interchangeable result identities.
internal interface SpeechReceipt {
    val replyHash:String
    val locale:HomeLocale
}
internal data class VoiceAnswerTicket(
    val epoch: Long, val scope: String, val binding: NoticeBinding?, val conversation: Conversation?,
    val surface: AnswerSurface, val target: TaskObservation, override val replyHash: String, override val locale: HomeLocale,
):SpeechReceipt
internal enum class PlaybackPhase { IDLE, PREPARING, SPEAKING, FINISHED, STOPPED, UNAVAILABLE, READ_UNAVAILABLE, FAILED }
internal typealias PlaybackState = PlaybackSnapshot<VoiceAnswerTicket>
internal data class PlaybackSnapshot<T:SpeechReceipt>(val ticket:T? = null, val phase: PlaybackPhase = PlaybackPhase.IDLE) {
    val active get() = phase == PlaybackPhase.PREPARING || phase == PlaybackPhase.SPEAKING
}

/** Audio never becomes a Home artifact. One OS utterance at a time; no replay/queue on restoration. */
internal interface SpeechOutput {
    fun initialize(locale: HomeLocale, listener: SpeechEvents)
    fun speak(text: String, id: String): Boolean
    fun close()
}
internal interface SpeechEvents {
    fun ready(maxChars: Int)
    fun start(id: String)
    fun done(id: String)
    fun error(id: String?)
    fun unavailable()
}

/** Preserve every UTF-16 code unit, including separators, without cutting a surrogate pair. */
internal fun speechChunks(text: String, max: Int): List<String> {
    require(max >= 2 && text.isNotBlank())
    val chunks = mutableListOf<String>()
    var at = 0
    while (at < text.length) {
        var end = (at + max.toLong()).coerceAtMost(text.length.toLong()).toInt()
        if (end < text.length) {
            if (Character.isHighSurrogate(text[end - 1]) && Character.isLowSurrogate(text[end])) end--
            // Prefer a natural boundary when doing so doesn't fragment utterances excessively.
            val space = (end - 1 downTo (at + (end - at) / 2)).firstOrNull { text[it].isWhitespace() }
            if (space != null) end = space + 1
        }
        check(end > at)
        chunks += text.substring(at, end)
        at = end
    }
    return chunks
}

/** All transitions on the UI dispatcher. Every callback is fenced by run and utterance IDs and
 * the current account/visible answer. The engine is closed on stop, finish, error or navigation. */
internal class AnswerPlayback(current: (VoiceAnswerTicket) -> Boolean, output: () -> SpeechOutput):
    ReceiptPlayback<VoiceAnswerTicket>(current,output)

internal open class ReceiptPlayback<T:SpeechReceipt>(private val current:(T)->Boolean,
                                                      private val output:()->SpeechOutput) {
    val state = MutableStateFlow(PlaybackSnapshot<T>())
    private var generation = 0L
    private var engine: SpeechOutput? = null
    private var chunks: List<String> = emptyList()
    private var index = 0
    private var utterance: String? = null
    private var ready = false
    fun request(ticket: T): Long? {
        stop(hide = true)
        if (!current(ticket)) return null
        state.value = PlaybackSnapshot(ticket, PlaybackPhase.PREPARING)
        return generation
    }
    fun active(run: Long): Boolean {
        if (generation != run || !state.value.active) return false
        if (state.value.ticket?.let(current) != true) { end(PlaybackPhase.IDLE); return false }
        return true
    }
    fun readFailed(run: Long) { if (active(run)) end(PlaybackPhase.READ_UNAVAILABLE) }
    fun timeout(run: Long) { if (active(run) && !ready) end(PlaybackPhase.UNAVAILABLE) }
    fun verified(run: Long, text: String) {
        val ticket = state.value.ticket ?: return
        if (!active(run) || sha256(text.encodeToByteArray()) != ticket.replyHash) { readFailed(run); return }
        if (engine != null) return
        try {
            engine = output()
            engine!!.initialize(ticket.locale, object : SpeechEvents {
                override fun ready(maxChars: Int) {
                    if (!active(run) || ready) return
                    try { chunks = speechChunks(text, maxChars); ready = true; next(run) }
                    catch (_: Exception) { end(PlaybackPhase.UNAVAILABLE) }
                }
                override fun start(id: String) {
                    if (active(run) && utterance == id) state.value = PlaybackSnapshot(ticket, PlaybackPhase.SPEAKING)
                }
                override fun done(id: String) {
                    if (!active(run) || utterance != id) return
                    utterance = null; index++
                    if (index == chunks.size) end(PlaybackPhase.FINISHED) else next(run)
                }
                override fun error(id: String?) {
                    if (active(run) && (id == null || id == utterance)) end(PlaybackPhase.FAILED)
                }
                override fun unavailable() {
                    if (active(run)) end(PlaybackPhase.UNAVAILABLE)
                }
            })
        } catch (_: Exception) { if (active(run)) end(PlaybackPhase.UNAVAILABLE) }
    }
    private fun next(run: Long) {
        if (!active(run)) return
        val id = "${UUID.randomUUID()}-$index"
        utterance = id
        val admitted = runCatching { engine?.speak(chunks[index], id) == true }.getOrDefault(false)
        if (!admitted && active(run) && utterance == id) end(PlaybackPhase.FAILED)
    }
    fun reconcile() { if (state.value.ticket?.let(current) == false) stop(hide = true) }
    fun stop(hide: Boolean = false) {
        if (hide || state.value.active) end(if (hide) PlaybackPhase.IDLE else PlaybackPhase.STOPPED)
    }
    private fun end(phase: PlaybackPhase) {
        // Invalidate before invoking a provider's stop/shutdown, which may itself emit callbacks.
        generation++
        val old = engine
        engine = null; utterance = null; chunks = emptyList(); index = 0; ready = false
        state.value = if (phase == PlaybackPhase.IDLE) PlaybackSnapshot<T>() else state.value.copy(phase = phase)
        runCatching { old?.close() }
    }
}
