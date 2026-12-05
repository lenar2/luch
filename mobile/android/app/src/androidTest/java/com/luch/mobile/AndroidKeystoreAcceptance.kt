package com.luch.mobile

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/** Device-only acceptance: actual OS-backed, non-exportable AES key. Compiled with the current APK. */
@RunWith(AndroidJUnit4::class)
class AndroidKeystoreAcceptance {
    @Test fun actualAndroidKeystoreEncryptRestoreAndErase() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val suffix = requestId()
        val path = File(context.noBackupFilesDir, "test-keystore-$suffix/session.bin")
        val alias = context.packageName + ".test-key-$suffix"
        val keys = AndroidSessionKeys(alias)
        val vault = EncryptedSessionVault(path, keys, context.packageName)
        val principal = HomePrincipal(LUCH_ISSUER, "synthetic-subject", "synthetic-home-user")
        val saved = StoredSession(AuthSecret("synthetic-keystore-test-only"), SessionProof(principal, "fixture", "test-session", 1, 1765030000L))
        val disk = AuthDisk(HomeSelection(MobileDestination.TASKS, HomeLocale.RU), principal, saved)
        try {
            vault.write(disk)
            assertNull(keys.existing()!!.encoded) // actual non-exportable key
            assertEquals(disk, EncryptedSessionVault(path, AndroidSessionKeys(alias), context.packageName).read())
            assertFalse(path.readBytes().decodeToString().contains(saved.credential.value))
            assertTrue(vault.erase()); assertNull(keys.existing()); assertFalse(path.exists())
        } finally { vault.erase(); path.parentFile?.delete() }
    }
}
