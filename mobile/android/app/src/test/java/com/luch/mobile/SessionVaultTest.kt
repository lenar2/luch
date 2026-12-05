package com.luch.mobile

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import android.content.Context
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.runBlocking
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey

/** Real JCA AES-GCM in the JVM/Android sandbox. AndroidKeyStore implementation is separately compiled for device testing. */
internal class JcaSessionKeys : SessionKeys {
    private var key: SecretKey? = null
    var creations = 0; private set
    override fun existing() = key
    override fun getOrCreate(): SecretKey = key ?: KeyGenerator.getInstance("AES").apply { init(256) }.generateKey().also { key = it; creations++ }
    override fun erase(): Boolean { key = null; return true }
}
internal fun syntheticStoredSession() = StoredSession(AuthSecret("only-synthetic-credential-0123456789"), SessionProof(
    HomePrincipal(LUCH_ISSUER, "synthetic-session-subject", "synthetic-home-id"), "fixture-display", "synthetic-session-id", 3, 1765030000))

@RunWith(RobolectricTestRunner::class)
class SessionVaultTest {
    @get:Rule val folder = TemporaryFolder()

    @Test fun encryptedCredentialRoundTripWithFreshVaultInstanceAndUniqueCiphertext() {
        val path = folder.newFolder().resolve("session.bin")
        val keys = JcaSessionKeys(); val a = EncryptedSessionVault(path, keys, "test-app")
        val saved = syntheticStoredSession()
        val disk = AuthDisk(HomeSelection(MobileDestination.TASKS, HomeLocale.RU), saved.proof.principal, saved)
        assertEquals(AuthDisk(), a.read()); a.write(disk)
        val encrypted = path.readBytes()
        for (privateValue in listOf(saved.credential.value, saved.proof.principal.subject, saved.proof.principal.homeUserId, saved.proof.username))
            assertFalse(encrypted.toString(Charsets.ISO_8859_1).contains(privateValue))
        assertFalse(saved.toString().contains(saved.credential.value))
        assertEquals(disk, EncryptedSessionVault(path, keys, "test-app").read())
        a.write(disk)
        assertFalse(encrypted.contentEquals(path.readBytes()))
        assertEquals(disk, a.read()); assertEquals(1, keys.creations)
    }

    @Test fun pendingVerifierEncryptedAndAtomicComparePreventsSecondConsumption() {
        val path = folder.newFolder().resolve("session.bin"); val keys = JcaSessionKeys()
        val first = EncryptedSessionVault(path, keys, "test-app"); val second = EncryptedSessionVault(path, keys, "test-app")
        val pending = PendingLogin("s".repeat(43), AuthSecret("v".repeat(43)), 100, 700)
        val disk = AuthDisk(HomeSelection(MobileDestination.ACCOUNT, HomeLocale.EN), pending = pending)
        first.write(disk)
        assertFalse(path.readBytes().toString(Charsets.ISO_8859_1).contains(pending.verifier.value))
        assertEquals(disk, second.read())
        val consumed = disk.copy(pending = null)
        assertTrue(second.compareAndWrite(disk, consumed))
        assertFalse(first.compareAndWrite(disk, disk.copy(selection = HomeSelection())))
        assertEquals(consumed, first.read())
    }

    @Test fun tamperWrongContextAndMissingKeyFailClosedWithoutRegeneratingCredentials() {
        val path = folder.newFolder().resolve("session.bin"); val keys = JcaSessionKeys()
        val first = EncryptedSessionVault(path, keys, "test-app")
        val saved = syntheticStoredSession(); val disk = AuthDisk(expected = saved.proof.principal, saved = saved)
        first.write(disk); val ciphertext = path.readBytes()
        assertTrue(runCatching { EncryptedSessionVault(path, keys, "different-app").read() }.isFailure)
        path.writeBytes(ciphertext.copyOf().apply { this[lastIndex] = (this[lastIndex].toInt() xor 1).toByte() })
        assertTrue(runCatching { first.read() }.isFailure)
        path.writeBytes(ciphertext)
        assertTrue(keys.erase()); assertTrue(runCatching { first.read() }.isFailure); assertEquals(1, keys.creations)
    }

    @Test fun eraseDestroysKeyAndFileAndDoesNotRestoreOldAccount() {
        val path = folder.newFolder().resolve("session.bin"); val keys = JcaSessionKeys()
        val first = EncryptedSessionVault(path, keys, "test-app")
        val saved = syntheticStoredSession(); first.write(AuthDisk(expected = saved.proof.principal, saved = saved))
        assertTrue(first.erase()); assertFalse(path.exists()); assertNull(keys.existing())
        assertEquals(AuthDisk(), EncryptedSessionVault(path, keys, "test-app").read())
    }

    @Test fun syntheticAuthorityRestartsWithDigestOnlyAndRevocationSurvivesProcessReplacement() = runBlocking {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val prefs = context.getSharedPreferences("m3-synthetic-authority-receipts", Context.MODE_PRIVATE)
        prefs.edit().clear().commit()
        try {
            val first = FixtureAuthority(PersistentFixtureGrants(context))
            val verifier = AuthSecret("v".repeat(43)); val start = NativeStart("s".repeat(43), pkce(verifier), HomeSelection())
            val returned = ReturnPolicy(FIXTURE_RETURN).parse(first.approve(start, "fixture-a"))!!
            val credential = first.exchange(NativeExchange(start.state, returned.code!!, verifier))
            val receipt = first.inspect(credential)
            assertTrue(receipt is AuthorityCheck.Verified)
            assertFalse(prefs.all.values.any { it.toString().contains(credential.value) })
            val next = FixtureAuthority(PersistentFixtureGrants(context))
            assertEquals(receipt, next.inspect(credential))
            assertTrue(next.logout(credential))
            assertEquals(AuthorityCheck.Ended(EndReason.REVOKED), FixtureAuthority(PersistentFixtureGrants(context)).inspect(credential))
        } finally { prefs.edit().clear().commit() }
    }
}
