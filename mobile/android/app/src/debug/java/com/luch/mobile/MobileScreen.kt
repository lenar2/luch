package com.luch.mobile

import android.view.Gravity
import android.view.WindowManager
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.focusable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.AccountCircle
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusProperties
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.LayoutCoordinates
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInRoot
import androidx.compose.ui.platform.ClipboardManager
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.invisibleToUser
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.isTraversalGroup
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.paneTitle
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.DialogWindowProvider
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlin.math.ceil
import kotlin.math.floor

private val LocalExplicitLocale = compositionLocalOf<HomeLocale?> { null }

internal data class SessionControls(
    val state: NativeSessionState, val onChoose: (HomeSelection) -> Unit, val onStart: () -> Unit,
    val onCancel: () -> Unit, val onRetry: () -> Unit, val onSignOut: () -> Unit, val onReset: () -> Unit,
    val onOpenWeb: () -> Unit, val webUnavailable: Boolean,
    val noticeAccess: NoticeAccess = NoticeAccess(), val staleNotice: Boolean = false,
    val onDismissNotice: () -> Unit = {}, val onEnableNotices: () -> Unit = {}, val onNoticeSettings: () -> Unit = {},
    val firstDraft: String = "", val onFirstDraft: (String) -> Unit = {}, val onOpenGuest: (Boolean) -> Unit = {},
    val firstEditorGeneration: Long = 0L,
    val onOpenGuestBrowser: () -> Unit = {},
    val exampleRequest: FirstIntentExampleRequest? = null, val onChooseExample: () -> Unit = {},
    val onReplaceExample: (FirstIntentExampleRequest) -> Boolean = { false },
    val onDismissExample: (FirstIntentExampleRequest) -> Unit = {}, val examplePending: () -> Boolean = { false },
    val exampleReview: FirstIntentExampleReview? = null,
    val exampleReviewCurrent: (FirstIntentExampleReview) -> Boolean = { false },
    val onExampleReviewPresented: (FirstIntentExampleReview) -> Unit = {},
    val onFillSignedInExample: (SignedInExampleAnchor) -> Boolean = { false },
    val onEditSignedInDraft: (SignedInEditorAnchor, String) -> Boolean = { _, _ -> false },
)
internal data class VoiceControls(
    val dictation: DictationPhase, val playback: PlaybackState,
    val onCancelDictation: () -> Unit, val onRead: (VoiceAnswerTicket) -> Unit,
    val onStopAnswer: (VoiceAnswerTicket) -> Unit, val onStopSpeech: () -> Unit, val onLegacyPage: (MobileDestination) -> Unit,
)
internal data class ReplyControls(
    val export: AnswerExportState,
    val ticket: (String, AnswerSurface, HomeLocale) -> VoiceAnswerTicket?,
    val onExport: (VoiceAnswerTicket, AnswerExportAction, String?) -> Unit,
)

/** Local, non-persisted modal ownership. Each opening is a distinct request, even on the same
 * route; a disposed dialog's callbacks cannot choose a conversation in a later opening. */
internal data class ConversationChooserOwner(val epoch: Long, val scope: String, val session: String, val locale: HomeLocale) {
    fun matches(state: WorkspaceState) = state.epoch == epoch && state.openedResult == null &&
        state.account?.let { it.journalScope == scope && it.coreReady && it.capabilities.chat } == true
}
internal class ConversationChooserRequest(val owner: ConversationChooserOwner)

/** Reviewing local files is another presentation of the current Chat editor, not a
 * transfer or a new draft. A closed window's retained actions cannot affect a later
 * presentation, even for the same account/route. */
private data class MediaReviewOwner(val editor: SignedInEditorAnchor, val scope: MediaScope?)
private class MediaReviewRequest(val owner: MediaReviewOwner)
private fun MediaDraftState.hasReview() = items.isNotEmpty() || busy || notice != MediaDraftNotice.NONE

/** Compose 1.7.8 SelectionContainer routes both its toolbar and keyboard copy through
 * LocalClipboardManager.setText. Do not let a cached selection bypass the owned-reply readback. */
@Suppress("DEPRECATION")
internal class SavedReplySelectionClipboard(private val requestCopy: (String) -> Unit) : ClipboardManager {
    private var attached = true
    override fun setText(annotatedString: AnnotatedString) { if (attached) requestCopy(annotatedString.text) }
    override fun getText(): AnnotatedString? = null
    fun detach() { attached = false }
}

@Composable
private fun t(en: String, ru: String): String =
    if ((LocalExplicitLocale.current?.wire ?: LocalConfiguration.current.locales[0].language) == "ru") ru else en
@Composable private fun displayedLocale() = LocalExplicitLocale.current ?:
    if (LocalConfiguration.current.locales[0].language == "ru") HomeLocale.RU else HomeLocale.EN

@Composable internal fun LuchWordmark(size: androidx.compose.ui.unit.Dp) {
    Image(painterResource(R.drawable.luch_wordmark), contentDescription = "LUCH",
        modifier = Modifier.size(size).clip(RoundedCornerShape(size * .18f)).testTag("luch-full-wordmark"),
        contentScale = ContentScale.Fit)
}

@Composable private fun destinationLabel(page: MobileDestination) = when (page) {
    MobileDestination.CHAT -> t("Chat", "Чат")
    MobileDestination.TASKS -> t("History", "История")
    MobileDestination.ACCOUNT -> t("Account", "Аккаунт")
}

@Composable private fun ShellHeader(signedIn: Boolean, page: MobileDestination, session: SessionControls?,
                                    busy: Boolean, enabled: Boolean, onChoose: (MobileDestination) -> Unit,
                                    onRefresh: () -> Unit, backgroundEnabled: Boolean = true) {
    val enlarged = LocalDensity.current.fontScale > 1.2f
    val compact = LocalConfiguration.current.screenWidthDp < 400 || enlarged
    val fullWidthTitle = signedIn && enlarged && LocalConfiguration.current.screenWidthDp < 400 && page != MobileDestination.CHAT
    Surface(color = LuchBrand.paper) {
        Column(Modifier.fillMaxWidth().statusBarsPadding().padding(horizontal = 16.dp, vertical = 6.dp)) {
            // The longer History/Account titles at large system text need a real full-width line,
            // not a broken word squeezed between the locale and toolbar actions.
            if (fullWidthTitle) Text(destinationLabel(page), style = MaterialTheme.typography.titleLarge,
                modifier = Modifier.fillMaxWidth().testTag("page-title"))
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                if (signedIn && !fullWidthTitle) Column(Modifier.weight(1f)) {
                    Text(destinationLabel(page), style = MaterialTheme.typography.titleLarge, maxLines = 2,
                        overflow = TextOverflow.Ellipsis, modifier = Modifier.testTag("page-title"))
                    if (!enlarged) Text(t("Offline fixture • synthetic data", "Локальный тест • синтетические данные"),
                        style = MaterialTheme.typography.labelSmall, color = LuchBrand.muted)
                } else Spacer(Modifier.weight(1f))
                if (session != null) TextButton(
                    onClick = { session.onChoose(session.state.selection.copy(locale = if (session.state.selection.locale == HomeLocale.RU) HomeLocale.EN else HomeLocale.RU)) },
                    enabled = backgroundEnabled,
                    modifier = Modifier.heightIn(min = 48.dp).semantics {
                        contentDescription = if (session.state.selection.locale == HomeLocale.RU) "English" else "Русский"
                    }.testTag("locale-switch")) { Text(t("РУ", "EN")) }
                if (!signedIn && session != null && session.state.stage in setOf(SessionStage.GUEST, SessionStage.SIGN_IN_REQUIRED, SessionStage.STORE_ERROR)) {
                    TextButton(onClick = session.onOpenWeb, enabled = backgroundEnabled, modifier = Modifier.heightIn(min = 48.dp).testTag("web-sign-in")) {
                        Text(t("Sign in on web", "Войти на сайте"))
                    }
                }
                if (signedIn) {
                    IconButton(onClick = onRefresh, enabled = enabled && backgroundEnabled, modifier = Modifier.testTag("refresh-workspace")) {
                        Icon(Icons.Default.Refresh, contentDescription = t("Refresh", "Обновить"))
                    }
                    if (page != MobileDestination.ACCOUNT) {
                        if (compact) IconButton(onClick = { onChoose(MobileDestination.ACCOUNT) }, enabled = backgroundEnabled, modifier = Modifier.testTag("profile")) {
                            Icon(Icons.Default.AccountCircle, contentDescription = t("Account", "Аккаунт"))
                        } else TextButton(onClick = { onChoose(MobileDestination.ACCOUNT) }, enabled = backgroundEnabled, modifier = Modifier.heightIn(min = 48.dp).testTag("profile")) {
                            Text(t("Account", "Аккаунт"))
                        }
                    }
                }
            }
            if (signedIn && enlarged) Text(t("Local test · synthetic data", "Локальный тест · тестовые данные"),
                style = MaterialTheme.typography.labelSmall, color = LuchBrand.muted,
                modifier = Modifier.fillMaxWidth().padding(bottom = 2.dp))
            if (signedIn && busy) LinearProgressIndicator(Modifier.fillMaxWidth().padding(top = 4.dp))
        }
    }
}

