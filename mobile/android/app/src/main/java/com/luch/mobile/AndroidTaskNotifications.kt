package com.luch.mobile

import android.Manifest
import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.ContextCompat

internal const val TASK_NOTICE_CHANNEL = "luch.saved-task-updates.v5"
internal const val TASK_NOTICE_ACTION = "com.luch.mobile.OPEN_SAVED_TASK"
internal const val TASK_NOTICE_ID = 5001
internal const val TASK_NOTICE_TAG = "luch-task-v5:"
private const val NOTICE_LINK = "luch-mobile-notice://local/"

/** Not a public web/app link; this explicit Intent carries only an opaque, privately recorded token. */
internal fun taskNoticeIntent(context: Context, activity: Class<out Activity>, token: String): Intent {
    require(REQUEST_ID.matches(token))
    return Intent(context, activity).setAction(TASK_NOTICE_ACTION).setData(Uri.parse(NOTICE_LINK + token))
        .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
}
internal fun taskNoticeToken(intent: Intent?): String? {
    if (intent?.action != TASK_NOTICE_ACTION || intent.type != null) return null
    val value = intent.dataString ?: return null
    return value.removePrefix(NOTICE_LINK).takeIf { value == NOTICE_LINK + it && REQUEST_ID.matches(it) }
}

internal fun notificationRuntimeGranted(context: Context): Boolean =
    Build.VERSION.SDK_INT < 33 || ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) ==
        PackageManager.PERMISSION_GRANTED

internal fun taskNotificationSettings(context: Context) = Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
    .putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName).putExtra(Settings.EXTRA_CHANNEL_ID, TASK_NOTICE_CHANNEL)

/** API 26+ system channel, Android 13+ runtime opt-in, no service, receiver, SDK push or background job. */
internal class AndroidTaskNoticePlatform(context: Context, private val activity: Class<out Activity>) : TaskNoticePlatform {
    private val app = context.applicationContext
    private val manager = app.getSystemService(NotificationManager::class.java)
    private var channelLocale: HomeLocale? = null

    private fun channel(locale: HomeLocale) {
        if (channelLocale == locale && manager.getNotificationChannel(TASK_NOTICE_CHANNEL) != null) return
        val ru = locale == HomeLocale.RU
        manager.createNotificationChannel(NotificationChannel(TASK_NOTICE_CHANNEL,
            if (ru) "Статусы задач Luch" else "Luch task updates", NotificationManager.IMPORTANCE_DEFAULT).apply {
            description = if (ru) "Сохранённые результаты, замеченные приложением" else "Saved results observed by the app"
            lockscreenVisibility = Notification.VISIBILITY_PRIVATE
        })
        channelLocale = locale
    }

    override fun permitted(locale: HomeLocale): Boolean {
        channel(locale)
        return notificationRuntimeGranted(app) && manager.areNotificationsEnabled() &&
            manager.getNotificationChannel(TASK_NOTICE_CHANNEL)?.importance?.let { it != NotificationManager.IMPORTANCE_NONE } == true
    }

    override fun post(reservation: NoticeReservation, locale: HomeLocale): Boolean {
        if (!permitted(locale)) return false
        val target = reservation.observation
        require(target.terminal)
        val ru = locale == HomeLocale.RU
        val title = when {
            target.phase == ObservedPhase.CANCELLED -> if (ru) "Задача отменена" else "Task cancelled"
            target.kind == ResultKind.CHAT -> if (ru) "Сохранён ответ" else "Reply saved"
            else -> if (ru) "Задача завершена" else "Task finished"
        }
        val pending = PendingIntent.getActivity(app, 0, taskNoticeIntent(app, activity, reservation.token),
            PendingIntent.FLAG_IMMUTABLE)
        // Even the public lock-screen content has no account/task ID, message, file name or result text.
        val n = Notification.Builder(app, TASK_NOTICE_CHANNEL)
            .setSmallIcon(R.drawable.ic_task_notice)
            .setContentTitle("Luch · " + title)
            .setContentText(if (target.kind == ResultKind.CHAT || target.file) {
                if (ru) "Открыть сохранённый результат" else "Open the saved result"
            } else {
                if (ru) "Открыть сохранённый статус" else "Open the saved status"
            })
            .setContentIntent(pending)
            .setCategory(Notification.CATEGORY_STATUS)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .setOnlyAlertOnce(true)
            .setAutoCancel(true)
            .build()
        return try {
            manager.notify(TASK_NOTICE_TAG + reservation.token, TASK_NOTICE_ID, n)
            true
        } catch (_: SecurityException) { false }
    }

    override fun cancelExcept(tokens: Set<String>) {
        manager.activeNotifications.filter {
            it.id == TASK_NOTICE_ID && it.tag?.startsWith(TASK_NOTICE_TAG) == true &&
                it.tag.removePrefix(TASK_NOTICE_TAG) !in tokens
        }.forEach { manager.cancel(it.tag, it.id) }
    }
    override fun dismiss(token: String) {
        if (REQUEST_ID.matches(token)) manager.cancel(TASK_NOTICE_TAG + token, TASK_NOTICE_ID)
    }
}
