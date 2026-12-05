package com.luch.mobile

import android.content.ClipData
import android.content.ContentResolver
import android.content.Context
import android.content.Intent
import android.database.Cursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.provider.OpenableColumns
import androidx.core.content.FileProvider
import androidx.core.content.IntentCompat
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap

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

internal fun saveArtifact(resolver: ContentResolver, uri: Uri, artifact: Artifact, admitted: () -> Boolean = { true }) {
    require(isLocalContentUri(uri.toString()))
    if (!admitted()) throw IOException("Saved-file selection no longer current")
    val data = artifact.bytes()
    val stream = resolver.openOutputStream(uri, "wt") ?: throw IOException("Selected destination unavailable")
    stream.use {
        var offset = 0
        while (offset < data.size) {
            if (!admitted()) throw IOException("Saved-file selection no longer current")
            val n = minOf(8192, data.size - offset)
            it.write(data, offset, n); offset += n
        }
        if (!admitted()) throw IOException("Saved-file selection no longer current")
    }
}

internal enum class ArtifactHandoff { OPEN, SHARE }
internal const val EXPORT_LEASE_MILLIS = 30 * 60 * 1000L
private data class ExportLease(val uri: Uri, val folder: File, val mime: String, val until: Long)
private val exportLeases = ConcurrentHashMap<String, ExportLease>()
private fun exportUri(uri: Uri) = uri.pathSegments.firstOrNull() == "mobile-exports"
private fun liveLease(uri: Uri): ExportLease? =
    exportLeases[uri.toString()]?.takeIf { it.until > SystemClock.elapsedRealtime() && it.folder.isDirectory }

/** Same existing non-exported provider, with only live explicitly prepared export URIs readable.
 * The filename remains original; MIME comes from verified local format checks, not its extension.
 * A process restart destroys this in-memory admission even before Activity cleanup runs. Camera
 * capture retains its preexisting independent selected-URI contract. */
class LuchFileProvider : FileProvider() {
    override fun getType(uri: Uri): String? =
        if (exportUri(uri)) liveLease(uri)?.mime ?: ArtifactFormat.UNKNOWN.mime else super.getType(uri)
    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor? {
        if (exportUri(uri) && liveLease(uri) == null) throw FileNotFoundException("Saved-file handoff expired")
        return super.openFile(uri, mode)
    }
    override fun query(uri: Uri, projection: Array<out String>?, selection: String?,
                       selectionArgs: Array<out String>?, sortOrder: String?): Cursor {
        if (exportUri(uri) && liveLease(uri) == null) throw SecurityException("Saved-file handoff expired")
        return super.query(uri, projection, selection, selectionArgs, sortOrder)
    }
}

internal data class PreparedShare(val intent: Intent, val uri: Uri, private val context: Context, private val directory: File) {
    fun limitRemaining(millis: Long): Boolean {
        if (millis <= 0) { discard(); return false }
        val now = SystemClock.elapsedRealtime()
        val lease = exportLeases.computeIfPresent(uri.toString()) { _, old ->
            old.copy(until = minOf(old.until, now + minOf(millis, EXPORT_LEASE_MILLIS)))
        }
        return lease != null && lease.until > now && directory.isDirectory
    }
    fun discard() {
        exportLeases.remove(uri.toString())
        runCatching { context.revokeUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION) }
        directory.deleteRecursively()
    }
}

internal fun prepareArtifactHandoff(context: Context, artifact: Artifact, action: ArtifactHandoff,
                                    leaseMillis: Long = EXPORT_LEASE_MILLIS): PreparedShare {
    val app = context.applicationContext
    require(safeArtifactName(artifact.filename) && leaseMillis in 1..EXPORT_LEASE_MILLIS)
    pruneLocalExports(app)
    val format = inspectArtifact(app, artifact).format
    val dir = File(app.cacheDir, "mobile-exports/${UUID.randomUUID()}")
    check(dir.mkdirs())
    var uri: Uri? = null
    try {
        val file = File(dir, artifact.filename)
        check(file.parentFile == dir)
        file.writeBytes(artifact.bytes())
        check(file.length() == artifact.size.toLong() && sha256(file.readBytes()) == artifact.localSha256)
        val exact = FileProvider.getUriForFile(app, "${app.packageName}.exports", file).also { uri = it }
        val lease = ExportLease(exact, dir, format.mime, SystemClock.elapsedRealtime() + leaseMillis)
        exportLeases[exact.toString()] = lease
        val intent = when (action) {
            ArtifactHandoff.OPEN -> Intent(Intent.ACTION_VIEW).setDataAndType(exact, format.mime)
            ArtifactHandoff.SHARE -> Intent(Intent.ACTION_SEND).setType(format.mime).putExtra(Intent.EXTRA_STREAM, exact)
        }.apply {
            clipData = ClipData.newRawUri(artifact.filename, exact)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        return PreparedShare(intent, exact, app, dir)
    } catch (x: Exception) {
        uri?.let { exportLeases.remove(it.toString()); runCatching { app.revokeUriPermission(it, Intent.FLAG_GRANT_READ_URI_PERMISSION) } }
        dir.deleteRecursively()
        throw x
    }
}
internal fun prepareArtifactShare(context: Context, artifact: Artifact) =
    prepareArtifactHandoff(context, artifact, ArtifactHandoff.SHARE)
internal fun prepareArtifactOpen(context: Context, artifact: Artifact) =
    prepareArtifactHandoff(context, artifact, ArtifactHandoff.OPEN)

internal fun artifactShareIntent(context: Context, artifact: Artifact): Intent = prepareArtifactShare(context, artifact).intent

internal fun artifactSaveIntent(artifact: Artifact, format: ArtifactFormat): Intent =
    Intent(Intent.ACTION_CREATE_DOCUMENT).setType(format.mime).addCategory(Intent.CATEGORY_OPENABLE)
        .putExtra(Intent.EXTRA_TITLE, artifact.filename)

internal fun pruneLocalExports(context: Context, now: Long = SystemClock.elapsedRealtime()) {
    val root = File(context.cacheDir, "mobile-exports")
    exportLeases.values.filter { it.folder.parentFile == root && it.until <= now }.forEach { lease ->
        exportLeases.remove(lease.uri.toString())
        runCatching { context.revokeUriPermission(lease.uri, Intent.FLAG_GRANT_READ_URI_PERMISSION) }
        lease.folder.deleteRecursively()
    }
}

internal fun clearLocalExports(context: Context) {
    // Narrow, app-owned ephemeral export cache only. Never delete a user's chosen destination.
    val root = File(context.cacheDir, "mobile-exports")
    exportLeases.values.filter { it.folder.parentFile == root }.forEach { lease ->
        exportLeases.remove(lease.uri.toString())
        runCatching { context.revokeUriPermission(lease.uri, Intent.FLAG_GRANT_READ_URI_PERMISSION) }
    }
    // Revoke any surviving URI from an interrupted previous process (the provider also denies it).
    root.listFiles()?.filter { it.isDirectory }?.forEach { dir ->
        dir.listFiles()?.filter { it.isFile && safeArtifactName(it.name) }?.forEach { file ->
            runCatching {
                val uri = FileProvider.getUriForFile(context, "${context.packageName}.exports", file)
                context.revokeUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
        }
    }
    root.deleteRecursively()
}
