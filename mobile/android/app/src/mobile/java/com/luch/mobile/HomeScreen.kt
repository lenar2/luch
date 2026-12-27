package com.luch.mobile

import android.webkit.WebView
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.draw.*
import androidx.compose.ui.geometry.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.*
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.style.*
import androidx.compose.ui.unit.*
import androidx.compose.ui.viewinterop.AndroidView

private val brand = LuchBrand

// Draw at the available density. The orbit is decorative, never a progress indicator.
@Composable private fun Pearl(height:Dp) {
    Canvas(Modifier.fillMaxWidth().height(height)) {
        val r = minOf(size.width / 3.28f, size.height / 2.45f)
        if(r <= 0f) return@Canvas
        val white = Color(0xfffffef7)
        val sea = Color(0xff91bebb)
        drawCircle(Brush.radialGradient(0f to white, .58f to Color(0xffcee7e2),
            1f to sea.copy(alpha=0f),center=center,radius=1.62f*r), radius=1.62f*r)
        drawCircle(Brush.radialGradient(0f to white, .5f to white.copy(.94f),
            .78f to Color(0xffe6f4ee),1f to Color(0xffb3d6d1), center=center-Offset(.11f*r,.12f*r),
            radius=r*1.16f),radius=r)
        drawCircle(Brush.linearGradient(listOf(white,Color.Transparent,white,Color.Transparent),
            start=center-Offset(r,r),end=center+Offset(r,r)),radius=.985f*r,style=Stroke(1.3.dp.toPx()))
        drawCircle(Brush.radialGradient(0f to Color.Transparent,.81f to Color.White.copy(.03f),
            1f to white.copy(.66f),center=center,radius=.984f*r),radius=.984f*r)
        rotate(-30f) {
            val rim=Brush.horizontalGradient(listOf(sea.copy(.09f),sea.copy(.6f),Color.White,sea.copy(.68f),sea.copy(.35f)),
                startX=center.x-r*1.55f,endX=center.x+r*1.55f)
            fun oval(rx:Float,ry:Float,alpha:Float) {
                val ax=r*rx;val ay=r*ry
                drawOval(rim,topLeft=center-Offset(ax,ay),size=Size(ax*2f,ay*2f),alpha=alpha,style=Stroke(.95.dp.toPx()))
            }
            oval(1.55f,.42f,1f)
            rotate(5f) {oval(1.49f,.47f,.46f)}
            val pearl=center+Offset(1.04f*r,.31f*r)
            drawCircle(Brush.radialGradient(listOf(white,white.copy(0f)),pearl,.39f*r),radius=.39f*r,center=pearl)
            drawCircle(white,4.dp.toPx(),pearl)
            drawCircle(sea.copy(.56f),4.dp.toPx(),pearl,style=Stroke(.75.dp.toPx()))
        }
    }
}

@Composable private fun VoiceWave() {
    Canvas(Modifier.size(21.dp)) {
        listOf(.24f,.65f,.91f,.48f,.25f).forEachIndexed { index, height ->
            val x=size.width*(.1f+.2f*index)
            drawLine(brand.white,Offset(x,center.y*(1-height)),Offset(x,center.y*(1+height)),1.9.dp.toPx(),StrokeCap.Round)
        }
    }
}

private fun GoalRow.label(ru:Boolean):String {
    fun t(en:String,ruText:String)=if(ru) ruText else en
    val status=when(state) {
        "FILE"->t("File ready","Файл готов")
        "ANSWER"->t("Answer","Ответ")
        "PARTIAL"->t("Partial answer","Частичный ответ")
        "UNAVAILABLE"->t("No answer","Нет ответа")
        "WAIT"->t("Waiting","Ожидает ответа")
        "VERIFIED"->t("Verified","Проверено")
        "SAVED","RESULT_SAVED"->t("Saved","Сохранено")
        "DONE","FINISHED","COMPLETED"->t("Done","Готово")
        "PAUSING"->t("Pausing","Переход на паузу")
        "STOPPING"->t("Stopping","Останавливается")
        "CANCELLED"->t("Cancelled","Отменено")
        "STOPPED"->t("Stopped","Остановлено")
        "WAITING_INPUT"->t("Needs you","Нужен ответ")
        "REJECTED"->t("Rejected","Отклонено")
        "ACCEPTED","PENDING","ACTIVE","RUNNING"->t("In progress","В работе")
        "FAILED","ERROR"->t("Could not finish","Не удалось завершить")
        "PAUSED"->t("Paused","На паузе")
        else->t("Check status","Проверьте статус")
    }
    val channel=when(source) {
        "chat"->t("Chat","Чат")
        "agent"->"LUCH Agent"
        "file"->t("Files","Файлы")
        "telegram"->"Telegram"
        "extension"->t("Extension","Расширение")
        else->"LUCH"
    }
    return "$status · $channel"
}

internal fun GoalRow.location():String=when(source) {
    "agent"->"" // Agent answers open the native editor, never a task URL.
    "chat"->"#chat="+id.removePrefix("chat:")
    "file"->"#files="+id.removePrefix("file:")
    else->"#task="+id
}

