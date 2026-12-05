package com.luch.mobile

import android.os.Build
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

private enum class Page { CHAT, TASKS, ACCOUNT }

@Composable
private fun t(en: String, ru: String): String =
    if (LocalConfiguration.current.locales[0].language == "ru") ru else en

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
    state: WorkspaceState, workspace: Workspace, offered: ShareOffer?, deviceNotice: DeviceNotice,
    onAccount: (String?) -> Unit, onAcceptShare: () -> Unit, onDiscardShare: () -> Unit,
    onPhotos: () -> Unit, onFiles: () -> Unit, onDictate: () -> Unit, onSave: () -> Unit, onShare: () -> Unit,
) {
    val context = LocalContext.current
    val dark = isSystemInDarkTheme()
    // Platform defaults for the fixture; the Founder wordmark/tokens will be supplied by HEA.
    val colors = if (Build.VERSION.SDK_INT >= 31) {
        if (dark) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
    } else if (dark) darkColorScheme() else lightColorScheme()
    MaterialTheme(colorScheme = colors) {
        var page by rememberSaveable { mutableStateOf(Page.CHAT) }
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
                    TextButton(onClick = { scope.launch { workspace.refresh() } },
                        enabled = !state.busy && state.account != null) { Text(t("Refresh", "Обновить")) }
                })
                TabRow(selectedTabIndex = page.ordinal) {
                    Page.entries.forEach { p ->
                        Tab(selected = p == page, onClick = { page = p }, text = { Text(when (p) {
                            Page.CHAT -> t("Chat", "Чат")
                            Page.TASKS -> t("Tasks", "Задачи")
                            Page.ACCOUNT -> t("Account", "Аккаунт")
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
                    else notice(state.notice)
                    if (n.isNotBlank()) Text(n, Modifier.padding(vertical = 8.dp), style = MaterialTheme.typography.bodySmall)
                    if (offered != null) {
                        Card(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
                            Column(Modifier.padding(12.dp)) {
                                Text(t("Add shared content?", "Добавить то, чем поделились?"), style = MaterialTheme.typography.titleMedium)
                                Text(t("Review ${offered.uris.size} selected files and text before sending.",
                                    "Проверьте выбранные файлы (${offered.uris.size}) и текст перед отправкой."))
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Button(onClick = onAcceptShare, enabled = state.account != null) { Text(t("Add to draft", "В черновик")) }
                                    TextButton(onClick = onDiscardShare) { Text(t("Discard", "Отменить")) }
                                }
                            }
                        }
                    }
                    when (page) {
                        Page.CHAT -> ChatPage(state, workspace, onPhotos, onFiles, onDictate)
                        Page.TASKS -> TasksPage(state, workspace, onSave, onShare, deviceNotice)
                        Page.ACCOUNT -> AccountPage(state, onAccount, deviceNotice)
                    }
                }
            }
        }
    }
}

@Composable
private fun ChatPage(state: WorkspaceState, workspace: Workspace, onPhotos: () -> Unit, onFiles: () -> Unit, onDictate: () -> Unit) {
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
        OutlinedTextField(value = state.draft, onValueChange = workspace::editDraft, minLines = 1, maxLines = 4,
            modifier = Modifier.fillMaxWidth().testTag("composer"), enabled = state.account != null,
            placeholder = { Text(t("Message Luch", "Сообщение для Luch")) })
        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            var attach by remember { mutableStateOf(false) }
            Box {
                OutlinedButton(onClick = { attach = true }, enabled = state.account != null) { Text(t("Attach", "Добавить")) }
                DropdownMenu(expanded = attach, onDismissRequest = { attach = false }) {
                    DropdownMenuItem(text = { Text(t("Photo or video", "Фото или видео")) }, onClick = { attach = false; onPhotos() })
                    DropdownMenuItem(text = { Text(t("Files", "Файлы")) }, onClick = { attach = false; onFiles() })
                }
            }
            TextButton(onClick = onDictate, enabled = state.account != null) { Text(t("Dictate", "Диктовать")) }
            Spacer(Modifier.weight(1f))
            Button(onClick = { scope.launch { workspace.send() } }, enabled = state.canSend,
                modifier = Modifier.testTag("send")) { Text(t("Send", "Отправить")) }
        }
    }
}