@Composable private fun MainDestination(page: MobileDestination, target: MobileDestination, onChoose: (MobileDestination) -> Unit,
                                       label: String, labelWidth: Dp, modifier: Modifier = Modifier, enabled: Boolean = true) {
    val selected = page == target
    val color = if (selected) LuchBrand.primary else LuchBrand.muted
    Column(modifier.heightIn(min = 60.dp).clip(RoundedCornerShape(18.dp))
        .background(if (selected) LuchBrand.glow else LuchBrand.paper)
        .selectable(selected, enabled = enabled, onClick = { onChoose(target) }, role = Role.Tab)
        .testTag("nav-${target.name.lowercase()}").padding(horizontal = 8.dp, vertical = 8.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
        Icon(if (target == MobileDestination.CHAT) Icons.Default.Edit else Icons.Default.List, null,
            tint = color, modifier = Modifier.size(22.dp))
        Text(label, modifier = Modifier.width(labelWidth), style = MaterialTheme.typography.labelLarge,
            color = color, textAlign = TextAlign.Center)
    }
}
@Composable private fun MainDestinations(page: MobileDestination, onChoose: (MobileDestination) -> Unit, wide: Boolean, enabled: Boolean = true) {
    val chat = destinationLabel(MobileDestination.CHAT)
    val history = destinationLabel(MobileDestination.TASKS)
    val style = MaterialTheme.typography.labelLarge
    val textMeasurer = rememberTextMeasurer()
    val density = LocalDensity.current
    fun widthFor(label: String): Dp {
        val px = textMeasurer.measure(AnnotatedString(label), style = style, softWrap = false, maxLines = 1).size.width
        return with(density) { px.toDp() } + 1.dp // keep glyph rounding room at the actual system scale
    }
    val chatWidth = widthFor(chat)
    val historyWidth = widthFor(history)
    // Keep the approved baseline rail/wordmark, but admit the whole longer localized word.
    // 32dp = both edges of the existing 8dp rail padding + 8dp tab padding.
    // This is a layout measurement, not a smaller text style or a destination/state change.
    val railWidth = maxOf(126.dp, maxOf(chatWidth, historyWidth) + 32.dp)
    Surface(color = LuchBrand.paper) {
        if (wide) Column(Modifier.width(railWidth).fillMaxHeight().navigationBarsPadding().selectableGroup()
            .testTag("main-navigation-rail").padding(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)) {
            LuchWordmark(100.dp)
            MainDestination(page, MobileDestination.CHAT, onChoose, chat, chatWidth, Modifier.fillMaxWidth(), enabled)
            MainDestination(page, MobileDestination.TASKS, onChoose, history, historyWidth, Modifier.fillMaxWidth(), enabled)
        } else Row(Modifier.fillMaxWidth().navigationBarsPadding().selectableGroup().testTag("main-navigation-bottom")
            .padding(horizontal = 12.dp, vertical = 4.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            MainDestination(page, MobileDestination.CHAT, onChoose, chat, chatWidth, Modifier.weight(1f), enabled)
            MainDestination(page, MobileDestination.TASKS, onChoose, history, historyWidth, Modifier.weight(1f), enabled)
        }
    }
}

@Composable private fun Details(tag: String, allowed: () -> Boolean = { true }, enabled: Boolean = true,
                                content: @Composable ColumnScope.() -> Unit) {
    var expanded by rememberSaveable { mutableStateOf(false) }
    Column {
        TextButton(onClick = { if (allowed()) expanded = !expanded }, enabled = enabled,
            modifier = Modifier.heightIn(min = 48.dp).testTag(tag)) {
            Text(if (expanded) t("Hide details", "Скрыть детали") else t("Details", "Детали"))
        }
        if (expanded) Column(Modifier.fillMaxWidth().background(LuchBrand.soft, MaterialTheme.shapes.medium).padding(10.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp), content = content)
    }
}
private fun providerLabel(provider: String) = if (provider == "chatgpt") "ChatGPT" else "Claude"
@Composable private fun humanSize(bytes: Long): String {
    val locale = java.util.Locale.forLanguageTag(displayedLocale().wire)
    return when {
        bytes < 1024 -> "$bytes " + t("B", "Б")
        bytes < 1024L * 1024 -> String.format(locale, "%.1f %s", bytes / 1024.0, t("KB", "КБ"))
        else -> String.format(locale, "%.1f %s", bytes / (1024.0 * 1024), t("MB", "МБ"))
    }
}

@Composable private fun formattedDate(seconds: Long?): String? {
    val locale = java.util.Locale.forLanguageTag(displayedLocale().wire)
    return seconds?.takeIf { it > 0 }?.let {
    runCatching { java.time.format.DateTimeFormatter.ofLocalizedDate(java.time.format.FormatStyle.MEDIUM)
        .withLocale(locale)
        .withZone(java.time.ZoneId.systemDefault()).format(java.time.Instant.ofEpochSecond(it)) }.getOrNull()
    }
}

@Composable
private fun notice(value: Notice): String = when (value) {
    Notice.NONE -> ""
    Notice.LOADING -> t("Loading your workspace…", "Открываем ваше пространство…")
    Notice.SIGN_IN_REQUIRED -> t("Session ended. Connect your account again.", "Сессия завершена. Подключите аккаунт снова.")
    Notice.NOT_LINKED -> t("Connect Core in Home.", "Подключите Core в Home.")
    Notice.DIFFERENT_ACCOUNT -> t("Core is linked to a different account.", "Core связан с другим аккаунтом.")
    Notice.READ_UNAVAILABLE -> t("Could not read the latest state. Try refresh.", "Не удалось получить состояние. Обновите.")
    Notice.CHOOSE_CONVERSATION -> t("Choose a device and conversation.", "Выберите устройство и чат.")
    Notice.NO_CONVERSATIONS -> t("No ready conversations.", "Нет готовых чатов.")
    Notice.MESSAGE_TOO_LARGE -> t("Text exceeds the current Home request size.", "Текст превышает текущий размер запроса Home.")
    Notice.MEDIA_NOT_UPLOADED -> t("Sending attachments isn’t available yet. Remove them to send text.", "Отправка вложений пока недоступна. Уберите их, чтобы отправить текст.")
    Notice.SEND_NOT_CONFIRMED -> t("Send not confirmed. Check history; do not resend.", "Отправка не подтверждена. Проверьте историю; повтор не выполнялся.")
    Notice.JOURNAL_UNAVAILABLE -> t("Could not save request identity. Nothing was sent.", "Не удалось сохранить ID запроса. Ничего не отправлено.")
    Notice.ACCEPTED -> t("Accepted by Core. Awaiting result.", "Принято Core. Ожидается результат.")
    Notice.RESULT_UNCONFIRMED -> t("Outcome not confirmed. You can read status again.", "Результат не подтверждён. Можно снова проверить статус.")
    Notice.FILE_UNAVAILABLE -> t("Verified file unavailable.", "Подтверждённый файл недоступен.")
    Notice.IMPORT_UNAVAILABLE -> t("Selected content could not be read.", "Не удалось прочитать выбранный материал.")
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun MobileScreen(
    state: WorkspaceState, workspace: Workspace, media: MediaDraftState, offered: ShareOffer?, deviceNotice: DeviceNotice,
    onAccount: (String?) -> Unit, onAcceptShare: () -> Unit, onDiscardShare: () -> Unit,
    onPhotos: () -> Unit, onFiles: () -> Unit, onCamera: (MediaOrigin) -> Unit,
    onRemoveMedia: (String) -> Unit, onCancelMedia: () -> Unit, onRetryMedia: () -> Unit, onDismissMediaFailure: () -> Unit,
    onDictate: () -> Unit, onSave: () -> Unit, onShare: () -> Unit, onOpen: () -> Unit,
    artifactPreview: ArtifactPreviewState, artifactExportBusy: Boolean, onPreviewPage: (Int) -> Unit,
    voice: VoiceControls,
    reply: ReplyControls,
    session: SessionControls? = null,
) {
    val selectedMedia = if (media.epoch == state.epoch && state.account != null) media else MediaDraftState()
    CompositionLocalProvider(LocalExplicitLocale provides session?.state?.selection?.locale) {
    LuchTheme {
        var legacyPage by rememberSaveable { mutableStateOf(MobileDestination.CHAT) }
        val page = session?.state?.selection?.section ?: legacyPage
        val signedIn = session == null || session.state.stage == SessionStage.SIGNED_IN
        val scope = rememberCoroutineScope()
        val identity = session?.state?.proof?.let {
            sha256((it.scopeKey + "\u0000" + it.sessionId).encodeToByteArray())
        } ?: if (session == null) "legacy-${state.epoch}" else null
        val locale = displayedLocale()
        val chooserOwner = state.account?.takeIf { signedIn && page == MobileDestination.CHAT &&
            state.openedResult == null && identity != null && it.coreReady && it.capabilities.chat }?.let {
            ConversationChooserOwner(state.epoch, it.journalScope, identity!!, locale)
        }
        val latestOwner by rememberUpdatedState(chooserOwner)
        var chooserRequest by remember { mutableStateOf<ConversationChooserRequest?>(null) }
        var restoreFocus by remember { mutableStateOf<ConversationChooserRequest?>(null) }
        val triggerFocus = remember { FocusRequester() }
        val activeChooser = chooserRequest?.takeIf { it.owner == chooserOwner && it.owner.matches(state) }
        val hasLocalFiles = selectedMedia.hasReview() || state.attachments.isNotEmpty()
        val mediaOwner = state.signedInEditorAnchor(locale)?.takeIf {
            signedIn && page == MobileDestination.CHAT
        }?.let { MediaReviewOwner(it, selectedMedia.scope) }
        val latestMediaOwner by rememberUpdatedState(mediaOwner)
        var mediaRequest by remember { mutableStateOf<MediaReviewRequest?>(null) }
        val activeMediaReview = mediaRequest?.takeIf { it.owner == mediaOwner && hasLocalFiles }
        val exampleOwner = session?.let { firstIntentEntryOwner(it.state, state) }
        val activeExample = session?.exampleRequest?.takeIf { it.owner == exampleOwner }
        val latestExample by rememberUpdatedState(activeExample)
        val latestSession by rememberUpdatedState(session)
        val latestExampleOwner by rememberUpdatedState(exampleOwner)
        var shellAlive by remember { mutableStateOf(true) }
        DisposableEffect(Unit) { onDispose { shellAlive = false } }
        val exampleFocus = remember { FocusRequester() }
        var restoreExampleFocus by remember { mutableStateOf<FirstIntentExampleRequest?>(null) }
        val keyboardController = LocalSoftwareKeyboardController.current
        val focusManager = LocalFocusManager.current
        // Live state, not the composition's old enabled boolean: a cached accessibility action
        // or already scheduled click cannot mutate the underlying shell while this dialog owns input.
        val backgroundAllowed: () -> Boolean = { shellAlive && chooserRequest == null && mediaRequest == null && latestSession?.examplePending?.invoke() != true }
        val backgroundEnabled = chooserRequest == null && mediaRequest == null && session?.exampleRequest == null
        fun mediaCurrent(request: MediaReviewRequest) = shellAlive && mediaRequest === request &&
            latestMediaOwner == request.owner &&
            workspace.state.value.signedInEditorAnchor(request.owner.editor.locale) == request.owner.editor
        LaunchedEffect(mediaOwner, hasLocalFiles) {
            // Return to the still-mounted composer only after the actual local state is
            // empty, not when a removal was requested. Invalid contexts never retain UI authority.
            if (mediaRequest?.owner != mediaOwner || !hasLocalFiles) mediaRequest = null
        }
        val openMediaReview: () -> Unit = {
            if (backgroundAllowed() && mediaOwner != null && latestMediaOwner == mediaOwner &&
                workspace.state.value.signedInEditorAnchor(mediaOwner.editor.locale) == mediaOwner.editor &&
                hasLocalFiles) mediaRequest = MediaReviewRequest(mediaOwner)
        }
        fun current(request: ConversationChooserRequest) = shellAlive && chooserRequest === request &&
            latestOwner == request.owner && request.owner.matches(workspace.state.value)
        fun completeExample(request: FirstIntentExampleRequest, replace: Boolean) {
            // A retained request can survive rotation, but callbacks from its destroyed Activity
            // or any earlier opening cannot. The ViewModel rechecks live owner and draft revision.
            if (!shellAlive || latestExample !== request) return
            if (replace && latestSession?.onReplaceExample?.invoke(request) == true) {
                // A successful replace owns a new review presentation; do not scroll back
                // to the old, now offscreen example trigger as on dismissal.
                restoreExampleFocus = null
            } else {
                if (!replace) latestSession?.onDismissExample?.invoke(request)
                restoreExampleFocus = request
            }
        }
        LaunchedEffect(activeExample) {
            if (activeExample != null) { keyboardController?.hide(); focusManager.clearFocus(force = true) }
        }
        LaunchedEffect(restoreExampleFocus, exampleOwner, backgroundEnabled) {
            val returning = restoreExampleFocus ?: return@LaunchedEffect
            if (returning.owner != exampleOwner) { restoreExampleFocus = null; return@LaunchedEffect }
            if (backgroundEnabled) {
                delay(16)
                if (restoreExampleFocus === returning && backgroundAllowed() && latestExampleOwner == returning.owner) {
                    exampleFocus.requestFocus()
                    restoreExampleFocus = null
                }
            }
        }
        fun dismiss(request: ConversationChooserRequest) {
            if (chooserRequest !== request) return
            val restore = current(request)
            chooserRequest = null
            if (restore) restoreFocus = request
        }
        LaunchedEffect(chooserOwner) {
            if (chooserRequest?.owner != chooserOwner) chooserRequest = null
            if (restoreFocus?.owner != chooserOwner) restoreFocus = null
        }
        LaunchedEffect(restoreFocus, chooserOwner, state.busy, backgroundEnabled) {
            val returning = restoreFocus ?: return@LaunchedEffect
            if (backgroundEnabled && !state.busy && returning.owner == chooserOwner && returning.owner.matches(workspace.state.value)) {
                // Allow the platform Dialog window to detach and return window focus first.
                delay(16)
                if (restoreFocus === returning && backgroundAllowed() && latestOwner == returning.owner) {
                    triggerFocus.requestFocus() // non-editor focus; do not reopen the IME
                    restoreFocus = null
                }
            }
        }
        val openChooser: () -> Unit = {
            val owner = latestOwner
            if (backgroundAllowed() && owner != null && owner.matches(workspace.state.value) && !workspace.state.value.busy) {
                restoreFocus = null
                chooserRequest = ConversationChooserRequest(owner)
            }
        }
        fun guarded(action: () -> Unit): () -> Unit = { if (backgroundAllowed()) action() }
        val shellSession = session?.copy(
            onChoose = { selection -> if (backgroundAllowed()) session.onChoose(selection) },
            onStart = guarded(session.onStart), onCancel = guarded(session.onCancel), onRetry = guarded(session.onRetry),
            onSignOut = guarded(session.onSignOut), onReset = guarded(session.onReset), onOpenWeb = guarded(session.onOpenWeb),
            onFirstDraft = { text -> if (backgroundAllowed()) session.onFirstDraft(text) },
            onOpenGuest = { copy -> if (backgroundAllowed()) session.onOpenGuest(copy) },
            onOpenGuestBrowser = guarded(session.onOpenGuestBrowser),
            onChooseExample = { if (backgroundAllowed()) { restoreExampleFocus = null; session.onChooseExample() } },
            exampleReviewCurrent = { review -> backgroundAllowed() && session.exampleReviewCurrent(review) },
            onExampleReviewPresented = { review -> if (backgroundAllowed()) session.onExampleReviewPresented(review) },
        )
        val choose: (MobileDestination) -> Unit = { p ->
            if (backgroundAllowed()) {
                if (session == null) {
                    if (legacyPage != p) workspace.advanceComposerContext()
                    voice.onLegacyPage(p); legacyPage = p
                }
                else session.onChoose(session.state.selection.copy(section = p))
            }
        }
        val fillSignedInExample: (SignedInExampleAnchor) -> Unit = { anchor ->
            if (backgroundAllowed()) {
                // Keep the observed session attached to this action; substituting the latest
                // handler would let an old owner's callback acquire the new owner's identity.
                if (session != null) session.onFillSignedInExample(anchor)
                else if (legacyPage == MobileDestination.CHAT) workspace.fillSignedInExample(anchor)
            }
        }
        val editSignedInDraft: (SignedInEditorAnchor, String) -> Unit = { anchor, text ->
            if (backgroundAllowed()) {
                // As with the example action, keep the session observed by this editor.
                // The live handler of a replacement editor is not its authority.
                if (session != null) session.onEditSignedInDraft(anchor, text)
                else if (legacyPage == MobileDestination.CHAT) workspace.editSignedInDraft(anchor, text)
            }
        }
        val guardedReply = reply.copy(onExport = { ticket, action, selected ->
            if (backgroundAllowed()) reply.onExport(ticket, action, selected)
        })
        val guardedVoice = voice.copy(onRead = { ticket -> if (backgroundAllowed()) voice.onRead(ticket) },
            onStopAnswer = { ticket -> if (backgroundAllowed()) voice.onStopAnswer(ticket) })
        val holder = rememberSaveableStateHolder()
        var previousIdentity by rememberSaveable { mutableStateOf<String?>(null) }
        LaunchedEffect(identity, signedIn, state.epoch) {
            if (identity != null && identity != previousIdentity) {
                previousIdentity?.let { old -> MobileDestination.entries.forEach { holder.removeState("$old:${it.name}:list"); holder.removeState("$old:${it.name}:detail") } }
                previousIdentity = identity
            } else if (!signedIn && state.account == null && session?.state?.stage !in setOf(SessionStage.STARTING, SessionStage.CHECKING)) {
                previousIdentity?.let { old -> MobileDestination.entries.forEach { holder.removeState("$old:${it.name}:list"); holder.removeState("$old:${it.name}:detail") } }
                previousIdentity = null
            }
        }
        BackHandler(enabled = backgroundEnabled && signedIn && page != MobileDestination.CHAT && state.openedResult == null) {
            choose(MobileDestination.CHAT)
        }
        BoxWithConstraints(Modifier.fillMaxSize().background(LuchBrand.paper)) {
        val wide = maxWidth >= 720.dp && maxHeight >= 480.dp
        val keyboard = WindowInsets.ime.getBottom(LocalDensity.current) > 0
        Scaffold(modifier = if (backgroundEnabled) Modifier else Modifier.clearAndSetSemantics { invisibleToUser() },
            containerColor = LuchBrand.paper, contentWindowInsets = WindowInsets(0, 0, 0, 0),
            topBar = {
                ShellHeader(signedIn, page, shellSession, state.busy, signedIn && !state.busy && state.account != null,
                    choose, { if (backgroundAllowed()) {
                        if (session == null) scope.launch { if (backgroundAllowed()) workspace.refresh() } else session.onRetry()
                    } }, backgroundEnabled)
            }, bottomBar = {
                if (signedIn && !wide && !keyboard) MainDestinations(page, choose, false, backgroundEnabled)
            }) { contentPadding ->
            Row(Modifier.fillMaxSize().padding(contentPadding)) {
            if (signedIn && wide) MainDestinations(page, choose, true, backgroundEnabled)
            Box(Modifier.weight(1f).fillMaxHeight().imePadding()
                .then(if (!signedIn || wide || keyboard) Modifier.navigationBarsPadding() else Modifier)
                .then(if (!signedIn) Modifier.background(Brush.verticalGradient(listOf(LuchBrand.glow, LuchBrand.paper, LuchBrand.paper))) else Modifier),
                contentAlignment = Alignment.TopCenter) {
                Column(Modifier.widthIn(max = 760.dp).fillMaxWidth().fillMaxHeight().padding(horizontal = 16.dp)) {
                    val n = if (deviceNotice == DeviceNotice.DICTATION_UNAVAILABLE)
                        t("System dictation is unavailable. You can still type.", "Системная диктовка недоступна. Можно ввести текст.")
                    else if (deviceNotice == DeviceNotice.CAPTURE_UNAVAILABLE)
                        t("System camera is unavailable. Choose an existing file instead.", "Системная камера недоступна. Выберите готовый файл.")
                    else notice(state.notice)
                    if (signedIn && n.isNotBlank() && state.notice !in setOf(Notice.CHOOSE_CONVERSATION, Notice.NO_CONVERSATIONS) &&
                        !(page == MobileDestination.CHAT && hasLocalFiles && state.notice == Notice.MEDIA_NOT_UPLOADED && deviceNotice == DeviceNotice.NONE))
                        Text(n, Modifier.padding(vertical = 5.dp), style = MaterialTheme.typography.bodySmall)
                    if (signedIn && offered != null) {
                        Card(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
                            Column(Modifier.padding(12.dp)) {
                                Text(t("Add shared content?", "Добавить то, чем поделились?"), style = MaterialTheme.typography.titleMedium)
                                Text(t("Review ${offered.uris.size} selected files and text before sending.",
                                    "Проверьте выбранные файлы (${offered.uris.size}) и текст перед отправкой."))
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Button(onClick = { if (backgroundAllowed()) onAcceptShare() }, enabled = backgroundEnabled && state.account != null && selectedMedia.scope != null &&
                                        !selectedMedia.busy && !selectedMedia.unavailable) { Text(t("Add to draft", "В черновик")) }
                                    TextButton(onClick = { if (backgroundAllowed()) onDiscardShare() }, enabled = backgroundEnabled) { Text(t("Discard", "Отменить")) }
                                }
                            }
                        }
                    }
                    if (session?.staleNotice == true) {
                        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(t("This notification is no longer available for the verified session.",
                                "Это уведомление недоступно для подтверждённой сессии."), Modifier.weight(1f),
                                style = MaterialTheme.typography.bodySmall)
                            TextButton(onClick = { if (backgroundAllowed()) session.onDismissNotice() }, enabled = backgroundEnabled) { Text(t("Dismiss", "Закрыть")) }
                        }
                    }
                    if (shellSession != null && !signedIn) SessionSignInPage(shellSession, backgroundEnabled, exampleFocus)
                    else if (session != null && state.openedResult != null)
                        holder.SaveableStateProvider("${identity ?: "hidden"}:${page.name}:detail") {
                            SavedResultPage(state, workspace::closeSavedResult, session.onRetry, onSave, onShare, onOpen,
                                artifactPreview, artifactExportBusy, onPreviewPage, deviceNotice, voice, reply)
                        }
                    else holder.SaveableStateProvider("${identity ?: "hidden"}:${page.name}:list") {
                        when (page) {
                            MobileDestination.CHAT -> ChatPage(state, workspace, selectedMedia, onPhotos, onFiles, onCamera,
                                openMediaReview, onDictate, guardedVoice, guardedReply, !wide,
                                openChooser, triggerFocus, backgroundEnabled, backgroundAllowed, fillSignedInExample, editSignedInDraft)
                            MobileDestination.TASKS -> TasksPage(state, workspace, onSave, onShare, onOpen,
                                artifactPreview, artifactExportBusy, onPreviewPage, deviceNotice, session != null)
                            MobileDestination.ACCOUNT -> AccountPage(state, onAccount, deviceNotice, session, !wide)
                        }
                    }
                }
            }
            }
        }
        }
        activeChooser?.let { request ->
            key(request) {
                ConversationChooserDialog(state, workspace, request, { current(request) }, { dismiss(request) })
            }
        }
        activeExample?.let { request ->
            key(request) { FirstIntentExampleDialog(request, { completeExample(request, false) }, { completeExample(request, true) }) }
        }
        activeMediaReview?.let { request ->
            key(request) {
                MediaReviewDialog(selectedMedia, state.attachments,
                    close = { if (mediaRequest === request) mediaRequest = null },
                    onRemove = { if (mediaCurrent(request)) onRemoveMedia(it) },
                    onRemoveLegacy = { if (mediaCurrent(request)) workspace.removeAttachment(it) },
                    onCancel = { if (mediaCurrent(request)) onCancelMedia() },
                    onRetry = { if (mediaCurrent(request)) onRetryMedia() },
                    onDismiss = { if (mediaCurrent(request)) onDismissMediaFailure() })
            }
        }
    }
    }
}

/** Notification handoff presents the exact saved reply/file/status ahead of the normal history lists. */
@Composable private fun SavedResultPage(state: WorkspaceState, onClose: () -> Unit, onRetry: () -> Unit,
                                        onSave: () -> Unit, onShare: () -> Unit, onOpen: () -> Unit,
                                        preview: ArtifactPreviewState, exportBusy: Boolean, onPage: (Int) -> Unit,
                                        deviceNotice: DeviceNotice, voice: VoiceControls, reply: ReplyControls) {
    val result = state.openedResult ?: return
    BackHandler(onBack = onClose)
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(vertical = 16.dp).testTag("saved-result-detail"),
        verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(t("Saved result", "Сохранённый результат"), Modifier.weight(1f), style = MaterialTheme.typography.headlineSmall)
            if (LocalDensity.current.fontScale > 1.2f)
                IconButton(onClick = onClose) { Icon(Icons.Default.Close, t("Close", "Закрыть")) }
            else TextButton(onClick = onClose) { Text(t("Close", "Закрыть")) }
        }
        when (result.phase) {
            ResultViewPhase.READING -> {
                LinearProgressIndicator(Modifier.fillMaxWidth())
                Text(t("Reading the existing result…", "Получаем существующий результат…"))
            }
            ResultViewPhase.CHAT -> result.chat?.let { row ->
                Text(row.message, style = MaterialTheme.typography.titleMedium)
                formattedDate(row.createdSeconds)?.let { Text(it, color = LuchBrand.muted, style = MaterialTheme.typography.bodySmall) }
                SavedAnswerContent(row, AnswerSurface.DETAIL, state, voice, reply)
                Text(t("Read from saved Home history. No new message was sent.",
                    "Прочитано из истории Home. Новое сообщение не отправлялось."), style = MaterialTheme.typography.bodySmall)
            }
            ResultViewPhase.FILE -> state.artifact?.takeIf { it.jobId == result.target.id }?.let { file ->
                ArtifactPanel(file, preview, !state.busy && !exportBusy, onPage, onOpen, onSave, onShare, deviceNotice)
            } ?: Text(t("The verified file is unavailable.", "Подтверждённый файл недоступен."))
            ResultViewPhase.STATUS -> {
                Text(taskPhaseLabel(result.status ?: NativeTaskPhase.UNKNOWN), style = MaterialTheme.typography.titleLarge)
                Text(t("Home provides the saved status for this task, not a downloadable result.",
                    "Home предоставляет сохранённый статус этой задачи, а не файл результата."))
            }
            ResultViewPhase.UNAVAILABLE -> Text(t("The saved result is unavailable or no longer matches this task. Nothing was run again.",
                "Сохранённый результат недоступен или больше не соответствует задаче. Повторного запуска не было."),
                modifier = Modifier.testTag("saved-result-unavailable"))
        }
        key(result.target.id) { Details("saved-result-identity") {
            Text(result.target.id, style = MaterialTheme.typography.bodySmall)
            result.target.carrier?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
            result.target.receipt?.let { Text("SHA-256 $it", style = MaterialTheme.typography.bodySmall) }
            result.chat?.let { Text("${providerLabel(it.conversation.provider)} · ${it.conversation.thread}", style = MaterialTheme.typography.bodySmall) }
        } }
        if (result.phase == ResultViewPhase.CHAT)
            TextButton(onClick = onRetry, enabled = !state.busy, modifier = Modifier.testTag("saved-result-read-again")) {
                Text(t("Read saved result again", "Прочитать сохранённый результат снова"))
            }
        else if (result.phase != ResultViewPhase.READING)
            OutlinedButton(onClick = onRetry, enabled = !state.busy, modifier = Modifier.testTag("saved-result-read-again")) {
                Text(t("Read saved result again", "Прочитать сохранённый результат снова"))
            }
    }
}

