package com.luch.mobile

import android.util.AtomicFile
import kotlinx.serialization.json.*
import java.io.File

/** One explicit last conversation, not history, credentials, or a new message queue.
 * The existing verified M3 binding/session owns this app-private no-backup metadata. */
internal data class ConversationChoice(val binding: NoticeBinding, val route: Conversation)
internal interface ConversationChoiceStore {
    fun read(): ConversationChoice?
    fun write(choice: ConversationChoice?)
}
internal class MemoryConversationChoiceStore : ConversationChoiceStore {
    private var choice: ConversationChoice? = null
    override fun read() = choice
    override fun write(choice: ConversationChoice?) { this.choice = choice }
}
internal class PrivateConversationChoiceStore(private val path: File) : ConversationChoiceStore {
    private val file = AtomicFile(path)
    private fun present() = path.exists() || File(path.path + ".bak").exists() || File(path.path + ".new").exists()
    override fun read(): ConversationChoice? = synchronized(lock) {
        if (!present()) return@synchronized null
        val data = file.openRead().use { input ->
            val out = java.io.ByteArrayOutputStream()
            val chunk = ByteArray(4096)
            while (true) {
                val n = input.read(chunk); if (n < 0) break
                require(n > 0 && out.size() + n <= 16 * 1024); out.write(chunk, 0, n)
            }
            out.toByteArray()
        }
        val o = Json.parseToJsonElement(data.decodeToString()).jsonObject
        require(o.keys == setOf("scope", "session", "device", "provider", "thread"))
        fun get(key: String) = o.getValue(key).jsonPrimitive.also { require(it.isString) }.content
        ConversationChoice(NoticeBinding(get("scope"), get("session")), Conversation(get("device"), get("provider"), get("thread")))
    }
    override fun write(choice: ConversationChoice?) = synchronized(lock) {
        if (choice == null) { file.delete(); check(!present()); return@synchronized }
        val bytes = buildJsonObject {
            put("scope", choice.binding.scope); put("session", choice.binding.session)
            put("device", choice.route.deviceId); put("provider", choice.route.provider); put("thread", choice.route.thread)
        }.toString().encodeToByteArray()
        require(bytes.size <= 16 * 1024)
        check(path.parentFile!!.isDirectory || path.parentFile!!.mkdirs())
        val stream = file.startWrite()
        try { stream.write(bytes); file.finishWrite(stream) } catch (x: Exception) { file.failWrite(stream); throw x }
        check(read() == choice)
    }
    companion object { private val lock = Any() }
}
