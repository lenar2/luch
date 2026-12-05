package com.luch.mobile

/**
 * Shared client-side event semantics for an eventual advertised Core stream.
 * NOT a wire route on current Home. M1 uses authoritative history/result snapshots only.
 */
internal enum class StreamPhase { RUNNING, DONE, UNKNOWN, FAILED, CANCELLED }
internal data class StreamState(
    val accountEpoch: Long, val runId: String, val cursor: Long = 0, val text: String = "",
    val phase: StreamPhase = StreamPhase.RUNNING, val receipt: String? = null, val needsSnapshot: Boolean = false,
)
internal data class StreamEvent(
    val accountEpoch: Long, val runId: String, val seq: Long,
    val delta: String = "", val phase: StreamPhase = StreamPhase.RUNNING, val receipt: String? = null,
)
internal enum class StreamDecision { APPLIED, DUPLICATE, FOREIGN, RECONCILE, TERMINAL }
internal data class StreamUpdate(val state: StreamState, val decision: StreamDecision)

internal fun reduceStream(current: StreamState, event: StreamEvent): StreamUpdate {
    if (event.accountEpoch != current.accountEpoch || event.runId != current.runId)
        return StreamUpdate(current, StreamDecision.FOREIGN)
    if (event.seq <= current.cursor) return StreamUpdate(current, StreamDecision.DUPLICATE)
    if (current.phase != StreamPhase.RUNNING) return StreamUpdate(current, StreamDecision.TERMINAL)
    if (current.needsSnapshot || event.seq != current.cursor + 1 ||
        (event.phase == StreamPhase.DONE && (event.receipt == null || !RECEIPT.matches(event.receipt)))) {
        return StreamUpdate(current.copy(needsSnapshot = true), StreamDecision.RECONCILE)
    }
    // Unknown/failure/cancellation may leave partial text, but cannot claim a confirmed result.
    return StreamUpdate(current.copy(cursor = event.seq, text = current.text + event.delta,
        phase = event.phase, receipt = if (event.phase == StreamPhase.DONE) event.receipt else null),
        StreamDecision.APPLIED)
}

internal fun reconcileStream(current: StreamState, snapshot: StreamState): StreamState {
    if (snapshot.accountEpoch != current.accountEpoch || snapshot.runId != current.runId ||
        snapshot.cursor < current.cursor || snapshot.needsSnapshot ||
        (snapshot.phase == StreamPhase.DONE && (snapshot.receipt == null || !RECEIPT.matches(snapshot.receipt)))) return current
    if (current.phase == StreamPhase.DONE &&
        (snapshot.phase != StreamPhase.DONE || current.receipt != snapshot.receipt || snapshot.text != current.text)) return current
    return snapshot
}