@Composable private fun ArtifactPanel(file: Artifact, preview: ArtifactPreviewState, enabled: Boolean,
    onPage: (Int) -> Unit, onOpen: () -> Unit, onSave: () -> Unit, onShare: () -> Unit, deviceNotice: DeviceNotice) {
    val current = preview.takeIf { it.artifact === file }
    val view = current?.presentation
    Text(file.filename, style = MaterialTheme.typography.titleLarge, modifier = Modifier.testTag("saved-file-name"))
    val type = when (view?.format) {
        ArtifactFormat.PNG -> "PNG"
        ArtifactFormat.PDF -> "PDF"
        ArtifactFormat.DOCX -> "DOCX"
        ArtifactFormat.XLSX -> "XLSX"
        ArtifactFormat.PPTX -> "PPTX"
        ArtifactFormat.TEXT -> t("Text", "Текст")
        else -> t("File", "Файл")
    }
    Text("$type · ${humanSize(file.size.toLong())}", color = LuchBrand.muted)
    Text(t("Original saved file. Preview is local.", "Исходный сохранённый файл. Предпросмотр локальный."),
        style = MaterialTheme.typography.bodySmall)
    if (current == null || current.loading) {
        LinearProgressIndicator(Modifier.fillMaxWidth().testTag("artifact-preview-loading"))
        Text(t("Preparing preview…", "Готовим предпросмотр…"), style = MaterialTheme.typography.bodySmall)
    } else when (view?.phase) {
        PreviewPhase.IMAGE, PreviewPhase.PDF_PAGE -> if (view.bitmap != null) {
            Surface(shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.surfaceVariant,
                modifier = Modifier.fillMaxWidth()) {
                Image(view.bitmap.asImageBitmap(),
                    contentDescription = if (view.phase == PreviewPhase.IMAGE) t("Saved image preview", "Предпросмотр изображения")
                        else t("Saved PDF page", "Страница PDF"),
                    modifier = Modifier.fillMaxWidth().heightIn(max = 440.dp).padding(8.dp).testTag("artifact-preview-image"),
                    contentScale = ContentScale.Fit)
            }
            if (view.phase == PreviewPhase.PDF_PAGE) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                    TextButton(onClick = { onPage(view.page - 1) }, enabled = enabled && view.page > 0) { Text(t("Previous", "Назад")) }
                    Text(t("Page ${view.page + 1} of ${view.pages}", "Страница ${view.page + 1} из ${view.pages}"),
                        modifier = Modifier.testTag("artifact-preview-page"))
                    TextButton(onClick = { onPage(view.page + 1) }, enabled = enabled && view.page + 1 < view.pages) { Text(t("Next", "Далее")) }
                }
            }
        }
        PreviewPhase.TEXT -> {
            Text(if (view.format == ArtifactFormat.DOCX) t("Document text preview (layout not rendered)", "Текст документа (без исходной вёрстки)")
                else t("Text preview", "Предпросмотр текста"), style = MaterialTheme.typography.labelLarge)
            Surface(shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.surfaceVariant, modifier = Modifier.fillMaxWidth()) {
                SelectionContainer {
                    Text(view.text?.value.orEmpty(), modifier = Modifier.heightIn(max = 340.dp)
                        .verticalScroll(rememberScrollState()).padding(14.dp).testTag("artifact-preview-text"))
                }
            }
            if (view.text?.truncated == true) Text(t("Preview shortened. The original file is complete.",
                "Предпросмотр сокращён. Исходный файл полный."), style = MaterialTheme.typography.bodySmall)
        }
        PreviewPhase.UNSUPPORTED -> Text(t("No in-app preview for this file type. Open or share the original file.",
            "Для этого формата нет предпросмотра. Откройте или передайте исходный файл."),
            modifier = Modifier.testTag("artifact-preview-unsupported"))
        else -> Text(t("The preview could not be rendered. You can still open the verified original file.",
            "Предпросмотр недоступен. Можно открыть подтверждённый исходный файл."),
            modifier = Modifier.testTag("artifact-preview-unavailable"))
    }
    Button(onClick = onOpen, enabled = enabled, modifier = Modifier.fillMaxWidth().testTag("artifact-open")) {
        Text(t("Open with an app", "Открыть в приложении"))
    }
    if (LocalDensity.current.fontScale > 1.2f) Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton(onClick = onSave, enabled = enabled, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) { Text(t("Save", "Сохранить")) }
        OutlinedButton(onClick = onShare, enabled = enabled, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) { Text(t("Share", "Поделиться")) }
    } else Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton(onClick = onSave, enabled = enabled, modifier = Modifier.weight(1f)) { Text(t("Save", "Сохранить")) }
        OutlinedButton(onClick = onShare, enabled = enabled, modifier = Modifier.weight(1f)) { Text(t("Share", "Поделиться")) }
    }
    key(file.jobId) { Details("file-diagnostics") {
        Text(file.jobId, style = MaterialTheme.typography.bodySmall)
        Text("${file.size} B · SHA-256 ${file.localSha256}", style = MaterialTheme.typography.bodySmall)
        Text(t("Original bytes verified by Home.", "Исходные байты проверены Home."), style = MaterialTheme.typography.bodySmall)
    } }
    when (deviceNotice) {
        DeviceNotice.SAVED -> Text(t("File saved.", "Файл сохранён."))
        DeviceNotice.SAVE_UNAVAILABLE -> Text(t("Could not save the selected file.", "Не удалось сохранить файл."))
        DeviceNotice.SHARE_UNAVAILABLE -> Text(t("Share sheet unavailable.", "Меню отправки недоступно."))
        DeviceNotice.OPEN_UNAVAILABLE -> Text(t("Could not open the system app chooser.", "Не удалось открыть выбор приложения."))
        else -> Unit
    }
}

