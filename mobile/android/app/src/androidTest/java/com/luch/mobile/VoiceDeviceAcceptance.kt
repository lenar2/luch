package com.luch.mobile

import android.Manifest
import android.content.ComponentName
import android.content.pm.PackageManager
import android.speech.RecognizerIntent
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/** Compiled device acceptance; no automatic microphone invocation or speaker output. The
 * physical OS dialog, denial/cancellation and audible local TTS are explicit manual checks. */
@RunWith(AndroidJUnit4::class)
class VoiceDeviceAcceptance {
    @Test fun actualAndroidKeystoreRestoresOnlyEncryptedUnsentDraftAndEraseWorks() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val suffix = requestId()
        val path = File(context.noBackupFilesDir, "test-voice-$suffix/draft.bin")
        val alias = context.packageName + ".test-voice-$suffix"
        val keys = AndroidSessionKeys(alias)
        val first = EncryptedVoiceDraft(path, keys, context.packageName)
        val record = VoiceDraftRecord(NoticeBinding("a".repeat(64), "b".repeat(64)), "Тестовый черновик 🌿", HomeLocale.RU, false)
        try {
            first.write(record)
            assertNull(keys.existing()!!.encoded)
            assertEquals(record, EncryptedVoiceDraft(path, AndroidSessionKeys(alias), context.packageName).read())
            assertFalse(path.readBytes().toString(Charsets.ISO_8859_1).contains(record.text))
            assertTrue(first.erase()); assertNull(first.read()); assertNull(keys.existing())
        } finally { first.erase(); path.parentFile?.delete() }
    }
    @Test fun actualInstalledManifestAndRecognitionRequestAreScopedAndFinalOnly() {
        val ctx = InstrumentationRegistry.getInstrumentation().targetContext
        val permissions = ctx.packageManager.getPackageInfo(ctx.packageName, PackageManager.GET_PERMISSIONS).requestedPermissions.orEmpty()
        assertFalse(Manifest.permission.RECORD_AUDIO in permissions); assertFalse(Manifest.permission.INTERNET in permissions)
        assertFalse(ctx.packageManager.getActivityInfo(ComponentName(ctx, SystemDictationActivity::class.java), 0).exported)
        val intent = systemDictationIntent(HomeLocale.RU)
        assertEquals(RecognizerIntent.ACTION_RECOGNIZE_SPEECH, intent.action)
        assertEquals("ru-RU", intent.getStringExtra(RecognizerIntent.EXTRA_LANGUAGE))
        assertFalse(intent.getBooleanExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true))
        assertNull(intent.data); assertNull(intent.clipData)
    }
}
