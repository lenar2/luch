package com.luch.mobile

import org.junit.Assert.*
import org.junit.Test

internal fun sharedArtifactSamples() = parseArtifactSamples(
    ArtifactFormatTest::class.java.getResourceAsStream("/artifacts-v6-fixture.json")!!.bufferedReader().use { it.readText() })

class ArtifactFormatTest {
    @Test fun exactSharedSyntheticPngPdfAndUnicodeDocumentBytesHaveExpectedBounds() {
        val samples = sharedArtifactSamples()
        val png = samples.single { it.key == "png" }
        assertEquals(PngInfo(64, 32), staticPng(png.data)); assertTrue(pdfContainer(samples.single { it.key == "pdf" }.data))
        assertEquals("Exact saved notes — Луч\nSecond line\n", plainDocument(samples.single { it.key == "text" }.data, "fixture-notes.txt")!!.value)
        assertNull(staticPng(samples.single { it.key == "unknown" }.data))
        assertEquals(6, samples.size)
    }
    @Test fun pngRequiresStaticContainerCrcBoundedDimensionsAndCompleteEnd() {
        val original = sharedArtifactSamples().single { it.key == "png" }.data
        assertNull(staticPng(original.copyOf(original.size - 1)))
        assertNull(staticPng(original + byteArrayOf(0)))
        val broken = original.copyOf().apply { this[45] = (this[45].toInt() xor 1).toByte() }
        assertNull(staticPng(broken))
        val wrongHeader = original.copyOf().apply { this[16] = 0x7f }
        assertNull(staticPng(wrongHeader))
        assertNull(staticPng(byteArrayOf(1, 2, 3)))
        assertEquals(4, previewSample(4096, 4096)); assertEquals(1, previewSample(64, 32))
        assertEquals(1536 to 768, previewDimensions(4096, 2048))
    }
    @Test fun textRequiresSafePlainUtf8AndPreviewIsBoundedWithoutChangingOriginal() {
        assertNull(plainDocument(byteArrayOf(0, 1, 2), "bad.txt"))
        assertNull(plainDocument(byteArrayOf(0xc3.toByte(), 0x28), "broken.txt"))
        assertNull(plainDocument("<html>test</html>".encodeToByteArray(), "page.html"))
        val text = "a".repeat(PREVIEW_TEXT_CHARS + 31)
        val preview = plainDocument(text.encodeToByteArray(), "document.md")!!
        assertEquals(PREVIEW_TEXT_CHARS, preview.value.length); assertTrue(preview.truncated)
        assertEquals("Пример", plainDocument("\uFEFFПример".encodeToByteArray(), "a.txt")!!.value)
        assertFalse(pdfContainer("%PDF-1.4 malformed".encodeToByteArray()))
    }
    @Test fun artifactIdentityAndLocalChecksumRejectUnsafeNameOrOversizedBytes() {
        val id = sharedArtifactSamples().first().id("fixture-a")
        for (name in listOf("../a.pdf", "a/b.png", "a\\b.txt", "..")) {
            try { Artifact(id, name, byteArrayOf(1)); fail("unsafe filename admitted") } catch (_: IllegalArgumentException) {}
        }
        try { Artifact(id, "big.bin", ByteArray(ARTIFACT_MAX + 1)); fail("oversized") } catch (_: IllegalArgumentException) {}
        val file = Artifact(id, "a.bin", byteArrayOf(0, 1, -1))
        val copy = file.bytes(); copy[0] = 4
        assertArrayEquals(byteArrayOf(0, 1, -1), file.bytes()); assertEquals(sha256(file.bytes()), file.localSha256)
    }
}