@Composable private fun sessionNotice(value: SessionNotice) = when (value) {
    SessionNotice.NONE -> ""
    SessionNotice.CANCELLED -> t("Sign-in cancelled.", "Вход отменён.")
    SessionNotice.EXPIRED -> t("Session or sign-in has expired. Sign in again.", "Срок сессии или входа истёк. Войдите снова.")
    SessionNotice.REVOKED -> t("Access was revoked. Sign in again.", "Доступ отозван. Войдите снова.")
    SessionNotice.WRONG_ACCOUNT -> t("This is not the previous verified account. No workspace was opened.", "Это не прежний проверенный аккаунт. Пространство не открыто.")
    SessionNotice.BINDING_CHANGED -> t("Core connection changed. Reconnect before using it.", "Привязка Core изменилась. Подключитесь снова.")
    SessionNotice.RETURN_UNCONFIRMED -> t("Sign-in could not be confirmed. Start a new sign-in.", "Вход не подтверждён. Начните новый вход.")
    SessionNotice.VERIFY_UNAVAILABLE -> t("Session could not be verified. Your workspace is hidden until verified.", "Сессию не удалось подтвердить. Пространство скрыто до проверки.")
    SessionNotice.LOGOUT_UNCONFIRMED -> t("Signed out locally. The server confirmation was unavailable.", "Локальный выход выполнен. Подтверждение сервера недоступно.")
    SessionNotice.STORAGE -> t("Private session storage is unavailable. Reset it before signing in.", "Защищённое хранилище сессии недоступно. Сбросьте его перед входом.")
}

private data class FirstReviewRange(val top: Float, val height: Int) {
    val bottom get() = top + height
}
private fun LayoutCoordinates.firstReviewRange() = FirstReviewRange(positionInRoot().y, size.height)
private data class FirstReviewGeometry(val viewport: FirstReviewRange, val editor: FirstReviewRange, val action: FirstReviewRange) {
    /** The union of the two actual control bounds, not a guessed screen coordinate.
     * If an active IME makes both physically impossible, keep the editor reachable without hiding it. */
    fun scrollDelta(): Int {
        val top = minOf(editor.top, action.top)
        val bottom = maxOf(editor.bottom, action.bottom)
        val topDelta = top - viewport.top
        val bottomDelta = bottom - viewport.bottom
        return when {
            bottom - top > viewport.height + .5f -> floor(topDelta).toInt()
            topDelta < -.5f -> floor(topDelta).toInt()
            bottomDelta > .5f -> ceil(bottomDelta).toInt()
            else -> 0
        }
    }
}

@Composable private fun SessionSignInPage(controls: SessionControls, enabled: Boolean, exampleFocus: FocusRequester) {
    val s = controls.state
    val copy = firstUseCopy(s.selection.locale)
    val reviewLabel = t("Review your draft", "Проверьте черновик")
    val entryScroll = rememberScrollState()
    val reviewFocus = remember { FocusRequester() }
    var viewportRange by remember { mutableStateOf<FirstReviewRange?>(null) }
    var editorRange by remember { mutableStateOf<FirstReviewRange?>(null) }
    var placedEditorGeneration by remember { mutableStateOf<Long?>(null) }
    var actionRange by remember { mutableStateOf<FirstReviewRange?>(null) }
    fun geometry(): FirstReviewGeometry? {
        val viewport = viewportRange ?: return null
        val editor = editorRange ?: return null
        val action = actionRange ?: return null
        return FirstReviewGeometry(viewport, editor, action).takeIf { viewport.height > 0 && editor.height > 0 && action.height > 0 }
    }
    var editorFocused by remember { mutableStateOf(false) }
    val latestControls by rememberUpdatedState(controls)
    val imeVisible by rememberUpdatedState(WindowInsets.ime.getBottom(LocalDensity.current) > 0)
    val review = controls.exampleReview
    // The sample and request are distinct model flows; wait for the exact filled editor
    // and enabled layout (including actual dialog detachment) before presenting anything.
    LaunchedEffect(review, enabled, controls.firstDraft, controls.firstEditorGeneration) {
        if (review == null || !enabled || controls.firstDraft != review.example ||
            controls.firstEditorGeneration != review.editorGeneration) return@LaunchedEffect
        // Do not acknowledge M13's reveal using the previous inner editor's layout.
        snapshotFlow { geometry().takeIf { placedEditorGeneration == review.editorGeneration } }.filterNotNull().first()
        withFrameNanos { }
        if (!latestControls.exampleReviewCurrent(review)) return@LaunchedEffect
        // A non-editing review anchor is the safe focus destination. Never request the
        // text field/launch button, or change an already active editor/IME.
        if (!editorFocused && !imeVisible) reviewFocus.requestFocus()
        withFrameNanos { }
        if (!latestControls.exampleReviewCurrent(review)) return@LaunchedEffect
        // Use the measured scroll viewport and full child positions. In a recreated
        // short window a focus/relocation request can return while the card is still
        // entirely outside the viewport. Acknowledge only after actual placement.
        while (latestControls.exampleReviewCurrent(review)) {
            val measured = snapshotFlow { geometry() }.filterNotNull().first()
            if (!latestControls.exampleReviewCurrent(review)) return@LaunchedEffect
            val target = (entryScroll.value + measured.scrollDelta()).coerceIn(0, entryScroll.maxValue)
            if (target == entryScroll.value) {
                latestControls.onExampleReviewPresented(review)
                return@LaunchedEffect
            }
            entryScroll.scrollTo(target)
            // Wait for the real new layout, not an arbitrary delay or a presumed scroll.
            snapshotFlow { geometry() }.filterNotNull().first { it != measured }
        }
    }
    // At large system text on a narrow phone, the redundant introductory lines used to
    // push the actual editor/website action past the initial viewport. Reorder secondary
    // copy, not text size or the approved full mark. Other stages and larger layouts stay intact.
    val compactLargeEntry = s.stage in setOf(SessionStage.GUEST, SessionStage.SIGN_IN_REQUIRED) &&
        LocalConfiguration.current.screenWidthDp < 400 && LocalDensity.current.fontScale > 1.2f
    val introduction = t("Describe what you need done. You choose where to continue.", "Опишите, что нужно сделать. Вы сами решите, где продолжить.")
    Column(Modifier.fillMaxSize().onGloballyPositioned { viewportRange = it.firstReviewRange() }.verticalScroll(entryScroll)
        .padding(horizontal = 8.dp, vertical = if (compactLargeEntry) 8.dp else 12.dp).testTag("first-use"),
        verticalArrangement = Arrangement.spacedBy(if (compactLargeEntry) 8.dp else 12.dp)) {
        LuchWordmark(108.dp)
        if (!compactLargeEntry) Text(copy.descriptor, style = MaterialTheme.typography.titleMedium, color = LuchBrand.muted)
        Text(copy.question, style = MaterialTheme.typography.headlineMedium,
            modifier = Modifier.semantics { heading() }.testTag("first-intent-heading"))
        val notice = sessionNotice(s.notice)
        if (notice.isNotBlank()) Text(notice, style = MaterialTheme.typography.bodyMedium)
        when (s.stage) {
            SessionStage.STARTING, SessionStage.CHECKING -> {
                LinearProgressIndicator(Modifier.fillMaxWidth())
                Text(t("Verifying session…", "Проверяем сессию…"))
                if (s.stage == SessionStage.CHECKING) TextButton(onClick = controls.onSignOut) { Text(t("Cancel", "Отмена")) }
            }
            SessionStage.GUEST, SessionStage.SIGN_IN_REQUIRED -> {
                if (!compactLargeEntry) Text(introduction, style = MaterialTheme.typography.bodyMedium)
                Surface(color = LuchBrand.white, shape = RoundedCornerShape(24.dp),
                    modifier = Modifier.fillMaxWidth().border(1.dp, LuchBrand.line, RoundedCornerShape(24.dp))
                        .then(if (enabled && controls.firstDraft.isNotBlank()) Modifier
                            .focusProperties { canFocus = true }.focusRequester(reviewFocus).focusable()
                            .semantics { contentDescription = reviewLabel } else Modifier)
                        .testTag("first-intent-review")) {
                    Column(Modifier.padding(horizontal = 14.dp, vertical = if (compactLargeEntry) 10.dp else 14.dp),
                        verticalArrangement = Arrangement.spacedBy(if (compactLargeEntry) 6.dp else 10.dp)) {
                        // Compose's String BasicTextField owns its selection and internal
                        // scroll. Replace just that instance once, only for an accepted
                        // explicit replacement; the review card, outer viewport and
                        // every ordinary edit keep their existing state and focus.
                        key(controls.firstEditorGeneration) {
                            IntentEditor(controls.firstDraft, controls.onFirstDraft, t("Describe your task…", "Опишите задачу…"),
                                enabled, "first-intent-editor", 3, Modifier.onFocusChanged { editorFocused = it.hasFocus }
                                    .onGloballyPositioned {
                                        editorRange = it.firstReviewRange()
                                        placedEditorGeneration = controls.firstEditorGeneration
                                    })
                        }
                        Button(onClick = { controls.onOpenGuest(controls.firstDraft.isNotBlank()) }, enabled = enabled,
                            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                                .onGloballyPositioned { actionRange = it.firstReviewRange() }.testTag("guest-web-entry")) {
                            Text(if (controls.firstDraft.isNotBlank()) {
                                if (compactLargeEntry) t("Copy draft & open site", "Скопировать и открыть сайт")
                                else t("Copy draft & open guest", "Скопировать и открыть гостевой режим")
                            }
                                else t("Try guest on web", "Попробовать без входа на сайте"))
                        }
                    }
                }
                if (compactLargeEntry && controls.webUnavailable) Text(t("No system browser is available.", "Системный браузер недоступен."),
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                Text(if (controls.firstDraft.isBlank()) t("Guest tasks run on the LUCH website. This local app does not submit them.",
                    "Гостевые задания выполняются на сайте LUCH. Это локальное приложение их не отправляет.")
                else t("Your draft is copied only by your tap. Paste and send it on the LUCH website when ready.",
                    "Текст копируется только по вашему нажатию. Вставьте его на сайте LUCH и отправьте, когда готовы."),
                    style = MaterialTheme.typography.bodySmall, color = LuchBrand.muted)
                OutlinedButton(onClick = controls.onChooseExample, enabled = enabled,
                    modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).focusProperties { canFocus = true }
                        .focusRequester(exampleFocus).testTag("first-intent-example")) {
                    Text(copy.exampleTitle)
                }
                if (compactLargeEntry) {
                    // Same secondary information and typography, now following the first
                    // meaningful action/example rather than competing for the first viewport.
                    Text(copy.descriptor, style = MaterialTheme.typography.titleMedium, color = LuchBrand.muted)
                    Text(introduction, style = MaterialTheme.typography.bodyMedium)
                }
                TextButton(onClick = controls.onOpenGuestBrowser, enabled = enabled, modifier = Modifier.testTag("guest-browser-web-entry")) {
                    Text(t("Guest browser on web", "Гостевой браузер на сайте"))
                }
                HorizontalDivider(color = LuchBrand.line)
                Text(t("Web sign-in does not connect this native fixture. Native production sign-in is not admitted yet.",
                    "Вход на сайте не подключает локальное приложение. Рабочий нативный вход пока недоступен."),
                    style = MaterialTheme.typography.bodySmall, color = LuchBrand.muted)
                Text(t("Local test · two synthetic accounts", "Локальный тест · два тестовых аккаунта"),
                    style = MaterialTheme.typography.labelMedium, color = LuchBrand.muted)
                OutlinedButton(onClick = controls.onStart, enabled = enabled, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).testTag("fixture-sign-in")) {
                    Text(t("Test sign-in", "Тестовый вход"))
                }
                // A returning user can explicitly choose their intended section. No three
                // equivalent signed-out tabs, and never an account/dashboard prerequisite.
                Text(t("After test sign-in: ", "После тестового входа: ") + destinationLabel(s.selection.section),
                    style = MaterialTheme.typography.bodySmall)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TextButton(onClick = { controls.onChoose(s.selection.copy(section = MobileDestination.CHAT)) },
                        enabled = enabled && s.selection.section != MobileDestination.CHAT) { Text(t("Chat", "Чат")) }
                    TextButton(onClick = { controls.onChoose(s.selection.copy(section = MobileDestination.TASKS)) },
                        enabled = enabled && s.selection.section != MobileDestination.TASKS) { Text(t("History", "История")) }
                }
                if (s.stage == SessionStage.SIGN_IN_REQUIRED) TextButton(onClick = controls.onSignOut, enabled = enabled) { Text(t("Use another account", "Использовать другой аккаунт")) }
            }
            SessionStage.BROWSER_PENDING -> {
                Text(t("Return from the authorization fixture or cancel.", "Вернитесь из теста авторизации или отмените вход."))
                OutlinedButton(onClick = controls.onCancel) { Text(t("Cancel sign-in", "Отменить вход")) }
            }
            SessionStage.UNAVAILABLE -> {
                Button(onClick = controls.onRetry) { Text(t("Verify again", "Проверить снова")) }
                TextButton(onClick = controls.onSignOut) { Text(t("Sign out", "Выйти")) }
            }
            SessionStage.STORE_ERROR -> OutlinedButton(onClick = controls.onReset) { Text(t("Reset local session", "Сбросить локальную сессию")) }
            SessionStage.SIGNED_IN -> Unit
        }
        if (controls.webUnavailable && !compactLargeEntry) Text(t("No system browser is available.", "Системный браузер недоступен."))
    }
}

/** Only meaningful existing text needs this native, whole-window confirmation. The safe
 * choice is focused first; both actions wrap and remain reachable at enlarged text. */
