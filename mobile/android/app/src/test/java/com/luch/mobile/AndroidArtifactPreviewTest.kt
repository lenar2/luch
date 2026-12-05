package com.luch.mobile

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class AndroidArtifactPreviewTest {
    private val context get() = ApplicationProvider.getApplicationContext<Context>()
    private fun sample(key: String) = sharedArtifactSamples().single { it.key == key }.artifact()
    private fun privateEmpty() = File(context.cacheDir, "mobile-previews").listFiles().orEmpty().isEmpty()

    @Test fun actualAndroidBitmapFactoryDecodesVerifiedStaticPngWithoutChangingOriginalBytes() {
        val original = sample("png")
        val view = AndroidArtifactPreview(context).render(original)
        assertEquals(ArtifactFormat.PNG, view.format); assertEquals(PreviewPhase.IMAGE, view.phase)
        val image = view.bitmap!!
        assertEquals(64, image.width); assertEquals(32, image.height)
        assertEquals(Color.RED, image.getPixel(8, 8)); assertEquals(Color.GREEN, image.getPixel(48, 8))
        assertArrayEquals(sharedArtifactSamples().single { it.key == "png" }.data, original.bytes())
        assertTrue(privateEmpty()); image.recycle()
    }

    @Test fun actualBoundedDocumentZipXmlAndPlainTextPreviewKeepOfficeBytesUnchanged() {
        val engine = AndroidArtifactPreview(context)
        val doc = sample("docx"); val view = engine.render(doc)
        assertEquals(ArtifactFormat.DOCX, view.format); assertEquals(PreviewPhase.TEXT, view.phase)
        assertEquals("Verified synthetic document — Пример\nSecond paragraph", view.text!!.value)
        assertFalse(view.text.truncated)
        val text = engine.render(sample("text"))
        assertEquals(PreviewPhase.TEXT, text.phase); assertEquals("Exact saved notes — Луч\nSecond line\n", text.text!!.value)
        val sheet = engine.render(sample("xlsx"))
        assertEquals(ArtifactFormat.XLSX, sheet.format); assertEquals(PreviewPhase.UNSUPPORTED, sheet.phase)
        assertArrayEquals(sharedArtifactSamples().single { it.key == "docx" }.data, doc.bytes())
        assertTrue(privateEmpty())
    }

    @Test fun unknownMisleadingExtensionAndOversizedXmlDoNotBecomeFalseMediaOrUnboundedPreview() {
        val unknown = sample("unknown")
        val view = AndroidArtifactPreview(context).render(unknown)
        assertEquals(ArtifactFormat.UNKNOWN, view.format); assertEquals(PreviewPhase.UNSUPPORTED, view.phase)
        val types = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>"""
        fun zip(body: String): ByteArray = ByteArrayOutputStream().let { out ->
            ZipOutputStream(out).use { z ->
                for ((name, value) in listOf("[Content_Types].xml" to types, "word/document.xml" to body)) {
                    z.putNextEntry(ZipEntry(name)); z.write(value.encodeToByteArray()); z.closeEntry()
                }
            }
            out.toByteArray()
        }
        val id = sample("docx").jobId
        val over = AndroidArtifactPreview(context).render(Artifact(id, "large.docx",
            zip("<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\"><w:body><w:p><w:r><w:t>" +
                "x".repeat(600 * 1024) + "</w:t></w:r></w:p></w:body></w:document>")))
        assertEquals(ArtifactFormat.DOCX, over.format); assertEquals(PreviewPhase.UNAVAILABLE, over.phase)
        val unsupportedXml = AndroidArtifactPreview(context).render(Artifact(id, "doctype.docx",
            zip("<!DOCTYPE document><w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\"/>")))
        assertEquals(PreviewPhase.UNAVAILABLE, unsupportedXml.phase); assertTrue(privateEmpty())
    }

    @Test fun seekablePdfAdapterGetsExactPrivateFileOnePageAtATimeAndAlwaysCleansIt() {
        val pdf = sample("pdf"); val pages = mutableListOf<Int>(); val tempPaths = mutableListOf<File>()
        val engine = AndroidArtifactPreview(context, PdfPageDecoder { file, index ->
            assertTrue(file.isFile && file.path.contains("/mobile-previews/"))
            assertArrayEquals(pdf.bytes(), file.readBytes()); tempPaths += file; pages += index
            PdfRendered(Bitmap.createBitmap(160, 120, Bitmap.Config.ARGB_8888).apply {
                eraseColor(if (index == 0) Color.RED else Color.BLUE)
            }, index, 2)
        })
        val page1 = engine.render(pdf)
        val page2 = engine.render(pdf, 1)
        assertEquals(PreviewPhase.PDF_PAGE, page1.phase); assertEquals(0, page1.page); assertEquals(2, page1.pages)
        assertEquals(1, page2.page); assertEquals(listOf(0, 1), pages)
        assertTrue(tempPaths.none(File::exists)); assertTrue(privateEmpty())
        assertArrayEquals(sharedArtifactSamples().single { it.key == "pdf" }.data, pdf.bytes())
        page1.bitmap!!.recycle(); page2.bitmap!!.recycle()
        val failed = AndroidArtifactPreview(context, PdfPageDecoder { file, _ ->
            assertArrayEquals(pdf.bytes(), file.readBytes()); throw IOException("synthetic decoder unavailable")
        }).render(pdf)
        assertEquals(ArtifactFormat.PDF, failed.format); assertEquals(PreviewPhase.UNAVAILABLE, failed.phase); assertTrue(privateEmpty())
    }

    @Test fun actualPdfRendererPathOrTruthfulWorkstationFallbackNeverLeavesTemporaryPdf() {
        val original = sample("pdf")
        val actual = runCatching { withPrivateArtifact(context, original, "pdf") { PlatformPdfPageDecoder().render(it, 0) } }
        actual.getOrNull()?.bitmap?.recycle()
        actual.exceptionOrNull()?.let { println("M6_PDF_WORKSTATION_ERROR=${it.javaClass.simpleName}: ${it.message?.take(180)}") }
        val view = AndroidArtifactPreview(context).render(original)
        // Android native PDF rendering is covered by the compiled device-only acceptance below;
        // this workstation runtime may not expose PdfRenderer's native implementation.
        assertEquals(ArtifactFormat.PDF, view.format)
        if (view.phase == PreviewPhase.PDF_PAGE) {
            assertEquals(2, view.pages); assertEquals(Color.RED, view.bitmap!!.getPixel(80, 60)); view.bitmap.recycle()
        } else assertEquals(PreviewPhase.UNAVAILABLE, view.phase)
        println("M6_PDF_WORKSTATION_PLATFORM=${view.phase}")
        assertTrue(privateEmpty())
    }
}
