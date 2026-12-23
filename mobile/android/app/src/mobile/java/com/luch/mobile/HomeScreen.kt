package com.luch.mobile

import android.webkit.WebView
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.compose.ui.platform.LocalContext
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.geometry.Size
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.draw.*
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.*
import androidx.compose.ui.unit.*
import androidx.compose.ui.viewinterop.AndroidView

@Composable
internal fun HomeScreen(ru:Boolean, feed:HomeFeed, draft:String, edit:(String)->Unit,
    working:Boolean, unresolved:Boolean, section:Int, select:(Int)->Unit, browser:WebView?,
    open:(String)->Unit, close:()->Unit, refresh:()->Unit, send:()->Unit, incoming:String?,
    accept:(Boolean)->Unit, notice:String, older:()->Unit, localAvailable:Boolean, importLocal:()->Unit) {
    fun t(en:String,ruText:String)=if(ru) ruText else en
    val home="/home/?lang="+t("en","ru")
    val live=LIVE+"?entry=home&lang="+t("en","ru")
    val signed=feed.status=="ready"
    val guest=feed.status=="guest"
    val retry=feed.status=="retry" && unresolved
    val free=t("/","/ru/")
    var review by remember(feed.scope) { mutableStateOf(false) }
    var query by remember(feed.scope) { mutableStateOf("") }
    val brand=LuchBrand
    val resources=LocalContext.current.resources
    val density=LocalDensity.current.density
    // Preserve the very fine lettering in the original 512 px mark at low density.
    val wordmark=remember(density) {
        var bitmap=BitmapFactory.decodeResource(resources,R.drawable.luch_wordmark)
        while(bitmap.width>96*density) bitmap=Bitmap.createScaledBitmap(bitmap,bitmap.width/2,bitmap.height/2,true)
        bitmap.asImageBitmap()
    }
    val enlarged=LocalDensity.current.fontScale>1.3f
    val labels=listOf(t("Task","Задача"),t("History","История"),t("Files","Файлы"),"Live")
    val navigate:(Int)->Unit={ when(it) {
        3->open(live)
        else->select(it)
    } }
    val glyph:@Composable (Int)->Unit={ i ->
        when(i) {
            0 -> Icon(Icons.Default.Edit,null)
            1 -> Icon(Icons.AutoMirrored.Filled.List,null)
            2 -> Icon(painterResource(R.drawable.ic_mobile_files),null)
            else -> Icon(painterResource(R.drawable.ic_voice_mic),null)
        }
    }
    val failure=when {
        unresolved -> t("Delivery unconfirmed. Check the original task.","Доставка не подтверждена. Проверьте исходную задачу.")
        section==0 && browser==null -> t("No connection. You can still write your task.","Нет связи. Можно написать задачу в черновике.")
        else -> t("No connection. Try refreshing.","Нет связи. Попробуйте обновить данные.")
    }
    Surface(color=brand.paper,modifier=Modifier.fillMaxSize()) {
        BoxWithConstraints(Modifier.fillMaxSize().drawBehind {
            scale((size.width/(2*size.height.coerceAtLeast(1f))).coerceAtLeast(.01f),1f,pivot=Offset(size.width/2,0f)) {
                drawRect(Brush.radialGradient(0f to brand.glow,0.58f to brand.paper,
                    center=Offset(size.width/2,0f),radius=(size.height*1.414214f).coerceAtLeast(1f)),
                    topLeft=Offset(size.width/2-size.height,0f),size=Size(size.height*2,size.height))
            }
        }.safeDrawingPadding().imePadding()) {
            val wide=maxWidth>=700.dp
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
                if(wide) NavigationRail(containerColor=Color.Transparent) {
                    Spacer(Modifier.height(48.dp))
                    labels.forEachIndexed { i,name ->
                        NavigationRailItem(selected=i==section,onClick={navigate(i)},icon={glyph(i)},label={Text(name)})
                    }
                }
                Column(Modifier.weight(1f),horizontalAlignment=Alignment.CenterHorizontally) {
                    Column(Modifier.weight(1f).widthIn(max=680.dp).fillMaxWidth()
                        .verticalScroll(rememberScrollState()).padding(horizontal=20.dp,vertical=12.dp)) {
                        Row(verticalAlignment=Alignment.CenterVertically) {
                            Image(wordmark,"LUCH",Modifier.size(if(small) 44.dp else 48.dp)
                                .clip(RoundedCornerShape(11.dp)),filterQuality=FilterQuality.High)
                            Spacer(Modifier.width(10.dp))
                            if(!enlarged) Text(t("You live. LUCH works.","Ты живёшь — ЛУЧ работает."),Modifier.widthIn(max=if(small) 99.dp else 116.dp),
                                style=MaterialTheme.typography.bodySmall,color=brand.muted)
                            Spacer(Modifier.weight(1f))
                            OutlinedButton(onClick={open(home+"#permissions")},border=BorderStroke(1.dp,brand.line),
                                contentPadding=PaddingValues(horizontal=14.dp,vertical=8.dp),modifier=Modifier.heightIn(min=48.dp)) {
                                Text(if(signed || retry) t("Account","Аккаунт") else t("Sign in","Войти"))
                            }
                        }
                        Spacer(Modifier.height(if(section!=0 || fullHeight<540.dp || enlarged) 24.dp else if(wide) 100.dp else 94.dp))
                        Text(if(section==2) labels[2] else if(section==1) t("Your history","Ваша история") else t("How can I help?","Чем вам помочь?"),
                            style=MaterialTheme.typography.headlineMedium.copy(letterSpacing=(-1.26).sp,lineHeight=32.sp),
                            color=brand.ink,modifier=Modifier.semantics { heading() })
                        Spacer(Modifier.height(10.dp))
                        val explanation=when(feed.status) {
                            "ready" -> if(unresolved) t("Check delivery before continuing.","Проверьте доставку перед продолжением.")
                                else if(section==2 && !feed.filesAvailable) t("Some files could not be checked.","Часть файлов не удалось проверить.")
                                else if(section==2) t("Recent file tasks","Недавние задачи с файлами")
                                else if(section==1 && !feed.chatsAvailable) t("Some messages could not be checked.","Часть сообщений не удалось проверить.")
                                else if(section==1 && !feed.telegram) t("Telegram history is unavailable.","История Telegram недоступна.")
                                else if(section==1) t("Recent tasks · ","Недавние задачи · ")+feed.user
                                else if(!feed.canSend) t("Sending is unavailable. You can edit your draft and view history.","Отправка недоступна. Можно править черновик и смотреть историю.")
                                else t("What result do you want?","Какой результат вам нужен?")
                            "guest" -> t("First task free. No sign-up.","Первая задача бесплатно. Без регистрации.")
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
                        Text(explanation,style=MaterialTheme.typography.bodyLarge.copy(fontSize=15.sp,letterSpacing=0.sp,lineHeight=22.sp),color=brand.muted,
                            modifier=Modifier.semantics { liveRegion=LiveRegionMode.Polite })
                        Spacer(Modifier.height(20.dp))
                        if(notice=="storage") Text(t("Draft could not be saved.","Не удалось сохранить черновик."),
                            Modifier.semantics { liveRegion=LiveRegionMode.Polite },color=brand.muted)
                        if(notice=="missing") Text(t("File not verified or not available.","Файл не подтверждён или недоступен."),
                            Modifier.semantics { liveRegion=LiveRegionMode.Polite },color=brand.muted)
                        if(section==0) {
                            val shape=RoundedCornerShape(20.dp)
                            Column(Modifier.fillMaxWidth().shadow(14.dp,shape,ambientColor=brand.ink.copy(.07f),
                                spotColor=brand.ink.copy(.08f)).background(brand.white,shape).border(1.dp,brand.line,shape).padding(16.dp)) {
                                val prompt=t("Describe a task…","Опишите задачу…")
                                BasicTextField(draft,edit,readOnly=unresolved,modifier=Modifier.fillMaxWidth().heightIn(min=66.dp)
                                    .testTag("goal").semantics { contentDescription=prompt },
                                    textStyle=MaterialTheme.typography.bodyLarge.copy(color=brand.ink),
                                    decorationBox={ field -> Box { if(draft.isEmpty()) Text(prompt,color=brand.muted);field() } })
                                Spacer(Modifier.height(6.dp))
                                Button(onClick={
                                    when {
                                        retry && feed.canSend -> review=true
                                        retry -> refresh()
                                        unresolved -> refresh()
                                        guest -> open(free)
                                        !signed -> refresh()
                                        !feed.canSend -> refresh()
                                        else -> review=true
                                    }
                                },enabled=!working && (!signed || !feed.canSend || draft.isNotBlank() || unresolved),
                                    modifier=Modifier.align(Alignment.End).heightIn(min=48.dp).testTag("primary")) {
                                    Text(when {
                                        retry -> if(feed.canSend) t("Review retry","Проверить повтор") else t("Check again","Проверить снова")
                                        unresolved -> t("Check delivery","Проверить отправку")
                                        guest -> t("Start","Начать")
                                        !signed -> t("Refresh","Обновить")
                                        !feed.canSend -> t("Check again","Проверить снова")
                                        else -> t("Review","Проверить")
                                    })
                                }
                            }
                            if(guest) TextButton(onClick={open("/home/guest-browser/?lang="+t("en","ru"))}) { Text(t("Open browser","Открыть браузер")) }
                            if(signed && localAvailable && !unresolved) TextButton(onClick=importLocal,enabled=!working) {
                                Text(t("Add draft from this device","Добавить черновик с устройства"))
                            }
                            if(signed) TextButton(onClick={navigate(1)}) { Text(t("Resume a task","Продолжить задачу")) }
                        } else {
                            if(signed) OutlinedTextField(query,{query=it},label={Text(t("Search recent","Поиск по недавним"))},
                                singleLine=true,modifier=Modifier.fillMaxWidth())
                            TextButton(onClick=refresh,enabled=!working) { Icon(Icons.Default.Refresh,null); Text(t("Refresh","Обновить")) }
                            if(guest) Button(onClick={open(home)}) { Text(t("Sign in","Войти")) }
                        }
                        if(signed) {
                            val rows=if(section==0) feed.rows.take(1) else feed.rows.filter {
                                (it.source=="file")== (section==2) && (!it.earlier || query.isNotBlank()) && (it.title.contains(query,true)||it.result.contains(query,true))
                            }
                            if(section!=0 && rows.isEmpty()) Text(t("No matching recent tasks.","Нет подходящих недавних задач."))
                            rows.forEach { row ->
                                val state=when(row.state) {
                                    "FILE"->t("Check and share","Проверить и поделиться")
                                    "ANSWER"->t("Reply saved","Ответ сохранён")
                                    "WAIT"->t("Check status","Проверить статус")
                                    "VERIFIED"->t("Verified","Проверено")
                                    "SAVED","RESULT_SAVED"->t("Saved","Сохранено")
                                    "UNKNOWN"->t("Check status","Проверить статус")
                                    "CANCELLED"->t("Cancelled","Отменено")
                                    "STOPPED"->t("Stopped","Остановлено")
                                    "WAITING_INPUT"->t("Needs you","Нужен ответ")
                                    "REJECTED"->t("Rejected","Отклонено")
                                    "ACCEPTED","PENDING","ACTIVE"->t("In progress","В работе")
                                    "PAUSED"->t("Paused","На паузе")
                                    else->row.state
                                }
                                val source=when(row.source) { "chat"->t("Chat","Чат");"file"->t("File","Файл"); "telegram"->"Telegram"; "extension"->t("Extension","Расширение");else->"LUCH" }
                                HorizontalDivider(color=brand.line)
                                Column(Modifier.fillMaxWidth().clickable { open(home+when(row.source) { "chat"->"#chat="+row.id.removePrefix("chat:");"file"->"#files="+row.id.removePrefix("file:");else->"#task="+row.id }) }.padding(vertical=16.dp)) {
                                    Text("$source · $state",style=MaterialTheme.typography.labelMedium,color=brand.accent)
                                    Text(row.title.ifBlank { t("File task · ","Задача с файлом · ")+row.id.takeLast(6) },style=MaterialTheme.typography.titleMedium,maxLines=3)
                                    if (row.result.isNotBlank()) Text(row.result,color=brand.muted,maxLines=4)
                                }
                            }
                            if(section==2) TextButton(onClick={open(home+"#files")}) { Text(t("All files","Все файлы")) }
                            if(section==1 && feed.cursor.isNotEmpty()) TextButton(
                                onClick=older,enabled=!working,modifier=Modifier.testTag("older")
                            ) { Text(t("Show earlier tasks","Показать предыдущие задачи")) }
                            if(section==1) TextButton(onClick={open(home)}) { Text(t("All history and messages","Вся история и сообщения")) }
                        }
                    }
                    if(!wide) NavigationBar(containerColor=brand.paper,tonalElevation=0.dp,windowInsets=WindowInsets(0)) {
                        labels.forEachIndexed { i,name ->
                            NavigationBarItem(selected=i==section,onClick={navigate(i)},icon={glyph(i)},
                                label=if(enlarged) null else ({ Text(name,style=MaterialTheme.typography.labelSmall) }),
                                modifier=Modifier.semantics { if(enlarged) contentDescription=name })
                        }
                    }
                }
            }
        }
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