private val spaces=Regex("""\s+""")
internal fun String.previewLine():String=trim().replace(spaces," ")
private fun String.searchKey():String=lowercase().replace('ё','е')
private val activeStates=setOf("ACTIVE","ACCEPTED","RUNNING","PAUSING","STOPPING","PENDING")
private val completedStates=setOf("ANSWER","VERIFIED","DONE","FINISHED","COMPLETED","RESULT_SAVED")
internal enum class HistoryFilter { ALL, CONVERSATIONS, NEEDS_REPLY, ACTIVE, READY }
private fun String.epochSeconds():Double {
    if(isBlank())return 0.0
    val n=toDoubleOrNull()?.takeIf { it.isFinite() }
    if(n!=null)return if(n>1e11)n/1000 else n
    return runCatching { java.time.Instant.parse(this).toEpochMilli()/1000.0 }.getOrDefault(0.0)
}
internal fun HomeFeed.visibleHistory(files:Boolean,filter:HistoryFilter,query:String):List<GoalRow> {
    if(status!="ready")return emptyList()
    val words=query.trim().searchKey().split(spaces).filter(String::isNotEmpty)
    return rows.asSequence().filter { row ->
        row.id !in removed && (row.source=="file")==files && (!row.earlier || words.isNotEmpty()) &&
            (files || when(filter) {
                HistoryFilter.ALL -> true
                HistoryFilter.CONVERSATIONS -> row.source=="chat" || row.source=="agent"
                HistoryFilter.NEEDS_REPLY -> row.state=="WAITING_INPUT"
                HistoryFilter.ACTIVE -> row.state in activeStates
                HistoryFilter.READY -> row.state in completedStates && row.result.isNotBlank()
            })
    }.filter { row ->
        if(words.isEmpty())true
        else {
            val text=(row.title+"\n"+row.result).searchKey()
            words.all { it in text }
        }
    }.map { it to it.updated.epochSeconds() }
        .sortedByDescending { it.second }.map { it.first }.toList()
}

@Composable private fun GoalPreview(row:GoalRow,ru:Boolean,compact:Boolean=false,onClick:()->Unit) {
    Column(Modifier.fillMaxWidth().clickable(role=Role.Button,onClick=onClick)
        .padding(vertical=14.dp).testTag(if(compact)"resume" else "goalPreview"),
        horizontalAlignment=if(compact)Alignment.CenterHorizontally else Alignment.Start) {
        val alignment=if(compact)TextAlign.Center else TextAlign.Start
        Text(row.title.previewLine().ifBlank { if(ru)"Файл" else "File" },style=MaterialTheme.typography.titleMedium,
            maxLines=if(compact)1 else 2,color=brand.ink,textAlign=alignment,overflow=TextOverflow.Ellipsis)
        if(!compact && row.result.isNotBlank()) Text(row.result.previewLine(),color=brand.muted,
            style=MaterialTheme.typography.bodyMedium,maxLines=1,overflow=TextOverflow.Ellipsis)
        Spacer(Modifier.height(3.dp))
        Text(row.label(ru),style=MaterialTheme.typography.labelMedium,color=brand.accent,textAlign=alignment)
    }
}

// Retain the list position across a native result and Back. Never put search
// terms in saved instance state or reuse them across accounts.
private class HistoryState {
    var query by mutableStateOf("")
        private set
    var filter by mutableStateOf(HistoryFilter.ALL)
        private set
    var listState by mutableStateOf(LazyListState())
        private set
    fun search(value:String) {
        if(value!=query) { query=value;listState=LazyListState() }
    }
    fun select(value:HistoryFilter) {
        if(value!=filter) { filter=value;listState=LazyListState() }
    }
}

