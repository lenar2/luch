package com.luch.mobile

import android.content.ClipData
import android.content.ContentResolver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.CancellationSignal
import android.provider.MediaStore
import android.provider.OpenableColumns
import androidx.core.content.FileProvider
import java.io.File
import java.io.FileNotFoundException
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Read only the explicit OS-selected content URI. No persistent/general storage grant.
 * The grant is needed during copy, not after the app-owned snapshot has been validated.
 */
internal fun selectedMediaSource(resolver: ContentResolver, uri: Uri, origin: MediaOrigin,
                                 control: CopyControl): SelectedMedia? {
    if (!isLocalContentUri(uri.toString())) return null
    control.check()
    var name = if (origin == MediaOrigin.CAMERA_PHOTO) "photo.jpg" else
        if (origin == MediaOrigin.CAMERA_VIDEO) "video.mp4" else "Selected file"
    var size: Long? = null
    val mime = mediaMime(runCatching { resolver.getType(uri) }.getOrNull())
    val queryCancel = CancellationSignal()
    control.onCancel { queryCancel.cancel() }.use {
        // A provider may expose a readable stream but omit metadata. Actual byte count is authoritative.
        runCatching {
            resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null, queryCancel)
                ?.use { cursor ->
                    if (cursor.moveToFirst()) {
                        val ni = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                        val si = cursor.getColumnIndex(OpenableColumns.SIZE)
                        if (ni >= 0 && !cursor.isNull(ni)) name = mediaName(cursor.getString(ni).orEmpty())
                        if (si >= 0 && !cursor.isNull(si)) size = cursor.getLong(si).takeIf { it >= 0 }
                    }
                }
        }
    }
    control.check()
    return SelectedMedia(MediaMetadata(mediaName(name), mime, size, origin)) { token ->
        token.check()
        val signal = CancellationSignal()
        token.onCancel { signal.cancel() }.use {
            // AssetFileDescriptor handles content-provider offsets/lengths. The returned stream
            // closes its own descriptor. A revoked grant is propagated, not replaced by a file path.
            val descriptor = resolver.openAssetFileDescriptor(uri, "r", signal)
                ?: throw FileNotFoundException("Selected URI unavailable")
            try { descriptor.createInputStream() }
            catch (e: Exception) { descriptor.close(); throw e }
        }
    }
}

internal data class NativeCapture(val uri: Uri, val origin: MediaOrigin, private val file: File) {
    fun clean(context: Context) {
        runCatching { context.revokeUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION) }
        file.delete()
        file.parentFile?.delete()
    }
}
private val captureCleanupDone = AtomicBoolean(false)
internal fun cleanInterruptedCaptures(context: Context) {
    // A previous process's unreturned camera result is not associated with a current selection.
    // Keep only this app's ephemeral capture cache, never a user's camera library.
    if (captureCleanupDone.compareAndSet(false, true)) File(context.cacheDir, "mobile-capture").deleteRecursively()
}

/** Explicit system camera action, with an app-owned per-capture output URI, never a camera permission. */
internal fun prepareNativeCapture(context: Context, origin: MediaOrigin,
                                  byteHint: Long): Pair<NativeCapture, Intent> {
    require(origin in setOf(MediaOrigin.CAMERA_PHOTO, MediaOrigin.CAMERA_VIDEO) && byteHint in 1..MediaLimits().bytes)
    val folder = File(context.cacheDir, "mobile-capture/${requestId()}")
    check(folder.mkdirs())
    val video = origin == MediaOrigin.CAMERA_VIDEO
    val file = File(folder, if (video) "video.mp4" else "photo.jpg")
    check(file.createNewFile())
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.exports", file)
    val capture = NativeCapture(uri, origin, file)
    val intent = Intent(if (video) MediaStore.ACTION_VIDEO_CAPTURE else MediaStore.ACTION_IMAGE_CAPTURE).apply {
        putExtra(MediaStore.EXTRA_OUTPUT, uri)
        clipData = ClipData.newRawUri("Selected capture", uri)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
        if (video) {
            // Advisory hints for the system camera. Actual bytes are checked by the stage store.
            putExtra(MediaStore.EXTRA_SIZE_LIMIT, byteHint)
            putExtra(MediaStore.EXTRA_DURATION_LIMIT, 120)
        }
    }
    return capture to intent
}
