package com.luch.mobile

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import android.util.Xml
import org.xmlpull.v1.XmlPullParser
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction
import java.util.UUID
import java.util.zip.CRC32
import java.util.zip.ZipFile
import kotlin.math.max
import kotlin.math.roundToInt

// Keep the verified original unchanged. These are local display bounds, not a new server limit.
internal const val PREVIEW_SIDE = 1536
internal const val PREVIEW_TEXT_CHARS = 48_000
private const val PNG_MAX_SIDE = 4096 // current A37 candidate's static PNG bounds
private const val ZIP_ENTRY_MAX = 1024
private const val XML_MAX = 512 * 1024
private val PNG_SIGNATURE = byteArrayOf(0x89.toByte(), 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a)
private val PNG_DEPTHS = mapOf(0 to setOf(1, 2, 4, 8, 16), 2 to setOf(8, 16), 3 to setOf(1, 2, 4, 8),
    4 to setOf(8, 16), 6 to setOf(8, 16))

internal data class PngInfo(val width: Int, val height: Int)
private fun u32(b: ByteArray, offset: Int) = ByteBuffer.wrap(b, offset, 4).int.toLong() and 0xffffffffL
private fun ByteArray.starts(prefix: ByteArray) = size >= prefix.size && prefix.indices.all { this[it] == prefix[it] }

/** Match A37's bounded static PNG container admission locally; additionally use Android's actual decoder. */
internal fun staticPng(bytes: ByteArray): PngInfo? {
    if (bytes.size !in 45..ARTIFACT_MAX || !bytes.starts(PNG_SIGNATURE) || u32(bytes, 8) != 13L ||
        String(bytes, 12, 4, Charsets.US_ASCII) != "IHDR") return null
    val width = u32(bytes, 16); val height = u32(bytes, 20)
    if (width !in 1L..PNG_MAX_SIDE.toLong() || height !in 1L..PNG_MAX_SIDE.toLong() ||
        (bytes[24].toInt() and 255) !in PNG_DEPTHS[bytes[25].toInt() and 255].orEmpty() ||
        bytes[26].toInt() != 0 || bytes[27].toInt() != 0 || bytes[28].toInt() !in 0..1) return null
    var cursor = 8; var pixels = false
    repeat(1024) {
        if (cursor + 12 > bytes.size) return null
        val length = u32(bytes, cursor)
        val end = cursor.toLong() + 12 + length
        if (end > bytes.size) return null
        val name = String(bytes, cursor + 4, 4, Charsets.US_ASCII)
        if (name in setOf("acTL", "fcTL", "fdAT") || name == "IHDR" && cursor != 8) return null
        val crcOffset = cursor + 8 + length.toInt()
        val checksum = CRC32().apply { update(bytes, cursor + 4, 4 + length.toInt()) }.value
        if (checksum != u32(bytes, crcOffset)) return null
        if (name == "IEND") return if (pixels && length == 0L && end == bytes.size.toLong())
            PngInfo(width.toInt(), height.toInt()) else null
        if (name == "IDAT" && length > 0) pixels = true
        cursor = end.toInt()
    }
    return null
}

internal fun previewSample(width: Int, height: Int): Int {
    require(width > 0 && height > 0)
    var sample = 1
    while ((max(width, height).toLong() + sample - 1) / sample > PREVIEW_SIDE) sample *= 2
    return sample
}

internal fun previewDimensions(width: Int, height: Int): Pair<Int, Int> {
    require(width in 1..16384 && height in 1..16384)
    val scale = minOf(1.0, PREVIEW_SIDE.toDouble() / max(width, height))
    return max(1, (width * scale).roundToInt()) to max(1, (height * scale).roundToInt())
}

internal fun pdfContainer(bytes: ByteArray): Boolean {
    if (bytes.size !in 16..ARTIFACT_MAX) return false
    val head = String(bytes, 0, minOf(8, bytes.size), Charsets.US_ASCII)
    if (!Regex("%PDF-(1\\.[0-7]|2\\.0)").matches(head)) return false
    // EOF marker of a saved PDF, not merely a supplied .pdf filename.
    val tail = String(bytes, maxOf(0, bytes.size - 1024), minOf(bytes.size, 1024), Charsets.ISO_8859_1)
    return tail.trimEnd(' ', '\t', '\r', '\n', '\u000c', '\u0000').endsWith("%%EOF")
}

