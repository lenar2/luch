package com.luch.mobile

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.MediaStore
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.IntentCompat
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class PlatformIntentAcceptance {
    @Test fun platformPickersShareReadAndExactFileExport() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        refreshFixtureProvider(context)
        val photo = ActivityResultContracts.PickVisualMedia().createIntent(context,
            PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageAndVideo))
        // AndroidX uses the system Photo Picker or system document picker fallback.
        assertTrue(photo.action in setOf(MediaStore.ACTION_PICK_IMAGES, Intent.ACTION_OPEN_DOCUMENT,
            "androidx.activity.result.contract.action.PICK_IMAGES", "com.google.android.gms.provider.action.PICK_IMAGES"))
        val documents = ActivityResultContracts.OpenMultipleDocuments().createIntent(context, arrayOf("*/*"))
        assertEquals(Intent.ACTION_OPEN_DOCUMENT, documents.action)
        assertTrue(documents.getBooleanExtra(Intent.EXTRA_ALLOW_MULTIPLE, false))

        val bytes = byteArrayOf(0, 10, -1, 42)
        val file = Artifact("a348b9b6-bb07-4d58-ae8a-5e378c7cc2e6", "fixture.bin", bytes)
        val intent = artifactShareIntent(context, file)
        assertEquals(Intent.ACTION_SEND, intent.action)
        assertEquals(Intent.FLAG_GRANT_READ_URI_PERMISSION, intent.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION)
        val uri = IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java)!!
        assertEquals("content", uri.scheme)
        assertArrayEquals(bytes, context.contentResolver.openInputStream(uri)!!.use { it.readBytes() })
        assertEquals(uri, intent.clipData!!.getItemAt(0).uri)
        val attachment = selectedAttachment(context.contentResolver, uri)!!
        assertEquals("fixture.bin", attachment.name)
        val shared = shareOffer(intent)!!
        assertEquals(listOf(uri), shared.uris)
        val unsafe = Intent(Intent.ACTION_SEND).apply { putExtra(Intent.EXTRA_STREAM, Uri.parse("file:///private.txt")) }
        assertNull(shareOffer(unsafe))
        val newBytes = byteArrayOf(6, 8, 0)
        saveArtifact(context.contentResolver, uri, Artifact(file.jobId, file.filename, newBytes))
        assertArrayEquals(newBytes, context.contentResolver.openInputStream(uri)!!.use { it.readBytes() })
        // All of this is local. No share recipient or external service was invoked.
        clearLocalExports(context)
    }
}
