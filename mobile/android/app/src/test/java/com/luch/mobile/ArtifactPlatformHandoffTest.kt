package com.luch.mobile

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import androidx.core.content.FileProvider
import androidx.core.content.IntentCompat
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowSystemClock
import java.io.File
import java.io.IOException
import java.time.Duration
import java.util.UUID

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class ArtifactPlatformHandoffTest {
    private val context get() = ApplicationProvider.getApplicationContext<Context>()
    private fun sample(key: String) = sharedArtifactSamples().single { it.key == key }.artifact()
    private fun assertReadOnly(intent: Intent, uri: Uri, mime: String) {
        assertEquals("content", uri.scheme); assertEquals(mime, intent.type); assertEquals(uri, intent.clipData!!.getItemAt(0).uri)
        assertEquals(Intent.FLAG_GRANT_READ_URI_PERMISSION, intent.flags and
            (Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION or
                Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION or Intent.FLAG_GRANT_PREFIX_URI_PERMISSION))
        assertEquals(mime, context.contentResolver.getType(uri))
    }

    @Test fun exactOriginalPngPdfDocxOpenAndShareThroughExistingReadOnlyContentUris() {
        refreshFixtureProvider(context)
        try {
            for (key in listOf("png", "pdf", "docx", "text", "xlsx", "unknown")) {
                val file = sample(key)
                val expected = sharedArtifactSamples().single { it.key == key }.format
                val share = prepareArtifactShare(context, file)
                assertEquals(Intent.ACTION_SEND, share.intent.action)
                val uri = IntentCompat.getParcelableExtra(share.intent, Intent.EXTRA_STREAM, Uri::class.java)!!
                assertReadOnly(share.intent, uri, expected.mime)
                assertArrayEquals(file.bytes(), context.contentResolver.openInputStream(uri)!!.use { it.readBytes() })
                context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)!!.use {
                    assertTrue(it.moveToFirst()); assertEquals(file.filename, it.getString(0)); assertEquals(file.size.toLong(), it.getLong(1))
                }
                val open = prepareArtifactOpen(context, file)
                assertEquals(Intent.ACTION_VIEW, open.intent.action); assertReadOnly(open.intent, open.intent.data!!, expected.mime)
                assertArrayEquals(file.bytes(), context.contentResolver.openInputStream(open.uri)!!.use { it.readBytes() })
                assertNotEquals(share.uri, open.uri)
                assertEquals(file.filename, artifactSaveIntent(file, expected).getStringExtra(Intent.EXTRA_TITLE))
                assertEquals(expected.mime, artifactSaveIntent(file, expected).type)
                share.discard(); open.discard()
            }
            assertTrue(File(context.cacheDir, "mobile-exports").listFiles().orEmpty().isEmpty())
        } finally { clearLocalExports(context) }
    }

    @Test fun expiredDiscardedOrPreviousProcessUriCannotReadResidualFileAndCleanupIsNarrow() {
        refreshFixtureProvider(context)
        val unrelated = File(context.cacheDir, "unrelated-fixture.txt").apply { writeText("keep") }
        try {
            val own = prepareArtifactShare(context, sample("png"))
            pruneLocalExports(context, Long.MAX_VALUE)
            assertTrue(runCatching { context.contentResolver.openInputStream(own.uri)!!.use { it.readBytes() } }.isFailure)
            val dir = File(context.cacheDir, "mobile-exports/${UUID.randomUUID()}").apply { mkdirs() }
            val orphan = File(dir, "orphan.pdf").apply { writeBytes(sample("pdf").bytes()) }
            val uri = FileProvider.getUriForFile(context, "${context.packageName}.exports", orphan)
            assertTrue(orphan.exists())
            // No current process lease, even if an old OS grant is still around.
            assertTrue(runCatching { context.contentResolver.openInputStream(uri)!!.use { it.readBytes() } }.isFailure)
            val another = prepareArtifactOpen(context, sample("docx"))
            clearLocalExports(context)
            assertFalse(orphan.exists()); assertTrue(unrelated.exists())
            assertTrue(runCatching { context.contentResolver.openInputStream(another.uri)!!.use { it.readBytes() } }.isFailure)
        } finally { clearLocalExports(context); unrelated.delete() }
    }

    @Test fun leaseTightenedToKnownSessionExpiryDeniesReadBeforeAnyForegroundCleanup() {
        refreshFixtureProvider(context)
        val handoff = prepareArtifactOpen(context, sample("png"))
        try {
            assertTrue(handoff.limitRemaining(1_000))
            ShadowSystemClock.advanceBy(Duration.ofSeconds(2))
            assertTrue(runCatching { context.contentResolver.openInputStream(handoff.uri)!!.use { it.readBytes() } }.isFailure)
            pruneLocalExports(context)
            assertTrue(File(context.cacheDir, "mobile-exports").listFiles().orEmpty().isEmpty())
        } finally { handoff.discard(); clearLocalExports(context) }
    }

    @Test fun cancelledOrSwitchedSaveBeforeWritingDoesNotModifyExplicitChosenDestination() {
        refreshFixtureProvider(context)
        val destination = prepareArtifactShare(context, sample("unknown"))
        try {
            val before = context.contentResolver.openInputStream(destination.uri)!!.use { it.readBytes() }
            try { saveArtifact(context.contentResolver, destination.uri, sample("pdf")) { false }; fail("stale destination written") }
            catch (_: IOException) { }
            assertArrayEquals(before, context.contentResolver.openInputStream(destination.uri)!!.use { it.readBytes() })
            saveArtifact(context.contentResolver, destination.uri, sample("pdf")) { true }
            assertArrayEquals(sample("pdf").bytes(), context.contentResolver.openInputStream(destination.uri)!!.use { it.readBytes() })
        } finally { destination.discard(); clearLocalExports(context) }
    }
}