@Composable private fun HistoryPane(modifier:Modifier,history:HistoryState,feed:HomeFeed,section:Int,
    ru:Boolean,compact:Boolean,working:Boolean,explanation:String,notice:String,home:String,
    refresh:()->Unit,older:()->Unit,showSection:(Int)->Unit,open:(String)->Unit,show:(GoalRow)->Unit) {
    fun t(en:String,ruText:String)=if(ru) ruText else en
    val isFiles=section==2
    val signed=feed.status=="ready"
    val guest=feed.status=="guest"
    val tasks=t("My tasks","Мои дела")
    val files=t("Files","Файлы")
    val query=history.query
    val filter=history.filter
    val rows=remember(feed,filter,query,isFiles) { feed.visibleHistory(isFiles,filter,query) }
    Column(modifier) {
        if(!compact || !signed) Row(verticalAlignment=Alignment.CenterVertically) {
            Text(if(isFiles)files else tasks,
                style=MaterialTheme.typography.headlineMedium.copy(letterSpacing=(-1.26).sp),
                color=brand.ink,modifier=Modifier.weight(1f).semantics { heading() })
            IconButton(onClick=refresh,enabled=!working) {
                Icon(Icons.Default.Refresh,t("Refresh","Обновить"))
            }
        }
        if(signed) OutlinedTextField(query,{history.search(it)},placeholder={
            Text(if(isFiles)t("File name","Название файла") else t("Search tasks and answers","Поиск по делам и ответам"),
                maxLines=1,overflow=TextOverflow.Ellipsis)
        },leadingIcon={Icon(Icons.Default.Search,t("Search","Поиск"))},
            trailingIcon={if(query.isNotEmpty()) IconButton(onClick={history.search("")},modifier=Modifier.testTag("clearSearch")) {
                Icon(Icons.Default.Close,t("Clear search","Очистить поиск"))
            }},singleLine=true,modifier=Modifier.fillMaxWidth().testTag("historySearch"),shape=RoundedCornerShape(18.dp))
        if(signed) Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
            if(compact) IconButton(onClick=refresh,enabled=!working) {
                Icon(Icons.Default.Refresh,t("Refresh","Обновить"))
            }
            if(!isFiles) HistoryFilter.values().forEach { option ->
                FilterChip(selected=filter==option,onClick={history.select(option)},
                    modifier=Modifier.testTag("filter-"+option.name),label={Text(when(option) {
                        HistoryFilter.ALL -> t("All","Все")
                        HistoryFilter.CONVERSATIONS -> t("Chats","Диалоги")
                        HistoryFilter.NEEDS_REPLY -> t("Needs you","Нужен ответ")
                        HistoryFilter.ACTIVE -> t("Active","В работе")
                        HistoryFilter.READY -> t("Ready","Готово")
                    })})
            }
            TextButton(onClick={showSection(if(isFiles)1 else 2)}) { Text(if(isFiles)tasks else files) }
        }
        if(working) LinearProgressIndicator(modifier=Modifier.fillMaxWidth())
        LazyColumn(state=history.listState,modifier=Modifier.weight(1f).fillMaxWidth(),
            contentPadding=PaddingValues(bottom=20.dp)) {
            if(explanation.isNotBlank()) item {
                Text(explanation,color=brand.muted,style=MaterialTheme.typography.bodyMedium,
                    modifier=Modifier.padding(vertical=10.dp).semantics { liveRegion=LiveRegionMode.Polite })
            }
            if(notice=="resultChanged") item {
                Text(t("Result not verified. Nothing shared.","Результат не подтверждён. Передачи не было."),
                    color=brand.muted,modifier=Modifier.semantics { liveRegion=LiveRegionMode.Polite })
            }
            if(guest) item { Button(onClick={open(home)}) { Text(t("Sign in","Войти")) } }
            if(signed) {
                if(rows.isEmpty() && !working) item {
                    Text(when {
                        query.isNotBlank() -> t("No matches in loaded history.","В загруженной истории совпадений нет.")
                        isFiles -> t("No recent files.","Нет недавних файлов.")
                        filter==HistoryFilter.NEEDS_REPLY -> t("No replies needed.","Сейчас отвечать не нужно.")
                        filter==HistoryFilter.ACTIVE -> t("Nothing in progress.","Нет дел в работе.")
                        filter==HistoryFilter.READY -> t("No finished results yet.","Готовых результатов пока нет.")
                        filter==HistoryFilter.CONVERSATIONS -> t("No recent conversations.","Нет недавних диалогов.")
                        else -> t("Your tasks and answers will appear here.","Здесь появятся ваши дела и ответы.")
                    },color=brand.muted,modifier=Modifier.padding(vertical=16.dp))
                }
                items(rows,key={it.id}) { row ->
                    HorizontalDivider(color=brand.line)
                    GoalPreview(row,ru,onClick={show(row)})
                }
                if(!isFiles && feed.cursor.isNotEmpty()) item {
                    TextButton(onClick=older,enabled=!working,modifier=Modifier.testTag("older")) {
                        Text(t("Show earlier tasks","Показать предыдущие задачи"))
                    }
                }
                item {
                    TextButton(onClick={open(if(isFiles)home+"#files" else home)}) {
                        Text(if(isFiles)t("All files · Web","Все файлы · Веб")
                            else t("Full history · Web","Вся история · Веб"))
                    }
                }
            }
        }
    }
}

@Composable private fun GoalDetail(row:GoalRow,ru:Boolean,working:Boolean,canOpen:Boolean,open:()->Unit,refresh:()->Unit,export:(AnswerExportAction)->Unit) {
    fun t(en:String,ruText:String)=if(ru) ruText else en
    var fullTitle by remember(row.id,row.title) { mutableStateOf(false) }
    var clipped by remember(row.id,row.title) { mutableStateOf(false) }
    Text(row.label(ru),color=brand.accent,style=MaterialTheme.typography.labelLarge,
        modifier=Modifier.testTag("detailStatus").semantics { liveRegion=LiveRegionMode.Polite })
    Spacer(Modifier.height(10.dp))
    SelectionContainer {
        Column {
            Text(row.title.ifBlank { t("File","Файл") },style=MaterialTheme.typography.titleLarge,
                color=brand.ink,maxLines=if(fullTitle)Int.MAX_VALUE else 3,
                overflow=TextOverflow.Ellipsis,onTextLayout={ if(!fullTitle)clipped=it.hasVisualOverflow },
                modifier=Modifier.semantics { heading() })
            if(fullTitle || clipped) TextButton(onClick={fullTitle=!fullTitle},
                modifier=Modifier.heightIn(min=48.dp).testTag("expandTitle")) {
                Text(if(fullTitle)t("Collapse","Свернуть") else t("Show full request","Показать весь запрос"))
            }
            Spacer(Modifier.height(18.dp))
            if(row.result.isNotBlank()) {
                Text(row.result,style=MaterialTheme.typography.bodyLarge,color=brand.ink,
                    modifier=Modifier.fillMaxWidth().background(brand.white,RoundedCornerShape(20.dp))
                        .padding(18.dp).testTag("detailResult"))
                Spacer(Modifier.height(18.dp))
            }
        }
    }
    if(row.result.isNotBlank()) {
        val large=LocalDensity.current.fontScale>1.3f
        val actions:@Composable ()->Unit={
            TextButton(onClick={export(AnswerExportAction.COPY)},enabled=!working && canOpen,
                modifier=Modifier.heightIn(min=48.dp).testTag("copyResult")) {
                Text(t("Copy","Скопировать"))
            }
            TextButton(onClick={export(AnswerExportAction.SHARE)},enabled=!working && canOpen,
                modifier=Modifier.heightIn(min=48.dp).testTag("shareResult")) {
                Text(t("Share","Поделиться"))
            }
        }
        if(large) Column(Modifier.fillMaxWidth()) { actions() }
        else Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween) { actions() }
        Spacer(Modifier.height(8.dp))
    }
    Button(onClick=open,enabled=!working && canOpen,modifier=Modifier.fillMaxWidth().heightIn(min=48.dp).testTag("openOriginal")) {
        Text(when(row.source) {
            "file"->t("Verify and share","Проверить и поделиться")
            "chat"->t("Continue conversation","Продолжить разговор")
            "agent"->t("Add question to draft","Добавить вопрос в черновик")
            else->t("Open original task","Открыть исходное дело")
        })
    }
    TextButton(onClick=refresh,enabled=!working,modifier=Modifier.fillMaxWidth().heightIn(min=48.dp).testTag("checkStatus")) {
        Icon(Icons.Default.Refresh,null)
        Spacer(Modifier.width(6.dp))
        Text(t("Check status","Уточнить статус"))
    }
}