internal data class PreviewText(val value: String, val truncated: Boolean)
private fun clippedText(text: String): PreviewText {
    var stop = minOf(text.length, PREVIEW_TEXT_CHARS)
    if (stop < text.length && stop > 0 && text[stop - 1].isHighSurrogate()) stop--
    return PreviewText(text.substring(0, stop), stop < text.length)
}
internal fun plainDocument(bytes: ByteArray, filename: String): PreviewText? {
    if (filename.substringAfterLast('.', "").lowercase() !in setOf("txt", "md", "csv", "tsv", "json", "log")) return null
    if (bytes.size > ARTIFACT_MAX) return null
    val decoded = try {
        Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString().removePrefix("\uFEFF")
    } catch (_: Exception) { return null }
    if (decoded.any { it.isISOControl() && it !in setOf('\n', '\r', '\t') }) return null
    return clippedText(decoded)
}

private fun privatePreviewRoot(context: Context) = File(context.cacheDir, "mobile-previews")
internal fun clearPrivatePreviews(context: Context) { privatePreviewRoot(context).deleteRecursively() }

/** Seekable private copy for OS PDF/ZIP readers; no provider root, URI, grant or persistent copy. */
internal fun <T> withPrivateArtifact(context: Context, artifact: Artifact, suffix: String, action: (File) -> T): T {
    require(suffix in setOf("pdf", "zip"))
    val folder = File(privatePreviewRoot(context), UUID.randomUUID().toString())
    check(folder.mkdirs())
    try {
        val path = File(folder, "input.$suffix")
        path.writeBytes(artifact.bytes())
        check(path.length() == artifact.size.toLong() && sha256(path.readBytes()) == artifact.localSha256)
        return action(path)
    } finally { folder.deleteRecursively() }
}

private val contentTypes = mapOf(
    "/word/document.xml" to (ArtifactFormat.DOCX to "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"),
    "/xl/workbook.xml" to (ArtifactFormat.XLSX to "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"),
    "/ppt/presentation.xml" to (ArtifactFormat.PPTX to "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"))
