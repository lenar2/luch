package com.luch.mobile

import android.app.Application
import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.Looper
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.shadows.ShadowContentResolver
import java.io.File
import java.time.Duration

@RunWith(RobolectricTestRunner::class)
class PlatformMediaPermissionTest {
    @Test fun providerGrantLostBetweenMetadataAndActualOpenRejectsBytes() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val root = File(context.noBackupFilesDir, "test-denied-${requestId()}")
        val source = File(context.cacheDir, "provider-fixture-${requestId()}.bin")
        source.writeBytes(byteArrayOf(1, 2, 3))
        var permitted = true
        val provider = object : ContentProvider() {
            override fun onCreate() = true
            override fun getType(uri: Uri) = "application/octet-stream"
            override fun query(uri: Uri, projection: Array<out String>?, selection: String?,
                               selectionArgs: Array<out String>?, sortOrder: String?): Cursor =
                MatrixCursor(arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE)).apply {
                    addRow(arrayOf("fixture.bin", 3L))
                }
            override fun insert(uri: Uri, values: ContentValues?) = null
            override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?) = 0
            override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?) = 0
            override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
                if (!permitted) throw SecurityException("synthetic grant revoked")
                return ParcelFileDescriptor.open(source, ParcelFileDescriptor.MODE_READ_ONLY)
            }
        }
        ShadowContentResolver.registerProviderInternal("fixture.media.revocable", provider)
        try {
            val token = CopyControl()
            val selected = selectedMediaSource(context.contentResolver, Uri.parse("content://fixture.media.revocable/1"),
                MediaOrigin.SHARE, token)!!
            assertEquals("fixture.bin", selected.meta.name)
            permitted = false
            val stage = MediaStageStore(root)
            val row = (stage.stage(MediaScope.fixture("fixture-a"), selected, token) as StageResult.Saved).item
            assertEquals(StagePhase.PERMISSION_DENIED, row.phase)
            assertNull(row.ref)
            assertFalse(root.walkTopDown().any { it.name == "payload.bin" || it.name == "payload.part" })
        } finally { root.deleteRecursively(); source.delete() }
    }

    private fun await(condition: () -> Boolean) {
        val end = System.nanoTime() + 5_000_000_000L
        while (!condition() && System.nanoTime() < end) {
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(20))
            Thread.sleep(5)
        }
        assertTrue("fixture callback not settled", condition())
    }

    @Test fun outstandingPickerCallbackCannotAttachToAnotherAccount() {
        val app = ApplicationProvider.getApplicationContext<Application>()
        val root = File(app.noBackupFilesDir, "mobile-media-m2")
        root.deleteRecursively()
        val vmStore = ViewModelStore()
        val vm = ViewModelProvider(vmStore, ViewModelProvider.AndroidViewModelFactory.getInstance(app))[FixtureViewModel::class.java]
        refreshFixtureProvider(app)
        val prepared = prepareArtifactShare(app, Artifact("a348b9b6-bb07-4d58-ae8a-5e378c7cc2e6", "A-only.pdf", byteArrayOf(1)))
        try {
            await { vm.media.state.value.scope == MediaScope.fixture("fixture-a") && !vm.media.state.value.busy }
            assertTrue(vm.beginPicker(MediaOrigin.DOCUMENT_PICKER))
            vm.switchAccount("fixture-b")
            await { vm.media.state.value.scope == MediaScope.fixture("fixture-b") && !vm.media.state.value.busy }
            // Same launcher cannot be reused until its old result is consumed.
            assertFalse(vm.beginPicker(MediaOrigin.DOCUMENT_PICKER))
            vm.picked(MediaOrigin.DOCUMENT_PICKER, shareOffer(prepared.intent)!!.uris)
            assertTrue(vm.media.state.value.items.isEmpty())
            assertFalse(vm.workspace.state.value.mediaPending)
            assertTrue(vm.beginPicker(MediaOrigin.DOCUMENT_PICKER))
            vm.picked(MediaOrigin.DOCUMENT_PICKER, emptyList())
            assertFalse(vm.workspace.state.value.mediaPending)
        } finally { prepared.discard(); vmStore.clear(); root.deleteRecursively() }
    }
}
