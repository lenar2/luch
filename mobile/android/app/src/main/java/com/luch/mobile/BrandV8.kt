package com.luch.mobile

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontSynthesis
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.net.URI

/** Approved Pearl R6, byte/outline sources recorded in mobile/contracts/brand-tokens-v8.json.
 * The current brand has no approved dark variant. Never inherit OS wallpaper colors. */
internal object LuchBrand {
    val ink = Color(0xff0b2930)
    val primary = Color(0xff143c43)
    val accent = Color(0xff286e70)
    val muted = Color(0xff46636a)
    val paper = Color(0xfff3f7f5)
    val glow = Color(0xffe0eeea)
    val white = Color(0xffffffff)
    val line = Color(0xffccdcd6)
    val soft = Color(0xffeaf3f1)
    val logoAccent = Color(0xff77a6aa) // decoration, not a foreground text color
    val principal = FontWeight(550)
    val family = FontFamily(Font(R.font.inter_400, FontWeight.Normal), Font(R.font.inter_550, principal))
    val colors = lightColorScheme(
        primary = primary, onPrimary = white, primaryContainer = soft, onPrimaryContainer = ink,
        secondary = accent, onSecondary = white, secondaryContainer = glow, onSecondaryContainer = ink,
        tertiary = accent, onTertiary = white, tertiaryContainer = soft, onTertiaryContainer = ink,
        background = paper, onBackground = ink, surface = white, onSurface = ink,
        surfaceVariant = soft, onSurfaceVariant = muted, outline = muted, outlineVariant = line,
        surfaceTint = Color.Transparent, inverseSurface = primary, inverseOnSurface = white, inversePrimary = glow,
        surfaceBright = white, surfaceDim = glow, surfaceContainerLowest = white, surfaceContainerLow = paper,
        surfaceContainer = soft, surfaceContainerHigh = glow, surfaceContainerHighest = line,
    )
    private fun TextStyle.brand(heading: Boolean = false) = copy(
        fontFamily = family, fontWeight = if (heading) principal else FontWeight.Normal, fontSynthesis = FontSynthesis.None)
    private val base = Typography()
    val type = Typography(
        displayLarge = base.displayLarge.brand(true), displayMedium = base.displayMedium.brand(true), displaySmall = base.displaySmall.brand(true),
        headlineLarge = base.headlineLarge.brand(true), headlineMedium = base.headlineMedium.brand(true).copy(fontSize = 28.sp, lineHeight = 34.sp),
        headlineSmall = base.headlineSmall.brand(true),
        titleLarge = base.titleLarge.brand(true), titleMedium = base.titleMedium.brand(true), titleSmall = base.titleSmall.brand(true),
        bodyLarge = base.bodyLarge.brand(), bodyMedium = base.bodyMedium.brand(), bodySmall = base.bodySmall.brand(),
        labelLarge = base.labelLarge.brand(true), labelMedium = base.labelMedium.brand(true), labelSmall = base.labelSmall.brand(),
    )
}

@Composable internal fun LuchTheme(content: @Composable () -> Unit) =
    MaterialTheme(colorScheme = LuchBrand.colors, typography = LuchBrand.type, content = content)

/** These are the current existing canonical public entry links, not a native guest/auth API.
 * Nothing is added to their query or sent to them automatically. */
internal fun existingGuestEntry(locale: HomeLocale): URI =
    URI(HomeOrigin.CANONICAL.url + if (locale == HomeLocale.RU) "/ru/" else "/")
internal fun existingWebSignIn(locale: HomeLocale): URI =
    URI("${HomeOrigin.CANONICAL.url}/browser-bridge-v1/oauth/consent?entry=home&lang=${locale.wire}")
internal fun existingGuestBrowser(locale: HomeLocale): URI =
    URI("${HomeOrigin.CANONICAL.url}/home/guest-browser/?lang=${locale.wire}")

internal data class FirstUseCopy(val question: String, val descriptor: String, val exampleTitle: String, val example: String)
internal fun firstUseCopy(locale: HomeLocale) = if (locale == HomeLocale.RU)
    FirstUseCopy("Что поручим LUCH?", "Ваш ИИ для реальных дел", "Сравнить инструменты для PDF",
        "Сравни пять актуальных бесплатных способов объединить, сжать и отредактировать PDF. Проверь официальные страницы, ограничения, локальную обработку и требования входа. Не загружай никаких личных файлов.")
else FirstUseCopy("What can LUCH do for you?", "Your AI for real work", "Compare PDF tools",
    "Compare five currently available free ways to merge, compress and edit PDF files. Verify official limits, local processing and sign-in requirements. Do not upload personal files.")

/** An example belongs to the currently visible pre-sign-in editor, never a signed-in
 * conversation. Include the workspace epoch and the exact selected locale/section. */
