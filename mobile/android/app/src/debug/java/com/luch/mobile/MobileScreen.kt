package com.luch.mobile

import android.os.Build
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private val LocalExplicitLocale = compositionLocalOf<HomeLocale?> { null }

internal data class SessionControls(
    val state: NativeSessionState, val onChoose: (HomeSelection) -> Unit, val onStart: () -> Unit,
    val onCancel: () -> Unit, val onRetry: () -> Unit, val onSignOut: () -> Unit, val onReset: () -> Unit,
    val onOpenWeb: () -> Unit, val webUnavailable: Boolean,
    val noticeAccess: NoticeAccess = NoticeAccess(), val staleNotice: Boolean = false,
    val onDismissNotice: () -> Unit = {}, val onEnableNotices: () -> Unit = {}, val onNoticeSettings: () -> Unit = {},
)
internal data class VoiceControls(
    val dictation: DictationPhase, val playback: PlaybackState,
    val onCancelDictation: () -> Unit, val onRead: (String, AnswerSurface) -> Unit,
    val onStopSpeech: () -> Unit, val onLegacyPage: (MobileDestination) -> Unit,
)

@Composable
private fun t(en: String, ru: String): String =
    if ((LocalExplicitLocale.current?.wire ?: LocalConfiguration.current.locales[0].language) == "ru") ru else en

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
    Notice.MEDIA_NOT_UPLOADED -> t("Selected locally. Home attachment upload is not available yet.", "Выбрано локально. Загрузка вложений в Home пока недоступна.")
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
    session: SessionControls? = null,
) {
    val selectedMedia = if (media.epoch == state.epoch && state.account != null) media else MediaDraftState()
    val context = LocalContext.current
    val dark = isSystemInDarkTheme()
    // Platform defaults for the fixture; the Founder wordmark/tokens will be supplied by HEA.
    val colors = if (Build.VERSION.SDK_INT >= 31) {
        if (dark) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
    } else if (dark) darkColorScheme() else lightColorScheme()
    CompositionLocalProvider(LocalExplicitLocale provides session?.state?.selection?.locale) {
    MaterialTheme(colorScheme = colors) {
        var legacyPage by rememberSaveable { mutableStateOf(MobileDestination.CHAT) }
        val page = session?.state?.selection?.section ?: legacyPage
        val signedIn = session == null || session.state.stage == SessionStage.SIGNED_IN
        val scope = rememberCoroutineScope()
        Scaffold(topBar = {
            Column {
                TopAppBar(title = {
                    Column {
                        Text("Luch")
                        Text(t("Offline fixture • synthetic data", "Локальный тест • синтетические данные"),
                            style = MaterialTheme.typography.labelSmall)
                    }
                }, actions = {
                    if (session != null) TextButton(onClick = {
                        session.onChoose(session.state.selection.copy(locale = if (session.state.selection.locale == HomeLocale.RU) HomeLocale.EN else HomeLocale.RU))
                    }) { Text(t("РУ", "EN")) }
                    TextButton(onClick = { if (session == null) scope.launch { workspace.refresh() } else session.onRetry() },
                        enabled = signedIn && !state.busy && state.account != null) { Text(t("Refresh", "Обновить")) }
                })
                TabRow(selectedTabIndex = page.ordinal) {
                    MobileDestination.entries.forEach { p ->
                        Tab(selected = p == page, onClick = {
                            if (session == null) { voice.onLegacyPage(p); legacyPage = p }
                            else session.onChoose(session.state.selection.copy(section = p))
                        }, text = { Text(when (p) {
                            MobileDestination.CHAT -> t("Chat", "Чат")
                            MobileDestination.TASKS -> t("Tasks", "Задачи")
                            MobileDestination.ACCOUNT -> t("Account", "Аккаунт")
                        }) })
                    }
                }
                if (state.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            }
        }) { contentPadding ->
            Box(Modifier.fillMaxSize().padding(contentPadding).imePadding(), contentAlignment = Alignment.TopCenter) {
                Column(Modifier.widthIn(max = 760.dp).fillMaxWidth().fillMaxHeight().padding(horizontal = 16.dp)) {
                    val n = if (deviceNotice == DeviceNotice.DICTATION_UNAVAILABLE)
                        t("System dictation is unavailable. You can still type.", "Системная диктовка недоступна. Можно ввести текст.")
                    else if (deviceNotice == DeviceNotice.CAPTURE_UNAVAILABLE)
                        t("System camera is unavailable. Choose an existing file instead.", "Системная камера недоступна. Выберите готовый файл.")
                    else notice(state.notice)
                    if (signedIn && n.isNotBlank()) Text(n, Modifier.padding(vertical = 8.dp), style = MaterialTheme.typography.bodySmall)
                    if (signedIn && offered != null) {
                        Card(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
                            Column(Modifier.padding(12.dp)) {
                                Text(t("Add shared content?", "Добавить то, чем поделились?"), style = MaterialTheme.typography.titleMedium)
                                Text(t("Review ${offered.uris.size} selected files and text before sending.",
                                    "Проверьте выбранные файлы (${offered.uris.size}) и текст перед отправкой."))
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Button(onClick = onAcceptShare, enabled = state.account != null && selectedMedia.scope != null &&
                                        !selectedMedia.busy && !selectedMedia.unavailable) { Text(t("Add to draft", "В черновик")) }
                                    TextButton(onClick = onDiscardShare) { Text(t("Discard", "Отменить")) }
                                }
                            }
                        }
                    }
                    if (session?.staleNotice == true) {
                        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(t("This notification is no longer available for the verified session.",
                                "Это уведомление недоступно для подтверждённой сессии."), Modifier.weight(1f),
                                style = MaterialTheme.typography.bodySmall)
                            TextButton(onClick = session.onDismissNotice) { Text(t("Dismiss", "Закрыть")) }
                        }
                    }
                    if (session != null && !signedIn) SessionSignInPage(session)
                    else if (session != null && state.openedResult?.target?.destination == page) {
                        SavedResultPage(state, workspace::closeSavedResult, session.onRetry, onSave, onShare, onOpen,
                            artifactPreview, artifactExportBusy, onPreviewPage, deviceNotice, voice)
                    }
                    else when (page) {
                        MobileDestination.CHAT -> ChatPage(state, workspace, selectedMedia, onPhotos, onFiles, onCamera,
                            onRemoveMedia, onCancelMedia, onRetryMedia, onDismissMediaFailure, onDictate, voice)
                        MobileDestination.TASKS -> TasksPage(state, workspace, onSave, onShare, onOpen,
                            artifactPreview, artifactExportBusy, onPreviewPage, deviceNotice, session != null)
                        MobileDestination.ACCOUNT -> AccountPage(state, onAccount, deviceNotice, session)
                    }
                }
            }
        }
    }
    }
}