@Composable private fun FirstIntentExampleDialog(request: FirstIntentExampleRequest, keep: () -> Unit, replace: () -> Unit) {
    val config = LocalConfiguration.current
    val width = minOf(480.dp, (config.screenWidthDp.dp - 32.dp).coerceAtLeast(128.dp))
    val height = minOf(600.dp, (config.screenHeightDp.dp - 48.dp).coerceAtLeast(160.dp))
    val shortWindow = config.screenHeightDp < 480
    val title = t("Replace draft?", "Заменить черновик?")
    val latestKeep by rememberUpdatedState(keep)
    val latestReplace by rememberUpdatedState(replace)
    Dialog(onDismissRequest = { latestKeep() }, properties = DialogProperties(
        dismissOnBackPress = true, dismissOnClickOutside = true, usePlatformDefaultWidth = false, decorFitsSystemWindows = true)) {
        val window = (LocalView.current.parent as? DialogWindowProvider)?.window
        SideEffect {
            window?.setGravity(Gravity.CENTER)
            window?.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND)
            window?.setDimAmount(.30f)
        }
        val keepFocus = remember { FocusRequester() }
        LaunchedEffect(request) { keepFocus.requestFocus() }
        Surface(Modifier.width(width).heightIn(max = height)
            .semantics { paneTitle = title }.testTag("example-replacement-dialog"),
            color = LuchBrand.white, shape = RoundedCornerShape(28.dp), tonalElevation = 0.dp) {
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = if (shortWindow) 12.dp else 16.dp),
                verticalArrangement = Arrangement.spacedBy(if (shortWindow) 8.dp else 12.dp)) {
                Text(title, style = MaterialTheme.typography.titleLarge,
                    modifier = Modifier.fillMaxWidth().semantics { heading() }.testTag("example-replacement-heading"))
                Text(t("The example will replace your text. Nothing will be sent.",
                    "Пример заменит ваш текст. Ничего не отправится."), style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.fillMaxWidth())
                Button(onClick = { latestKeep() }, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                    .focusProperties { canFocus = true }.focusRequester(keepFocus).testTag("keep-first-draft")) {
                    Text(t("Keep draft", "Оставить черновик"), Modifier.fillMaxWidth(), textAlign = TextAlign.Center)
                }
                OutlinedButton(onClick = { latestReplace() }, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                    .testTag("replace-first-draft")) {
                    Text(t("Replace draft", "Заменить черновик"), Modifier.fillMaxWidth(), textAlign = TextAlign.Center)
                }
            }
        }
    }
}

@Composable private fun IntentEditor(value: String, edit: (String) -> Unit, placeholder: String, enabled: Boolean,
                                    tag: String, maxLines: Int = 4, editorModifier: Modifier = Modifier) {
    BasicTextField(value, edit, enabled = enabled, minLines = 1, maxLines = maxLines,
        textStyle = MaterialTheme.typography.bodyLarge.copy(color = LuchBrand.ink),
        cursorBrush = SolidColor(LuchBrand.accent),
        modifier = editorModifier.fillMaxWidth().heightIn(min = 58.dp).testTag(tag)
            .semantics { contentDescription = placeholder },
        decorationBox = { inner ->
            Box(Modifier.fillMaxWidth().padding(vertical = 5.dp)) {
                if (value.isEmpty()) Text(placeholder, style = MaterialTheme.typography.bodyLarge, color = LuchBrand.muted)
                inner()
            }
        })
}

@Composable
private fun ChatPage(state: WorkspaceState, workspace: Workspace, media: MediaDraftState,
                     onPhotos: () -> Unit, onFiles: () -> Unit, onCamera: (MediaOrigin) -> Unit,
                     openMediaReview: () -> Unit, onDictate: () -> Unit, voice: VoiceControls, reply: ReplyControls, showWordmark: Boolean,
                     openChooser: () -> Unit, triggerFocus: FocusRequester, backgroundEnabled: Boolean, backgroundAllowed: () -> Boolean,
                     fillSignedInExample: (SignedInExampleAnchor) -> Unit,
                     editSignedInDraft: (SignedInEditorAnchor, String) -> Unit) {
    val scope = rememberCoroutineScope()
    val list = rememberLazyListState()
    val focus = LocalFocusManager.current
    val keyboard = LocalSoftwareKeyboardController.current
    val history = state.visibleHistory
    val locale = displayedLocale()
    val copy = firstUseCopy(locale)
    val exampleAnchor = state.signedInExampleAnchor(locale)
    val editorAnchor = state.signedInEditorAnchor(locale)
    var chatAlive by remember { mutableStateOf(true) }
    DisposableEffect(Unit) { onDispose { chatAlive = false } }
    val enlarged = LocalDensity.current.fontScale > 1.2f
    val emptyHistory = history.isEmpty()
    Column(Modifier.fillMaxSize()) {
        if (state.unresolved.isNotEmpty()) {
            Surface(color = MaterialTheme.colorScheme.secondaryContainer, shape = MaterialTheme.shapes.medium) {
                Column(Modifier.padding(12.dp)) {
                    Text(t("A previous send has no confirmation. Refresh history first.",
                        "Предыдущая отправка не подтверждена. Сначала обновите историю."))
                    TextButton(onClick = { if (backgroundAllowed()) workspace.startNewDraft() }, enabled = backgroundEnabled && !state.busy) {
                        Text(t("Start a new message", "Начать новое сообщение"))
                    }
                }
            }
        }
        LazyColumn(state = list, modifier = Modifier.weight(1f).fillMaxWidth().testTag("history"),
            userScrollEnabled = backgroundEnabled,
            verticalArrangement = if (emptyHistory) Arrangement.Center else Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(vertical = if (emptyHistory && enlarged) 0.dp else 12.dp)) {
            if (emptyHistory) item(key = "empty-conversation") {
                // Empty-state guidance belongs to the available, scrollable history viewport,
                // before the existing composer in reading order. Never resize/reset its editor.
                Column(Modifier.fillMaxWidth().padding(vertical = if (enlarged) 4.dp else 16.dp)
                    .testTag("empty-conversation").semantics { isTraversalGroup = true },
                    verticalArrangement = Arrangement.spacedBy(if (enlarged) 8.dp else 12.dp),
                    horizontalAlignment = Alignment.CenterHorizontally) {
                    if (state.account?.capabilities?.chat == true) {
                        if (showWordmark && !enlarged) LuchWordmark(100.dp)
                        if (state.draft.isBlank()) Text(copy.question,
                            style = if (enlarged) MaterialTheme.typography.titleLarge else MaterialTheme.typography.headlineMedium,
                            modifier = Modifier.fillMaxWidth().testTag("empty-conversation-heading").semantics { heading() },
                            textAlign = TextAlign.Center)
                        // A filled editor needs just the relevant next step, not a second large
                        // title or an instruction to select a route that is already committed.
                        val hint = when {
                            state.draft.isNotBlank() && state.selectedConversation != null ->
                                t("Review your draft before sending.", "Проверьте текст перед отправкой.")
                            state.draft.isNotBlank() -> t("Choose a conversation for your draft.", "Выберите чат для ответа.")
                            state.selectedConversation != null -> t("Describe your task.", "Опишите задачу.")
                            else -> t("Describe a task and choose a conversation.", "Опишите задачу и выберите чат.")
                        }
                        // The file review control already explains the actionable blocker
                        // for a filled draft. Do not crowd it with a second Send hint.
                        if (state.draft.isBlank() || (!media.hasReview() && state.attachments.isEmpty()))
                            Text(hint, modifier = Modifier.fillMaxWidth().testTag("empty-conversation-hint"),
                                style = MaterialTheme.typography.bodyLarge, color = LuchBrand.muted, textAlign = TextAlign.Center)
                        if (exampleAnchor != null) key(exampleAnchor) {
                            // Only the example's action presentation gets a new identity.
                            // The editor node and its selection/scroll remain untouched.
                            OutlinedButton(onClick = { if (chatAlive) fillSignedInExample(exampleAnchor) }, enabled = backgroundEnabled,
                                modifier = Modifier.testTag("signed-in-example")) { Text(copy.exampleTitle) }
                        }
                    } else Text(t("No connected conversation is available. You can prepare a draft or browse your saved results.",
                        "Нет доступного чата. Можно подготовить текст или посмотреть сохранённые результаты."),
                        modifier = Modifier.fillMaxWidth().testTag("empty-conversation-hint"),
                        style = MaterialTheme.typography.bodyMedium, color = LuchBrand.muted)
                }
            }
            items(history, key = { it.id }) { row ->
                Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Surface(shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.primaryContainer,
                        modifier = Modifier.align(Alignment.End).widthIn(max = 580.dp)) {
                        Text(row.message, Modifier.padding(12.dp))
                    }
                    formattedDate(row.createdSeconds)?.let { Text(it, color = LuchBrand.muted, style = MaterialTheme.typography.labelSmall) }
                    if (row.isProven) {
                        SavedAnswerContent(row, AnswerSurface.HISTORY, state, voice, reply)
                    } else {
                        Text(when (row.phase) {
                            ChatPhase.ADMITTING, ChatPhase.PENDING -> t("Awaiting response…", "Ожидается ответ…")
                            else -> t("Outcome not confirmed", "Результат не подтверждён")
                        }, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        if (row.canReadResult && state.account?.capabilities?.resultRead == true) {
                            TextButton(onClick = { if (backgroundAllowed()) scope.launch { if (backgroundAllowed()) workspace.readResult(row.id) } }, enabled = backgroundEnabled && !state.busy) {
                                Text(t("Read result", "Получить ответ"))
                            }
                        }
                    }
                    Details("chat-details-${row.id}", backgroundAllowed, backgroundEnabled) {
                        Text("${providerLabel(row.conversation.provider)} · ${row.conversation.thread}", style = MaterialTheme.typography.bodySmall)
                        Text(row.id, style = MaterialTheme.typography.bodySmall)
                        row.receipt?.let { Text("SHA-256 $it", style = MaterialTheme.typography.bodySmall) }
                    }
                }
            }
        }
        // A new tail follows only while the previous tail was actually visible (or on a
        // deliberate route change/first visit). Do not pull a reader away from older content.
        val tail = history.lastOrNull()?.id
        val routeKey = state.selectedConversation?.let { sha256((it.deviceId + "\u0000" + it.provider + "\u0000" + it.thread).encodeToByteArray()) }.orEmpty()
        var previousTail by rememberSaveable { mutableStateOf<String?>(null) }
        var previousRoute by rememberSaveable { mutableStateOf<String?>(null) }
        LaunchedEffect(tail, routeKey) {
            val wasAtTail = list.layoutInfo.visibleItemsInfo.any { it.key == previousTail } && !list.isScrollInProgress
            if (tail != null && shouldFollowHistory(previousTail, tail, previousRoute != routeKey, wasAtTail))
                list.scrollToItem(history.lastIndex)
            previousTail = tail; previousRoute = routeKey
        }
        val showLatest by remember(tail, list) { derivedStateOf {
            tail != null && list.layoutInfo.totalItemsCount > 0 && list.layoutInfo.visibleItemsInfo.none { it.key == tail }
        } }
        if (showLatest) TextButton(onClick = { if (backgroundAllowed()) scope.launch { if (backgroundAllowed() && history.isNotEmpty()) list.scrollToItem(history.lastIndex) } }, enabled = backgroundEnabled,
            modifier = Modifier.align(Alignment.End).testTag("jump-latest")) {
            Text(t("Jump to latest", "К последнему ответу"))
        }
        MediaDraftSummary(media, state.attachments.size, openMediaReview, backgroundEnabled)
        Surface(color = LuchBrand.white, shape = RoundedCornerShape(24.dp),
            modifier = Modifier.fillMaxWidth().padding(bottom = 6.dp)
                .border(1.dp, LuchBrand.line, RoundedCornerShape(24.dp)).testTag("unified-composer")) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp)) {
            TextButton(onClick = {
                if (backgroundAllowed()) {
                    keyboard?.hide(); focus.clearFocus(force = true)
                    voice.onStopSpeech(); if (voice.dictation == DictationPhase.LISTENING) voice.onCancelDictation()
                    openChooser()
                }
            }, enabled = backgroundEnabled && !state.busy && state.account?.capabilities?.chat == true,
                modifier = Modifier.focusProperties { canFocus = backgroundEnabled && !state.busy && state.account?.capabilities?.chat == true }
                    .focusRequester(triggerFocus).heightIn(min = 48.dp).testTag("conversation-chooser")) {
                Text(state.selectedConversation?.let { route ->
                    val matching = state.conversations.filter { it.deviceId == route.deviceId && it.provider == route.provider }
                    val ordinal = matching.indexOf(route)
                    val device = state.devices.singleOrNull { it.id == route.deviceId }?.label
                    providerLabel(route.provider) + (if (state.devices.size > 1 && device != null) " · $device" else "") +
                        (if (matching.size > 1 && ordinal >= 0) " · ${ordinal + 1}" else "") + " · " + t("Change", "Изменить")
                }
                    ?: t("Choose conversation", "Выбрать чат"), style = MaterialTheme.typography.labelLarge)
            }
            if (!state.conversationRemembered && state.selectedConversation == null) Text(t("Reconnect or choose your conversation again.",
                "Подключитесь или выберите чат снова."), style = MaterialTheme.typography.bodySmall, color = LuchBrand.muted)
            // Keep the existing BasicTextField instance and its caret/composition/scroll.
            // A disposed ChatPage cannot edit the next presentation, even on the same route.
            IntentEditor(state.draft, { text -> if (chatAlive) editorAnchor?.let { editSignedInDraft(it, text) } }, t("Describe your task…", "Опишите задачу…"),
                backgroundEnabled && state.account != null, "composer", 3)
            DictationMessage(voice.dictation, state.voiceDraftStatus)
        Row(Modifier.fillMaxWidth().padding(top = 2.dp), verticalAlignment = Alignment.CenterVertically) {
            var attach by remember { mutableStateOf(false) }
            Box {
                IconButton(onClick = { if (backgroundAllowed()) attach = true }, enabled = backgroundEnabled && state.account != null && media.scope != null &&
                    !media.busy && !media.unavailable && media.items.size < MediaLimits().files,
                    modifier = Modifier.testTag("attach-content")) { Icon(Icons.Default.Add, t("Attach", "Добавить")) }
                DropdownMenu(expanded = attach && backgroundEnabled, onDismissRequest = { attach = false }) {
                    DropdownMenuItem(text = { Text(t("Photo or video", "Фото или видео")) }, onClick = { attach = false; if (backgroundAllowed()) onPhotos() })
                    DropdownMenuItem(text = { Text(t("Files", "Файлы")) }, onClick = { attach = false; if (backgroundAllowed()) onFiles() })
                    DropdownMenuItem(text = { Text(t("Take photo", "Сделать фото")) }, onClick = { attach = false; if (backgroundAllowed()) onCamera(MediaOrigin.CAMERA_PHOTO) })
                    DropdownMenuItem(text = { Text(t("Record video", "Снять видео")) }, onClick = { attach = false; if (backgroundAllowed()) onCamera(MediaOrigin.CAMERA_VIDEO) })
                }
            }
            val listening = voice.dictation == DictationPhase.LISTENING
            Spacer(Modifier.weight(1f))
            val voiceLabel = if (listening) t("Cancel dictation", "Отменить диктовку") else t("Dictate", "Диктовать")
            IconButton(onClick = { if (backgroundAllowed()) { if (listening) voice.onCancelDictation() else onDictate() } },
                enabled = backgroundEnabled && state.account?.capabilities?.chat == true, modifier = Modifier.testTag("voice-dictate")) {
                if (listening) Icon(Icons.Default.Close, voiceLabel)
                else Icon(painterResource(R.drawable.ic_voice_mic), voiceLabel)
            }
            if (enlarged || LocalConfiguration.current.screenWidthDp < 340) {
                FilledIconButton(onClick = { if (backgroundAllowed()) scope.launch { if (backgroundAllowed()) workspace.send() } }, enabled = backgroundEnabled && state.canSend && !media.blocksSend,
                    modifier = Modifier.size(56.dp).testTag("send")) {
                    Icon(Icons.AutoMirrored.Filled.Send, t("Send", "Отправить"))
                }
            } else Button(onClick = { if (backgroundAllowed()) scope.launch { if (backgroundAllowed()) workspace.send() } }, enabled = backgroundEnabled && state.canSend && !media.blocksSend,
                modifier = Modifier.heightIn(min = 48.dp).testTag("send")) { Text(t("Send", "Отправить")) }
        }
        }
        }
    }
}