internal data class FirstIntentEntryOwner(val epoch: Long, val session: NativeSessionState)
internal fun firstIntentEntryOwner(session: NativeSessionState, workspace: WorkspaceState): FirstIntentEntryOwner? =
    if (session.stage in setOf(SessionStage.GUEST, SessionStage.SIGN_IN_REQUIRED) && session.proof == null &&
        workspace.account == null && workspace.selectedConversation == null) FirstIntentEntryOwner(workspace.epoch, session) else null

/** Identity, not structural equality, distinguishes two openings for the same text. */
internal class FirstIntentExampleRequest(val owner: FirstIntentEntryOwner, val revision: Long, val example: String)

/** A one-shot presentation of a deliberately selected example, not a send or auth action.
 * The retained ViewModel can finish an interrupted reveal in the new Activity after rotation. */
internal class FirstIntentExampleReview(val owner: FirstIntentEntryOwner, val revision: Long, val example: String,
                                        val editorGeneration: Long)

/** A pre-sign-in editor is volatile in the retained Activity ViewModel, separate from any
 * owned workspace. Only the exact successful fixture return may move it to a verified editor.
 * Example confirmation is retained on configuration change, not persisted to disk. */
internal class FirstIntentDraft {
    private val mutableText = MutableStateFlow("")
    val text = mutableText.asStateFlow()
    private val mutableExample = MutableStateFlow<FirstIntentExampleRequest?>(null)
    val exampleRequest = mutableExample.asStateFlow()
    private val mutableReview = MutableStateFlow<FirstIntentExampleReview?>(null)
    val exampleReview = mutableReview.asStateFlow()
    // A confirmed replacement starts a fresh, unfocused inner editor at the first line.
    // Unlike the text revision or review identity, this key never changes on ordinary edits,
    // blank fills, identical-example review, dismissals or presentation acknowledgement.
    private val mutableEditorGeneration = MutableStateFlow(0L)
    val editorGeneration = mutableEditorGeneration.asStateFlow()
    private var revision = 0L
    private var attempt: Pair<String, String>? = null
    fun edit(value: String) {
        if (value == text.value) return
        invalidateExample(); revision++; mutableText.value = value
    }
    /** A blank editor can use the shortcut, identical text needs no rewrite, and an
     * existing meaningful draft is not overwritten by selecting the example.
     * Only a successful deliberate selection requests review of the filled editor. */
    fun chooseExample(observedOwner: FirstIntentEntryOwner?, observedText: String, currentOwner: FirstIntentEntryOwner?) {
        if (observedOwner == null || observedOwner != currentOwner || observedText != text.value || mutableExample.value != null) return
        val example = firstUseCopy(observedOwner.session.selection.locale).example
        when {
            observedText == example -> presentExample(observedOwner, example)
            observedText.isBlank() -> { edit(example); presentExample(observedOwner, example) }
            else -> {
                mutableReview.value = null
                mutableExample.value = FirstIntentExampleRequest(observedOwner, revision, example)
            }
        }
    }
    fun replaceExample(request: FirstIntentExampleRequest, currentOwner: FirstIntentEntryOwner?): Boolean {
        if (mutableExample.value !== request) return false
        invalidateExample()
        if (request.owner != currentOwner || request.revision != revision) return false
        edit(request.example)
        mutableEditorGeneration.value++
        presentExample(request.owner, request.example)
        return true
    }
    fun dismissExample(request: FirstIntentExampleRequest) {
        if (mutableExample.value === request) invalidateExample()
    }
    fun reconcileExample(owner: FirstIntentEntryOwner?) {
        if (mutableExample.value?.let { it.owner != owner } == true) mutableExample.value = null
        if (mutableReview.value?.let { it.owner != owner } == true) mutableReview.value = null
    }
    private fun presentExample(owner: FirstIntentEntryOwner, example: String) {
        mutableReview.value = FirstIntentExampleReview(owner, revision, example, editorGeneration.value)
    }
    fun reviewCurrent(review: FirstIntentExampleReview, currentOwner: FirstIntentEntryOwner?): Boolean =
        mutableReview.value === review && review.owner == currentOwner && review.revision == revision &&
            review.editorGeneration == editorGeneration.value && text.value == review.example && mutableExample.value == null
    fun finishReview(review: FirstIntentExampleReview, currentOwner: FirstIntentEntryOwner?): Boolean {
        if (!reviewCurrent(review, currentOwner)) return false
        mutableReview.value = null
        return true
    }
    fun invalidateExample() { mutableExample.value = null; mutableReview.value = null }
    fun started(start: NativeStart) { invalidateExample(); attempt = start.state to text.value }
    fun returned(state: String?, verified: Boolean): String? {
        val previous = attempt ?: return null
        if (state != previous.first) return null
        attempt = null
        if (!verified) return null
        edit("")
        return previous.second.takeIf(String::isNotBlank)
    }
    fun cancel() { invalidateExample(); attempt = null }
    fun clear() { cancel(); edit("") }
}
