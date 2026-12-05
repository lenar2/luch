package com.luch.mobile

import android.content.Intent
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class PlatformSessionAcceptance {
    @Test fun currentHomeWebEntryIsSystemBrowserOnlyWithExactExplicitLanguageAndSection() {
        val context = ApplicationProvider.getApplicationContext<android.content.Context>()
        for (locale in HomeLocale.entries) for (section in MobileDestination.entries) {
            val selection = HomeSelection(section, locale)
            val intent = existingHomeBrowserIntent(selection)
            assertEquals(Intent.ACTION_VIEW, intent.action)
            assertTrue(intent.hasCategory(Intent.CATEGORY_BROWSABLE)); assertNull(intent.component); assertNull(intent.`package`)
            assertEquals("https", intent.data!!.scheme); assertEquals("luch.lenarsalimov.ru", intent.data!!.host)
            assertEquals("/home/", intent.data!!.path)
            assertEquals(locale.wire, intent.data!!.getQueryParameter("lang")); assertEquals(section.homeSection, intent.data!!.fragment)
            assertNull(intent.extras); assertNull(intent.clipData)
        }
        val approved = NativeStart("s".repeat(43), "x".repeat(43), HomeSelection(MobileDestination.ACCOUNT, HomeLocale.RU))
        val start = fixtureBrowserIntent(context, approved)
        assertEquals(approved, parseFixtureStart(start))
        val info = context.packageManager.getActivityInfo(start.component!!, 0)
        assertFalse(info.exported)
        assertEquals(false, context.packageManager.getActivityInfo(android.content.ComponentName(context, FixtureActivity::class.java), 0).exported)
    }
}