private const val CONTENT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
private val WORD_NS = setOf("http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "http://purl.oclc.org/ooxml/wordprocessingml/main")

private fun ZipFile.readBounded(name: String): ByteArray? {
    val entry = getEntry(name) ?: return null
    if (entry.isDirectory || entry.size !in 0L..XML_MAX.toLong()) return null
    return getInputStream(entry).use { input ->
        val out = ByteArrayOutputStream()
        val buffer = ByteArray(4096)
        while (true) {
            val n = input.read(buffer)
            if (n == -1) break
            if (out.size() + n > XML_MAX) return null
            out.write(buffer, 0, n)
        }
        out.toByteArray().takeIf { it.size.toLong() == entry.size }
    }
}

/** Only selected small XML members; never extract a ZIP, follow relationships, macros, or parse a DTD. */
private fun xmlTokens(bytes: ByteArray, consume: (XmlPullParser, Int) -> Unit) {
    val parser = Xml.newPullParser()
    parser.setFeature(XmlPullParser.FEATURE_PROCESS_NAMESPACES, true)
    parser.setFeature(XmlPullParser.FEATURE_PROCESS_DOCDECL, false)
    parser.setInput(ByteArrayInputStream(bytes), null)
    var count = 0
    while (true) {
        val event = parser.nextToken()
        if (event == XmlPullParser.END_DOCUMENT) break
        require(event != XmlPullParser.DOCDECL && ++count <= 200_000 && parser.depth <= 128)
        if (event == XmlPullParser.ENTITY_REF) require(parser.name in setOf("lt", "gt", "amp", "apos", "quot") ||
            parser.name?.startsWith("#") == true)
        consume(parser, event)
    }
}
internal data class OfficeInfo(val format: ArtifactFormat, val text: PreviewText?)
private fun wordText(bytes: ByteArray): PreviewText? {
    val out = StringBuilder()
    var textDepth = -1; var truncated = false; var root = false
    fun append(value: String) {
        val remaining = PREVIEW_TEXT_CHARS - out.length
        if (value.length > remaining) truncated = true
        if (remaining > 0) out.append(value.take(remaining))
    }
    return try {
        xmlTokens(bytes) { p, event ->
            if (event == XmlPullParser.START_TAG && p.depth == 1) {
                require(p.name == "document" && p.namespace in WORD_NS); root = true
            }
            if (event == XmlPullParser.START_TAG && p.namespace in WORD_NS) when (p.name) {
                "t" -> textDepth = p.depth
                "tab" -> append("\t")
                "br" -> append("\n")
            }
            if (textDepth >= 0 && event in setOf(XmlPullParser.TEXT, XmlPullParser.CDSECT, XmlPullParser.ENTITY_REF))
                append(p.text.orEmpty())
            if (event == XmlPullParser.END_TAG && p.namespace in WORD_NS) {
                if (p.name == "t" && p.depth == textDepth) textDepth = -1
                if (p.name == "p") append("\n")
            }
        }
        if (!root) null else PreviewText(out.toString().trimEnd(), truncated)
    } catch (_: Exception) { null }
}

internal fun inspectOffice(context: Context, file: Artifact): OfficeInfo? {
    if (!file.bytes().starts(byteArrayOf(0x50, 0x4b, 0x03, 0x04))) return null
    return try {
        withPrivateArtifact(context, file, "zip") { path ->
            ZipFile(path).use { zip ->
                if (zip.size() > ZIP_ENTRY_MAX) return@use null
                val names = zip.entries().asSequence().map { it.name }.toList()
                if (names.distinct().size != names.size) return@use null
                val types = zip.readBounded("[Content_Types].xml") ?: return@use null
                val found = mutableSetOf<Pair<String, ArtifactFormat>>()
                var root = false
                xmlTokens(types) { p, event ->
                    if (event == XmlPullParser.START_TAG && p.depth == 1) {
                        require(p.name == "Types" && p.namespace == CONTENT_NS); root = true
                    }
                    if (event == XmlPullParser.START_TAG && p.namespace == CONTENT_NS && p.name == "Override") {
                        val part = p.getAttributeValue(null, "PartName")
                        val spec = contentTypes[part]
                        if (spec != null && p.getAttributeValue(null, "ContentType") == spec.second)
                            found += part to spec.first
                    }
                }
                if (!root || found.size != 1) return@use null
                val (part, format) = found.single()
                if (zip.getEntry(part.removePrefix("/"))?.isDirectory != false) return@use null
                val text = if (format == ArtifactFormat.DOCX) zip.readBounded("word/document.xml")?.let(::wordText) else null
                OfficeInfo(format, text)
            }
        }
    } catch (_: Exception) { null }
}

internal data class ArtifactInspection(val format: ArtifactFormat, val png: PngInfo? = null, val text: PreviewText? = null)
internal fun inspectArtifact(context: Context, artifact: Artifact): ArtifactInspection {
    val bytes = artifact.bytes()
    staticPng(bytes)?.let { return ArtifactInspection(ArtifactFormat.PNG, png = it) }
    if (pdfContainer(bytes)) return ArtifactInspection(ArtifactFormat.PDF)
    inspectOffice(context, artifact)?.let { return ArtifactInspection(it.format, text = it.text) }
    plainDocument(bytes, artifact.filename)?.let { return ArtifactInspection(ArtifactFormat.TEXT, text = it) }
    return ArtifactInspection(ArtifactFormat.UNKNOWN)
}

internal enum class PreviewPhase { IMAGE, PDF_PAGE, TEXT, UNSUPPORTED, UNAVAILABLE }
internal data class ArtifactPresentation(val format: ArtifactFormat, val phase: PreviewPhase,
    val bitmap: Bitmap? = null, val text: PreviewText? = null, val page: Int = 0, val pages: Int = 0)
internal data class PdfRendered(val bitmap: Bitmap, val index: Int, val pages: Int)
internal fun interface PdfPageDecoder { fun render(file: File, index: Int): PdfRendered }

/** Actual platform PdfRenderer, one selected page at a time; it owns the seekable descriptor. */
internal class PlatformPdfPageDecoder : PdfPageDecoder {
    override fun render(file: File, index: Int): PdfRendered {
        val fd = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
        val renderer = try { PdfRenderer(fd) } catch (x: Throwable) { fd.close(); throw x }
        renderer.use { pdf ->
            val count = pdf.pageCount
            require(count > 0 && index in 0 until count)
            pdf.openPage(index).use { page ->
                val (w, h) = previewDimensions(page.width, page.height)
                val bitmap = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
                try {
                    bitmap.eraseColor(Color.WHITE)
                    val transform = Matrix().apply { setScale(w.toFloat() / page.width, h.toFloat() / page.height) }
                    page.render(bitmap, null, transform, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                    return PdfRendered(bitmap, index, count)
                } catch (x: Throwable) { bitmap.recycle(); throw x }
            }
        }
    }
}

internal class AndroidArtifactPreview(private val context: Context, private val pdf: PdfPageDecoder = PlatformPdfPageDecoder()) {
    /** Caller uses IO dispatcher; returned display derivative is never the exported file. */
    fun render(artifact: Artifact, page: Int = 0): ArtifactPresentation {
        val inspected = inspectArtifact(context, artifact)
        val kind = inspected.format
        return try {
            when (kind) {
                ArtifactFormat.PNG -> {
                    val info = checkNotNull(inspected.png)
                    val data = artifact.bytes()
                    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                    BitmapFactory.decodeByteArray(data, 0, data.size, bounds)
                    require(bounds.outWidth == info.width && bounds.outHeight == info.height && bounds.outMimeType == "image/png")
                    val opts = BitmapFactory.Options().apply {
                        inSampleSize = previewSample(info.width, info.height); inPreferredConfig = Bitmap.Config.ARGB_8888
                    }
                    val bitmap = BitmapFactory.decodeByteArray(data, 0, data.size, opts) ?: throw IOException("PNG decode failed")
                    if (bitmap.width !in 1..PREVIEW_SIDE || bitmap.height !in 1..PREVIEW_SIDE) {
                        bitmap.recycle(); throw IOException("PNG preview bounds")
                    }
                    ArtifactPresentation(kind, PreviewPhase.IMAGE, bitmap = bitmap)
                }
                ArtifactFormat.PDF -> withPrivateArtifact(context, artifact, "pdf") { path ->
                    val rendered = pdf.render(path, page)
                    if (rendered.index != page || rendered.pages <= page || rendered.bitmap.width !in 1..PREVIEW_SIDE ||
                        rendered.bitmap.height !in 1..PREVIEW_SIDE) {
                        rendered.bitmap.recycle(); throw IOException("PDF page bounds")
                    }
                    ArtifactPresentation(kind, PreviewPhase.PDF_PAGE, bitmap = rendered.bitmap, page = page, pages = rendered.pages)
                }
                ArtifactFormat.TEXT, ArtifactFormat.DOCX -> inspected.text?.let {
                    ArtifactPresentation(kind, PreviewPhase.TEXT, text = it)
                } ?: ArtifactPresentation(kind, PreviewPhase.UNAVAILABLE)
                else -> ArtifactPresentation(kind, PreviewPhase.UNSUPPORTED)
            }
        } catch (_: Exception) { ArtifactPresentation(kind, PreviewPhase.UNAVAILABLE) }
        // API is present on every supported device; a workstation test runtime may lack native PDF rendering.
        catch (_: LinkageError) { ArtifactPresentation(kind, PreviewPhase.UNAVAILABLE) }
    }
}

internal data class ArtifactPreviewState(val artifact: Artifact? = null, val loading: Boolean = false,
                                        val presentation: ArtifactPresentation? = null)
