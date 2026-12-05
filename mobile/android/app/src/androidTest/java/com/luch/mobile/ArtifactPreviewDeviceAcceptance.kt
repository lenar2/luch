package com.luch.mobile

import android.content.Context
import android.graphics.Color
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/** Actual device-only Android framework PNG/PdfRenderer/ZIP acceptance (compiled, not claimed executed on host). */
@RunWith(AndroidJUnit4::class)
class ArtifactPreviewDeviceAcceptance {
    @Test fun actualNativePdfRendererTwoPagesAndPngPixelsExactOwnedFixture() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val fixtures = fixtureArtifactSamples(context)
        val engine = AndroidArtifactPreview(context)
        val pdf = fixtures.single { it.key == "pdf" }.artifact()
        val a = engine.render(pdf, 0); val b = engine.render(pdf, 1)
        assertEquals(PreviewPhase.PDF_PAGE, a.phase); assertEquals(PreviewPhase.PDF_PAGE, b.phase)
        assertEquals(2, a.pages); assertEquals(1, b.page)
        assertEquals(160, a.bitmap!!.width); assertEquals(120, a.bitmap.height)
        assertEquals(Color.RED, a.bitmap.getPixel(80, 60)); assertEquals(Color.BLUE, b.bitmap!!.getPixel(80, 60))
        a.bitmap.recycle(); b.bitmap.recycle()
        val png = engine.render(fixtures.single { it.key == "png" }.artifact())
        assertEquals(PreviewPhase.IMAGE, png.phase); assertEquals(Color.RED, png.bitmap!!.getPixel(8, 8)); png.bitmap.recycle()
        val doc = engine.render(fixtures.single { it.key == "docx" }.artifact())
        assertEquals("Verified synthetic document — Пример\nSecond paragraph", doc.text!!.value)
        assertTrue(File(context.cacheDir, "mobile-previews").listFiles().orEmpty().isEmpty())
    }
}
