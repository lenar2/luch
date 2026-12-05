package com.luch.mobile

import android.content.Context
import android.content.Intent
import android.provider.MediaStore
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

@RunWith(AndroidJUnit4::class)
class PlatformMediaAcceptance {
    @Test fun actualContentUriBytesFromCameraAndShareAreStagedAndSurviveSourceRemoval() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        refreshFixtureProvider(context)
        val directory = File(context.noBackupFilesDir, "test-selected-${requestId()}")
        val store = MediaStageStore(directory)
        val scope = MediaScope.fixture("fixture-a")
        val refs = mutableListOf<MediaByteRef>()
        try {
            for (origin in listOf(MediaOrigin.CAMERA_PHOTO, MediaOrigin.CAMERA_VIDEO)) {
                val (capture, intent) = prepareNativeCapture(context, origin, MediaLimits().bytes)
                try {
                    assertEquals(if (origin == MediaOrigin.CAMERA_PHOTO) MediaStore.ACTION_IMAGE_CAPTURE else MediaStore.ACTION_VIDEO_CAPTURE, intent.action)
                    assertEquals(capture.uri, intent.clipData!!.getItemAt(0).uri)
                    assertEquals("content", capture.uri.scheme)
                    assertEquals(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION,
                        intent.flags and (Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION))
                    if (origin == MediaOrigin.CAMERA_VIDEO) assertEquals(MediaLimits().bytes,
                        intent.getLongExtra(MediaStore.EXTRA_SIZE_LIMIT, -1))
                    val bytes = byteArrayOf(0, -1, 13, origin.ordinal.toByte())
                    context.contentResolver.openOutputStream(capture.uri, "wt")!!.use { it.write(bytes) }
                    val token = CopyControl()
                    val source = selectedMediaSource(context.contentResolver, capture.uri, origin, token)!!
                    val row = (store.stage(scope, source, token) as StageResult.Saved).item
                    assertEquals(StagePhase.READY, row.phase)
                    assertEquals(sha256(bytes), row.sha256)
                    refs.add(row.ref!!)
                } finally { capture.clean(context) }
            }
            val doc = byteArrayOf(10, 0, -1, 42, 17)
            val prepared = prepareArtifactShare(context, Artifact("a348b9b6-bb07-4d58-ae8a-5e378c7cc2e6", "selected.pdf", doc))
            try {
                val uri = shareOffer(prepared.intent)!!.uris.single()
                val token = CopyControl()
                val source = selectedMediaSource(context.contentResolver, uri, MediaOrigin.SHARE, token)!!
                assertEquals("selected.pdf", source.meta.name)
                val row = (store.stage(scope, source, token) as StageResult.Saved).item
                assertEquals(StagePhase.READY, row.phase)
                refs.add(row.ref!!)
            } finally { prepared.discard() }
            val recovered = MediaStageStore(directory).recover(scope)
            assertEquals(refs, recovered.map { it.ref })
            assertArrayEquals(doc, store.open(scope, refs.last()).use { it.readBytes() })
            assertTrue(MediaStageStore(directory).recover(MediaScope.fixture("fixture-b")).isEmpty())
        } finally { directory.deleteRecursively() }
    }

    @Test fun multiPhotoPickerAndDocumentPickerRemainSystemIntents() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val photo = ActivityResultContracts.PickMultipleVisualMedia(6).createIntent(context,
            PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageAndVideo))
        assertTrue(photo.action in setOf(MediaStore.ACTION_PICK_IMAGES, Intent.ACTION_OPEN_DOCUMENT,
            "androidx.activity.result.contract.action.PICK_IMAGES", "com.google.android.gms.provider.action.PICK_IMAGES"))
        val doc = ActivityResultContracts.OpenMultipleDocuments().createIntent(context, arrayOf("*/*"))
        assertEquals(Intent.ACTION_OPEN_DOCUMENT, doc.action)
        assertTrue(doc.getBooleanExtra(Intent.EXTRA_ALLOW_MULTIPLE, false))
    }
}
