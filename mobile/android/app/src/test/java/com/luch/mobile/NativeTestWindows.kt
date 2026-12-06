package com.luch.mobile

import android.app.Dialog
import android.view.View
import android.view.ViewGroup
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.InternalComposeUiApi
import androidx.compose.ui.platform.ViewRootForTest
import org.robolectric.shadows.ShadowDialog

/** Host-only layout driver for genuine Android dialog windows. The old Activity-only test
 * root cannot see a native Dialog; never synthesize its controls into the Activity tree. */
@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
internal object NativeTestWindows {
    fun root(view: View): ViewRootForTest? {
        if (view is ViewRootForTest) return view
        if (view is ViewGroup) for (i in 0 until view.childCount) root(view.getChildAt(i))?.let { return it }
        return null
    }
    fun dialog(): Dialog? = ShadowDialog.getShownDialogs().lastOrNull { dialog ->
        dialog.isShowing && dialog.window?.decorView?.let(::root) != null
    }
    fun activeRoot(activity: View): ViewRootForTest? = dialog()?.window?.decorView?.let(::root) ?: root(activity)
    fun layoutDialog(width: Int, height: Int) {
        val decor = dialog()?.window?.decorView ?: return
        decor.measure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.AT_MOST),
            View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.AT_MOST))
        decor.layout(0, 0, decor.measuredWidth.coerceIn(1, width), decor.measuredHeight.coerceIn(1, height))
        root(decor)?.measureAndLayoutForTest()
    }
}
