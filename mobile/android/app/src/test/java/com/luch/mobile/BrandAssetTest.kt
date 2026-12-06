package com.luch.mobile

import android.content.Context
import android.graphics.BitmapFactory
import androidx.compose.ui.graphics.toArgb
import androidx.core.content.res.ResourcesCompat
import androidx.test.core.app.ApplicationProvider
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import kotlin.math.pow

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class BrandAssetTest {
    private val context get() = ApplicationProvider.getApplicationContext<Context>()
    @Test fun exactBundledOriginalRasterFontsLicenseAndActualAndroidFontWeight() {
        val contract = Json.parseToJsonElement(javaClass.getResourceAsStream("/brand-tokens-v8.json")!!.use { it.readBytes().decodeToString() }).jsonObject
        val source = contract.getValue("source").jsonObject
        val type = contract.getValue("typography").jsonObject
        fun expected(o: JsonObject, key: String) = o.getValue(key).jsonPrimitive.content
        fun raw(id: Int) = context.resources.openRawResource(id).use { it.readBytes() }
        assertEquals(expected(source, "androidRasterSha256"), sha256(raw(R.drawable.luch_wordmark)))
        assertEquals(expected(type, "androidStatic400Sha256"), sha256(raw(R.font.inter_400)))
        assertEquals(expected(type, "androidStatic550Sha256"), sha256(raw(R.font.inter_550)))
        assertEquals(expected(type, "licenseSha256"), sha256(context.assets.open("inter-ofl.txt").use { it.readBytes() }))
        val raster = BitmapFactory.decodeResource(context.resources, R.drawable.luch_wordmark)
        assertEquals(512, raster.width); assertEquals(512, raster.height)
        assertEquals(400, ResourcesCompat.getFont(context, R.font.inter_400)!!.weight)
        assertEquals(550, ResourcesCompat.getFont(context, R.font.inter_550)!!.weight)
        assertEquals(550, LuchBrand.principal.weight)
        assertEquals(400, LuchBrand.type.bodyLarge.fontWeight!!.weight)
        assertEquals(550, LuchBrand.type.headlineMedium.fontWeight!!.weight)
    }

    @Test fun actualPaletteMatchesSharedTokensAndNormalTextContrast() {
        val values = mapOf("paper" to LuchBrand.paper, "glow" to LuchBrand.glow, "surface" to LuchBrand.white,
            "content" to LuchBrand.ink, "muted" to LuchBrand.muted, "primaryAction" to LuchBrand.primary,
            "interactive" to LuchBrand.accent, "line" to LuchBrand.line, "soft" to LuchBrand.soft,
            "logoAccentDecorativeOnly" to LuchBrand.logoAccent)
        val contract = Json.parseToJsonElement(javaClass.getResourceAsStream("/brand-tokens-v8.json")!!.use { it.readBytes().decodeToString() }).jsonObject
        val colors = contract.getValue("colors").jsonObject
        values.forEach { (name, value) ->
            assertEquals(colors.getValue(name).jsonPrimitive.content, String.format("#%06X", value.toArgb() and 0xffffff))
        }
        fun luminance(argb: Int): Double {
            fun channel(shift: Int): Double {
                val value = (argb shr shift and 0xff) / 255.0
                return if (value <= .04045) value / 12.92 else ((value + .055) / 1.055).pow(2.4)
            }
            return .2126 * channel(16) + .7152 * channel(8) + .0722 * channel(0)
        }
        for ((fg, bg) in listOf(LuchBrand.ink to LuchBrand.paper, LuchBrand.white to LuchBrand.primary,
            LuchBrand.accent to LuchBrand.white, LuchBrand.muted to LuchBrand.paper,
            LuchBrand.muted to LuchBrand.glow, LuchBrand.ink to LuchBrand.soft)) {
            val a = luminance(fg.toArgb()); val b = luminance(bg.toArgb())
            assertTrue((maxOf(a,b) + .05)/(minOf(a,b) + .05) >= 4.5)
        }
    }
}