/** Notification handoff presents the exact saved reply/file/status ahead of the normal history lists. */
@Composable private fun SavedResultPage(state: WorkspaceState, onClose: () -> Unit, onRetry: () -> Unit,
                                        onSave: () -> Unit, onShare: () -> Unit, onOpen: () -> Unit,
                                        preview: ArtifactPreviewState, exportBusy: Boolean, onPage: (Int) -> Unit,
                                        deviceNotice: DeviceNotice, voice: VoiceControls) {
    val result = state.openedResult ?: return
    BackHandler(onBack = onClose)
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(vertical = 16.dp).testTag("saved-result-detail"),
        verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(t("Saved result", "Сохранённый результат"), Modifier.weight(1f), style = MaterialTheme.typography.headlineSmall)
            TextButton(onClick = onClose) { Text(t("Close", "Закрыть")) }
        }
        Text(result.target.id, style = MaterialTheme.typography.labelSmall)
        when (result.phase) {
            ResultViewPhase.READING -> {
                LinearProgressIndicator(Modifier.fillMaxWidth())
                Text(t("Reading the existing result…", "Получаем существующий результат…"))
            }
            ResultViewPhase.CHAT -> result.chat?.let { row ->
                Text(row.conversation.provider + " · " + row.conversation.thread, style = MaterialTheme.typography.labelLarge)
                Text(row.reply.orEmpty(), style = MaterialTheme.typography.bodyLarge, modifier = Modifier.testTag("saved-chat-reply"))
                ReadAloudControl(row, AnswerSurface.DETAIL, state, voice)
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
        if (result.phase != ResultViewPhase.READING)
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
    Text("${file.size} B · SHA-256 ${file.localSha256.take(12)}…")
    Text(t("Original saved bytes verified by Home. Preview is local.", "Исходные сохранённые байты проверены Home. Предпросмотр локальный."),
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
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton(onClick = onSave, enabled = enabled, modifier = Modifier.weight(1f)) { Text(t("Save", "Сохранить")) }
        OutlinedButton(onClick = onShare, enabled = enabled, modifier = Modifier.weight(1f)) { Text(t("Share", "Поделиться")) }
    }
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

@Composable private fun SessionSignInPage(controls: SessionControls) {
    val s = controls.state
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(vertical = 24.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Text(t("One Luch account", "Один аккаунт Luch"), style = MaterialTheme.typography.headlineMedium)
        Text(t("Native Google return is not available yet. Test sign-in uses two synthetic accounts and no Internet.",
            "Нативный возврат Google пока недоступен. Тестовый вход использует два синтетических аккаунта без Интернета."))
        val notice = sessionNotice(s.notice)
        if (notice.isNotBlank()) Text(notice, style = MaterialTheme.typography.bodyMedium)
        when (s.stage) {
            SessionStage.STARTING, SessionStage.CHECKING -> {
                LinearProgressIndicator(Modifier.fillMaxWidth())
                Text(t("Verifying session…", "Проверяем сессию…"))
                if (s.stage == SessionStage.CHECKING) TextButton(onClick = controls.onSignOut) { Text(t("Cancel", "Отмена")) }
            }
            SessionStage.GUEST, SessionStage.SIGN_IN_REQUIRED -> {
                Button(onClick = controls.onStart, modifier = Modifier.fillMaxWidth().testTag("fixture-sign-in")) { Text(t("Test sign-in", "Тестовый вход")) }
                if (s.stage == SessionStage.SIGN_IN_REQUIRED) TextButton(onClick = controls.onSignOut) { Text(t("Use another account", "Использовать другой аккаунт")) }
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
        HorizontalDivider()
        OutlinedButton(onClick = controls.onOpenWeb, modifier = Modifier.fillMaxWidth()) { Text(t("Open Home in browser", "Открыть Home в браузере")) }
        Text(t("The existing Google sign-in entry is on the Home website. This only opens the website; a browser login does not sign in this native fixture.",
            "Вход через Google находится на сайте Home. Откроется только сайт; вход в браузере не авторизует это нативное приложение."),
            style = MaterialTheme.typography.bodySmall)
        if (controls.webUnavailable) Text(t("No system browser is available.", "Системный браузер недоступен."))
    }
}

@Composable
private fun ChatPage(state: WorkspaceState, workspace: Workspace, media: MediaDraftState,
                     onPhotos: () -> Unit, onFiles: () -> Unit, onCamera: (MediaOrigin) -> Unit,
                     onRemoveMedia: (String) -> Unit, onCancelMedia: () -> Unit, onRetryMedia: () -> Unit,
                     onDismissMediaFailure: () -> Unit, onDictate: () -> Unit, voice: VoiceControls) {
    val scope = rememberCoroutineScope()
    val list = rememberLazyListState()
    Column(Modifier.fillMaxSize()) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
            Column(Modifier.weight(1f)) {
                Text(state.selectedConversation?.thread ?: t("Your conversations", "Ваши чаты"),
                    style = MaterialTheme.typography.titleMedium)
                Text(state.account?.username ?: t("No account", "Нет аккаунта"), style = MaterialTheme.typography.bodySmall)
            }
            OutlinedButton(onClick = { scope.launch { workspace.loadConversations() } },
                enabled = !state.busy && state.account?.capabilities?.chat == true) {
                Text(t("Load conversations", "Загрузить чаты"))
            }
        }
        if (state.devices.isNotEmpty()) Row(Modifier.horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            state.devices.forEach { d ->
                FilterChip(selected = state.selectedDevice == d, onClick = { scope.launch { workspace.selectDevice(d) } },
                    label = { Text(d.label) }, enabled = !state.busy)
            }
        }
        if (state.conversations.isNotEmpty()) Row(Modifier.horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            state.conversations.forEach { route ->
                FilterChip(selected = state.selectedConversation == route, onClick = { workspace.selectConversation(route) },
                    label = { Text(route.provider + " · " + route.thread) }, enabled = !state.busy)
            }
        }
        if (state.unresolved.isNotEmpty()) {
            Surface(color = MaterialTheme.colorScheme.secondaryContainer, shape = MaterialTheme.shapes.medium) {
                Column(Modifier.padding(12.dp)) {
                    Text(t("A previous send has no confirmation. Refresh history first.",
                        "Предыдущая отправка не подтверждена. Сначала обновите историю."))
                    TextButton(onClick = workspace::startNewDraft, enabled = !state.busy) {
                        Text(t("Start a new message", "Начать новое сообщение"))
                    }
                }
            }
        }
        val history = state.visibleHistory
        LazyColumn(state = list, modifier = Modifier.weight(1f).fillMaxWidth().testTag("history"),
            verticalArrangement = Arrangement.spacedBy(12.dp), contentPadding = PaddingValues(vertical = 12.dp)) {
            if (history.isEmpty()) item {
                Text(t("No saved messages here yet. Select a connected conversation to begin.",
                    "Здесь пока нет сохранённых сообщений. Выберите подключённый чат."),
                    style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            items(history, key = { it.id }) { row ->
                Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Surface(shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.primaryContainer,
                        modifier = Modifier.align(Alignment.End).widthIn(max = 580.dp)) {
                        Text(row.message, Modifier.padding(12.dp))
                    }
                    Text(row.conversation.provider + " · " + row.conversation.thread,
                        style = MaterialTheme.typography.labelMedium)
                    if (row.isProven) {
                        Text(row.reply.orEmpty(), style = MaterialTheme.typography.bodyLarge)
                        Text(t("Saved fixture receipt", "Сохранённая тестовая квитанция"),
                            style = MaterialTheme.typography.labelSmall)
                        ReadAloudControl(row, AnswerSurface.HISTORY, state, voice)
                    } else {
                        Text(when (row.phase) {
                            ChatPhase.ADMITTING, ChatPhase.PENDING -> t("Awaiting response…", "Ожидается ответ…")
                            else -> t("Outcome not confirmed", "Результат не подтверждён")
                        }, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        if (row.canReadResult && state.account?.capabilities?.resultRead == true) {
                            TextButton(onClick = { scope.launch { workspace.readResult(row.id) } }, enabled = !state.busy) {
                                Text(t("Read result", "Получить ответ"))
                            }
                        }
                    }
                }
            }
        }
        LaunchedEffect(history.size, state.selectedConversation) {
            if (history.isNotEmpty()) list.scrollToItem(history.lastIndex)
        }
        if (state.attachments.isNotEmpty()) {
            Column(Modifier.fillMaxWidth().heightIn(max = 144.dp).verticalScroll(rememberScrollState())) {
                for (file in state.attachments) {
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.weight(1f)) {
                            Text(file.name, style = MaterialTheme.typography.bodyMedium)
                            Text(file.mime + t(" · local only", " · только локально"), style = MaterialTheme.typography.labelSmall)
                        }
                        TextButton(onClick = { workspace.removeAttachment(file.uri) }) { Text(t("Remove", "Убрать")) }
                    }
                }
            }
        }
        MediaDraftPanel(media, onRemoveMedia, onCancelMedia, onRetryMedia, onDismissMediaFailure)
        OutlinedTextField(value = state.draft, onValueChange = workspace::editDraft, minLines = 1, maxLines = 4,
            modifier = Modifier.fillMaxWidth().testTag("composer"), enabled = state.account != null,
            placeholder = { Text(t("Message Luch", "Сообщение для Luch")) })
        DictationMessage(voice.dictation, state.voiceDraftStatus)
        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            var attach by remember { mutableStateOf(false) }
            Box {
                OutlinedButton(onClick = { attach = true }, enabled = state.account != null && media.scope != null &&
                    !media.busy && !media.unavailable && media.items.size < MediaLimits().files) { Text(t("Attach", "Добавить")) }
                DropdownMenu(expanded = attach, onDismissRequest = { attach = false }) {
                    DropdownMenuItem(text = { Text(t("Photo or video", "Фото или видео")) }, onClick = { attach = false; onPhotos() })
                    DropdownMenuItem(text = { Text(t("Files", "Файлы")) }, onClick = { attach = false; onFiles() })
                    DropdownMenuItem(text = { Text(t("Take photo", "Сделать фото")) }, onClick = { attach = false; onCamera(MediaOrigin.CAMERA_PHOTO) })
                    DropdownMenuItem(text = { Text(t("Record video", "Снять видео")) }, onClick = { attach = false; onCamera(MediaOrigin.CAMERA_VIDEO) })
                }
            }
            val listening = voice.dictation == DictationPhase.LISTENING
            TextButton(onClick = if (listening) voice.onCancelDictation else onDictate,
                enabled = state.account?.capabilities?.chat == true, modifier = Modifier.testTag("voice-dictate")) {
                Text(if (listening) t("Cancel", "Отменить") else t("Dictate", "Диктовать"))
            }
            Spacer(Modifier.weight(1f))
            Button(onClick = { scope.launch { workspace.send() } }, enabled = state.canSend && !media.blocksSend,
                modifier = Modifier.testTag("send")) { Text(t("Send", "Отправить")) }
        }
    }
}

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

@Composable private fun ReadAloudControl(row: ChatRun, surface: AnswerSurface, state: WorkspaceState, voice: VoiceControls) {
    if (!row.isProven || state.account?.capabilities?.resultRead != true || row.taskObservation()?.terminal != true) return
    val current = voice.playback.takeIf { it.ticket?.target?.id == row.id && it.ticket.surface == surface }
    val active = current?.active == true
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        TextButton(onClick = if (active) voice.onStopSpeech else ({ voice.onRead(row.id, surface) }),
            enabled = active || !state.busy, modifier = Modifier.testTag("voice-read-${surface.name.lowercase()}-${row.id}")) {
            Text(if (active) t("Stop reading", "Остановить") else t("Read aloud", "Озвучить"))
        }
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
        if (label.isNotBlank()) Text(label, style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.weight(1f).testTag("voice-read-status"))
    }
}