/** A separate, focusable Android window. The activity's entire scaffold (including tablet rail)
 * is behind the system dim layer; Android owns Back and outside-window dismissal. */
@Composable private fun ConversationChooserDialog(state: WorkspaceState, workspace: Workspace,
    request: ConversationChooserRequest, current: () -> Boolean, dismiss: () -> Unit) {
    val scope = rememberCoroutineScope()
    val stillCurrent by rememberUpdatedState(current)
    val close by rememberUpdatedState(dismiss)
    var devicesReady by remember { mutableStateOf(false) }
    var routesReady by remember { mutableStateOf(false) }
    var attempted by remember { mutableStateOf(false) }
    fun active() = stillCurrent()
    suspend fun readDevice(device: Device) {
        if (!active() || !devicesReady || workspace.state.value.busy) return
        routesReady = false
        workspace.selectDevice(device, ::active)
        if (active()) routesReady = workspace.state.value.let { !it.busy && it.selectedDevice == device && it.notice != Notice.READ_UNAVAILABLE }
    }
    suspend fun loadChoices() {
        if (!active() || workspace.state.value.busy) return
        devicesReady = false; routesReady = false; attempted = false
        workspace.loadConversations(::active)
        if (!active()) return
        val refreshed = workspace.state.value
        attempted = true
        devicesReady = !refreshed.busy && refreshed.notice != Notice.READ_UNAVAILABLE
        // Prefer showing the *already committed* route's available device; otherwise the sole
        // device may be read. Neither path selects or changes a conversation automatically.
        val device = refreshed.selectedConversation?.let { route -> refreshed.devices.singleOrNull { it.id == route.deviceId } }
            ?: refreshed.devices.singleOrNull()
        if (devicesReady && device != null) readDevice(device)
    }
    val config = LocalConfiguration.current
    val panelWidth = minOf(560.dp, (config.screenWidthDp.dp - 32.dp).coerceAtLeast(128.dp))
    val panelHeight = minOf(600.dp, (config.screenHeightDp.dp - 48.dp).coerceAtLeast(160.dp))
    val title = t("Choose a conversation", "Выберите чат")
    Dialog(onDismissRequest = { close() }, properties = DialogProperties(
        dismissOnBackPress = true, dismissOnClickOutside = true, usePlatformDefaultWidth = false, decorFitsSystemWindows = true)) {
        val window = (LocalView.current.parent as? DialogWindowProvider)?.window
        SideEffect {
            window?.setGravity(Gravity.CENTER)
            window?.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND)
            window?.setDimAmount(.30f)
        }
        val closeFocus = remember { FocusRequester() }
        LaunchedEffect(request) {
            closeFocus.requestFocus()
            loadChoices()
        }
        Surface(Modifier.width(panelWidth).heightIn(max = panelHeight)
            .semantics { paneTitle = title }.testTag("conversation-sheet"), color = LuchBrand.white,
            shape = RoundedCornerShape(28.dp), tonalElevation = 0.dp) {
            Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(title, style = MaterialTheme.typography.titleLarge,
                        modifier = Modifier.weight(1f).semantics { heading() }.testTag("conversation-chooser-heading"))
                    IconButton(onClick = { close() }, modifier = Modifier.focusProperties { canFocus = true }
                        .focusRequester(closeFocus).testTag("close-conversation-sheet")) {
                        Icon(Icons.Default.Close, t("Close", "Закрыть"))
                    }
                }
                if (state.busy) LinearProgressIndicator(Modifier.fillMaxWidth().padding(vertical = 8.dp))
                LazyColumn(Modifier.fillMaxWidth().weight(1f, fill = false).testTag("conversation-choices-list"),
                    verticalArrangement = Arrangement.spacedBy(6.dp), contentPadding = PaddingValues(bottom = 6.dp)) {
                    if (state.draft.isNotBlank()) item {
                        Text(t("Your unsent draft stays here.", "Ваш черновик сохранится."), color = LuchBrand.muted,
                            style = MaterialTheme.typography.bodySmall)
                    }
                    if (devicesReady) {
                        if (state.devices.size > 1 || state.selectedDevice == null) items(state.devices, key = { "device:${it.id}" }) { device ->
                            val inspected = state.selectedDevice == device
                            OutlinedButton(onClick = { scope.launch { readDevice(device) } }, enabled = !state.busy,
                                colors = ButtonDefaults.outlinedButtonColors(containerColor = if (inspected) LuchBrand.glow else LuchBrand.white),
                                modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).semantics { selected = inspected }
                                    .testTag("choose-device-${device.id}")) { Text(device.label) }
                        }
                        state.selectedConversation?.takeIf { it.deviceId != state.selectedDevice?.id }?.let { committed ->
                            item {
                                val device = state.devices.singleOrNull { it.id == committed.deviceId }?.label
                                Text(t("Current conversation: ", "Текущий чат: ") + providerLabel(committed.provider) +
                                    (device?.let { " · $it" } ?: ""), style = MaterialTheme.typography.bodySmall, color = LuchBrand.muted)
                            }
                        }
                        state.selectedDevice?.takeIf { state.devices.size == 1 }?.let { device ->
                            item { Text(device.label, style = MaterialTheme.typography.bodySmall, color = LuchBrand.muted) }
                        }
                        if (routesReady) items(state.conversations, key = { "route:${it.deviceId}:${it.provider}:${it.thread}" }) { route ->
                            val siblings = state.conversations.filter { it.provider == route.provider }
                            val label = providerLabel(route.provider)
                            val name = if (displayedLocale() == HomeLocale.RU) "Чат $label" else "$label conversation"
                            val chosen = state.selectedConversation == route
                            Column {
                                OutlinedButton(onClick = {
                                    if (active() && routesReady && !workspace.state.value.busy && route in workspace.state.value.conversations) {
                                        workspace.selectConversation(route)
                                        if (active() && workspace.state.value.selectedConversation == route) close()
                                    }
                                }, enabled = !state.busy, colors = ButtonDefaults.outlinedButtonColors(containerColor = if (chosen) LuchBrand.glow else LuchBrand.white),
                                    modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).semantics { selected = chosen }
                                        .testTag("choose-conversation-${route.provider}-${siblings.indexOf(route)}")) {
                                    Text(name + if (siblings.size > 1) " · ${siblings.indexOf(route) + 1}" else "")
                                    if (chosen) { Spacer(Modifier.width(6.dp)); Icon(Icons.Default.Check, null, modifier = Modifier.size(20.dp)) }
                                }
                                if (siblings.size > 1 || state.devices.size > 1) Details("route-details-${route.thread}") {
                                    Text(route.thread); Text(route.deviceId)
                                }
                            }
                        }
                    }
                    if (attempted && !state.busy && (!devicesReady || state.notice == Notice.READ_UNAVAILABLE ||
                            (state.conversations.isEmpty() && (state.devices.isEmpty() || state.selectedDevice != null)))) item {
                        Text(if (!devicesReady || state.notice == Notice.READ_UNAVAILABLE) t("Could not read connections. Try again.", "Не удалось получить чаты. Повторите.")
                            else t("No ready conversation. Connect your account in Home, or try again.", "Нет готовых чатов. Подключите аккаунт в Home или повторите."),
                            color = LuchBrand.muted)
                        TextButton(onClick = { scope.launch { loadChoices() } }) { Text(t("Try again", "Повторить")) }
                    }
                }
            }
        }
    }
}

internal fun shouldFollowHistory(previousTail: String?, nextTail: String, routeChanged: Boolean, wasAtTail: Boolean) =
    routeChanged || previousTail == null || (previousTail != nextTail && wasAtTail)

@Composable private fun DictationMessage(phase: DictationPhase, stored: VoiceDraftStatus) {
    val status = when (phase) {
        DictationPhase.IDLE -> ""
        DictationPhase.LISTENING -> t("System dictation uses the installed speech service and its settings.",
            "Диктовка использует установленную системную службу речи и её настройки.")
        DictationPhase.EDITABLE -> t("Recognized text added. Edit before sending.", "Текст добавлен. Проверьте и отредактируйте перед отправкой.")
        DictationPhase.CANCELLED -> t("Dictation cancelled. Draft unchanged.", "Диктовка отменена. Черновик не изменён.")
        DictationPhase.DENIED -> t("System speech permission denied. You can type instead.",
            "Системное разрешение на диктовку не предоставлено. Можно ввести текст.")
        DictationPhase.UNAVAILABLE -> t("System dictation unavailable. You can type instead.",
            "Системная диктовка недоступна. Можно ввести текст.")
        DictationPhase.NO_MATCH -> t("No speech result returned. Draft unchanged.", "Служба не вернула текст. Черновик не изменён.")
        DictationPhase.FAILED -> t("System dictation did not complete. Try again or type.", "Системная диктовка не завершилась. Повторите или введите текст.")
        DictationPhase.TOO_LONG -> t("Recognized text exceeds the local draft size; nothing was added.",
            "Распознанный текст превышает размер локального черновика; ничего не добавлено.")
        DictationPhase.INTERRUPTED -> t("Dictation interrupted. Start again if needed.", "Диктовка прервана. Начните заново при необходимости.")
    }
    val recovery = when (stored) {
        VoiceDraftStatus.NONE -> ""
        VoiceDraftStatus.RESTORED -> t("Unsent draft restored. Select a conversation and review it.",
            "Неотправленный черновик восстановлен. Выберите чат и проверьте текст.")
        VoiceDraftStatus.INTERRUPTED -> t("Previous dictation was interrupted; no microphone was restarted.",
            "Предыдущая диктовка прервана; микрофон не запускался снова.")
        VoiceDraftStatus.NOT_SAVED -> t("Private draft recovery could not be confirmed. Your current editor is still available.",
            "Восстановление защищённого черновика не подтверждено. Текущий текст можно редактировать.")
    }
    if (status.isNotBlank()) Text(status, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("voice-dictation-status"))
    if (recovery.isNotBlank()) Text(recovery, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("voice-draft-recovery"))
}

@Composable private fun SavedAnswerContent(row: ChatRun, surface: AnswerSurface, state: WorkspaceState,
                                          voice: VoiceControls, reply: ReplyControls) {
    val body = row.reply.orEmpty()
    val locale = displayedLocale()
    val ticket = reply.ticket(row.id, surface, locale)?.takeIf {
        it.epoch == state.epoch && it.replyHash == sha256(body.encodeToByteArray()) && it.target == row.taskObservation()
    }
    val textModifier = Modifier.testTag(if (surface == AnswerSurface.DETAIL) "saved-chat-reply" else "saved-reply-${row.id}")
    if (ticket == null) {
        Text(body, style = MaterialTheme.typography.bodyLarge, modifier = textModifier)
    } else SelectableSavedReplyText(ticket, body, textModifier, reply.onExport)
    if (surface == AnswerSurface.HISTORY)
        Text(t("Saved answer", "Сохранённый ответ"), style = MaterialTheme.typography.labelSmall)
    if (ticket == null) return
    val export = reply.export.takeIf { it.ticket == ticket }
    val enabled = !state.busy && !reply.export.busy
    val current = voice.playback.takeIf { it.ticket == ticket }
    val active = current?.active == true
    val suffix = "${surface.name.lowercase()}-${row.id}"
    SavedAnswerActions(locale, suffix, enabled, active,
        onCopy = { reply.onExport(ticket, AnswerExportAction.COPY, null) },
        onShare = { reply.onExport(ticket, AnswerExportAction.SHARE, null) },
        onSpeak = { if (active) voice.onStopAnswer(ticket) else voice.onRead(ticket) })
    val exportLabel = when (export?.phase) {
        AnswerExportPhase.VERIFYING -> t("Checking saved answer…", "Проверяем сохранённый ответ…")
        AnswerExportPhase.COPIED -> t("Copied", "Скопировано")
        AnswerExportPhase.SHARE_OPENED -> t("Share menu opened", "Открыто меню отправки")
        AnswerExportPhase.UNAVAILABLE -> when (export.deliveryUnavailable) {
            AnswerExportAction.SHARE -> t("System share is unavailable. You can copy the saved answer instead.",
                "Системное меню «Поделиться» недоступно. Можно скопировать сохранённый ответ.")
            AnswerExportAction.COPY -> t("System clipboard is unavailable. Try copying again.",
                "Системный буфер обмена недоступен. Попробуйте скопировать снова.")
            null -> t("Could not verify or export the saved answer. Try again.",
                "Не удалось подтвердить или передать сохранённый ответ. Попробуйте снова.")
        }
        else -> ""
    }
    if (exportLabel.isNotBlank()) Text(exportLabel, style = MaterialTheme.typography.bodySmall, color = LuchBrand.muted,
        modifier = Modifier.testTag("reply-export-status").semantics { liveRegion = LiveRegionMode.Polite })
    val label = when (current?.phase) {
        PlaybackPhase.PREPARING -> t("Preparing saved answer…", "Готовим сохранённый ответ…")
        PlaybackPhase.SPEAKING -> t("Reading…", "Читаем…")
        PlaybackPhase.FINISHED -> t("Finished", "Прочитано")
        PlaybackPhase.STOPPED -> t("Stopped", "Остановлено")
        PlaybackPhase.UNAVAILABLE -> t("Local system voice unavailable.", "Локальный системный голос недоступен.")
        PlaybackPhase.READ_UNAVAILABLE -> t("Saved answer could not be verified.", "Сохранённый ответ не подтверждён.")
        PlaybackPhase.FAILED -> t("System speech stopped or failed.", "Системная речь прервана или недоступна.")
        else -> ""
    }
    if (label.isNotBlank()) Text(label, style = MaterialTheme.typography.bodySmall, color = LuchBrand.muted,
        modifier = Modifier.testTag("voice-read-status").semantics { liveRegion = LiveRegionMode.Polite })
}