@Composable private fun ReplyCard(ru:Boolean,question:HomeQuestion,answer:String?,busy:Boolean,
                                  check:()->Unit,dismiss:()->Unit) {
    fun t(en:String,ruText:String)=if(ru) ruText else en
    val shown=question.partial ?: answer
    var expanded by remember(question.id,shown) { mutableStateOf(false) }
    var overflow by remember(question.id,shown) { mutableStateOf(false) }
    var titleOverflow by remember(question.id,shown) { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth().background(brand.white,RoundedCornerShape(20.dp)).padding(16.dp)) {
        Row(verticalAlignment=Alignment.CenterVertically) {
            Text(when {
                question.partial!=null -> t("Partial answer","Частичный ответ")
                question.completed && shown==null -> t("Question saved","Вопрос сохранён")
                else -> "LUCH"
            },style=MaterialTheme.typography.labelLarge,color=brand.accent,
                modifier=Modifier.weight(1f).semantics { heading() })
            if(question.closed) IconButton(onClick=dismiss,modifier=Modifier.testTag("collapseReply")) {
                Icon(Icons.Default.Close,t("Collapse answer","Свернуть ответ"))
            }
        }
        SelectionContainer {
            Column {
                Text(if(expanded)question.text else question.text.previewLine(),
                    style=MaterialTheme.typography.bodyMedium,color=brand.muted,
                    onTextLayout={ if(!expanded)titleOverflow=it.hasVisualOverflow },
                    maxLines=if(expanded)Int.MAX_VALUE else 2,overflow=TextOverflow.Ellipsis)
                if(!shown.isNullOrBlank()) {
                    Spacer(Modifier.height(12.dp))
                    Text(shown,style=MaterialTheme.typography.bodyLarge,color=brand.ink,
                        maxLines=if(expanded)Int.MAX_VALUE else 8,overflow=TextOverflow.Ellipsis,
                        onTextLayout={ if(!expanded)overflow=it.hasVisualOverflow },
                        modifier=Modifier.testTag("agentAnswer").semantics { liveRegion=LiveRegionMode.Polite })
                }
            }
        }
        if(expanded || overflow || titleOverflow) TextButton(onClick={expanded=!expanded},
            modifier=Modifier.heightIn(min=48.dp)) {
            Text(if(expanded)t("Collapse","Свернуть") else t("Read more","Читать полностью"))
        }
        if(question.unavailable) {
            Spacer(Modifier.height(8.dp))
            Text(t("LUCH couldn’t answer. Your question is saved.","ЛУЧ не смог ответить. Вопрос сохранён."),
                color=brand.muted,modifier=Modifier.testTag("agentUnavailable").semantics { liveRegion=LiveRegionMode.Polite })
        } else if(shown.isNullOrBlank()) TextButton(onClick=check,enabled=!busy,
            modifier=Modifier.heightIn(min=48.dp).testTag("checkAgent")) {
            Text(if(question.completed)t("Show answer","Показать ответ") else t("Check answer","Проверить ответ"))
        }
    }
}

