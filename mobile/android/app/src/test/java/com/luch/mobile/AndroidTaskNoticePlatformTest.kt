package com.luch.mobile

import android.Manifest
import android.app.Application
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Intent
import android.net.Uri
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class AndroidTaskNoticePlatformTest {
    private val one = "1".repeat(32)
    private val two = "2".repeat(32)
    private val final = nativeObservation(phase = ObservedPhase.COMPLETED, file = true)

    @Test fun sdk35RuntimeDenialAndAppNotificationSwitchPreventRealSystemPosts() {
        val app = ApplicationProvider.getApplicationContext<Application>()
        val manager = app.getSystemService(NotificationManager::class.java)
        val platform = AndroidTaskNoticePlatform(app, SessionActivity::class.java)
        shadowOf(app).denyPermissions(Manifest.permission.POST_NOTIFICATIONS)
        assertFalse(platform.permitted(HomeLocale.RU))
        assertFalse(platform.post(NoticeReservation(one, final), HomeLocale.RU))
        assertTrue(manager.activeNotifications.isEmpty())
        shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
        assertTrue(platform.permitted(HomeLocale.RU))
        shadowOf(manager).setNotificationsEnabled(false)
        assertFalse(platform.permitted(HomeLocale.RU))
        assertFalse(platform.post(NoticeReservation(one, final), HomeLocale.RU))
        assertTrue(manager.activeNotifications.isEmpty())
        shadowOf(manager).setNotificationsEnabled(true)
        assertTrue(platform.post(NoticeReservation(one, final), HomeLocale.RU))
        assertEquals(1, manager.activeNotifications.size)
    }

    @Test fun disabledSystemChannelIsNotReenabledByExplicitLocaleChange() {
        val app = ApplicationProvider.getApplicationContext<Application>()
        shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
        val manager = app.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(TASK_NOTICE_CHANNEL, "Disabled", NotificationManager.IMPORTANCE_NONE))
        val platform = AndroidTaskNoticePlatform(app, SessionActivity::class.java)
        assertFalse(platform.permitted(HomeLocale.RU))
        assertFalse(platform.post(NoticeReservation(one, final), HomeLocale.EN))
        assertTrue(manager.activeNotifications.isEmpty())
    }

    @Test fun realNotificationChannelImmutableUniquePendingIntentsAndPrivateLocalizedContent() {
        val app = ApplicationProvider.getApplicationContext<Application>()
        shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
        val manager = app.getSystemService(NotificationManager::class.java)
        val platform = AndroidTaskNoticePlatform(app, SessionActivity::class.java)
        assertTrue(platform.post(NoticeReservation(one, final), HomeLocale.RU))
        assertTrue(platform.post(NoticeReservation(two, chatObservation(ObservedPhase.COMPLETED)), HomeLocale.EN))
        val posted = manager.activeNotifications.associateBy { it.tag }
        val a = posted.getValue(TASK_NOTICE_TAG + one).notification
        val b = posted.getValue(TASK_NOTICE_TAG + two).notification
        assertEquals(TASK_NOTICE_CHANNEL, a.channelId)
        assertEquals(Notification.VISIBILITY_PRIVATE, a.visibility)
        assertTrue(a.flags and Notification.FLAG_AUTO_CANCEL != 0)
        assertTrue(a.flags and Notification.FLAG_ONLY_ALERT_ONCE != 0)
        assertEquals("Luch · Задача завершена", a.extras.getCharSequence(Notification.EXTRA_TITLE).toString())
        assertEquals("Luch · Reply saved", b.extras.getCharSequence(Notification.EXTRA_TITLE).toString())
        for (notice in listOf(a, b)) {
            val text = notice.extras.getCharSequence(Notification.EXTRA_TEXT).toString()
            assertFalse(text.contains(TASK_ACTIVE) || text.contains("fixture-a") || text.contains("synthetic"))
            assertTrue(shadowOf(notice.contentIntent).isImmutable)
            assertTrue(shadowOf(notice.contentIntent).isActivity)
            val intent = shadowOf(notice.contentIntent).savedIntent
            assertEquals(SessionActivity::class.java.name, intent.component!!.className)
            assertNull(intent.extras); assertNull(intent.clipData)
        }
        assertNotEquals(a.contentIntent, b.contentIntent)
        assertEquals(one, taskNoticeToken(shadowOf(a.contentIntent).savedIntent))
        assertEquals(two, taskNoticeToken(shadowOf(b.contentIntent).savedIntent))
        // Even a fill-in Intent cannot alter the explicit immutable saved-result token.
        a.contentIntent.send(app, 0, Intent().setData(Uri.parse("luch-mobile-notice://local/$two")))
        val delivered = shadowOf(app).nextStartedActivity
        assertEquals(one, taskNoticeToken(delivered))
        manager.notify("unrelated", TASK_NOTICE_ID, a)
        platform.cancelExcept(setOf(two))
        assertEquals(setOf(TASK_NOTICE_TAG + two, "unrelated"), manager.activeNotifications.map { it.tag }.toSet())
        platform.dismiss(two)
        assertEquals(setOf("unrelated"), manager.activeNotifications.map { it.tag }.toSet())
    }

    @Test fun onlyExactOpaqueExplicitTapFormatIsParsedNoUrlOrForeignPathIsAdmitted() {
        val app = ApplicationProvider.getApplicationContext<Application>()
        assertEquals(one, taskNoticeToken(taskNoticeIntent(app, SessionActivity::class.java, one)))
        for (raw in listOf("https://luchone.com/home/?task=$one", "luch-mobile-notice://other/$one",
            "luch-mobile-notice://local/$one?account=a", "luch-mobile-notice://local/$one#x",
            "luch-mobile-notice://local/%31${one.drop(1)}", "luch-mobile-notice://local/../$one")) {
            assertNull(taskNoticeToken(Intent(TASK_NOTICE_ACTION, Uri.parse(raw))))
        }
        assertNull(taskNoticeToken(Intent(Intent.ACTION_VIEW, Uri.parse("luch-mobile-notice://local/$one"))))
        assertNull(taskNoticeToken(Intent(TASK_NOTICE_ACTION).setType("text/plain").setDataAndType(Uri.parse("luch-mobile-notice://local/$one"), "text/plain")))
    }
}
