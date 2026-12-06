package com.luch.mobile

import android.content.res.Configuration
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** Baseline probe: exact M10 production source, before the M11 layout change. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeVoiceTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class M10FirstUseProbe : BrandVisualHarness() {
    @Test fun baselineActual320Ru200PercentPrincipalActionGeometry() {
        val config = Configuration(app.resources.configuration).apply { fontScale = 2f }
        app.resources.updateConfiguration(config, app.resources.displayMetrics)
        app.vault.write(AuthDisk(selection = HomeSelection(locale = HomeLocale.RU)))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val ui = Ui(parent.get(), 320, 720)
            ui.waitFor("RU M10 first editor") { ui.tag("first-intent-editor") != null && ui.tag("guest-web-entry") != null }
            assertEquals(2f, parent.get().resources.configuration.fontScale)
            fun measure(name: String) {
                val viewport = ui.tag("first-use")!!.boundsInRoot
                val action = ui.tag("guest-web-entry")!!
                val editor = ui.tag("first-intent-editor")!!
                val mark = ui.tag("luch-full-wordmark")!!
                val required = (action.positionInRoot.y + action.size.height - viewport.bottom).coerceAtLeast(0f)
                println("M10_BASELINE $name viewport=$viewport editorY=${editor.positionInRoot.y} editorH=${editor.size.height} " +
                    "ctaY=${action.positionInRoot.y} ctaH=${action.size.height} visibleH=${action.boundsInRoot.height} " +
                    "scrollNeeded=$required mark=${mark.size.width}x${mark.size.height} visibleMark=${mark.boundsInRoot.height}")
                assertTrue("baseline CTA not fully inside initial viewport", required > 0f)
                assertEquals(108, mark.size.width); assertEquals(108, mark.size.height)
                ui.raster("m11-before-$name-ru-320x720-font200")
            }
            measure("empty")
            ui.edit("first-intent-editor", "Проверь сайт LUCH.\nДай краткий ответ 🌿")
            ui.scrollBy(-2000f)
            assertEquals("Проверь сайт LUCH.\nДай краткий ответ 🌿", ui.editable("first-intent-editor"))
            measure("draft")
            assertEquals(0, app.home.sends); assertNull(app.vault.read().saved)
        } finally { parent.pause().stop().destroy(); app.vault.erase() }
    }
}
