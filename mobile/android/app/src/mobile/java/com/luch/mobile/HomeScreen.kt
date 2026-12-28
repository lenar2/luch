package com.luch.mobile

import android.webkit.WebView
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.ui.text.font.FontWeight
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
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
    return "$channel · $status"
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
internal enum class HistoryFilter { ALL, NEEDS_REPLY, ACTIVE, READY, CONVERSATIONS }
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

internal enum class HistoryGroup { NEEDS_REPLY, TODAY, YESTERDAY, EARLIER }
private fun GoalRow.localTime(zone:ZoneId)=updated.epochSeconds().takeIf { it>0 }?.let {
    Instant.ofEpochMilli((it*1000).toLong()).atZone(zone)
}
internal fun GoalRow.group(today:LocalDate,zone:ZoneId):HistoryGroup {
    if(state=="WAITING_INPUT")return HistoryGroup.NEEDS_REPLY
    return when(localTime(zone)?.toLocalDate()) {
        today -> HistoryGroup.TODAY
        today.minusDays(1) -> HistoryGroup.YESTERDAY
        else -> HistoryGroup.EARLIER
    }
}

// These marks are decorative. The accessible status is supplied by the row.
@Composable private fun ResultMark(row:GoalRow) {
    val reply=row.state=="WAITING_INPUT"
    val tone=if(reply)brand.white else brand.accent
    Box(Modifier.size(34.dp).background(if(reply)brand.primary else brand.glow,RoundedCornerShape(50)),
        contentAlignment=Alignment.Center) {
        when {
            row.source=="file" -> Icon(painterResource(R.drawable.ic_mobile_files),null,Modifier.size(18.dp),tint=tone)
            reply -> Canvas(Modifier.size(18.dp)) {
                val u=size.width/18
                drawRoundRect(tone,Offset(u,2*u),Size(16*u,12*u),CornerRadius(6*u))
                drawPath(Path().apply { moveTo(4*u,12*u);lineTo(4*u,16*u);lineTo(9*u,12*u);close() },tone)
            }
            row.state in completedStates && row.result.isNotBlank() -> Box(contentAlignment=Alignment.Center,
                modifier=Modifier.size(17.dp).border(1.3.dp,tone,RoundedCornerShape(50))) {
                Icon(Icons.Default.Check,null,Modifier.size(13.dp),tint=tone)
            }
            row.state in activeStates || row.state=="WAIT" -> Canvas(Modifier.size(18.dp)) {
                val w=1.4.dp.toPx()
                drawCircle(tone,radius=size.width*.43f,style=Stroke(w))
                drawLine(tone,center,center-Offset(0f,size.height*.23f),w,StrokeCap.Round)
                drawLine(tone,center,center+Offset(size.width*.18f,size.height*.12f),w,StrokeCap.Round)
            }
            else -> Icon(Icons.Default.Info,null,Modifier.size(18.dp),tint=tone)
        }
    }
}

