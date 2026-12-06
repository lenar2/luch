package com.luch.mobile

import android.graphics.BitmapFactory
import android.os.Build
import androidx.core.content.res.ResourcesCompat
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

/** Compiled for actual physical device verification, separate from author JVM raster. */
@RunWith(AndroidJUnit4::class)
class BrandDeviceAcceptance {
    @Test fun installedFullWordmarkAndNativeInterStaticFonts() {
        val ctx = InstrumentationRegistry.getInstrumentation().targetContext
        val png = BitmapFactory.decodeResource(ctx.resources, R.drawable.luch_wordmark)
        assertEquals(512, png.width); assertEquals(512, png.height)
        val normal = ResourcesCompat.getFont(ctx, R.font.inter_400)!!
        val principal = ResourcesCompat.getFont(ctx, R.font.inter_550)!!
        if (Build.VERSION.SDK_INT >= 28) {
            assertEquals(400, normal.weight)
            assertEquals(550, principal.weight)
        }
        assertEquals("0cd22d0b3c4275623aa4a3e989e8285b153c55813daf059f9b7b641366afbdea",
            sha256(ctx.resources.openRawResource(R.font.inter_400).use { it.readBytes() }))
        assertEquals("853607d7173cd3e153e0e7e93a503d3f8817a01f910e6bcbb6ec15353246b6cd",
            sha256(ctx.resources.openRawResource(R.font.inter_550).use { it.readBytes() }))
    }
}
