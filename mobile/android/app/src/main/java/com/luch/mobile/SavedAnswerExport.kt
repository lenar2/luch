package com.luch.mobile

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.os.PersistableBundle
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

internal enum class AnswerExportAction { COPY, SHARE }
internal enum class AnswerExportPhase { IDLE, VERIFYING, COPIED, SHARE_OPENED, UNAVAILABLE }
internal data class AnswerExportState(val ticket: VoiceAnswerTicket? = null, val phase: AnswerExportPhase = AnswerExportPhase.IDLE,
                                      val deliveryUnavailable: AnswerExportAction? = null) {
    val busy get() = phase == AnswerExportPhase.VERIFYING
}
internal class AnswerExportRequest internal constructor(val ticket: VoiceAnswerTicket, val action: AnswerExportAction,
                                                      val selection: String?)

/** One explicit foreground intent. Nothing is persisted or replayed after loss of the current UI.
 * Selection is untrusted until it matches the freshly verified original body. */
internal class AnswerExportGate(private val current: (VoiceAnswerTicket) -> Boolean) {
    private val mutable = MutableStateFlow(AnswerExportState())
    val state = mutable.asStateFlow()
    private var pending: AnswerExportRequest? = null

    fun begin(ticket: VoiceAnswerTicket, action: AnswerExportAction, selection: String? = null): AnswerExportRequest? {
        if (pending != null || !current(ticket) ||
            selection != null && (selection.isEmpty() || action != AnswerExportAction.COPY)) return null
        return AnswerExportRequest(ticket, action, selection).also {
            pending = it
            mutable.value = AnswerExportState(ticket, AnswerExportPhase.VERIFYING)
        }
    }

    fun finish(request: AnswerExportRequest, verifiedBody: String?, deliver: (AnswerExportAction, String) -> Unit) {
        if (pending !== request) return
        if (!current(request.ticket)) { clear(); return }
        val text = verifiedBody?.takeIf {
            sha256(it.encodeToByteArray()) == request.ticket.replyHash
        }?.let { body -> if (request.selection == null) body else request.selection.takeIf {
            // A selected emoji/grapheme must not be changed into a replacement byte.
            body.contains(it) && it.encodeToByteArray().decodeToString() == it
        } }
        // Continue to hold the one intent until the synchronous OS action returns; no late callback
        // or second tap can export again. Only the exact saved text (or its explicit selection).
        // Distinguish an actual rejected OS action after verification from a failed
        // readback. Never suggest the system share opened or auto-copy as a fallback.
        var deliveryUnavailable: AnswerExportAction? = null
        val phase = if (text == null) AnswerExportPhase.UNAVAILABLE else try {
            deliver(request.action, text)
            if (request.action == AnswerExportAction.COPY) AnswerExportPhase.COPIED else AnswerExportPhase.SHARE_OPENED
        } catch (_: Exception) { deliveryUnavailable = request.action; AnswerExportPhase.UNAVAILABLE }
        if (pending === request) {
            pending = null
            mutable.value = AnswerExportState(request.ticket, phase, deliveryUnavailable)
        }
    }

    fun reconcile(): Boolean {
        if (state.value.ticket?.let(current) == false) { clear(); return true }
        return false
    }

    fun abandon(request: AnswerExportRequest) { if (pending === request) clear() }

    fun clear() { pending = null; mutable.value = AnswerExportState() }
}

/** OS handoff only. The caller has just verified the owned immutable answer and visible intent.
 * No provider/recipient, URL, credentials, IDs, extra history, attachment or network action. */
internal fun writeSensitiveText(context: Context, text: String) {
    val clip = ClipData.newPlainText("LUCH", text)
    clip.description.extras = PersistableBundle().apply { putBoolean("android.content.extra.IS_SENSITIVE", true) }
    context.getSystemService(ClipboardManager::class.java).setPrimaryClip(clip)
}

internal fun answerShareIntent(text: String): Intent = Intent.createChooser(Intent(Intent.ACTION_SEND).apply {
    type = "text/plain"
    putExtra(Intent.EXTRA_TEXT, text)
}, null)

internal fun deliverSavedAnswer(context: Context, action: AnswerExportAction, text: String) {
    when (action) {
        AnswerExportAction.COPY -> writeSensitiveText(context, text)
        AnswerExportAction.SHARE -> context.startActivity(answerShareIntent(text))
    }
}