@Composable
private fun MediaDraftPanel(media: MediaDraftState, onRemove: (String) -> Unit, onCancel: () -> Unit,
                            onRetry: () -> Unit, onDismiss: () -> Unit) {
    if (media.items.isEmpty() && !media.busy && media.notice == MediaDraftNotice.NONE) return
    Surface(Modifier.fillMaxWidth().padding(vertical = 4.dp), color = MaterialTheme.colorScheme.surfaceVariant,
        shape = MaterialTheme.shapes.medium) {
        Column(Modifier.fillMaxWidth().padding(10.dp)) {
            val total = media.items.sumOf { it.ref?.bytes ?: 0L }
            Text(t("Local attachments", "Локальные вложения") + " · ${media.items.size}/6 · ${total / 1024} KiB / 20 MiB",
                style = MaterialTheme.typography.labelLarge)
            if (media.copying) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(if (media.notice == MediaDraftNotice.CANCEL_REQUESTED) t("Cancelling…", "Отмена…")
                            else t("Preparing selected bytes…", "Подготавливаем выбранные файлы…"),
                            style = MaterialTheme.typography.bodySmall)
                        val p = media.progress
                        if (p?.expected != null && p.expected > 0) {
                            LinearProgressIndicator(progress = { (p.read.toDouble() / p.expected).coerceIn(0.0, 1.0).toFloat() },
                                modifier = Modifier.fillMaxWidth())
                        } else LinearProgressIndicator(Modifier.fillMaxWidth())
                        p?.let { Text("${it.read / 1024} KiB", style = MaterialTheme.typography.labelSmall) }
                    }
                    TextButton(onClick = onCancel, enabled = media.notice != MediaDraftNotice.CANCEL_REQUESTED) {
                        Text(t("Cancel", "Отменить"))
                    }
                }
            } else if (media.busy) Text(t("Restoring selected files…", "Восстанавливаем выбранные файлы…"),
                style = MaterialTheme.typography.bodySmall)
            if (media.items.isNotEmpty()) {
                Column(Modifier.heightIn(max = 144.dp).verticalScroll(rememberScrollState())) {
                    media.items.forEach { item ->
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(item.meta.name, style = MaterialTheme.typography.bodyMedium)
                                Text(when (item.phase) {
                                    StagePhase.READY -> t("Ready locally", "Готово локально") + " · ${item.bytes} B · SHA-256 ${item.sha256!!.take(10)}…"
                                    StagePhase.COPYING -> t("Preparing…", "Подготовка…")
                                    StagePhase.INTERRUPTED -> t("Interrupted — choose again", "Прервано — выберите снова")
                                    StagePhase.CANCELLED -> t("Cancelled", "Отменено")
                                    StagePhase.PERMISSION_DENIED -> t("File permission denied or revoked", "Доступ к файлу запрещён или отозван")
                                    StagePhase.SIZE_LIMIT -> t("Selected bytes exceed the limit", "Превышен размер вложений")
                                    StagePhase.SIZE_MISMATCH -> t("Incomplete or changed file", "Файл неполный или изменился")
                                    StagePhase.CORRUPT -> t("Local snapshot changed — choose again", "Локальный файл изменился — выберите снова")
                                    StagePhase.UNAVAILABLE -> t("Cannot read this file", "Не удалось прочитать файл")
                                }, style = MaterialTheme.typography.labelSmall)
                            }
                            TextButton(onClick = { onRemove(item.id) }, enabled = !media.busy) { Text(t("Remove", "Убрать")) }
                        }
                    }
                }
            }
            when (media.notice) {
                MediaDraftNotice.TOO_MANY -> Text(t("Up to six files in this fixture. Extra selections were not copied.",
                    "В тесте до шести вложений. Остальные не скопированы."), style = MaterialTheme.typography.bodySmall)
                MediaDraftNotice.STORE_UNAVAILABLE -> Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(t("Local draft unavailable.", "Локальный черновик недоступен."), Modifier.weight(1f))
                    TextButton(onClick = onRetry, enabled = !media.busy) { Text(t("Retry", "Повторить")) }
                }
                MediaDraftNotice.IMPORT_UNAVAILABLE -> Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(t("Selection could not be opened.", "Выбранный файл недоступен."), Modifier.weight(1f))
                    TextButton(onClick = onDismiss, enabled = !media.busy) { Text(t("Dismiss", "Убрать")) }
                }
                else -> Unit
            }
            if (media.items.isNotEmpty()) Text(t("Not uploaded. Core has no admitted attachment upload route yet.",
                "Не загружено. У Core пока нет подключённого маршрута загрузки вложений."),
                style = MaterialTheme.typography.labelSmall)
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
        item {
            Text(t("Saved tasks & files", "Задачи и файлы"), style = MaterialTheme.typography.headlineSmall)
            if (state.nativeTasks.partial) Text(t("Some sources are unavailable or the list is partial.", "Часть источников недоступна или список неполный."))
            if (!canRead) Text(t("Core job history is not available.", "История задач Core недоступна."))
            else {
                if (state.nativeTasks.readState == TaskReadState.UNAVAILABLE) Text(t("Current saved status is unavailable. Checking again will not repeat a task.",
                    "Текущий статус недоступен. Повторная проверка не запускает задачу заново."))
                if (!state.nativeTasks.journalReady) Text(t("Local recovery journal is unavailable. Refresh status before cancelling.",
                    "Локальный журнал восстановления недоступен. Обновите статус перед отменой."))
                if (state.nativeTasks.readState == TaskReadState.CURRENT && state.nativeTasks.entries.isEmpty()) Text(t("No recent native jobs.", "Недавних задач Core нет."))
                OutlinedButton(onClick = { scope.launch { workspace.refreshTasks() } }, enabled = !state.busy,
                    modifier = Modifier.testTag("native-task-refresh")) { Text(t("Check saved status", "Проверить статус")) }
            }
        }
        if (state.artifactSelection != null && state.artifact == null) item {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(t("Previously selected file", "Ранее выбранный файл"), style = MaterialTheme.typography.titleMedium)
                    Text(state.artifactSelection.jobId, style = MaterialTheme.typography.labelSmall)
                    Text(t("Read this same saved file again; no task will be repeated.", "Прочитать тот же сохранённый файл; задача не запустится снова."))
                    Button(onClick = { scope.launch { workspace.resumeArtifact() } },
                        enabled = !state.busy && state.account?.capabilities?.artifactRead == true,
                        modifier = Modifier.testTag("artifact-reopen")) { Text(t("Reopen saved file", "Открыть сохранённый файл")) }
                    TextButton(onClick = workspace::forgetArtifact, enabled = !state.busy) { Text(t("Forget selection", "Забыть выбор")) }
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
                    Text(if (entry.row?.tool == "files_read") t("File result", "Результат: файл") else
                        entry.row?.tool ?: t("Saved task identity", "Сохранённый ID задачи"), style = MaterialTheme.typography.titleMedium)
                    Text(entry.id, style = MaterialTheme.typography.labelSmall)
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

@Composable
private fun AccountPage(state: WorkspaceState, onAccount: (String?) -> Unit, deviceNotice: DeviceNotice, session: SessionControls?) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(t("One Luch account", "Один аккаунт Luch"), style = MaterialTheme.typography.headlineSmall)
        if (session == null) {
            Text(t("This offline fixture has two synthetic accounts. It is not signed into production.",
                "В локальном тесте два синтетических аккаунта. Рабочий аккаунт не подключён."))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(selected = state.account?.username == "fixture-a", onClick = { onAccount("fixture-a") }, label = { Text("Fixture A") })
                FilterChip(selected = state.account?.username == "fixture-b", onClick = { onAccount("fixture-b") }, label = { Text("Fixture B") })
            }
            OutlinedButton(onClick = { onAccount(null) }) { Text(t("Disconnect", "Отключить")) }
        } else {
            Text(session.state.proof?.username.orEmpty(), style = MaterialTheme.typography.titleLarge)
            Text(t("Verified synthetic session. No production account is connected.", "Проверена тестовая сессия. Рабочий аккаунт не подключён."))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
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
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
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