@Suppress("DEPRECATION")
@Composable internal fun SelectableSavedReplyText(ticket: VoiceAnswerTicket, body: String, modifier: Modifier,
                                               onExport: (VoiceAnswerTicket, AnswerExportAction, String?) -> Unit) {
    key(ticket) {
        val request by rememberUpdatedState(onExport)
        val clipboard = remember { SavedReplySelectionClipboard { selected -> request(ticket, AnswerExportAction.COPY, selected) } }
        DisposableEffect(clipboard) { onDispose { clipboard.detach() } }
        CompositionLocalProvider(LocalClipboardManager provides clipboard) {
            SelectionContainer { Text(body, style = MaterialTheme.typography.bodyLarge, modifier = modifier) }
        }
    }
}

@Composable private fun localFileCount(media: MediaDraftState, legacyCount: Int): String =
    t("Files", "Файлы") + " · " + if (legacyCount == 0) "${media.items.size}/${MediaLimits().files}"
    else (media.items.size + legacyCount).toString()

@Composable private fun localCopyLabel(media: MediaDraftState): String = when {
    media.notice == MediaDraftNotice.CANCEL_REQUESTED -> t("Cancelling…", "Отмена…")
    media.copying -> t("Preparing files on this device…", "Сохраняем файлы на устройстве…")
    media.busy -> t("Updating local files…", "Обновляем список файлов…")
    media.notice == MediaDraftNotice.STORE_UNAVAILABLE -> t("Local files unavailable.", "Локальные файлы недоступны.")
    media.notice == MediaDraftNotice.IMPORT_UNAVAILABLE -> t("Could not open selected files.", "Не удалось открыть выбранные файлы.")
    media.notice == MediaDraftNotice.TOO_MANY && media.items.isEmpty() -> t("File limit reached.", "Достигнут предел файлов.")
    else -> t("Remove to send text.", "Уберите, чтобы отправить текст.")
}

@Composable private fun LocalCopyProgress(media: MediaDraftState, modifier: Modifier = Modifier) {
    val p = media.progress
    if (p?.expected != null && p.expected > 0) {
        LinearProgressIndicator(progress = { (p.read.toDouble() / p.expected).coerceIn(0.0, 1.0).toFloat() },
            modifier = modifier.fillMaxWidth())
    } else {
        // An unknown length is not a percentage. Show the real number of selected
        // bytes copied, including when a provider has not reported its size.
        val label = when {
            p == null -> t("Waiting for file…", "Ожидаем файл…")
            p.expected == null -> humanSize(p.read) + " · " + t("size unknown", "размер неизвестен")
            else -> humanSize(p.read) + " / " + humanSize(p.expected)
        }
        Text(label, style = MaterialTheme.typography.bodySmall, color = LuchBrand.muted,
            modifier = modifier.fillMaxWidth().semantics { progressBarRangeInfo = ProgressBarRangeInfo.Indeterminate })
    }
}

/** A bounded-height amount of content, irrespective of how many files or how long their
 * names are. The editor and its Send control stay in the normal Chat layout. */
@Composable private fun MediaDraftSummary(media: MediaDraftState, legacyCount: Int, open: () -> Unit, enabled: Boolean) {
    if (!media.hasReview() && legacyCount == 0) return
    OutlinedButton(onClick = open, enabled = enabled,
        modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp).heightIn(min = 48.dp).testTag("review-local-files"),
        shape = MaterialTheme.shapes.medium,
        colors = ButtonDefaults.outlinedButtonColors(containerColor = LuchBrand.soft, contentColor = LuchBrand.ink),
        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(localFileCount(media, legacyCount), style = MaterialTheme.typography.labelLarge)
                Text(localCopyLabel(media), style = MaterialTheme.typography.bodySmall, modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                if (media.copying) LocalCopyProgress(media)
            }
            Icon(Icons.Default.List, t("Review files", "Просмотреть файлы"))
        }
    }
}

/** A single scroll region for explanations, all rows and expanded details. The count,
 * scroll cue and return action stay outside it; no nested list or separate detail window. */
@Composable private fun MediaReviewDialog(media: MediaDraftState, legacy: List<LocalAttachment>, close: () -> Unit,
    onRemove: (String) -> Unit, onRemoveLegacy: (String) -> Unit, onCancel: () -> Unit, onRetry: () -> Unit, onDismiss: () -> Unit) {
    val config = LocalConfiguration.current
    val narrow = config.screenWidthDp < 360
    val width = minOf(560.dp, (config.screenWidthDp.dp - if (narrow) 16.dp else 32.dp).coerceAtLeast(128.dp))
    val height = minOf(760.dp, (config.screenHeightDp.dp - if (narrow) 24.dp else 48.dp).coerceAtLeast(160.dp))
    val title = localFileCount(media, legacy.size)
    val scroll = rememberScrollState()
    Dialog(onDismissRequest = close, properties = DialogProperties(dismissOnBackPress = true,
        dismissOnClickOutside = true, usePlatformDefaultWidth = false, decorFitsSystemWindows = true)) {
        val window = (LocalView.current.parent as? DialogWindowProvider)?.window
        SideEffect {
            window?.setGravity(Gravity.CENTER)
            window?.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND)
            window?.setDimAmount(.30f)
        }
        Surface(Modifier.width(width).heightIn(max = height).testTag("local-files-dialog").semantics { paneTitle = title },
            color = LuchBrand.white, shape = RoundedCornerShape(28.dp), tonalElevation = 0.dp) {
            Column(Modifier.fillMaxWidth().padding(horizontal = if (narrow) 12.dp else 16.dp, vertical = 12.dp)) {
                Text(title, style = MaterialTheme.typography.titleLarge,
                    modifier = Modifier.fillMaxWidth().semantics { heading() }.testTag("local-files-count"))
                if (scroll.maxValue > 0 && scroll.maxValue != Int.MAX_VALUE)
                    Text(t("Scroll to see all files.", "Прокрутите, чтобы увидеть все файлы."),
                        color = LuchBrand.muted, style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.testTag("local-files-scroll-hint"))
                Column(Modifier.fillMaxWidth().weight(1f, fill = false).verticalScroll(scroll).padding(vertical = 8.dp)
                    .testTag("local-files-list"), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    if (media.busy) {
                        Text(localCopyLabel(media), style = MaterialTheme.typography.bodyMedium,
                            modifier = Modifier.testTag("local-files-status").semantics { liveRegion = LiveRegionMode.Polite })
                        if (media.copying) {
                            LocalCopyProgress(media, Modifier.testTag("local-files-progress"))
                            media.progress?.takeIf { it.expected != null && it.expected > 0 }?.let { p ->
                                Text(humanSize(p.read) + " / " + humanSize(p.expected!!),
                                    style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("local-files-progress-bytes"))
                            }
                            TextButton(onClick = onCancel, enabled = media.notice != MediaDraftNotice.CANCEL_REQUESTED,
                                modifier = Modifier.heightIn(min = 48.dp).testTag("cancel-local-copy")) { Text(t("Cancel", "Отменить")) }
                        }
                    }
                    if (media.items.isNotEmpty() || legacy.isNotEmpty()) {
                        val allSaved = legacy.isEmpty() && media.items.all { it.ref != null }
                        Text(if (allSaved) t("Files are saved on this device. Sending attachments isn’t available yet. Remove them to send text.",
                            "Файлы сохранены на устройстве. Отправка вложений пока недоступна. Уберите их, чтобы отправить текст.")
                        else t("Sending attachments isn’t available yet. Remove the file entries to send text.",
                            "Отправка вложений пока недоступна. Уберите файлы из списка, чтобы отправить текст."),
                            style = MaterialTheme.typography.bodyMedium, modifier = Modifier.testTag("local-files-explanation"))
                        if (media.items.isNotEmpty()) Text(humanSize(media.items.sumOf { it.ref?.bytes ?: 0L }) + " / " + humanSize(MediaLimits().bytes),
                            color = LuchBrand.muted, style = MaterialTheme.typography.bodySmall)
                    }
                    when (media.notice) {
                        MediaDraftNotice.TOO_MANY -> Text(t("Up to six files. Extra selections were not saved.",
                            "До шести файлов. Остальные не сохранены."), style = MaterialTheme.typography.bodyMedium)
                        MediaDraftNotice.STORE_UNAVAILABLE -> {
                            Text(localCopyLabel(media), style = MaterialTheme.typography.bodyMedium)
                            TextButton(onClick = onRetry, enabled = !media.busy, modifier = Modifier.heightIn(min = 48.dp)) { Text(t("Retry", "Повторить")) }
                        }
                        MediaDraftNotice.IMPORT_UNAVAILABLE -> {
                            Text(localCopyLabel(media), style = MaterialTheme.typography.bodyMedium)
                            TextButton(onClick = onDismiss, enabled = !media.busy, modifier = Modifier.heightIn(min = 48.dp)
                                .testTag("dismiss-local-import")) { Text(t("Dismiss", "Закрыть")) }
                        }
                        else -> Unit
                    }
                    media.items.forEach { item -> key(item.id) {
                        HorizontalDivider(color = LuchBrand.line)
                        val status = when (item.phase) {
                            StagePhase.READY -> t("Saved on this device", "Сохранён на устройстве") + " · " + humanSize(item.bytes!!)
                            StagePhase.COPYING -> t("Preparing…", "Подготовка…")
                            StagePhase.INTERRUPTED -> t("Interrupted — choose again", "Прервано — выберите снова")
                            StagePhase.CANCELLED -> t("Cancelled", "Отменено")
                            StagePhase.PERMISSION_DENIED -> t("File permission denied or revoked", "Доступ к файлу запрещён или отозван")
                            StagePhase.SIZE_LIMIT -> t("Selected bytes exceed the limit", "Превышен размер вложений")
                            StagePhase.SIZE_MISMATCH -> t("Incomplete or changed file", "Файл неполный или изменился")
                            StagePhase.CORRUPT -> t("Local snapshot changed — choose again", "Локальный файл изменился — выберите снова")
                            StagePhase.UNAVAILABLE -> t("Cannot read this file", "Не удалось прочитать файл")
                        }
                        LocalFileRow(item.id, item.meta.name, status, item.meta.mime, item.ref?.sha256, !media.busy) { onRemove(item.id) }
                    } }
                    // Retain the original M1 local-only entry presentation if present;
                    // it is not an M2 verified byte snapshot or a newly admitted route.
                    legacy.forEach { item -> key(item.uri) {
                        HorizontalDivider(color = LuchBrand.line)
                        LocalFileRow("legacy-" + sha256(item.uri.encodeToByteArray()), item.name,
                            t("Selected locally", "Выбран локально"), item.mime, null, !media.busy) { onRemoveLegacy(item.uri) }
                    } }
                }
                HorizontalDivider(color = LuchBrand.line)
                TextButton(onClick = close, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).testTag("close-local-files")) {
                    Text(t("Back to draft", "К черновику"))
                }
            }
        }
    }
}

@Composable private fun LocalFileRow(id: String, name: String, status: String, mime: String, hash: String?, canRemove: Boolean,
                                     remove: () -> Unit) {
    var details by rememberSaveable { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth().semantics { isTraversalGroup = true },
        verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(name, Modifier.fillMaxWidth().testTag("media-name-$id"), style = MaterialTheme.typography.bodyMedium)
        Text(status, style = MaterialTheme.typography.bodySmall, color = LuchBrand.muted, modifier = Modifier.testTag("media-status-$id"))
        val detailLabel = if (details) t("Hide details", "Скрыть детали") else t("Details", "Детали")
        val removeLabel = t("Remove", "Убрать")
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            TextButton(onClick = { details = !details }, modifier = Modifier.weight(1f).heightIn(min = 48.dp)
                .testTag("media-details-$id").semantics { contentDescription = "$detailLabel: $name" }) { Text(detailLabel) }
            TextButton(onClick = remove, enabled = canRemove, modifier = Modifier.weight(1f).heightIn(min = 48.dp)
                .testTag("media-remove-$id").semantics { contentDescription = "$removeLabel: $name" }) { Text(removeLabel) }
        }
        if (details) Column(Modifier.fillMaxWidth().background(LuchBrand.soft, MaterialTheme.shapes.medium).padding(10.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(mime, style = MaterialTheme.typography.bodySmall)
            hash?.let { Text("SHA-256 $it", style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("media-hash-$id")) }
        }
    }
}