@Composable
internal fun HomeScreen(ru:Boolean, feed:HomeFeed, draft:String, edit:(String)->Unit,
    working:Boolean, unresolved:Boolean, section:Int, select:(Int)->Unit, browser:WebView?,
    open:(String)->Unit, close:()->Unit, refresh:()->Unit, send:()->Unit, incoming:String?,
    accept:(Boolean)->Unit, notice:String, older:()->Unit, localAvailable:Boolean, importLocal:()->Unit,
    position:GoalPosition?=null, exportResult:(GoalRow,AnswerExportAction)->Unit={_,_->}, dictate:()->Unit={},
    question:HomeQuestion?=null, answer:String?=null, agent:(Boolean)->Unit={}, language:(Boolean)->Unit={}, focus:(GoalPosition?)->Unit={}) {
    fun t(en:String,ruText:String)=if(ru) ruText else en
    val home="/home/?lang="+t("en","ru")
    val live=LIVE+"?entry=home&lang="+t("en","ru")
    val signed=feed.status=="ready"
    val guest=feed.status=="guest"
    val retry=feed.status=="retry" && unresolved
    val free=t("/","/ru/")
    var askReview by remember(feed.scope,feed.user,draft) { mutableStateOf(false) }
    var review by remember(feed.scope,feed.user,draft) { mutableStateOf(false) }
    val history=remember(feed.scope,feed.user,section) { HistoryState() }
    var hideReply by remember(feed.scope,feed.user,question?.id) { mutableStateOf(false) }
    var profile by remember(feed.scope,feed.user) { mutableStateOf(false) }

    var attachments by remember(feed.scope) { mutableStateOf(false) }
    val enlarged=LocalDensity.current.fontScale>1.3f
    val detail=if(section!=0) position?.row(feed) else null
    val tasks=t("My tasks","Мои дела")
    val files=t("Files","Файлы")
    val account=if(guest) t("Sign in","Войти") else t("My space","Моё пространство")
    val showSection:(Int)->Unit={ focus(null);select(it) }
    val show:(GoalRow)->Unit={ row ->
        focus(GoalPosition(feed.scope,row.id))
        val target=if(row.source=="file")2 else 1
        if(section!=target)select(target)
    }
    val backToList:()->Unit={
        focus(null)
        // The initial receipt contains only the focused task. Load the other channels once.
        if(section==1 && feed.agentAvailable==null)refresh()
    }
    BackHandler(enabled=detail!=null && browser==null,onBack=backToList)
    val failure=when {
        unresolved -> t("Delivery unconfirmed. Check the original task.","Доставка не подтверждена. Проверьте исходную задачу.")
        section==0 && browser==null -> t("No connection. You can still write your task.","Нет связи. Можно написать задачу в черновике.")
        else -> t("No connection. Try refreshing.","Нет связи. Попробуйте обновить данные.")
    }
    val explanation=when(feed.status) {
        "ready" -> if(unresolved) t("Check delivery before continuing.","Проверьте доставку перед продолжением.")
            else if(section==2 && !feed.filesAvailable) t("Some files could not be checked.","Часть файлов не удалось проверить.")
            else if(section==2) t("Recent file tasks","Недавние задачи с файлами")
            else if(section==1 && feed.agentAvailable==false) t("LUCH answers are unavailable right now.","Ответы ЛУЧа сейчас недоступны.")
            else if(section==1 && !feed.chatsAvailable) t("Some messages could not be checked.","Часть сообщений не удалось проверить.")
            else if(section==1 && !feed.telegram) t("Telegram history is unavailable.","История Telegram недоступна.")
            else if(section==1) ""
            else if(!feed.canSend) when(feed.gate) {
                "unlinked" -> t("This account is not connected to tasks. Your text stays here.","Аккаунт не подключён к поручениям. Текст останется здесь.")
                "disabled" -> t("Sending is turned off for this account. Your draft stays here.","Отправка для этого аккаунта отключена. Черновик останется здесь.")
                else -> t("Sending is unavailable. You can edit your draft and view history.","Отправка недоступна. Можно править черновик и смотреть историю.")
            }
            else ""
        "history" -> if(unresolved) t("Checking delivery failed. Check again before continuing.","Не удалось проверить отправку. Обновите статус.")
            else t("You’re signed in. Your history is temporarily unavailable.","Вы вошли. История временно недоступна.")
        "guest" -> t("Sign in to pick up your tasks and results.","Войдите, чтобы продолжить свои дела и открыть результаты.")
        "runtime" -> t("Update Android System WebView to connect to LUCH.","Обновите Android System WebView для подключения к ЛУЧу.")
        "loading" -> t("Checking your account…","Проверяю аккаунт…")
        "link" -> t("Could not verify access to tasks.","Не удалось подтвердить доступ к задачам.")
        "changed" -> t("Account changed. Refresh your history.","Аккаунт изменился. Обновите историю.")
        "conflict" -> t("Versions differ. Check the original.","Версии расходятся. Проверьте оригинал.")
        "retry" -> if(!feed.canSend) t("No receipt yet. Sending is unavailable.","Подтверждения нет. Отправка недоступна.") else t("No receipt yet. You can resend this same request.","Подтверждения нет. Можно повторить запрос с тем же номером.")
        "unknown" -> t("Delivery unconfirmed. Check by ID.","Доставка не подтверждена. Проверьте по ID.")
        "unsent" -> t("Nothing sent. Your draft is here.","Отправки не было. Текст остался в черновике.")
        "storage" -> t("Draft could not be saved. Nothing sent.","Не удалось сохранить черновик. Отправки не было.")
        "invalid" -> t("Review the text. Limit is 4096 bytes.","Проверьте текст. Предел — 4096 байт.")
        else -> failure
    }
    Surface(color=brand.paper,modifier=Modifier.fillMaxSize()) {
        BoxWithConstraints(Modifier.fillMaxSize().drawBehind {
            scale((size.width/(2*size.height.coerceAtLeast(1f))).coerceAtLeast(.01f),1f,pivot=Offset(size.width/2,0f)) {
                drawRect(Brush.radialGradient(0f to brand.glow,0.58f to brand.paper,
                    center=Offset(size.width/2,0f),radius=(size.height*1.414214f).coerceAtLeast(1f)),
                    topLeft=Offset(size.width/2-size.height,0f),size=Size(size.height*2,size.height))
            }
        }.safeDrawingPadding().imePadding()) {
            val wide=maxWidth>=760.dp && !enlarged
            val small=maxWidth<=360.dp
            val fullHeight=maxHeight
            if (browser!=null) {
                Column {
                    Row(verticalAlignment=Alignment.CenterVertically,modifier=Modifier.fillMaxWidth().padding(horizontal=12.dp)) {
                        TextButton(onClick=close) { Icon(Icons.Default.Close,null);Spacer(Modifier.width(6.dp));Text(t("Close","Закрыть")) }
                        Spacer(Modifier.weight(1f))
                        Text("luchone.com",color=brand.muted,style=MaterialTheme.typography.labelLarge)
                    }
                    if(notice.isNotEmpty()) Text(if(notice=="draft") t("Draft kept on your phone.","Черновик остался на телефоне.") else failure,Modifier.padding(16.dp).semantics { liveRegion=LiveRegionMode.Polite })
                    AndroidView(factory={browser},modifier=Modifier.weight(1f).fillMaxWidth())
                }
            } else Row(Modifier.fillMaxSize()) {
                val composer=section==0
                val formActive=working || unresolved || !signed || !feed.canSend
                val dictateReady=signed && feed.canSend && !unresolved && draft.isBlank()
                val preview=feed.rows.firstOrNull { it.state=="WAITING_INPUT" && !it.earlier }
                    ?: feed.rows.firstOrNull { !it.earlier }
                val compact=fullHeight<480.dp || enlarged
                if(wide) {
                    Column(Modifier.width(250.dp).fillMaxHeight().background(brand.glow.copy(alpha=.45f))
                        .verticalScroll(rememberScrollState()).padding(18.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
                        TextButton(onClick={showSection(0)}) {
                            Icon(Icons.Default.Add,null)
                            Text(t("New task","Новое дело"))
                        }
                        TextButton(onClick={showSection(1)}) { Text(tasks) }
                        TextButton(onClick={showSection(2)}) { Text(files) }
                        if(signed && composer) TextButton(onClick=dictate,enabled=!unresolved && !working) {
                            Icon(painterResource(R.drawable.ic_voice_mic),null)
                            Spacer(Modifier.width(6.dp))
                            Text(t("Dictate text","Надиктовать текст"))
                        }
                        if(signed) feed.rows.filterNot { it.earlier }.take(5).forEach { row ->
                            HorizontalDivider(color=brand.line)
                            GoalPreview(row,ru,onClick={show(row)})
                        }
                    }
                    VerticalDivider(color=brand.line)
                }
                Column(Modifier.weight(1f).fillMaxHeight(),horizontalAlignment=Alignment.CenterHorizontally) {
                    Row(Modifier.fillMaxWidth().padding(horizontal=10.dp,vertical=if(compact)0.dp else 8.dp),
                        verticalAlignment=Alignment.CenterVertically) {
                        if(composer) {
                            if(!wide) IconButton(onClick={showSection(1)},modifier=Modifier.testTag("tasks")) {
                                Icon(Icons.Default.Menu,tasks)
                            }
                        } else IconButton(onClick={
                            if(detail!=null) backToList() else showSection(0)
                        }) {Icon(Icons.AutoMirrored.Filled.ArrowBack,t("Back","Назад"))}
                        if(composer && wide) Spacer(Modifier.width(48.dp))
                        Spacer(Modifier.weight(1f))
                        Image(painterResource(R.drawable.luch_agent_wordmark),"LUCH",Modifier.width(84.dp).height(18.dp))
                        Spacer(Modifier.weight(1f))
                        Box {
                            IconButton(onClick={profile=true},modifier=Modifier.testTag("account")) {
                                Icon(Icons.Default.AccountCircle,t("Account and language","Аккаунт и язык"),
                                    Modifier.size(29.dp),tint=brand.primary)
                            }
                            DropdownMenu(expanded=profile,onDismissRequest={profile=false}) {
                                if(signed) DropdownMenuItem(text={
                                    Text(feed.user,style=MaterialTheme.typography.titleSmall,
                                        maxLines=1,overflow=TextOverflow.Ellipsis)
                                },enabled=false,onClick={})
                                DropdownMenuItem(text={Text(account)},onClick={
                                    profile=false
                                    open(if(signed)home+"#permissions" else home)
                                })
                                DropdownMenuItem(text={Text(t("Русский","English"))},
                                    modifier=Modifier.testTag("switchLanguage"),onClick={profile=false;language(!ru)})
                                if(signed) DropdownMenuItem(text={Text(t("LUCH Live · Web","LUCH Live · Веб"))},
                                    onClick={profile=false;open(live)})
                            }
                        }
                    }
                    if(section!=0 && detail==null) {
                        HistoryPane(Modifier.weight(1f).widthIn(max=600.dp).fillMaxWidth()
                            .padding(horizontal=if(small)16.dp else 20.dp),
                            history,feed,section,ru,compact,working,explanation,notice,home,refresh,older,showSection,open,show)
                    } else key(section,detail?.id) {
                        Column(Modifier.weight(1f).widthIn(max=600.dp).fillMaxWidth()
                            .verticalScroll(rememberScrollState()).padding(horizontal=if(small)16.dp else 20.dp,vertical=8.dp),
                            horizontalAlignment=Alignment.CenterHorizontally) {
                            val message=when(notice) {
                                "storage" -> t("Draft could not be saved.","Не удалось сохранить черновик.")
                                "agentWait" -> t("Waiting for LUCH…","Жду ответ ЛУЧа…")
                                "agentBudget" -> t("No credits left. Your question is saved.","Кредиты закончились. Вопрос сохранён в черновике.")
                                "agentLong" -> t("Shorten the question to 4096 bytes.","Сократите вопрос до 4096 байт.")
                                "agentUnsent" -> t("Question not sent. Your draft is saved.","Вопрос не отправлен. Черновик сохранён.")
                                "agentPending" -> t("No confirmed answer yet. Check without resending.","Ответ пока не подтверждён. Можно проверить без повторной отправки.")
                                "voiceWaiting" -> if(!working && feed.status!="loading")
                                    t("Refresh to add your dictation. Editing will discard it.","Обновите данные, чтобы добавить диктовку. Правка текста отменит её.")
                                    else t("Checking the account before adding your words…","Проверяю аккаунт перед добавлением текста…")
                                "voiceEmpty" -> t("No speech detected. Try again.","Не удалось расслышать. Попробуйте ещё раз.")
                                "voiceUnavailable" -> t("Voice typing is unavailable on this device.","На этом устройстве голосовой ввод недоступен.")
                                "voiceFailed" -> t("Dictation wasn’t added. Check your draft.","Диктовка не добавлена. Проверьте черновик.")
                                "missing" -> t("File not verified or not available.","Файл не подтверждён или недоступен.")
                                "copied" -> t("Result copied.","Результат скопирован.")
                                "resultChanged" -> t("Could not verify the result. Nothing shared.","Результат не подтверждён. Передачи не было.")
                                "exportFailed" -> t("Could not export the result.","Не удалось передать результат.")
                                else -> ""
                            }
                            if(message.isNotEmpty()) {
                                Text(message,
                                    color=brand.muted,modifier=Modifier.semantics { liveRegion=LiveRegionMode.Polite })
                                Spacer(Modifier.height(8.dp))
                            }
                            if(detail!=null) {
                                Column(Modifier.fillMaxWidth().padding(top=18.dp)) {
                                    GoalDetail(detail,ru,working,!unresolved,{
                                        if(detail.source=="agent") {
                                            showSection(0)
                                            edit(mergeSharedDraft(draft,detail.title))
                                        } else open(home+detail.location())
                                    },refresh) { exportResult(detail,it) }
                                }
                            } else if(composer) {
                                val showReply=signed && question!=null && (!hideReply || !question.closed)
                                val canAsk=signed && !unresolved && draft.isNotBlank() && question?.closed!=false
                                if(showReply && question!=null) {
                                    ReplyCard(ru,question,answer,working || unresolved,{agent(false)},{hideReply=true})
                                } else if(!compact) {
                                    val orb=(fullHeight*(if(formActive).25f else .31f)).coerceAtMost(260.dp)
                                    val room=fullHeight-160.dp-orb-(if(formActive)360.dp else 296.dp)
                                    Spacer(Modifier.height((room*.48f).coerceIn(0.dp,120.dp)))
                                    Pearl(orb)
                                    Spacer(Modifier.height(20.dp))
                                }
                                if(!showReply) Text(t("What can I take on?","Что взять на себя?"),
                                    style=MaterialTheme.typography.headlineMedium.copy(letterSpacing=(-1.26).sp,lineHeight=32.sp),
                                    color=brand.ink,textAlign=TextAlign.Center,modifier=Modifier.semantics { heading() })
                                if(explanation.isNotBlank()) {
                                    Spacer(Modifier.height(10.dp))
                                    Text(explanation,style=MaterialTheme.typography.bodyLarge.copy(fontSize=15.sp,letterSpacing=0.sp,lineHeight=22.sp),
                                        color=brand.muted,textAlign=TextAlign.Center,modifier=Modifier.semantics { liveRegion=LiveRegionMode.Polite })
                                }
                                Spacer(Modifier.height(if(compact)12.dp else 20.dp))
                                val shape=RoundedCornerShape(20.dp)
                                Column(Modifier.fillMaxWidth().shadow(14.dp,shape,ambientColor=brand.ink.copy(.07f),
                                    spotColor=brand.ink.copy(.08f)).background(brand.white,shape).padding(14.dp)) {
                                    val prompt=t("Type or speak…","Напишите или скажите…")
                                    BasicTextField(draft,edit,readOnly=unresolved,modifier=Modifier.fillMaxWidth()
                                        .heightIn(min=if(compact)48.dp else 62.dp).padding(horizontal=3.dp)
                                        .testTag("goal").semantics { contentDescription=prompt },
                                        maxLines=if(compact)4 else 8,
                                        textStyle=MaterialTheme.typography.bodyLarge.copy(color=brand.ink),
                                        decorationBox={ field -> Box { if(draft.isEmpty()) Text(prompt,color=brand.muted);field() } })
                                    Spacer(Modifier.height(4.dp))
                                    Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                                        Box {
                                            IconButton(onClick={attachments=true},modifier=Modifier.testTag("more")) {
                                                Icon(Icons.Default.Add,t("Files and input methods","Файлы и способы ввода"))
                                            }
                                            DropdownMenu(expanded=attachments,onDismissRequest={attachments=false}) {
                                                DropdownMenuItem(text={Text(files)},onClick={attachments=false;showSection(2)},
                                                    leadingIcon={Icon(painterResource(R.drawable.ic_mobile_files),null)})
                                                if(signed && localAvailable && !unresolved) DropdownMenuItem(
                                                    text={ Text(t("Add draft from device","Добавить черновик с устройства")) },
                                                    onClick={attachments=false;importLocal()},enabled=!working)
                                                if(signed && !unresolved) DropdownMenuItem(
                                                    text={Text(t("Dictate text","Надиктовать текст"))},
                                                    onClick={attachments=false;dictate()},enabled=!working,
                                                    leadingIcon={Icon(painterResource(R.drawable.ic_voice_mic),null)})
                                            }
                                        }
                                        Spacer(Modifier.weight(1f))
                                        if(signed && !unresolved && !dictateReady) {
                                            IconButton(onClick=dictate,enabled=!working,modifier=Modifier.testTag("dictate")) {
                                                Icon(painterResource(R.drawable.ic_voice_mic),t("Dictate text","Надиктовать текст"))
                                            }
                                        }
                                        Button(onClick={
                                            when {
                                                retry && feed.canSend -> review=true
                                                unresolved -> refresh()
                                                guest -> open(home)
                                                !signed || !feed.canSend -> refresh()
                                                dictateReady -> dictate()
                                                else -> review=true
                                            }
                                        },enabled=!working && !(question?.closed==false && draft==question.text && !unresolved),
                                            colors=if(canAsk) ButtonDefaults.textButtonColors() else ButtonDefaults.buttonColors(),
                                            contentPadding=PaddingValues(horizontal=if(enlarged)8.dp else 18.dp,vertical=10.dp),
                                            modifier=Modifier.heightIn(min=48.dp).testTag("primary")) {
                                            if(dictateReady) {
                                                VoiceWave()
                                                Spacer(Modifier.width(8.dp))
                                            }
                                            Text(when {
                                                retry -> if(feed.canSend) t("Review retry","Проверить повтор") else t("Check again","Проверить снова")
                                                unresolved -> t("Check delivery","Проверить отправку")
                                                guest -> t("Sign in","Войти")
                                                !signed -> t("Refresh","Обновить")
                                                !feed.canSend -> t("Check again","Проверить снова")
                                                dictateReady -> t("Dictate","Диктовать")
                                                else -> t("Task","Задача")
                                            },textAlign=TextAlign.Center)
                                        }
                                    }
                                }
                                Spacer(Modifier.height(10.dp))
                                if(canAsk) {
                                    Button(onClick={askReview=true},enabled=!working,
                                        modifier=Modifier.fillMaxWidth().heightIn(min=48.dp).testTag("askAgent")) {
                                        Text(t("Ask LUCH","Спросить ЛУЧ"))
                                    }
                                }
                                if(guest) {
                                    TextButton(onClick={open(free)},modifier=Modifier.testTag("guestEntry")) { Text(t("Continue as a guest","Открыть в гостевом режиме")) }
                                    TextButton(onClick={open("/home/guest-browser/?lang="+t("en","ru"))}) { Text(t("Open browser","Открыть браузер")) }
                                }
                                if(signed && localAvailable && !unresolved) TextButton(onClick=importLocal,enabled=!working) {
                                    Text(t("Add draft from this device","Добавить черновик с устройства"))
                                }
                                if(signed && hideReply && question!=null) {
                                    TextButton(onClick={hideReply=false}) { Text(t("Last question","Последний вопрос")) }
                                }
                                if(signed && !wide) {
                                    if(preview!=null) GoalPreview(preview,ru,compact=true,onClick={show(preview)})
                                    else TextButton(onClick={showSection(1)}) { Text(tasks) }
                                }
                            }
                        }
                    }
                }
            }
        }
        if(askReview && signed && !unresolved && question?.closed!=false && browser==null)
            AlertDialog(onDismissRequest={askReview=false},title={Text(t("Ask LUCH?","Спросить ЛУЧ?"))},
                text={Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text(t("The answer may use credits.","На ответ могут расходоваться кредиты."))
                    Spacer(Modifier.height(12.dp))
                    SelectionContainer { Text(draft) }
                }},
                confirmButton={TextButton(enabled=!working,onClick={askReview=false;agent(true)},
                    modifier=Modifier.testTag("confirmAgent")) { Text(t("Ask","Спросить")) }},
                dismissButton={TextButton(onClick={askReview=false}) { Text(t("Edit","Изменить")) }})
        if(review) AlertDialog(onDismissRequest={review=false},title={Text(if(retry)t("Retry the same request?","Повторить запрос с тем же номером?") else t("Send task?","Отправить задачу?"))},
            text={SelectionContainer { Text(feed.user+"\n\n"+draft,Modifier.verticalScroll(rememberScrollState())) }},
            confirmButton={TextButton(onClick={review=false;send()}) { Text(t("Send","Отправить")) }},
            dismissButton={TextButton(onClick={review=false}) { Text(t("Edit","Изменить")) }})
        if(incoming!=null) AlertDialog(onDismissRequest={accept(false)},
            title={Text(t("Add to your draft?","Добавить в черновик?"))},
            text={Text((if(notice=="storage") t("Cannot save. ","Не удалось сохранить. ") else "")+incoming,Modifier.verticalScroll(rememberScrollState()))},
            confirmButton={TextButton(enabled=!unresolved,onClick={accept(true)}) { Text(t("Add","Добавить")) }},
            dismissButton={TextButton(onClick={accept(false)}) { Text(t("Cancel","Отмена")) }})
    }
}