@Composable private fun GoalPreview(row:GoalRow,ru:Boolean,compact:Boolean=false,
    first:Boolean=true,last:Boolean=true,onClick:()->Unit) {
    val large=LocalDensity.current.fontScale>1.3f
    val zone=ZoneId.systemDefault()
    val today=LocalDate.now(zone)
    val time=remember(row.updated,ru,zone,today) {
        row.localTime(zone)?.let {
            val pattern=if(it.toLocalDate()==today)"HH:mm" else if(ru)"d MMM" else "MMM d"
            it.format(DateTimeFormatter.ofPattern(pattern,if(ru)Locale.forLanguageTag("ru") else Locale.ENGLISH))
        }
    }
    val top=if(first)20.dp else 0.dp
    val bottom=if(last)20.dp else 0.dp
    val shape=RoundedCornerShape(top,top,bottom,bottom)
    val preview=row.state in completedStates && row.result.isNotBlank()
    Column(Modifier.fillMaxWidth().clip(shape).background(brand.white)
        .clickable(role=Role.Button,onClick=onClick)
        .semantics { if(preview)stateDescription=row.label(ru) }
        .testTag(if(compact)"resume" else "goalPreview")) {
        Row(Modifier.fillMaxWidth().padding(horizontal=14.dp,vertical=13.dp),
            verticalAlignment=Alignment.CenterVertically) {
            if(!large) {
                ResultMark(row)
                Spacer(Modifier.width(12.dp))
            }
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment=Alignment.CenterVertically) {
                    Text(row.title.previewLine().ifBlank { if(ru)"Файл" else "File" },
                        modifier=Modifier.weight(1f),
                        style=MaterialTheme.typography.titleMedium.copy(fontWeight=FontWeight.SemiBold,letterSpacing=(-.25).sp),
                        maxLines=if(large)2 else 1,color=brand.ink,overflow=TextOverflow.Ellipsis)
                    if(time!=null && !large) {
                        Spacer(Modifier.width(8.dp))
                        Text(time,style=MaterialTheme.typography.labelSmall,color=brand.muted)
                    }
                }
                Spacer(Modifier.height(2.dp))
                Text(if(preview)row.result.previewLine() else row.label(ru),
                    style=MaterialTheme.typography.bodyMedium.copy(letterSpacing=0.sp),
                    maxLines=if(large)2 else 1,color=if(row.state=="WAITING_INPUT")brand.accent else brand.muted,
                    overflow=TextOverflow.Ellipsis)
            }
        }
        if(!last) HorizontalDivider(modifier=Modifier.padding(start=if(large)14.dp else 60.dp,end=14.dp),color=brand.line)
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
    val zone=ZoneId.systemDefault()
    val today=LocalDate.now(zone)
    val groups=remember(rows,today,zone) { rows.groupBy { it.group(today,zone) } }
    Column(modifier) {
        if(!compact || !signed) Row(verticalAlignment=Alignment.CenterVertically) {
            Text(if(isFiles)files else tasks,
                style=MaterialTheme.typography.headlineMedium.copy(letterSpacing=(-1.26).sp),
                color=brand.ink,modifier=Modifier.weight(1f).semantics { heading() })
            IconButton(onClick=refresh,enabled=!working) {
                Icon(Icons.Default.Refresh,t("Refresh","Обновить"))
            }
        }
        if(!compact && signed) Spacer(Modifier.height(12.dp))
        if(signed) OutlinedTextField(query,{history.search(it)},colors=OutlinedTextFieldDefaults.colors(
            focusedContainerColor=brand.white,unfocusedContainerColor=brand.white,
            focusedBorderColor=brand.accent,unfocusedBorderColor=Color.Transparent,
            focusedPlaceholderColor=brand.muted,unfocusedPlaceholderColor=brand.muted,
            focusedLeadingIconColor=brand.accent,unfocusedLeadingIconColor=brand.muted
        ),placeholder={
            Text(if(isFiles)t("File name","Название файла") else t("Search tasks and answers","Поиск по делам и ответам"),
                maxLines=1,overflow=TextOverflow.Ellipsis)
        },leadingIcon={Icon(Icons.Default.Search,t("Search","Поиск"))},
            trailingIcon={if(query.isNotEmpty()) IconButton(onClick={history.search("")},modifier=Modifier.testTag("clearSearch")) {
                Icon(Icons.Default.Close,t("Clear search","Очистить поиск"))
            }},singleLine=true,modifier=Modifier.fillMaxWidth().testTag("historySearch"),shape=RoundedCornerShape(18.dp))
        if(!compact && signed) Spacer(Modifier.height(6.dp))
        if(signed) Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
            if(compact) IconButton(onClick=refresh,enabled=!working) {
                Icon(Icons.Default.Refresh,t("Refresh","Обновить"))
            }
            if(!isFiles) HistoryFilter.values().forEach { option ->
                FilterChip(selected=filter==option,onClick={history.select(option)},border=null,
                    shape=RoundedCornerShape(50),colors=FilterChipDefaults.filterChipColors(
                        containerColor=brand.white,labelColor=brand.muted,
                        selectedContainerColor=brand.primary,selectedLabelColor=brand.white),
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
                HistoryGroup.values().forEach { group ->
                    val members=groups[group].orEmpty()
                    if(members.isNotEmpty()) {
                        item(key="section-"+group.name) {
                            Text(when(group) {
                                HistoryGroup.NEEDS_REPLY -> t("Needs you","Нужен ответ")
                                HistoryGroup.TODAY -> t("Today","Сегодня")
                                HistoryGroup.YESTERDAY -> t("Yesterday","Вчера")
                                HistoryGroup.EARLIER -> t("Earlier","Ранее")
                            },style=MaterialTheme.typography.labelLarge,color=brand.muted,
                                modifier=Modifier.padding(start=4.dp,top=18.dp,bottom=8.dp).semantics { heading() })
                        }
                        itemsIndexed(members,key={_,row -> row.id}) { index,row ->
                            GoalPreview(row,ru,first=index==0,last=index==members.lastIndex,onClick={show(row)})
                        }
                    }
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

internal class HomeVoiceControls(
    val readAloud:Boolean=false, val select:(Boolean)->Unit={}, val askAloud:()->Unit={},
    val phase:PlaybackPhase=PlaybackPhase.IDLE, val play:()->Unit={}, val stop:()->Unit={}
)

@Composable private fun ReadReply(ru:Boolean,voice:HomeVoiceControls,busy:Boolean) {
    fun t(en:String,ruText:String)=if(ru) ruText else en
    val playing=voice.phase==PlaybackPhase.PREPARING || voice.phase==PlaybackPhase.SPEAKING
    TextButton(onClick=if(playing)voice.stop else voice.play,enabled=playing || !busy,
        modifier=Modifier.heightIn(min=48.dp).testTag(if(playing)"stopReply" else "readReply")) {
        if(playing) {
            Box(Modifier.size(13.dp).background(brand.primary,RoundedCornerShape(3.dp)))
        } else Canvas(Modifier.size(20.dp)) {
            val u=size.width/20
            val stroke=Stroke(width=1.6f*u,cap=StrokeCap.Round,join=StrokeJoin.Round)
            drawPath(Path().apply {
                moveTo(2*u,7*u);lineTo(6*u,7*u);lineTo(10*u,3*u);lineTo(10*u,17*u)
                lineTo(6*u,13*u);lineTo(2*u,13*u);close()
            },brand.accent,style=stroke)
            for(r in listOf(4f,7f))drawArc(brand.accent,-50f,100f,false,Offset(11*u-r*u,10*u-r*u),
                Size(2*r*u,2*r*u),style=stroke)
        }
        Spacer(Modifier.width(8.dp))
        Text(if(playing)t("Stop","Остановить") else t("Read aloud","Озвучить"))
    }
    val feedback=when(voice.phase) {
        PlaybackPhase.READ_UNAVAILABLE -> t("Couldn’t verify this answer. Refresh it first.","Не удалось подтвердить ответ. Обновите его.")
        PlaybackPhase.UNAVAILABLE -> t("No local voice or audio is available for this language.","Нет доступного голоса для этого языка или звук занят.")
        PlaybackPhase.FAILED -> t("Playback interrupted.","Озвучивание прервано.")
        else -> ""
    }
    if(feedback.isNotEmpty()) Text(feedback,style=MaterialTheme.typography.bodyMedium,color=brand.muted,
        modifier=Modifier.testTag("speakerFeedback").semantics { liveRegion=LiveRegionMode.Polite })
}

@Composable private fun GoalDetail(row:GoalRow,ru:Boolean,working:Boolean,canOpen:Boolean,voice:HomeVoiceControls,open:()->Unit,refresh:()->Unit,export:(AnswerExportAction)->Unit) {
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
        if(row.source=="agent" && row.state=="ANSWER")ReadReply(ru,voice,working || !canOpen)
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


@Composable private fun ReplyCard(ru:Boolean,question:HomeQuestion,answer:String?,busy:Boolean,voice:HomeVoiceControls,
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
                Text(if(expanded)question.expected else question.expected.previewLine(),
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
        if(question.completed && !question.unavailable && question.partial==null && !answer.isNullOrBlank())
            ReadReply(ru,voice,busy)
        if(question.filename!=null && (question.unavailable || question.partial!=null)) {
            Spacer(Modifier.height(8.dp))
            Text(t("To send this file again, attach it first.","Чтобы отправить файл ещё раз, прикрепите его заново."),
                color=brand.muted,modifier=Modifier.semantics { liveRegion=LiveRegionMode.Polite })
        }
        if(question.unavailable) {
            Spacer(Modifier.height(8.dp))
            Text(t("LUCH couldn’t answer. Your question is saved.","ЛУЧ не смог ответить. Вопрос сохранён."),
                color=brand.muted,modifier=Modifier.testTag("agentUnavailable").semantics { liveRegion=LiveRegionMode.Polite })
        } else if(question.completed && shown.isNullOrBlank()) TextButton(onClick=check,enabled=!busy,
            modifier=Modifier.heightIn(min=48.dp).testTag("restoreAnswer")) {
            Text(t("Show answer","Показать ответ"))
        }
    }
}

private fun Int.fileSizeLabel(ru:Boolean):String=when {
    this<1024 -> "$this "+(if(ru)"Б" else "B")
    this<1024*1024 -> "${(this+1023)/1024} "+(if(ru)"КБ" else "KB")
    else -> String.format(if(ru)Locale.forLanguageTag("ru") else Locale.US,"%.1f ",this/1048576.0)+(if(ru)"МБ" else "MB")
}

internal enum class ComposerAction { RETRY_TASK, CHECK_DELIVERY, SIGN_IN, REFRESH, CHECK_ANSWER, DICTATE, ASK }
internal fun HomeFeed.action(draft:String,unresolved:Boolean,question:HomeQuestion?,attached:Boolean=false):ComposerAction=when {
    unresolved && status=="retry" && canSend -> ComposerAction.RETRY_TASK
    unresolved -> ComposerAction.CHECK_DELIVERY
    status=="guest" -> ComposerAction.SIGN_IN
    status!="ready" -> ComposerAction.REFRESH
    question?.closed==false -> ComposerAction.CHECK_ANSWER
    draft.isBlank() && !attached -> ComposerAction.DICTATE
    else -> ComposerAction.ASK
}

internal fun HomeFeed.canReviewTask(draft:String,unresolved:Boolean,question:HomeQuestion?):Boolean =
    status=="ready" && canSend && !unresolved && draft.isNotBlank() &&
        !(question?.closed==false && draft.trim()==question.text.trim())

internal fun HomeFeed.previewRow():GoalRow? {
    if(status!="ready")return null
    val current=rows.asSequence().filterNot { it.earlier || it.id in removed }
    return current.firstOrNull { it.state=="WAITING_INPUT" } ?: current.firstOrNull()
}

@Composable
internal fun HomeScreen(ru:Boolean, feed:HomeFeed, draft:String, edit:(String)->Unit,
    working:Boolean, unresolved:Boolean, section:Int, select:(Int)->Unit, browser:WebView?,
    open:(String)->Unit, close:()->Unit, refresh:()->Unit, send:()->Unit, incoming:String?,
    accept:(Boolean)->Unit, notice:String, older:()->Unit, localAvailable:Boolean, importLocal:()->Unit,
    position:GoalPosition?=null, exportResult:(GoalRow,AnswerExportAction)->Unit={_,_->}, dictate:()->Unit={},
    question:HomeQuestion?=null, answer:String?=null, agent:(Boolean)->Unit={}, language:(Boolean)->Unit={},
    voice:HomeVoiceControls=HomeVoiceControls(),fileChoice:FileControls=FileControls(),focus:(GoalPosition?)->Unit={}) {
    fun t(en:String,ruText:String)=if(ru) ruText else en
    val home="/home/?lang="+t("en","ru")
    val live=LIVE+"?entry=home&lang="+t("en","ru")
    val signed=feed.status=="ready"
    val guest=feed.status=="guest"
    val selected=fileChoice.selected?.takeIf { signed && !unresolved && question?.closed!=false }
    val action=feed.action(draft,unresolved,question,selected!=null)
    val retry=action==ComposerAction.RETRY_TASK
    val canAsk=action==ComposerAction.ASK
    val canTask=selected==null && !fileChoice.loading && feed.canReviewTask(draft,unresolved,question)
    val free=t("/","/ru/")
    var askReview by remember(feed.scope,feed.user,draft,action,selected,section,incoming) { mutableStateOf(false) }
    var review by remember(feed.scope,feed.user,draft,canTask,retry) { mutableStateOf(false) }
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
                "unlinked" -> t("Tasks aren’t linked to this account.","Поручения не подключены к этому аккаунту.")
                "disabled" -> t("Task submission is off for this account.","Отправка задач для этого аккаунта отключена.")
                else -> t("Task submission is unavailable right now.","Отправка задач сейчас недоступна.")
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
                val formActive=working || unresolved || !signed || !feed.canSend || selected!=null
                val dictateReady=action==ComposerAction.DICTATE
                val preview=remember(feed) { feed.previewRow() }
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
                        if(signed) feed.rows.filterNot { it.earlier || it.id in feed.removed }.take(5).forEach { row ->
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
                            IconButton(onClick={voice.stop();profile=true},modifier=Modifier.testTag("account")) {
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
                                "fileStaging" -> t("Preparing your file…","Готовлю файл…")
                                "fileFailed" -> t("Can’t open this file. Choose a photo or supported document.","Не удалось открыть файл. Выберите фото или документ поддерживаемого формата.")
                                "fileSize" -> t("Choose a file up to 20 MB.","Выберите файл до 20 МБ.")
                                "fileMemory" -> t("Not enough memory. Choose a smaller file.","Недостаточно памяти. Выберите файл поменьше.")
                                "fileInterrupted" -> t("File wasn’t sent. Check the draft.","Файл не отправлен. Проверьте черновик.")
                                "agentWait" -> t("Waiting for LUCH…","Жду ответ ЛУЧа…")
                                "agentRecover" -> t("Checking the original answer…","Проверяю ответ на ваш вопрос…")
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
                                    GoalDetail(detail,ru,working,!unresolved,voice,{
                                        if(detail.source=="agent") {
                                            showSection(0)
                                            edit(mergeSharedDraft(draft,detail.title))
                                        } else open(home+detail.location())
                                    },refresh) { exportResult(detail,it) }
                                }
                            } else if(composer) {
                                val showReply=signed && question!=null && (!hideReply || !question.closed)
                                if(showReply && question!=null) {
                                    ReplyCard(ru,question,answer,working || unresolved,voice,{agent(false)},{voice.stop();hideReply=true})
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
                                    if(selected!=null || fileChoice.loading) {
                                        Row(Modifier.fillMaxWidth().background(brand.paper,RoundedCornerShape(12.dp))
                                            .padding(start=12.dp),verticalAlignment=Alignment.CenterVertically) {
                                            Column(Modifier.weight(1f).padding(vertical=8.dp)) {
                                                Text(selected?.name ?: t("Opening file…","Открываю файл…"),
                                                    style=MaterialTheme.typography.bodyMedium,color=brand.ink,maxLines=2,
                                                    overflow=TextOverflow.Ellipsis,modifier=Modifier.testTag("attachmentName"))
                                                if(selected!=null)Text(selected.size.fileSizeLabel(ru),
                                                    style=MaterialTheme.typography.labelMedium,color=brand.muted)
                                            }
                                            IconButton(onClick=fileChoice.remove,enabled=!working || fileChoice.loading,
                                                modifier=Modifier.testTag("removeFile")) {
                                                Icon(Icons.Default.Close,t("Remove attachment","Убрать вложение"),tint=brand.accent)
                                            }
                                        }
                                        Spacer(Modifier.height(10.dp))
                                    }
                                    val prompt=if(selected==null)t("Type or speak…","Напишите или скажите…")
                                        else t("What should I do with this file?","Что сделать с файлом?")
                                    BasicTextField(draft,edit,readOnly=unresolved,modifier=Modifier.fillMaxWidth()
                                        .heightIn(min=if(compact)48.dp else 62.dp).padding(horizontal=3.dp)
                                        .testTag("goal").semantics { contentDescription=prompt },
                                        maxLines=if(compact)4 else 8,
                                        textStyle=MaterialTheme.typography.bodyLarge.copy(color=brand.ink),
                                        decorationBox={ field -> Box { if(draft.isEmpty()) Text(prompt,color=brand.muted);field() } })
                                    Spacer(Modifier.height(4.dp))
                                    val actionButton:@Composable ()->Unit={
                                        val actionTag=when(action) {
                                            ComposerAction.ASK -> "askAgent"
                                            ComposerAction.CHECK_ANSWER -> "checkAgent"
                                            else -> "primary"
                                        }
                                        Button(onClick={
                                            when(action) {
                                                ComposerAction.RETRY_TASK -> review=true
                                                ComposerAction.CHECK_DELIVERY,ComposerAction.REFRESH -> refresh()
                                                ComposerAction.SIGN_IN -> open(home)
                                                ComposerAction.CHECK_ANSWER -> agent(false)
                                                ComposerAction.DICTATE -> voice.askAloud()
                                                ComposerAction.ASK -> {voice.stop();askReview=true}
                                            }
                                        },enabled=!working,
                                            colors=ButtonDefaults.buttonColors(containerColor=brand.primary,contentColor=brand.white),
                                            contentPadding=PaddingValues(horizontal=if(enlarged || small)10.dp else 18.dp,vertical=10.dp),
                                            modifier=Modifier.then(if(enlarged)Modifier.fillMaxWidth() else Modifier)
                                                .semantics { if(canAsk && voice.readAloud) contentDescription=t("Ask and listen","Спросить и прослушать") }
                                                .heightIn(min=48.dp).testTag(actionTag)) {
                                            if((dictateReady || canAsk && voice.readAloud) && !enlarged && !small) {
                                                VoiceWave()
                                                Spacer(Modifier.width(8.dp))
                                            }
                                            Text(when(action) {
                                                ComposerAction.RETRY_TASK -> t("Review retry","Проверить повтор")
                                                ComposerAction.CHECK_DELIVERY -> t("Check delivery","Проверить отправку")
                                                ComposerAction.SIGN_IN -> t("Sign in","Войти")
                                                ComposerAction.REFRESH -> t("Refresh","Обновить")
                                                ComposerAction.CHECK_ANSWER -> t("Check answer","Проверить ответ")
                                                ComposerAction.DICTATE -> t("Ask aloud","Вопрос вслух")
                                                ComposerAction.ASK -> when {
                                                    selected!=null -> t("Send file","Отправить файл")
                                                    !voice.readAloud -> t("Ask LUCH","Спросить ЛУЧ")
                                                    enlarged -> t("Ask and listen","Спросить и прослушать")
                                                    else -> t("Ask","Спросить")
                                                }
                                            },textAlign=TextAlign.Center)
                                        }
                                    }
                                    Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                                        Box {
                                            IconButton(onClick={voice.stop();attachments=true},modifier=Modifier.testTag("more")) {
                                                Icon(Icons.Default.Add,t("Tasks, files and dictation","Задачи, файлы и диктовка"))
                                            }
                                            DropdownMenu(expanded=attachments,onDismissRequest={attachments=false}) {
                                                if(signed && !unresolved) {
                                                    if(selected==null && question?.closed!=false) {
                                                        DropdownMenuItem(text={Text(t("Choose a photo","Выбрать фото"))},
                                                            modifier=Modifier.testTag("choosePhoto"),enabled=!working,
                                                            onClick={attachments=false;fileChoice.choose(true)})
                                                        DropdownMenuItem(text={Text(t("Attach a file","Прикрепить файл"))},
                                                            modifier=Modifier.testTag("chooseFile"),enabled=!working,
                                                            onClick={attachments=false;fileChoice.choose(false)})
                                                    }
                                                    if(selected==null && feed.canSend) DropdownMenuItem(
                                                        text={Text(t("Send as a task","Отправить как задачу"))},
                                                        modifier=Modifier.testTag("reviewTask"),
                                                        enabled=canTask && !working,
                                                        onClick={attachments=false;review=true},
                                                        leadingIcon={Icon(Icons.Default.Check,null)})
                                                    else if(selected==null) DropdownMenuItem(
                                                        text={Text(t("Check task access","Проверить доступ к задачам"))},
                                                        modifier=Modifier.testTag("checkTaskGate"),enabled=!working,
                                                        onClick={attachments=false;refresh()},
                                                        leadingIcon={Icon(Icons.Default.Refresh,null)})
                                                }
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
                                        if(canAsk || dictateReady) {
                                            IconButton(onClick=dictate,enabled=!working,modifier=Modifier.testTag("dictate")
                                                .background(brand.paper,RoundedCornerShape(50))) {
                                                Icon(painterResource(R.drawable.ic_voice_mic),t("Dictate text","Надиктовать текст"))
                                            }
                                        }
                                        if((canAsk || dictateReady) && !enlarged) Spacer(Modifier.width(8.dp))
                                        if(!enlarged)actionButton()
                                    }
                                    if(enlarged)actionButton()
                                }
                                Spacer(Modifier.height(10.dp))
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
                                    if(preview!=null && !showReply) {
                                        Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                                            Text(tasks,style=MaterialTheme.typography.titleMedium,color=brand.ink,
                                                modifier=Modifier.weight(1f).semantics { heading() })
                                            TextButton(onClick={showSection(1)}) { Text(t("View all","Все дела")) }
                                        }
                                        GoalPreview(preview,ru,compact=true,onClick={show(preview)})
                                    } else TextButton(onClick={showSection(1)}) { Text(tasks) }
                                }
                            }
                        }
                    }
                }
            }
        }
        if(askReview && canAsk && browser==null && incoming==null && section==0)
            AlertDialog(onDismissRequest={askReview=false},title={Text(if(selected==null)t("Ask LUCH?","Спросить ЛУЧ?")
                    else t("Send file to LUCH?","Отправить файл ЛУЧу?"))},
                text={Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text(t("The answer may use credits.","На ответ могут расходоваться кредиты."))
                    Spacer(Modifier.height(12.dp))
                    if(selected!=null) {
                        Text(feed.user,style=MaterialTheme.typography.labelLarge)
                        Text(selected.name,style=MaterialTheme.typography.bodyLarge)
                        Text(selected.size.fileSizeLabel(ru),style=MaterialTheme.typography.bodyMedium)
                        Spacer(Modifier.height(12.dp))
                    }
                    if(draft.isNotBlank())SelectionContainer { Text(draft) }
                    Row(Modifier.fillMaxWidth().heightIn(min=48.dp)
                        .toggleable(value=voice.readAloud,role=Role.Checkbox,onValueChange=voice.select)
                        .testTag("chooseReadAloud"),verticalAlignment=Alignment.CenterVertically) {
                        Checkbox(checked=voice.readAloud,onCheckedChange=null)
                        Spacer(Modifier.width(10.dp))
                        Text(t("Read this answer aloud","Озвучить этот ответ"))
                    }
                }},
                confirmButton={TextButton(enabled=!working,onClick={if(askReview){askReview=false;agent(true)}},
                    modifier=Modifier.testTag("confirmAgent")) {
                    Text(if(selected==null)t("Ask","Спросить") else t("Send file","Отправить файл"))
                }},
                dismissButton={TextButton(onClick={askReview=false}) { Text(t("Edit","Изменить")) }})
        if(review && (canTask || retry) && browser==null) AlertDialog(onDismissRequest={review=false},title={Text(if(retry)t("Retry the same request?","Повторить запрос с тем же номером?") else t("Send task?","Отправить задачу?"))},
            text={SelectionContainer { Text(feed.user+"\n\n"+draft,Modifier.verticalScroll(rememberScrollState())) }},
            confirmButton={TextButton(enabled=!working,onClick={review=false;send()},modifier=Modifier.testTag("confirmTask")) { Text(t("Send","Отправить")) }},
            dismissButton={TextButton(onClick={review=false}) { Text(t("Edit","Изменить")) }})
        if(incoming!=null) AlertDialog(onDismissRequest={accept(false)},
            title={Text(t("Add to your draft?","Добавить в черновик?"))},
            text={Text((if(notice=="storage") t("Cannot save. ","Не удалось сохранить. ") else "")+incoming,Modifier.verticalScroll(rememberScrollState()))},
            confirmButton={TextButton(enabled=!unresolved,onClick={accept(true)}) { Text(t("Add","Добавить")) }},
            dismissButton={TextButton(onClick={accept(false)}) { Text(t("Cancel","Отмена")) }})
    }
}
