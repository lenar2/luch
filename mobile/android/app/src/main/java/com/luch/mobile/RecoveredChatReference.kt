package com.luch.mobile

// Bound both the local resolved references and the existing per-refresh exact reads.
internal const val CHAT_HISTORY_READ_LIMIT = 20

/** A previously verified Home receipt. The message and answer stay on Home. */
internal data class RecoveredChatReference(
    val target: TaskObservation,
    val createdSeconds: Long,
    val bodyHash: String,
) {
    init {
        require(target.kind == ResultKind.CHAT && target.terminal)
        require(createdSeconds >= 0 && RECEIPT.matches(bodyHash))
    }

    val id get() = target.id

    fun matches(row: ChatRun) = target.matches(row) && createdSeconds == row.createdSeconds &&
        bodyHash == fingerprint(row)

    fun encode() = listOf(id, target.carrier, target.receipt, createdSeconds, bodyHash).joinToString(":")

    companion object {
        fun of(row: ChatRun): RecoveredChatReference? =
            row.taskObservation()?.takeIf { it.terminal && row.createdSeconds >= 0 }?.let {
                RecoveredChatReference(it, row.createdSeconds, fingerprint(row))
            }

        fun decode(value: String): RecoveredChatReference? = runCatching {
            val fields = value.split(':', limit = 5)
            require(fields.size == 5)
            RecoveredChatReference(TaskObservation(ResultKind.CHAT, fields[0], ObservedPhase.COMPLETED,
                fields[1], fields[2]), fields[3].toLong(), fields[4])
        }.getOrNull()

        private fun fingerprint(row: ChatRun) = sha256(buildString {
            // Length framing makes the conversation, message and exact reply unambiguous.
            listOf(row.conversation.deviceId, row.conversation.provider, row.conversation.thread,
                row.message, row.reply.orEmpty()).forEach { value -> append(value.length).append(':').append(value) }
        }.encodeToByteArray())
    }
}

/** Keep the latest recoveries even when their original creation times are old. */
internal fun newestRecoveredChats(rows: Collection<RecoveredChatReference>) = rows
    .groupBy(RecoveredChatReference::id).values.mapNotNull { it.distinct().singleOrNull() }
    .takeLast(CHAT_HISTORY_READ_LIMIT)
