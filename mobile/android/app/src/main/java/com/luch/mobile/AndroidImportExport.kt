package com.luch.mobile

import android.content.ClipData
import android.content.ContentResolver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import androidx.core.content.FileProvider
import androidx.core.content.IntentCompat
import java.io.File
import java.io.IOException
import java.util.UUID

internal data class ShareOffer(val text: String?, val uris: List<Uri>)

/** Incoming shares remain an offer until the user adds them to a particular draft. */
internal fun shareOffer(intent: Intent): ShareOffer? {
    if (intent.action != Intent.ACTION_SEND && intent.action != Intent.ACTION_SEND_MULTIPLE) return null
    return try {
        val extra = if (intent.action == Intent.ACTION_SEND_MULTIPLE)
            IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java).orEmpty()
        else listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java))
        val clip = intent.clipData?.let { data -> (0 until data.itemCount).mapNotNull { data.getItemAt(it).uri } }.orEmpty()
        val uris = (extra + clip).distinct().filter { isLocalContentUri(it.toString()) }
        val text = intent.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString()?.takeIf(String::isNotBlank)
        if (uris.isEmpty() && text == null) null else ShareOffer(text, uris)
    } catch (_: RuntimeException) { null }
}

internal fun selectedAttachment(resolver: ContentResolver, uri: Uri): LocalAttachment? {
    if (!isLocalContentUri(uri.toString())) return null
    return try {
        // Verify that the selected URI is readable via its OS-provided grant, without copying or uploading it.
        resolver.openAssetFileDescriptor(uri, "r")?.use { } ?: return null
        val mime = resolver.getType(uri)?.takeIf { it.contains('/') } ?: "application/octet-stream"
        var name = "Selected file"
        var size: Long? = null
        resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { cursor ->
            if (cursor.moveToFirst()) {
                val ni = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                val si = cursor.getColumnIndex(OpenableColumns.SIZE)
                if (ni >= 0 && !cursor.isNull(ni)) name = cursor.getString(ni).orEmpty().filterNot(Char::isISOControl).ifBlank { name }
                if (si >= 0 && !cursor.isNull(si)) size = cursor.getLong(si).takeIf { it >= 0 }
            }
        }
        LocalAttachment(uri.toString(), name, mime, size)
    } catch (_: Exception) { null }
}

internal fun saveArtifact(resolver: ContentResolver, uri: Uri, artifact: Artifact) {
    require(isLocalContentUri(uri.toString()))
    val stream = resolver.openOutputStream(uri, "wt") ?: throw IOException("Selected destination unavailable")
    stream.use { it.write(artifact.bytes()) }
}

internal data class PreparedShare(val intent: Intent, private val directory: File) {
    fun discard() { directory.deleteRecursively() }
}

internal fun prepareArtifactShare(context: Context, artifact: Artifact): PreparedShare {
    val dir = File(context.cacheDir, "mobile-exports/${UUID.randomUUID()}")
    check(dir.mkdirs())
    val file = File(dir, artifact.filename)
    check(file.parentFile == dir) // filename has already been validated by HomeApi
    file.writeBytes(artifact.bytes())
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.exports", file)
    val intent = Intent(Intent.ACTION_SEND).apply {
        type = "application/octet-stream"
        putExtra(Intent.EXTRA_STREAM, uri)
        clipData = ClipData.newRawUri(artifact.filename, uri)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    return PreparedShare(intent, dir)
}

internal fun artifactShareIntent(context: Context, artifact: Artifact): Intent = prepareArtifactShare(context, artifact).intent

internal fun clearLocalExports(context: Context) {
    // Narrow, app-owned ephemeral export cache only. Never delete a user's chosen destination.
    File(context.cacheDir, "mobile-exports").deleteRecursively()
}
