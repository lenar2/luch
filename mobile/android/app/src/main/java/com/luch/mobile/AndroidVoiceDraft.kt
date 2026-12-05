package com.luch.mobile

import android.content.Context
import android.util.AtomicFile
import kotlinx.serialization.json.*
import java.io.File
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec

/** Separate purpose/alias from the existing credentials vault. No transcript/audio/result cache,
 * only the one editable unsent draft in noBackupFilesDir under the verified mobile binding. */
internal class EncryptedVoiceDraft(private val path: File, private val keys: SessionKeys, packageName: String) : VoiceDraftStore {
    private val file = AtomicFile(path)
    private val aad = "luch-voice-draft-v7:$packageName".encodeToByteArray()
    private val magic = "LM7\u0001".encodeToByteArray()
    private val limit = VOICE_DRAFT_MAX * 6 + 4096 // worst JSON escaping + binding + GCM envelope
    private fun present() = path.exists() || File(path.path + ".bak").exists() || File(path.path + ".new").exists()
    private fun readEnvelope() = file.openRead().use { input ->
        val out = java.io.ByteArrayOutputStream()
        val chunk = ByteArray(4096)
        while (out.size() <= limit) {
            val n = input.read(chunk, 0, minOf(chunk.size, limit + 1 - out.size()))
            if (n < 0) break
            require(n > 0)
            out.write(chunk, 0, n)
        }
        out.toByteArray().also { require(it.size in (magic.size + 28)..limit) }
    }
    override fun read(): VoiceDraftRecord? = synchronized(lock) {
        if (!present()) return@synchronized null
        val bytes = readEnvelope()
        require(bytes.copyOfRange(0, magic.size).contentEquals(magic))
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, keys.existing() ?: error("Draft key missing"),
            GCMParameterSpec(128, bytes.copyOfRange(magic.size, magic.size + 12)))
        cipher.updateAAD(aad)
        val plain = cipher.doFinal(bytes, magic.size + 12, bytes.size - magic.size - 12)
        try {
            val o = Json.parseToJsonElement(plain.decodeToString()).jsonObject
            require(o.keys == setOf("version", "scope", "session", "text", "locale", "interrupted"))
            require(o.getValue("version").jsonPrimitive.int == 1)
            VoiceDraftRecord(NoticeBinding(o.getValue("scope").jsonPrimitive.content, o.getValue("session").jsonPrimitive.content),
                o.getValue("text").jsonPrimitive.also { require(it.isString) }.content,
                HomeLocale.entries.single { it.wire == o.getValue("locale").jsonPrimitive.content },
                o.getValue("interrupted").jsonPrimitive.boolean)
        } finally { plain.fill(0) }
    }
    override fun write(record: VoiceDraftRecord?) = synchronized(lock) {
        if (record == null) {
            file.delete()
            check(!present())
            return@synchronized
        }
        val plain = buildJsonObject {
            put("version", 1); put("scope", record.binding.scope); put("session", record.binding.session)
            put("text", record.text); put("locale", record.locale.wire); put("interrupted", record.interrupted)
        }.toString().encodeToByteArray()
        val encrypted = try {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.ENCRYPT_MODE, keys.getOrCreate())
            require(cipher.iv.size == 12)
            cipher.updateAAD(aad)
            magic + cipher.iv + cipher.doFinal(plain)
        } finally { plain.fill(0) }
        require(encrypted.size <= limit)
        check(path.parentFile!!.isDirectory || path.parentFile!!.mkdirs())
        val stream = file.startWrite()
        try { stream.write(encrypted); file.finishWrite(stream) }
        catch (x: Exception) { file.failWrite(stream); throw x }
        check(readEnvelope().contentEquals(encrypted))
    }
    override fun erase(): Boolean = synchronized(lock) {
        val keyGone = runCatching { keys.erase() }.getOrDefault(false)
        runCatching { file.delete() }
        keyGone && !present()
    }
    companion object {
        private val lock = Any()
        fun forApp(context: Context) = EncryptedVoiceDraft(
            File(context.noBackupFilesDir, "voice-draft-v7/draft.bin"),
            AndroidSessionKeys(context.packageName + ".voice-draft-v7"), context.packageName)
    }
}
