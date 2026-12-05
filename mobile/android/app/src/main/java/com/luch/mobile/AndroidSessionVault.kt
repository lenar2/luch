package com.luch.mobile

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import kotlinx.serialization.json.*
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

private const val VAULT_MAX = 24 * 1024
private val MAGIC = "LM3\u0001".encodeToByteArray()

/** Injectable JCA key boundary for deterministic local tests. The APK uses AndroidKeyStore only. */
internal interface SessionKeys {
    fun existing(): SecretKey?
    fun getOrCreate(): SecretKey
    fun erase(): Boolean
}
internal class AndroidSessionKeys(private val alias: String) : SessionKeys {
    private fun store() = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    @Synchronized override fun existing(): SecretKey? = store().getKey(alias, null) as? SecretKey
    @Synchronized override fun getOrCreate(): SecretKey = existing() ?: KeyGenerator.getInstance(
        KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
        init(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256).setRandomizedEncryptionRequired(true).build())
    }.generateKey()
    @Synchronized override fun erase(): Boolean = runCatching {
        store().apply { if (containsAlias(alias)) deleteEntry(alias) }
        !store().containsAlias(alias)
    }.getOrDefault(false)
}

/** Atomic private AES-GCM envelope. No browser cookie access, logs, backup, or plaintext preferences. */
internal class EncryptedSessionVault(private val path: File, private val keys: SessionKeys, private val contextTag: String) : SessionVault {
    private val file = AtomicFile(path)
    private val aad = ("luch-native-auth-v3:" + contextTag).encodeToByteArray()
    private fun present() = path.exists() || File(path.path + ".bak").exists() || File(path.path + ".new").exists()

    override fun read(): AuthDisk = synchronized(vaultLock) {
        if (!present()) return@synchronized AuthDisk()
        val encrypted = file.openRead().use { input ->
            val out = input.readNBytesCompat(VAULT_MAX + 1)
            require(out.size in (MAGIC.size + 12 + 16)..VAULT_MAX)
            out
        }
        require(encrypted.copyOfRange(0, MAGIC.size).contentEquals(MAGIC))
        val key = keys.existing() ?: error("Keystore key not available")
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, encrypted.copyOfRange(MAGIC.size, MAGIC.size + 12)))
        cipher.updateAAD(aad)
        val plain = cipher.doFinal(encrypted, MAGIC.size + 12, encrypted.size - MAGIC.size - 12)
        try { decodeDisk(plain) } finally { plain.fill(0) }
    }
    override fun write(value: AuthDisk) = synchronized(vaultLock) {
        val plain = encodeDisk(value)
        val encrypted = try {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.ENCRYPT_MODE, keys.getOrCreate())
            require(cipher.iv.size == 12)
            cipher.updateAAD(aad)
            MAGIC + cipher.iv + cipher.doFinal(plain)
        } finally { plain.fill(0) }
        require(encrypted.size <= VAULT_MAX)
        val parent = path.parentFile ?: error("Missing private directory")
        check(parent.isDirectory || parent.mkdirs())
        val stream = file.startWrite()
        try { stream.write(encrypted); file.finishWrite(stream) }
        catch (x: Exception) { file.failWrite(stream); throw x }
        // AtomicFile.finishWrite may log a rename failure rather than throw. Verify exact ciphertext.
        check(file.openRead().use { it.readNBytesCompat(VAULT_MAX + 1) }.contentEquals(encrypted))
    }
    override fun compareAndWrite(expected: AuthDisk, next: AuthDisk): Boolean = synchronized(vaultLock) {
        if (read() != expected) false else { write(next); true }
    }
    override fun erase(): Boolean = synchronized(vaultLock) {
        val keyGone = runCatching { keys.erase() }.getOrDefault(false)
        runCatching { file.delete() }
        keyGone && !present()
    }
    private fun java.io.InputStream.readNBytesCompat(limit: Int): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buffer = ByteArray(4096)
        while (out.size() < limit) {
            val n = read(buffer, 0, minOf(buffer.size, limit - out.size()))
            if (n < 0) break
            if (n == 0) error("Could not read vault")
            out.write(buffer, 0, n)
        }
        return out.toByteArray()
    }
    companion object {
        // One process, single-task Activity; also protects against a stale recreated controller.
        private val vaultLock = Any()
        fun forApp(context: Context): EncryptedSessionVault = EncryptedSessionVault(
            File(context.noBackupFilesDir, "native-session-v3/session.bin"),
            AndroidSessionKeys(context.packageName + ".native-session-v3"), context.packageName)
    }
}

private fun HomePrincipal.json() = buildJsonObject {
    put("issuer", issuer); put("subject", subject); put("homeUserId", homeUserId)
}
private fun SessionProof.json() = buildJsonObject {
    put("principal", principal.json()); put("username", username); put("sessionId", sessionId)
    put("generation", generation?.let(::JsonPrimitive) ?: JsonNull); put("expiresAt", expiresAt)
}
private fun encodeDisk(disk: AuthDisk): ByteArray = buildJsonObject {
    put("version", 1); put("section", disk.selection.section.name); put("locale", disk.selection.locale.wire)
    put("expected", disk.expected?.json() ?: JsonNull)
    put("saved", disk.saved?.let { saved -> buildJsonObject {
        put("credential", saved.credential.value); put("proof", saved.proof.json())
    } } ?: JsonNull)
    put("pending", disk.pending?.let { attempt -> buildJsonObject {
        put("state", attempt.state); put("verifier", attempt.verifier.value)
        put("createdAt", attempt.createdAt); put("expiresAt", attempt.expiresAt)
    } } ?: JsonNull)
}.toString().encodeToByteArray()

private fun JsonObject.fields(vararg names: String): JsonObject = apply { require(keys == names.toSet()) }
private fun JsonObject.text(name: String): String = getValue(name).jsonPrimitive.also { require(it.isString) }.content
private fun JsonObject.long(name: String): Long = getValue(name).jsonPrimitive.also { require(!it.isString) }.long
private fun JsonObject.optional(name: String): JsonObject? = getValue(name).let { if (it == JsonNull) null else it.jsonObject }
private fun JsonObject.principal(): HomePrincipal = fields("issuer", "subject", "homeUserId").let {
    HomePrincipal(text("issuer"), text("subject"), text("homeUserId"))
}
private fun JsonObject.proof(): SessionProof = fields("principal", "username", "sessionId", "generation", "expiresAt").let {
    SessionProof(getValue("principal").jsonObject.principal(), text("username"), text("sessionId"),
        if (getValue("generation") == JsonNull) null else long("generation"), long("expiresAt"))
}
private fun decodeDisk(bytes: ByteArray): AuthDisk {
    require(bytes.size in 1 until VAULT_MAX)
    val json = Json.parseToJsonElement(bytes.decodeToString()).jsonObject.fields("version", "section", "locale", "expected", "saved", "pending")
    require(json.long("version") == 1L)
    return AuthDisk(HomeSelection(MobileDestination.valueOf(json.text("section")), HomeLocale.entries.single { it.wire == json.text("locale") }),
        json.optional("expected")?.principal(), json.optional("saved")?.fields("credential", "proof")?.let {
            StoredSession(AuthSecret(it.text("credential")), it.getValue("proof").jsonObject.proof())
        }, json.optional("pending")?.fields("state", "verifier", "createdAt", "expiresAt")?.let {
            PendingLogin(it.text("state"), AuthSecret(it.text("verifier")), it.long("createdAt"), it.long("expiresAt"))
        })
}