@Composable
private fun TasksPage(state: WorkspaceState, workspace: Workspace, onSave: () -> Unit, onShare: () -> Unit, deviceNotice: DeviceNotice) {
    val scope = rememberCoroutineScope()
    LazyColumn(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(12.dp),
        contentPadding = PaddingValues(vertical = 12.dp)) {
        item {
            Text(t("Saved tasks & files", "Задачи и файлы"), style = MaterialTheme.typography.headlineSmall)
            if (state.jobsPartial) Text(t("Some sources are unavailable.", "Часть источников недоступна."))
            if (state.account?.capabilities?.jobList != true) Text(t("Core job history is not available.", "История задач Core недоступна."))
        }
        items(state.jobs, key = { it.id }) { job ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(if (job.tool == "files_read") t("File result", "Результат: файл") else job.tool, style = MaterialTheme.typography.titleMedium)
                    val label = when {
                        job.outcomeUnknown -> t("Outcome unknown", "Результат неизвестен")
                        job.error != null && job.error.isNotEmpty() -> t("Unavailable", "Недоступно")
                        job.state == "DONE" -> t("Completed", "Выполнено")
                        else -> t("In progress", "Выполняется")
                    }
                    Text(label)
                    if (job.mayReadFile && state.account?.capabilities?.artifactRead == true) {
                        Button(onClick = { scope.launch { workspace.readArtifact(job.id) } }, enabled = !state.busy) {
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
                        Text(file.filename, style = MaterialTheme.typography.titleLarge)
                        Text("${file.size} B · SHA-256 ${file.localSha256.take(12)}…")
                        Text(t("Received via Home's verified-file route (fixture).",
                            "Получено через маршрут проверенных файлов Home (тест)."))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = onSave) { Text(t("Save", "Сохранить")) }
                            OutlinedButton(onClick = onShare) { Text(t("Share", "Поделиться")) }
                        }
                        when (deviceNotice) {
                            DeviceNotice.SAVED -> Text(t("File saved.", "Файл сохранён."))
                            DeviceNotice.SAVE_UNAVAILABLE -> Text(t("Could not save the selected file.", "Не удалось сохранить файл."))
                            DeviceNotice.SHARE_UNAVAILABLE -> Text(t("Share sheet unavailable.", "Меню отправки недоступно."))
                            else -> Unit
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun AccountPage(state: WorkspaceState, onAccount: (String?) -> Unit, deviceNotice: DeviceNotice) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(t("One Luch account", "Один аккаунт Luch"), style = MaterialTheme.typography.headlineSmall)
        Text(t("This offline fixture has two synthetic accounts. It is not signed into production.",
            "В локальном тесте два синтетических аккаунта. Рабочий аккаунт не подключён."))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = state.account?.username == "fixture-a", onClick = { onAccount("fixture-a") }, label = { Text("Fixture A") })
            FilterChip(selected = state.account?.username == "fixture-b", onClick = { onAccount("fixture-b") }, label = { Text("Fixture B") })
        }
        OutlinedButton(onClick = { onAccount(null) }) { Text(t("Disconnect", "Отключить")) }
        HorizontalDivider()
        Text(t("Permissions & capabilities", "Разрешения и возможности"), style = MaterialTheme.typography.titleLarge)
        val account = state.account
        Text(t("Core session", "Сессия Core") + ": " + if (account?.coreReady == true) t("fixture connected", "подключён тест") else t("not connected", "не подключена"))
        Text(t("Conversation · result · task history: selected account only.", "Чат, результат, история задач: только выбранный аккаунт."))
        Text(t("Photos, videos and files: system picker or share sheet; selected items only.",
            "Фото, видео и файлы: системный выбор или меню «Поделиться»; только выбранное."))
        Text(t("Dictation: system recognizer when installed; text is reviewed before Send.",
            "Диктовка: системное распознавание при наличии; текст проверяется перед отправкой."))
        Text(t("Live AI, true streaming, media upload and common sign-in are not connected in M1.",
            "Живой ИИ, настоящий поток, загрузка медиа и общий вход пока не подключены в M1."))
        if (deviceNotice == DeviceNotice.DICTATION_UNAVAILABLE) Text(t("System dictation is unavailable.", "Системная диктовка недоступна."))
    }
}
