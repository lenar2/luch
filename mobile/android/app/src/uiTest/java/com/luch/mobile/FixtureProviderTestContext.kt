package com.luch.mobile

import android.content.Context
import android.content.pm.PackageManager
import androidx.core.content.FileProvider

/** Reattach the declared test provider to the current app instance. Robolectric uses
 * a different data directory per test while AndroidX may retain a static path strategy. */
internal fun refreshFixtureProvider(context: Context) {
    val info = context.packageManager.resolveContentProvider("${context.packageName}.exports", PackageManager.GET_META_DATA)!!
    FileProvider().attachInfo(context, info)
}