@Composable
private fun TasksPage(state: WorkspaceState, workspace: Workspace, onSave: () -> Unit, onShare: () -> Unit, onOpen: () -> Unit,
    preview: ArtifactPreviewState, exportBusy: Boolean, onPage: (Int) -> Unit, deviceNotice: DeviceNotice, native: Boolean) {
    val scope = rememberCoroutineScope()
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val canRead = state.account?.coreReady == true && state.account.capabilities.jobList
    LaunchedEffect(lifecycle, workspace, state.epoch, canRead) {
        if (!canRead) return@LaunchedEffect
        val epoch = state.epoch
        lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            // Read only while this task surface is visible and the verified binding remains current.
            workspace.refreshTasks()
            while (workspace.state.value.epoch == epoch && workspace.state.value.account?.capabilities?.jobList == true) {
                delay(workspace.state.value.nativeTasks.pollDelayMillis)
                if (workspace.state.value.epoch == epoch) workspace.refreshTasks()
            }
        }
    }
    LazyColumn(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(12.dp),
        contentPadding = PaddingValues(vertical = 12.dp)) {
        if (native && state.history.isNotEmpty()) {
            item {
                Text(t("Your conversations", "Ваши чаты"), style = MaterialTheme.typography.headlineSmall)
                Text(t("Open a saved answer. Nothing will run again.", "Откройте сохранённый ответ. Повторного запуска не будет."),
                    color = LuchBrand.muted, style = MaterialTheme.typography.bodyMedium)
            }
            items(state.history.sortedByDescending { it.createdSeconds }, key = { "chat-${it.id}" }) { row ->
                Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.large, color = LuchBrand.white) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(row.message, style = MaterialTheme.typography.titleMedium, maxLines = 3, overflow = TextOverflow.Ellipsis)
                        formattedDate(row.createdSeconds)?.let { Text(it, color = LuchBrand.muted, style = MaterialTheme.typography.bodySmall) }
                        if (row.isProven) {
                            Text(row.reply.orEmpty(), maxLines = 2, overflow = TextOverflow.Ellipsis, color = LuchBrand.muted)
                            val target = row.taskObservation()
                            val owner = state.account
                            if (target != null && owner != null && owner.capabilities.resultRead)
                                Button(onClick = { scope.launch { workspace.openSavedResult(owner.journalScope, target) } },
                                    enabled = !state.busy, modifier = Modifier.testTag("history-open-answer-${row.id}")) {
                                    Text(t("Open saved answer", "Открыть сохранённый ответ"))
                                }
                        } else {
                            Text(if (row.phase == ChatPhase.PENDING || row.phase == ChatPhase.ADMITTING) t("Awaiting response…", "Ожидается ответ…")
                                else t("Outcome not confirmed", "Итог не подтверждён"), color = LuchBrand.muted)
                            if (row.canReadResult && state.account?.capabilities?.resultRead == true)
                                TextButton(onClick = { scope.launch { workspace.readResult(row.id) } }, enabled = !state.busy) {
                                    Text(t("Read result", "Получить ответ"))
                                }
                        }
                        Details("history-chat-details-${row.id}") {
                            Text(row.id); Text("${providerLabel(row.conversation.provider)} · ${row.conversation.thread}")
                            row.receipt?.let { Text("SHA-256 $it") }
                        }
                    }
                }
            }
        }
        item {
            Text(t("Saved tasks & files", "Задачи и файлы"), style = MaterialTheme.typography.headlineSmall)
            if (state.nativeTasks.partial) Text(t("Some sources are unavailable or the list is partial.", "Часть источников недоступна или список неполный."))
            if (!canRead) Text(t("Task history is not available.", "История задач недоступна."))
            else {
                if (state.nativeTasks.readState == TaskReadState.UNAVAILABLE) Text(t("Current saved status is unavailable. Checking again will not repeat a task.",
                    "Текущий статус недоступен. Повторная проверка не запускает задачу заново."))
                if (!state.nativeTasks.journalReady) Text(t("Local recovery journal is unavailable. Refresh status before cancelling.",
                    "Локальный журнал восстановления недоступен. Обновите статус перед отменой."))
                if (state.nativeTasks.readState == TaskReadState.CURRENT && state.nativeTasks.entries.isEmpty()) Text(t("No recent tasks.", "Недавних задач нет."))
                OutlinedButton(onClick = { scope.launch { workspace.refreshTasks() } }, enabled = !state.busy,
                    modifier = Modifier.testTag("native-task-refresh")) { Text(t("Check saved status", "Проверить статус")) }
            }
        }
        if (state.artifactSelection != null && state.artifact == null) item {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(t("Previously selected file", "Ранее выбранный файл"), style = MaterialTheme.typography.titleMedium)
                    Text(t("Read this same saved file again; no task will be repeated.", "Прочитать тот же сохранённый файл; задача не запустится снова."))
                    Button(onClick = { scope.launch { workspace.resumeArtifact() } },
                        enabled = !state.busy && state.account?.capabilities?.artifactRead == true,
                        modifier = Modifier.testTag("artifact-reopen")) { Text(t("Reopen saved file", "Открыть сохранённый файл")) }
                    TextButton(onClick = workspace::forgetArtifact, enabled = !state.busy) { Text(t("Forget selection", "Забыть выбор")) }
                    Details("remembered-file-details") { Text(state.artifactSelection.jobId) }
                }
            }
        }
        if (!state.artifactJournalReady) item {
            Text(t("Local file-selection recovery is unavailable. You can still read an owned file.",
                "Восстановление выбора файла недоступно. Свой файл по-прежнему можно прочитать."))
        }
        items(state.nativeTasks.entries, key = { it.id }) { entry ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(when (entry.row?.tool) {
                        "files_read" -> t("File result", "Результат: файл")
                        "device_list" -> t("Connected device check", "Проверка устройств")
                        "chat_bridge_send" -> t("Message task", "Задача в чате")
                        else -> t("Saved task", "Сохранённая задача")
                    }, style = MaterialTheme.typography.titleMedium)
                    formattedDate(entry.row?.createdAt)?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = LuchBrand.muted) }
                    Text(taskStatusLabel(entry), style = MaterialTheme.typography.bodyLarge)
                    taskCancelNote(entry)?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
                    if (state.nativeTasks.mayCancel(entry)) {
                        OutlinedButton(onClick = { scope.launch { workspace.cancelTask(entry.id) } }, enabled = !state.busy,
                            modifier = Modifier.testTag("cancel-task-${entry.id}")) {
                            Text(if (entry.memo?.cancel == null) t("Cancel waiting job", "Отменить задание в очереди")
                                else t("Cancel waiting job again", "Повторно отменить задание в очереди"))
                        }
                    }
                    if (entry.mayReadFile && state.account?.capabilities?.artifactRead == true) {
                        Button(onClick = { scope.launch { if (native) workspace.openArtifactDetail(entry.id) else workspace.readArtifact(entry.id) } },
                            enabled = !state.busy, modifier = Modifier.testTag("read-artifact-${entry.id}")) {
                            Text(t("Read saved file", "Получить файл"))
                        }
                    }
                    val target = entry.taskObservation()
                    val owner = state.account
                    if (native && target?.terminal == true && !target.file && owner != null && owner.capabilities.jobList)
                        TextButton(onClick = { scope.launch { workspace.openSavedResult(owner.journalScope, target) } },
                            enabled = !state.busy, modifier = Modifier.testTag("open-saved-task-${entry.id}")) {
                            Text(t("Open saved status", "Открыть сохранённый статус"))
                        }
                    Details("task-details-${entry.id}") {
                        Text(entry.id, style = MaterialTheme.typography.bodySmall)
                        entry.row?.let { Text(it.tool, style = MaterialTheme.typography.bodySmall) }
                    }
                }
            }
        }
        state.artifact?.let { file ->
            item {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        ArtifactPanel(file, preview, !state.busy && !exportBusy, onPage, onOpen, onSave, onShare, deviceNotice)
                    }
                }
            }
        }
    }
}

@Composable private fun taskPhaseLabel(phase: NativeTaskPhase): String = when (phase) {
    NativeTaskPhase.WAITING -> t("Waiting", "В очереди")
    NativeTaskPhase.DISPATCHED -> t("Dispatched to executor", "Передано исполнителю")
    NativeTaskPhase.COMPLETED -> t("Completed (saved status)", "Выполнено (сохранённый статус)")
    NativeTaskPhase.CANCELLED -> t("Cancelled", "Отменено")
    NativeTaskPhase.UNAVAILABLE -> t("Unavailable", "Недоступно")
    NativeTaskPhase.UNKNOWN -> t("Outcome not confirmed", "Итог не подтверждён")
    NativeTaskPhase.FINISHED -> t("Already finished; check saved status", "Уже завершено; проверьте статус")
}

@Composable private fun taskStatusLabel(entry: TaskEntry): String {
    if (entry.cancelling) return t("Cancelling…", "Отменяем…")
    return when (entry.freshness) {
        TaskFreshness.CURRENT, TaskFreshness.RECEIPT -> taskPhaseLabel(entry.phase)
        TaskFreshness.CONFLICT -> t("Conflicting saved status; check again", "Сведения о статусе расходятся; проверьте снова")
        TaskFreshness.NOT_VISIBLE -> t("Not in the current recent list", "Задача не видна в текущем списке") +
            if (entry.memo?.terminal == true) " · ${taskPhaseLabel(entry.memo.phase)}" else " · ${taskPhaseLabel(NativeTaskPhase.UNKNOWN)}"
        TaskFreshness.UNAVAILABLE -> t("Current status unavailable", "Текущий статус недоступен") +
            if (entry.memo?.terminal == true) " · ${taskPhaseLabel(entry.memo.phase)}" else " · ${taskPhaseLabel(NativeTaskPhase.UNKNOWN)}"
    }
}

@Composable private fun taskCancelNote(entry: TaskEntry): String? {
    val mark = entry.memo?.cancel ?: return null
    if (entry.cancelling) return t("Only this existing task ID will be cancelled.", "Отмена относится только к этому существующему ID задачи.")
    if (mark.readback == TaskReadback.TERMINAL && entry.phase == NativeTaskPhase.CANCELLED)
        return t("Cancellation confirmed by saved status.", "Отмена подтверждена сохранённым статусом.")
    if (mark.readback == TaskReadback.WAITING && entry.freshness == TaskFreshness.CURRENT)
        return t("The task is still waiting. A new explicit cancellation is possible.", "Задача всё ещё в очереди. Можно явно повторить отмену.")
    return when (mark.receipt?.kind) {
        CancelKind.CANCELLED -> t("Cancellation receipt received.", "Получено подтверждение отмены.")
        CancelKind.ALREADY_DONE -> t("The task had already finished; no task was repeated.", "Задача уже завершилась; повторного запуска не было.")
        CancelKind.CLAIMED -> t("Already dispatched. Cancellation was not performed.", "Уже передано исполнителю. Отмена не выполнена.")
        CancelKind.NOT_FOUND -> t("The task could not be found in the current account; check status.", "В текущем аккаунте задача не найдена; проверьте статус.")
        CancelKind.UNAVAILABLE -> t("Cancellation unavailable. Check saved status.", "Отмена недоступна. Проверьте сохранённый статус.")
        CancelKind.UNCONFIRMED, null -> t("Cancellation not confirmed. No automatic repeat.", "Отмена не подтверждена. Автоматического повтора не было.")
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun AccountPage(state: WorkspaceState, onAccount: (String?) -> Unit, deviceNotice: DeviceNotice, session: SessionControls?, showWordmark: Boolean) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (showWordmark) LuchWordmark(100.dp)
        Text(t("Your account", "Ваш аккаунт"), style = MaterialTheme.typography.headlineSmall)
        if (session == null) {
            Text(t("This offline fixture has two synthetic accounts. It is not signed into production.",
                "В локальном тесте два синтетических аккаунта. Рабочий аккаунт не подключён."))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(selected = state.account?.username == "fixture-a", onClick = { onAccount("fixture-a") }, label = { Text("Fixture A") })
                FilterChip(selected = state.account?.username == "fixture-b", onClick = { onAccount("fixture-b") }, label = { Text("Fixture B") })
            }
            OutlinedButton(onClick = { onAccount(null) }) { Text(t("Disconnect", "Отключить")) }
        } else {
            Text(session.state.proof?.username.orEmpty(), style = MaterialTheme.typography.titleLarge)
            Text(t("Verified synthetic session. No production account is connected.", "Проверена тестовая сессия. Рабочий аккаунт не подключён."))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = session.onSignOut) { Text(t("Sign out", "Выйти")) }
                TextButton(onClick = session.onSignOut) { Text(t("Use another account", "Другой аккаунт")) }
            }
        }
        HorizontalDivider()
        Text(t("Permissions & capabilities", "Разрешения и возможности"), style = MaterialTheme.typography.titleLarge)
        if (session != null) {
            Text(t("Task notifications", "Уведомления о задачах"), style = MaterialTheme.typography.titleMedium)
            Text(if (session.noticeAccess.permitted) t("System notifications enabled", "Системные уведомления включены")
                else t("System notifications disabled", "Системные уведомления выключены"),
                modifier = Modifier.testTag("task-notification-access"))
            Text(t("For saved task transitions observed by this app. No remote push while the app is closed.",
                "Для изменений сохранённых задач, замеченных приложением. Удалённых push при закрытом приложении пока нет."),
                style = MaterialTheme.typography.bodySmall)
            if (!session.noticeAccess.journalReady)
                Text(t("Notification recovery storage is unavailable. Saved tasks can still be read.",
                    "Хранилище восстановления уведомлений недоступно. Задачи по-прежнему можно читать."))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (!session.noticeAccess.permitted) OutlinedButton(onClick = session.onEnableNotices,
                    modifier = Modifier.testTag("enable-task-notifications")) { Text(t("Enable", "Включить")) }
                TextButton(onClick = session.onNoticeSettings) { Text(t("System settings", "Настройки системы")) }
            }
            HorizontalDivider()
        }
        val account = state.account
        Text(t("Core session", "Сессия Core") + ": " + if (account?.coreReady == true) t("fixture connected", "подключён тест") else t("not connected", "не подключена"))
        Text(t("Conversation · result · task history: selected account only.", "Чат, результат, история задач: только выбранный аккаунт."))
        Text(t("Photos, videos and files: system picker, camera or share sheet; selected bytes are kept privately for this draft. Remove or Disconnect clears local copies.",
            "Фото, видео и файлы: системный выбор, камера или «Поделиться»; выбранные байты хранятся локально. Удаление или отключение очищает копии."))
        Text(t("Dictation: system recognizer when installed; text is reviewed before Send.",
            "Диктовка: системное распознавание при наличии; текст проверяется перед отправкой."))
        Text(t("Live AI, token streaming, media upload and native production sign-in are not connected.",
            "Живой ИИ, поток токенов, загрузка медиа и рабочий нативный вход пока не подключены."))
        if (deviceNotice == DeviceNotice.DICTATION_UNAVAILABLE) Text(t("System dictation is unavailable.", "Системная диктовка недоступна."))
    }
}
