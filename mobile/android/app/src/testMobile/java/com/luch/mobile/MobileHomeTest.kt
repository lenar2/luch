package com.luch.mobile

import android.graphics.Bitmap
import android.graphics.Canvas
import android.net.Uri
import android.os.Looper
import android.view.View
import android.view.ViewGroup
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.ViewRootForTest
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.unit.Density
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.time.Duration

@OptIn(InternalComposeUiApi::class, ExperimentalComposeUiApi::class)
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk=[35],qualifiers="w390dp-h844dp-port-mdpi")
class MobileHomeTest {
    private fun root(v:View):ViewRootForTest? {
        if(v is ViewRootForTest)return v
        if(v is ViewGroup) for(i in 0 until v.childCount)root(v.getChildAt(i))?.let{return it}
        return null
    }
    private fun tree(n:SemanticsNode):List<SemanticsNode> = listOf(n)+n.children.flatMap(::tree)
    @Test fun shareIsIdempotentAfterAnInterruptedWrite() {
        val link="https://maps.app.goo.gl/example"
        val combined=mergeSharedDraft("Route",link)
        assertEquals("Route\n$link",combined)
        assertEquals(combined,mergeSharedDraft(combined,link))
        assertEquals(link,mergeSharedDraft("",link))
    }
    @Test fun pagesRequireSameOwnerAndConsistentVersions() {
        val row=GoalRow("one","Trip","VERIFIED","Bag","telegram","1")
        val view=HomeFeed("ready","mine","demo",listOf(row),cursor="A",filesAvailable=false)
        val next=view.copy(rows=listOf(row,row.copy(id="two")),cursor="B")
        val full=view.append(next)
        assertEquals(listOf("one","two"),full.rows.map { it.id })
        assertFalse(full.filesAvailable)
        assertEquals("conflict",full.append(view).status)
        assertEquals("conflict",view.append(next.copy(rows=listOf(row.copy(version="2")))).status)
        assertEquals("changed",view.append(next.copy(user="another")).status)
        assertEquals("changed",view.append(next.copy(scope="elsewhere")).status)
        assertTrue(view.append(HomeFeed("guest")).rows.isEmpty())
    }
    @Test fun exactOrigin() {
        assertTrue(homeOrigin(Uri.parse("https://luchone.com/home/")))
        listOf("https://luchone.com.evil","https://name@luchone.com","http://luchone.com","https://luchone.com:123")
            .forEach { assertFalse(homeOrigin(Uri.parse(it))) }
    }
    @Test fun removeSavedResultOnDeleteAndRejectStaleReappearance() {
        val old=GoalRow("old","Trip","VERIFIED","ticket","telegram","1")
        val page=HomeFeed("ready","mine","demo",listOf(old),cursor="A")
        val removed=page.append(page.copy(rows=emptyList(),cursor="B",removed=setOf("old")))
        assertTrue(removed.rows.isEmpty())
        assertEquals("conflict",removed.append(page.copy(cursor="C")).status)
    }
    @Test fun shareTakesExplicitMapOnlyOnce() {
        val link="https://maps.app.goo.gl/example"
        val send=android.content.Intent(android.content.Intent.ACTION_SEND).apply {
            type="text/uri-list"
            clipData=android.content.ClipData.newRawUri("Map",Uri.parse(link))
            putExtra(android.content.Intent.EXTRA_TEXT,"Встреча\n$link")
        }
        assertEquals("Встреча\n$link",sharedContent(send))
        send.removeExtra(android.content.Intent.EXTRA_TEXT)
        assertEquals(link,sharedContent(send))
        send.clipData=android.content.ClipData.newRawUri("Map",Uri.parse("geo:51.1,13.2"))
        assertEquals("geo:51.1,13.2",sharedContent(send))
        send.clipData=android.content.ClipData.newRawUri("Map",Uri.parse("http://example.com/map"))
        assertEquals("http://example.com/map",sharedContent(send))
        for (u in listOf("file:///private.txt","content://other/b","https://user@example.com/")) {
            send.clipData=android.content.ClipData.newRawUri("Map",Uri.parse(u))
            assertNull(sharedContent(send))
        }
    }

    @Test fun resumptionReadsOnlyTheSelectedOwnerAndVersion() {
        val id="42763bc7-38dc-4c62-974f-bb46708335e7"
        val row=GoalRow(id,"Check booking","VERIFIED","Opens","home","1")
        val feed=HomeFeed("ready","mine","demo",listOf(row))
        val selected=GoalPosition("mine",id)
        assertSame(row,selected.row(feed))
        for(action in AnswerExportAction.entries) {
            val export=ResultExport(selected,row,action)
            assertEquals(row.result,export.verified(selected,feed))
            assertNull(export.verified(null,feed))
            assertNull(export.verified(selected,feed.copy(scope="elsewhere")))
            assertNull(export.verified(selected,feed.copy(rows=listOf(row.copy(version="2")))))
            assertNull(export.verified(selected,feed.copy(rows=listOf(row.copy(result="changed")))))
            assertNull(export.verified(selected,feed.copy(removed=setOf(id))))
        }
        assertEquals("2",selected.row(feed.copy(rows=listOf(row.copy(version="2"))))?.version)
        assertNull(selected.row(feed.copy(scope="elsewhere")))
        assertNull(selected.row(feed.copy(removed=setOf(id))))
        assertNull(selected.row(feed.copy(rows=listOf(row,row))))
        assertNull(selected.row(feed.copy(status="guest")))
        fun request(pos:GoalPosition,kind:String)=org.json.JSONObject().put("kind",kind).apply { pos.addToRefresh(this) }
        val refresh=request(selected,"refresh")
        assertEquals(id,refresh.getString("focus"))
        assertEquals("mine",refresh.getString("scope"))
        assertFalse(refresh.has("text"))
        assertFalse(refresh.has("id"))
        assertFalse(request(selected,"send").has("focus"))
        assertFalse(request(selected.copy(id="not-a-task-id"),"refresh").has("focus"))
        assertFalse(request(selected.copy(id="file:$id"),"refresh").has("focus"))
        assertFalse(request(selected.copy(id="chat:$id"),"refresh").has("focus"))
        assertEquals("#files=$id",row.copy(id="file:$id",source="file").location())
        assertEquals("#chat=$id",row.copy(id="chat:$id",source="chat").location())
    }

    private fun ComponentActivity.frame(w:Int,h:Int,name:String=""):List<SemanticsNode> {
        val decor=window.decorView
        repeat(4) {
            // A fresh Activity may be using the same Compose runtime in this JVM.
            androidx.compose.runtime.snapshots.Snapshot.sendApplyNotifications()
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(120))
            decor.measure(View.MeasureSpec.makeMeasureSpec(w,View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(h,View.MeasureSpec.EXACTLY))
            decor.layout(0,0,w,h)
            root(decor)?.measureAndLayoutForTest()
        }
        val output=System.getenv("LUCH_MOBILE_VISUAL_DIR")
        if(output!=null && name.isNotEmpty()){
            val map=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888)
            decor.draw(Canvas(map))
            File(output).mkdirs()
            File(output,"$name.png").outputStream().use { map.compress(Bitmap.CompressFormat.PNG,100,it) }
            map.recycle()
        }
        return tree(requireNotNull(root(decor)).semanticsOwner.rootSemanticsNode)
    }
    private fun List<SemanticsNode>.tag(name:String)=first{it.config.getOrNull(SemanticsProperties.TestTag)==name}

    @Test fun connectedButBlocked() {
        for(gate in listOf("disabled","unlinked","unavailable")) {
            val json=org.json.JSONObject("""{"status":"ready","scope":"mine","items":[],"user":"demo","canSend":false,"telegram":true}""")
            val feed=HomeFeed.read(json.put("gate",gate))
            assertEquals(gate,feed.gate)
            assertFalse(feed.canSend)
            assertTrue(feed.telegram)
            assertEquals("",feed.resume)
        }
    }

    @Test fun dictationIsConsumedOnceForTheUnchangedOwnerAndDraft() {
        val feed=HomeFeed("ready","mine","demo")
        fun capture()=HomeDictation(feed,"Первое",HomeLocale.RU,7L)
        val take=capture()
        val words=DictationResult(take.ticket.id,DictationPhase.EDITABLE,"Второе")
        assertFalse(take.receive(words.copy(id="other")))
        assertTrue(take.receive(words))
        assertFalse(take.receive(words))
        assertEquals("Первое\nВторое",take.consume(feed,"Первое"))
        assertNull(take.consume(feed,"Первое"))
        for(next in listOf(feed.copy(scope="other"),feed.copy(user="other"),HomeFeed("guest"),HomeFeed("history"))) {
            val changed=capture()
            assertTrue(changed.receive(words.copy(id=changed.ticket.id)))
            assertNull(changed.consume(next,"Первое"))
            assertNull(changed.consume(feed,"Первое"))
        }
        val edited=capture()
        assertTrue(edited.receive(words.copy(id=edited.ticket.id)))
        assertNull(edited.consume(feed,"Изменено"))
        val cancelled=capture()
        assertFalse(cancelled.receive(DictationResult(cancelled.ticket.id,DictationPhase.CANCELLED)))
        assertNull(cancelled.consume(feed,"Первое"))
    }

    @Test fun agentAnswerMustMatchTheOriginalQuestionAndOwner() {
        val prompt=HomeQuestion("a".repeat(32),"Пример")
        val stored=prompt.encode("owner")
        assertEquals(prompt,HomeQuestion.decode(stored,"owner"))
        assertNull(HomeQuestion.decode(stored,"another"))
        val row=org.json.JSONObject().put("id","agent:"+prompt.id).put("title",prompt.text)
            .put("result","Ответ").put("state","ANSWER").put("source","agent")
        val data=org.json.JSONObject().put("state","verified").put("rows",org.json.JSONArray().put(row))
        assertEquals("Ответ",prompt.answer(data))
        assertNull(prompt.answer(data.put("state","unknown")))
        data.put("state","verified")
        assertNull(prompt.answer(data.put("rows",org.json.JSONArray().put(row).put(row))))
        data.put("rows",org.json.JSONArray().put(row))
        for((field,value) in mapOf("title" to "Замена","id" to "agent:other","state" to "PENDING","source" to "chat")) {
            val original=row.getString(field)
            row.put(field,value)
            assertNull(prompt.answer(data))
            row.put(field,original)
        }
    }

    @Test fun anUncertainAskCanOnlyFallBackToASingleRead() {
        val q=HomeQuestion("b".repeat(32),"Который час?")
        val unknown=org.json.JSONObject().put("state","unknown").put("notSent",false)
        val read=q.copy(filename="Фото.jpg")
        for(prompt in listOf(q,read)) {
            assertTrue(prompt.recoverOnce("ask",unknown))
            assertTrue(prompt.recoverOnce("ask",null))
            assertFalse(prompt.recoverOnce("read",null))
            assertFalse(prompt.recoverOnce("read",unknown))
            assertFalse(prompt.recoverOnce("ask",org.json.JSONObject().put("state","unknown").put("notSent",true)))
            for(state in listOf("changed","verified","budget","binding","file")) {
                assertFalse(prompt.recoverOnce("ask",org.json.JSONObject().put("state",state)))
            }
            assertFalse(prompt.copy(completed=true).recoverOnce("ask",unknown))
            assertFalse(prompt.copy(unavailable=true).recoverOnce("ask",unknown))
            assertFalse(prompt.copy(partial="Часть ответа").recoverOnce("ask",unknown))
        }
    }

    @Test fun unavailableAnswerClosesOnlyTheVerifiedQuestionAndKeepsItsText() {
        val prompt=HomeQuestion("a".repeat(32),"Текст голосового вопроса")
        val row=org.json.JSONObject().put("id","agent:"+prompt.id).put("title",prompt.text)
            .put("state","UNAVAILABLE").put("source","agent").put("result","")
        val data=org.json.JSONObject().put("state","verified").put("rows",org.json.JSONArray().put(row))
        assertTrue(prompt.noAnswer(data))
        assertNull(prompt.answer(data))
        assertFalse(prompt.copy(id="b".repeat(32)).noAnswer(data))
        assertFalse(prompt.copy(text="Другой вопрос").noAnswer(data))
        assertFalse(prompt.noAnswer(data.put("state","unknown")))
        val saved=prompt.copy(unavailable=true).encode("owner")
        val restored=requireNotNull(HomeQuestion.decode(saved,"owner"))
        assertTrue(restored.closed)
        assertFalse(restored.completed)
        assertEquals(prompt.id,restored.id)
        assertEquals(prompt.text,restored.text)
        assertNull(HomeQuestion.decode(saved,"other"))
    }

    @Test fun partialIsDisplayOnlyAndRemainsBoundToTheOriginalQuestion() {
        val prompt=HomeQuestion("a".repeat(32),"Исправить файл")
        val response="Какой файл изменить?"
        val row=org.json.JSONObject().put("id","agent:"+prompt.id).put("title",prompt.text)
            .put("state","PARTIAL").put("source","agent").put("result",response)
        val data=org.json.JSONObject().put("state","verified").put("rows",org.json.JSONArray().put(row))
        assertEquals(response,prompt.partialAnswer(data))
        assertFalse(prompt.noAnswer(data))
        assertNull(prompt.answer(data))
        assertNull(prompt.copy(text="Заменённый вопрос").partialAnswer(data))
        assertNull(prompt.copy(id="b".repeat(32)).partialAnswer(data))
        val saved=prompt.copy(partial=prompt.partialAnswer(data)).encode("owner")
        val restored=requireNotNull(HomeQuestion.decode(saved,"owner"))
        assertTrue(restored.closed)
        assertFalse(restored.completed)
        assertFalse(restored.unavailable)
        assertEquals(response,restored.partial)
        assertEquals(prompt.text,restored.text)
        assertNull(HomeQuestion.decode(saved,"other"))
    }

    @Test fun nativeHistorySearchKeepsOriginalTextAndSeparatesFilesAndActiveWork() {
        val task=GoalRow("one","Собрать список","ACTIVE","","telegram",updated="1700000000000")
        val chat=GoalRow("chat:previous","Ранее","ANSWER","Авиабилет","chat",earlier=true)
        val question=GoalRow("agent:example","  Перелёт\n   в Сочи  ","PARTIAL","Проверьте багаж","agent",
            updated="1700000001")
        val file=GoalRow("file:plan","План","FILE","","file")
        val feed=HomeFeed("ready","mine","demo",listOf(task,chat,question,file))
        fun find(query:String="",filter:HistoryFilter=HistoryFilter.ALL)=feed.visibleHistory(false,filter,query)
        assertEquals(listOf(question,task),find())
        val dated=task.copy(id="iso",updated="2026-01-02T03:04:05Z")
        assertEquals(listOf(dated,question,task),feed.copy(rows=feed.rows+dated)
            .visibleHistory(false,HistoryFilter.ALL,""))
        assertEquals("Перелёт в Сочи",question.title.previewLine())
        assertEquals(listOf(question),find("багаж   ПЕРЕЛЕТ"))
        assertEquals(listOf(chat),find("билет"))
        assertEquals(listOf(question),find(filter=HistoryFilter.CONVERSATIONS))
        assertEquals(listOf(task),find(filter=HistoryFilter.ACTIVE))
        assertEquals(listOf(file),feed.visibleHistory(true,HistoryFilter.ALL,"ПлАн"))
        assertEquals("  Перелёт\n   в Сочи  ",question.title)
        assertTrue(feed.copy(status="guest").visibleHistory(false,HistoryFilter.ALL,"").isEmpty())
        assertTrue(feed.copy(removed=setOf(question.id)).visibleHistory(false,HistoryFilter.ALL,"багаж").isEmpty())
    }

    @Test fun resultFilterRequiresCompletedStateAndContent() {
        val states=listOf("PARTIAL","WAITING_INPUT","PAUSED","CANCELLED","PENDING","SAVED","WAIT","UNAVAILABLE",
            "STOPPED","UNKNOWN","FAILED","PAUSING","STOPPING","ANSWER","DONE","FINISHED","VERIFIED","COMPLETED","RESULT_SAVED")
        val rows=states.map { GoalRow(it,"Проверить рейс",it,"Багаж","home") }
        val empty=GoalRow("empty","Проверить рейс","COMPLETED","  ","home")
        val feed=HomeFeed("ready","mine","demo",rows+empty)
        val ready=feed.visibleHistory(false,HistoryFilter.READY,"")
        assertEquals(listOf("ANSWER","DONE","FINISHED","VERIFIED","COMPLETED","RESULT_SAVED"),ready.map { it.id })
        assertEquals(ready,feed.visibleHistory(false,HistoryFilter.READY,"  багаЖ    РеЙс "))
        assertEquals(listOf("WAITING_INPUT"),feed.visibleHistory(false,HistoryFilter.NEEDS_REPLY,"").map { it.id })
        assertEquals(listOf("PENDING","PAUSING","STOPPING"),feed.visibleHistory(false,HistoryFilter.ACTIVE,"").map { it.id })
    }

    @Test fun onlyExplicitVerifiedDeletionRetiresTheMatchingClosedAnswer() {
        val question=HomeQuestion("a".repeat(32),"Где файл?",partial="О каком файле речь?")
        val id="agent:"+question.id
        val feed=HomeFeed("ready","mine","demo",agentAvailable=true,removed=setOf(id))
        assertTrue(question.deletedIn(feed))
        assertFalse(question.deletedIn(feed.copy(removed=emptySet())))
        assertFalse(question.deletedIn(feed.copy(removed=setOf("agent:another"))))
        assertFalse(question.deletedIn(feed.copy(agentAvailable=false)))
        assertFalse(question.copy(partial=null).deletedIn(feed))
        val receipt=org.json.JSONObject().put("state","verified").put("rows",org.json.JSONArray())
            .put("removed",org.json.JSONArray().put(id))
        assertTrue(question.deletedInReceipt(receipt))
        assertFalse(question.copy(partial=null).deletedInReceipt(receipt))
        assertFalse(question.deletedInReceipt(receipt.put("state","changed")))
    }

    @Test fun mainActionSeparatesAgentFromTaskAvailabilityAndNeverRetriesByItself() {
        val question=HomeQuestion("a".repeat(32),"Текст")
        for(allowed in listOf(false,true)) {
            val feed=HomeFeed("ready","mine","demo",canSend=allowed)
            assertEquals(ComposerAction.DICTATE,feed.action("  ",false,null))
            assertEquals(ComposerAction.ASK,feed.action("Текст",false,null))
            assertEquals(ComposerAction.CHECK_ANSWER,feed.action("Новый вопрос",false,question))
            assertEquals(ComposerAction.ASK,feed.action("Уточнение",false,question.copy(partial="Когда?")))
            assertEquals(ComposerAction.CHECK_DELIVERY,feed.action("Текст",true,question))
            assertEquals(if(allowed)ComposerAction.RETRY_TASK else ComposerAction.CHECK_DELIVERY,
                feed.copy(status="retry").action("Текст",true,null))
        }
        assertEquals(ComposerAction.SIGN_IN,HomeFeed("guest").action("Текст",false,null))
        assertEquals(ComposerAction.REFRESH,HomeFeed("offline").action("Текст",false,null))
    }

    @Test fun taskReviewNeverRepurposesAnUnconfirmedQuestion() {
        val feed=HomeFeed("ready","mine","demo",canSend=true)
        val pending=HomeQuestion("a".repeat(32),"Текст")
        assertFalse(feed.canReviewTask(" Текст\n",false,pending))
        assertFalse(feed.canReviewTask("  ",false,null))
        assertFalse(feed.canReviewTask("Другая задача",true,null))
        assertFalse(feed.copy(canSend=false).canReviewTask("Другая задача",false,null))
        assertTrue(feed.canReviewTask("Другая задача",false,pending))
    }

    @Test fun withdrawnItemsNeverBecomeTheHomePreview() {
        val active=GoalRow("one","Билеты","ACTIVE","","home")
        val removed=active.copy(id="two",state="WAITING_INPUT")
        val waiting=removed.copy(id="three")
        val feed=HomeFeed("ready","mine","demo",listOf(active,removed,waiting),removed=setOf("two"))
        assertEquals(waiting,feed.previewRow())
        assertEquals(active,feed.copy(removed=setOf("two","three")).previewRow())
        assertNull(feed.copy(removed=setOf("one","two","three")).previewRow())
        assertNull(feed.copy(status="guest").previewRow())
    }

    @Test fun groupsUseLocalDaysAndPrioritizeRequestsForInput() {
        val today=java.time.LocalDate.parse("2026-12-27")
        val zone=java.time.ZoneOffset.ofHours(7)
        val row=GoalRow("one","Летим?","ACTIVE","","home",updated="2026-12-26T17:00:00Z")
        assertEquals(HistoryGroup.TODAY,row.group(today,zone))
        assertEquals(HistoryGroup.YESTERDAY,row.copy(updated="2026-12-26T16:59:59Z").group(today,zone))
        assertEquals(HistoryGroup.EARLIER,row.copy(updated="2026-12-22T23:59:59Z").group(today,zone))
        assertEquals(HistoryGroup.NEEDS_REPLY,row.copy(state="WAITING_INPUT").group(today,zone))
    }

    @Test fun mobileUsesPrivateSystemRecognitionWithoutPassingAnyDraft() {
        val context=org.robolectric.RuntimeEnvironment.getApplication()
        val take=HomeDictation(HomeFeed("ready","mine","demo"),"Первое",HomeLocale.RU,7L)
        val request=dictationLaunch(context,take.ticket)
        val info=context.packageManager.getActivityInfo(requireNotNull(request.component),0)
        assertFalse(info.exported)
        assertEquals(2,requireNotNull(request.extras).size())
        val recognition=systemDictationIntent(take.ticket.anchor.locale)
        assertEquals(android.speech.RecognizerIntent.ACTION_RECOGNIZE_SPEECH,recognition.action)
        assertEquals("ru-RU",recognition.getStringExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE))
    }

    @Test fun voiceQuestionIsEditableAndCannotRunAsAHiddenTask() {
        val viewer=HomeFeed("ready","mine","demo",canSend=false)
        val take=HomeDictation(viewer,"Черновик",HomeLocale.RU,7L,readAloud=true)
        assertTrue(take.readAloud)
        assertTrue(take.receive(DictationResult(take.ticket.id,DictationPhase.EDITABLE,"Уточнить")))
        val draft=requireNotNull(take.consume(viewer,"Черновик"))
        assertEquals("Черновик\nУточнить",draft)
        assertNull(take.consume(viewer,"Черновик"))
        assertEquals(ComposerAction.ASK,viewer.action(draft,false,null))
        assertFalse(viewer.canReviewTask(draft,false,null))
        val plain=HomeDictation(viewer,"",HomeLocale.EN,8L)
        assertFalse(plain.readAloud)
        assertTrue(plain.receive(DictationResult(plain.ticket.id,DictationPhase.EDITABLE,"Draft")))
        assertNull(plain.consume(viewer.copy(user="another"),""))
    }

    @Test fun attachmentUsesOneBoundedMemoryStreamAndValidatesNamesBeforeUse() {
        for(name in listOf("Оценка 1.pdf","File.CSV","Photo.jpg","данные.xlsx","💡.md"))assertTrue(allowedFilename(name))
        for(name in listOf(".jpg","A.txt ","/file.pdf","a\\b.csv"," bad.docx","x.exe","\nname.txt",
                "x\u202e.pdf","a".repeat(157)+".pdf"))assertFalse(allowedFilename(name))
        val data=ByteArray(FILE_BLOCK*2+1){(it%251).toByte()}
        val bytes=MemoryFile.read(data.inputStream())
        assertEquals(3,bytes.blocks)
        assertEquals(65536,bytes.encoded(0).length)
        assertEquals(65536,bytes.encoded(1).length)
        assertEquals(4,bytes.encoded(2).length)
        assertArrayEquals(data,bytes.stream().use {it.readBytes()})
        assertArrayEquals(data,android.util.Base64.decode((0 until bytes.blocks).joinToString(""){bytes.encoded(it)},android.util.Base64.NO_WRAP))
        assertThrows(AttachmentLimit::class.java){MemoryFile.read(data.inputStream(),MAX_QUESTION_FILE+1L)}
        assertThrows(IllegalArgumentException::class.java){MemoryFile.read(data.inputStream(),123)}
        assertThrows(IllegalArgumentException::class.java){MemoryFile.read(byteArrayOf().inputStream())}
        val full=MemoryFile()
        val block=ByteArray(FILE_BLOCK)
        repeat(MAX_QUESTION_FILE/FILE_BLOCK) {full.write(block)}
        full.write(block,0,MAX_QUESTION_FILE%FILE_BLOCK)
        assertEquals(427,full.blocks)
        assertThrows(AttachmentLimit::class.java){full.write(0)}
        full.clear()
        assertEquals(0,full.blocks)
        bytes.clear()
        assertEquals(0,bytes.size)
    }

    @Test fun onlyOriginalOwnerAndFilenameCanRecoverTheQuestionWithoutFileData() {
        val feed=HomeFeed("ready","mine","tester",canSend=true)
        val owner=FileOwner(feed.scope,feed.user)
        assertTrue(owner.matches(feed))
        assertFalse(owner.matches(feed.copy(scope="elsewhere")))
        assertFalse(owner.matches(feed.copy(user="another")))
        assertFalse(owner.matches(feed.copy(status="guest")))
        for(text in listOf("","  ","  Опиши таблицу  ")) {
            val name="Май.xlsx"
            val question=HomeQuestion("d".repeat(32),text,filename=name)
            val expected=if(text.isBlank())"[Май.xlsx]" else "Опиши таблицу\n[Май.xlsx]"
            assertEquals(expected,question.expected)
            val journal=question.encode(feed.user)
            assertFalse(journal.has("uri") || journal.has("bytes") || journal.has("base64") || journal.has("attachment"))
            val stored=org.json.JSONObject().put("draft",text).put("question",journal)
            assertFalse(HomeQuestion.matchesJournal(stored,"another"))
            assertTrue(HomeQuestion.matchesJournal(stored,feed.user))
            assertFalse(HomeQuestion.matchesJournal(stored.put("userKey","wrong"),feed.user))
            assertNull(HomeQuestion.decode(journal,"another"))
            val restored=requireNotNull(HomeQuestion.decode(journal,feed.user))
            assertEquals(question,restored)
            assertEquals(ComposerAction.ASK,feed.action(text,false,null,attached=true))
            assertEquals(ComposerAction.CHECK_ANSWER,feed.action(text,false,restored))
            fun receipt(label:String)=org.json.JSONObject().put("state","verified")
                .put("rows",org.json.JSONArray().put(org.json.JSONObject().put("id","agent:"+question.id)
                    .put("source","agent").put("state","ANSWER").put("title",label).put("result","Ответ")))
            assertNull(restored.answer(receipt(text)))
            assertNull(restored.answer(receipt(expected.replace("Май","Июнь"))))
            assertEquals("Ответ",restored.answer(receipt(expected)))
            val ticket=HomeVoiceReceipt.visible(feed,true,0,null,restored.copy(completed=true),"Ответ","")
            assertEquals(expected,requireNotNull(ticket).title)
        }
    }

    @Test fun voiceTicketRequiresTheExactVisibleCompleteAnswer() {
        val q=HomeQuestion("e".repeat(32),"Где файл?",completed=true)
        val result="Готовый ответ"
        val row=GoalRow("agent:"+q.id,q.text,"ANSWER",result,"agent","v2")
        val viewer=HomeFeed("ready","mine","demo",rows=listOf(row),agentAvailable=true)
        val pos=GoalPosition(viewer.scope,row.id)
        fun ticket(feed:HomeFeed=viewer,prompt:HomeQuestion=q,locale:Boolean=true)=
            HomeVoiceReceipt.visible(feed,locale,0,null,prompt,result,"v2")
        val current=requireNotNull(ticket())
        assertNull(ticket(viewer.copy(status="guest")))
        assertNull(ticket(viewer.copy(removed=setOf(row.id))))
        assertNull(ticket(prompt=q.copy(completed=false,partial="Половина")))
        assertNull(ticket(prompt=q.copy(completed=false,unavailable=true)))
        assertNull(ticket(prompt=q.copy(completed=false)))
        assertNotEquals(current,ticket(viewer.copy(scope="them")))
        assertNotEquals(current,ticket(viewer.copy(user="other")))
        assertNotEquals(current,ticket(locale=false))
        val detail=HomeVoiceReceipt.visible(viewer,true,1,pos,null,null,"")
        assertEquals(current.copy(detail=true),detail)
        assertNull(HomeVoiceReceipt.visible(viewer,true,1,pos.copy(scope="them"),null,null,""))
        assertNull(HomeVoiceReceipt.visible(viewer.copy(rows=listOf(row.copy(state="PARTIAL"))),true,1,pos,null,null,""))
        fun receipt(body:String=result,version:String="v2")=org.json.JSONObject().put("state","verified")
            .put("rows",org.json.JSONArray().put(org.json.JSONObject().put("id",row.id).put("source","agent")
                .put("title",q.text).put("version",version).put("state","ANSWER").put("result",body)))
        assertEquals(result,current.verified(receipt()))
        assertNull(current.verified(receipt(version="v3")))
        assertNull(current.verified(receipt(body="Другое содержимое")))
        assertNull(current.verified(receipt().put("state","changed")))
    }

    @Test fun oldSpeakerCallbacksCannotResumeAfterStopOrSwitch() {
        val q=HomeQuestion("e".repeat(32),"Где файл?",completed=true)
        val text="Ответ с длинной строкой и эмодзи 🎉"
        val ticket=requireNotNull(HomeVoiceReceipt.visible(HomeFeed("ready","mine","demo"),true,0,null,q,text,"r1"))
        var visible:HomeVoiceReceipt?=ticket
        val spoken=mutableListOf<Pair<String,String>>()
        var closed=0
        val signals=mutableListOf<SpeechEvents>()
        val player=ReceiptPlayback<HomeVoiceReceipt>({it==visible}) {
            object:SpeechOutput {
                override fun initialize(locale:HomeLocale,listener:SpeechEvents) {signals+=listener}
                override fun speak(text:String,id:String):Boolean {spoken+=text to id;return true}
                override fun close(){closed++}
            }
        }
        player.verified(requireNotNull(player.request(ticket)),q.text)
        assertEquals(PlaybackPhase.READ_UNAVAILABLE,player.state.value.phase)
        assertTrue(signals.isEmpty())
        fun begin():SpeechEvents {
            player.verified(requireNotNull(player.request(ticket)),text)
            return signals.last()
        }
        val first=begin()
        first.ready(10)
        val initial=spoken.single().second
        first.start(initial)
        assertEquals(PlaybackPhase.SPEAKING,player.state.value.phase)
        player.stop(hide=true)
        first.done(initial)
        assertEquals(1,spoken.size)
        assertEquals(1,closed)
        val second=begin()
        second.ready(10)
        first.done(initial)
        assertEquals(2,spoken.size)
        visible=ticket.copy(scope="other")
        second.done(spoken.last().second)
        assertEquals(2,spoken.size)
        assertEquals(2,closed)
        assertEquals(PlaybackPhase.IDLE,player.state.value.phase)
        visible=ticket
        begin().unavailable()
        assertEquals(PlaybackPhase.UNAVAILABLE,player.state.value.phase)
        val fourth=begin()
        fourth.ready(40)
        fourth.error(null)
        assertEquals(PlaybackPhase.FAILED,player.state.value.phase)
        val final=begin()
        spoken.clear()
        final.ready(10)
        repeat(20) { if(player.state.value.active) final.done(spoken.last().second) }
        assertEquals(text,spoken.joinToString(""){it.first})
        assertEquals(PlaybackPhase.FINISHED,player.state.value.phase)
    }

    @Test fun phoneTabletAndLargeText() {
        val controller=Robolectric.buildActivity(ComponentActivity::class.java).setup()
        try {
            val activity=controller.get()
            var feed by mutableStateOf(HomeFeed("guest"))
            var scale by mutableFloatStateOf(1f)
            var draft by mutableStateOf("")
            var section by mutableIntStateOf(0)
            var route=""
            var sends=0
            var dictations=0
            var voiceAsks=0
            var attachment by mutableStateOf<AttachmentPreview?>(null)
            var phase by mutableStateOf(PlaybackPhase.IDLE)
            var latest by mutableStateOf<HomeQuestion?>(null)
            var reply by mutableStateOf<String?>(null)
            val agentCalls=mutableListOf<Boolean>()
            var pages=0
            var reads=0
            var selected by mutableStateOf<GoalPosition?>(null)
            var ru by mutableStateOf(true)
            activity.setContent {
                CompositionLocalProvider(LocalDensity provides Density(1f,scale)) {
                    LuchTheme {
                        HomeScreen(ru,feed,draft,{draft=it},false,false,section,{section=it},null,
                            {route=it},{},{reads++},{sends++},null,{},"",{pages++},false,{},selected,dictate={dictations++},
                            question=latest,answer=reply,agent={agentCalls.add(it)},
                            voice=HomeVoiceControls(askAloud={voiceAsks++},phase=phase,
                                play={phase=PlaybackPhase.SPEAKING},stop={phase=PlaybackPhase.IDLE}),
                            fileChoice=FileControls(attachment,remove={attachment=null})) {selected=it}
                    }
                }
            }
            feed=HomeFeed("ready","mine","demo",canSend=false,telegram=true,gate="disabled")
            val phone=activity.frame(390,844,"core-390")
            val primary=phone.tag("primary")
            assertFalse(primary.config.contains(SemanticsProperties.Disabled))
            assertTrue(primary.config[SemanticsActions.OnClick].action!!.invoke())
            assertEquals(0,reads)
            assertEquals(1,voiceAsks)
            assertEquals(0,dictations)
            assertTrue(phone.tag("goal").config[SemanticsActions.SetText].action!!.invoke(AnnotatedString("Собрать список")))
            assertEquals("Собрать список",draft)
            val wide=activity.frame(900,920,"core-900")
            assertTrue(wide.tag("askAgent").boundsInRoot.height>=48f)
            scale=2f
            val small=activity.frame(320,740,"core-320-200")
            assertTrue(small.tag("askAgent").boundsInRoot.width>=240f)
            assertTrue(small.tag("askAgent").boundsInRoot.height>=48f)
            assertTrue(small.tag("askAgent").boundsInRoot.top>=small.tag("dictate").boundsInRoot.bottom)
            assertTrue(small.tag("more").boundsInRoot.width>=48f)
            assertEquals(0,sends)
            assertEquals("",route)

            // A disabled task gate must not prevent dictating into the editable local draft.
            assertTrue(small.tag("dictate").config[SemanticsActions.OnClick].action!!.invoke())
            assertEquals(1,dictations)
            assertEquals("Собрать список",draft)
            // Empty editor uses native dictation. It never navigates or submits a task.
            val task=GoalRow("42763bc7-38dc-4c62-974f-bb46708335e7","Проверить запись в поход","VERIFIED",
                "Форма открывается в исправленной копии.","telegram","2")
            draft=""
            scale=1f
            feed=feed.copy(canSend=true,gate="ready",rows=listOf(task))
            val ready=activity.frame(390,844,"agent-390")
            fun List<SemanticsNode>.tap(name:String)=assertTrue(tag(name).config[SemanticsActions.OnClick].action!!.invoke())
            fun List<SemanticsNode>.hasText(text:String)=any {node ->
                node.config.getOrNull(SemanticsProperties.Text)?.any { it.text.contains(text) }==true
            }
            assertTrue(phone.hasText("Отправка задач для этого аккаунта отключена"))
            assertTrue(phone.hasText("Вопрос вслух"))
            assertTrue(small.hasText("Спросить ЛУЧ"))
            assertFalse(small.hasText("Проверить снова"))
            assertTrue(ready.hasText("Что взять на себя?"))
            assertTrue(ready.hasText("Вопрос вслух"))
            ready.tap("primary")
            assertEquals(2,voiceAsks)
            assertTrue(agentCalls.isEmpty())
            ready.tap("dictate")
            assertEquals(2,dictations)
            assertEquals("",route)
            assertEquals(0,sends)
            attachment=AttachmentPreview("Май.xlsx",2341)
            val fileReady=activity.frame(390,844)
            assertTrue(fileReady.hasText("Отправить файл"))
            assertTrue(fileReady.hasText("Май.xlsx"))
            assertTrue(fileReady.tag("removeFile").boundsInRoot.height>=48f)
            fileReady.tap("removeFile")
            assertNull(attachment)
            assertTrue(agentCalls.isEmpty())
            assertEquals(0,sends)
            draft="Текст"
            activity.frame(390,844).tap("dictate")
            assertEquals(3,dictations)
            val withText=activity.frame(390,844)
            assertTrue(withText.hasText("Спросить ЛУЧ"))
            assertFalse(withText.hasText("Задача"))
            assertFalse(withText.hasText("Отправить как задачу"))
            assertTrue(withText.tag("askAgent").boundsInRoot.height>=48f)
            latest=HomeQuestion("a".repeat(32),draft)
            val reserved=activity.frame(390,844)
            assertFalse(reserved.hasText("Спросить ЛУЧ"))
            assertEquals(1,reserved.count { it.config.getOrNull(SemanticsProperties.TestTag)=="checkAgent" })
            reserved.tap("checkAgent")
            assertEquals(listOf(false),agentCalls)
            reply="Проверенный ответ"
            assertTrue(activity.frame(390,844).hasText("Проверенный ответ"))
            latest=latest?.copy(completed=true)
            activity.frame(390,844).tap("readReply")
            val spoken=activity.frame(390,844)
            assertTrue(spoken.hasText("Остановить"))
            spoken.tap("stopReply")
            assertEquals(PlaybackPhase.IDLE,phase)
            assertEquals(listOf(false),agentCalls)
            phase=PlaybackPhase.UNAVAILABLE
            assertTrue(activity.frame(390,844).hasText("Нет доступного голоса"))
            phase=PlaybackPhase.IDLE
            reply=null
            val restored=activity.frame(390,844)
            assertTrue(restored.hasText("Показать ответ"))
            assertTrue(restored.none { it.config.getOrNull(SemanticsProperties.TestTag)=="checkAgent" })
            latest=latest?.copy(completed=false,unavailable=true)
            val finished=activity.frame(390,844)
            assertTrue(finished.hasText("Вопрос сохранён"))
            assertTrue(finished.hasText("Спросить ЛУЧ"))
            assertFalse(finished.hasText("Проверить ответ"))
            assertFalse(finished.hasText("Кредиты закончились"))
            assertEquals(listOf(false),agentCalls)
            latest=HomeQuestion("c".repeat(32),draft,partial="Какой файл изменить?")
            val partial=activity.frame(390,844)
            assertTrue(partial.hasText("Частичный ответ"))
            assertTrue(partial.hasText("Какой файл изменить?"))
            assertTrue(partial.none { it.config.getOrNull(SemanticsProperties.TestTag)=="readReply" })
            assertFalse(partial.hasText("Проверить ответ"))
            assertFalse(partial.hasText("не смог ответить"))
            assertEquals("Текст",draft)
            assertTrue(partial.tag("goal").config[SemanticsActions.SetText].action!!.invoke(AnnotatedString("Файл отчёта")))
            val followUp=activity.frame(390,844)
            assertTrue(followUp.hasText("Спросить ЛУЧ"))
            assertFalse(followUp.tag("askAgent").config.contains(SemanticsProperties.Disabled))
            assertTrue(followUp.hasText("Какой файл изменить?"))
            assertEquals("Файл отчёта",draft)
            assertEquals(listOf(false),agentCalls)
            assertEquals(0,sends)
            latest=null
            draft="Текст"
            assertEquals("Текст",draft)
            assertEquals("",route)
            draft=""
            val prior=feed
            feed=HomeFeed("history")
            val missing=activity.frame(390,844)
            assertTrue(missing.hasText("История временно недоступна"))
            assertFalse(missing.hasText("Войти"))
            feed=prior
            route=""
            ru=false
            val landscape=activity.frame(844,390,"agent-844-en")
            assertTrue(landscape.hasText("Ask aloud"))
            assertTrue(landscape.tag("primary").boundsInRoot.bottom<=390)
            ru=true
            val tablet=activity.frame(900,920,"agent-900")
            assertTrue(tablet.hasText("Мои дела"))
            assertTrue(tablet.hasText(task.title))
            scale=2f
            val accessible=activity.frame(320,740,"agent-320-200")
            assertTrue(accessible.tag("primary").boundsInRoot.height>=48f)
            scale=1f
            activity.frame(390,844).tap("resume")
            assertEquals(1,section)
            assertEquals(GoalPosition("mine",task.id),selected)
            val detail=activity.frame(390,844,"agent-result-390")
            assertTrue(detail.hasText(task.result))
            detail.tap("checkStatus")
            assertEquals(1,reads)
            assertEquals("",route)
            detail.tap("openOriginal")
            assertEquals("/home/?lang=ru#task="+task.id,route)
            feed=feed.copy(rows=emptyList(),removed=setOf(task.id))
            assertFalse(activity.frame(390,844).hasText(task.result))
            assertEquals(0,sends)

            // Exercise the same mounted UI through sign-out and a different account.
            route=""
            section=0
            selected=null
            feed=HomeFeed("guest")
            val guest=activity.frame(390,844,"guest-390")
            assertTrue(guest.tag("primary").boundsInRoot.height>=48f)
            val share="Маршрут\nhttps://maps.app.goo.gl/example"
            assertTrue(guest.tag("goal").config[SemanticsActions.SetText].action!!.invoke(AnnotatedString(share)))
            assertEquals(share,draft)
            val draftFrame=activity.frame(900,1000,"draft-900")
            assertEquals(share,draftFrame.tag("goal").config[SemanticsProperties.EditableText].text)
            scale=2f
            val large=activity.frame(320,720,"draft-320-200")
            assertTrue(large.tag("goal").boundsInRoot.width>0)
            assertEquals(0,sends)
            scale=1f
            val go=activity.frame(390,844).tag("primary")
            assertTrue(go.config[SemanticsActions.OnClick].action!!.invoke())
            assertEquals("/home/?lang=ru",route)
            // Guest mode is an explicit, separate path. The default opens the shared account.
            val asGuest=activity.frame(390,844).tag("guestEntry")
            assertTrue(asGuest.config[SemanticsActions.OnClick].action!!.invoke())
            assertEquals("/ru/",route)
            assertEquals(0,sends)
            feed=HomeFeed("ready","fixture","demo",listOf(
                GoalRow("42763bc7-38dc-4c62-974f-bb46708335e7","Составить список для поездки","VERIFIED","Паспорт, билеты, зарядка","telegram")
            ),true,true)
            section=1
            val history=activity.frame(390,844,"history-390-synthetic")
            assertTrue(history.any{n->n.config.getOrNull(SemanticsProperties.Text)?.any{it.text.contains("Паспорт")}==true})
            feed=feed.copy(cursor="opaque")
            val earlier=activity.frame(390,844).tag("older")
            assertTrue(earlier.config[SemanticsActions.OnClick].action!!.invoke())
            assertEquals(1,pages)
            assertEquals(0,sends)
            val question=GoalRow("agent:"+"e".repeat(32),"Как выбрать рейс?","ANSWER","Проверьте багаж","agent")
            feed=feed.copy(rows=feed.rows+question,cursor="")
            route=""
            activity.frame(390,844).tap("filter-CONVERSATIONS")
            val chats=activity.frame(390,844,"agent-history-390")
            assertFalse(chats.hasText("Паспорт"))
            assertTrue(chats.hasText("Проверьте багаж"))
            assertTrue(chats.tag("historySearch").config[SemanticsActions.SetText].action!!.invoke(AnnotatedString("БАГАЖ")))
            activity.frame(390,844).tap("goalPreview")
            val answerDetail=activity.frame(390,844,"agent-answer-detail-390")
            assertTrue(answerDetail.hasText("Проверьте багаж"))
            assertTrue(answerDetail.tag("detailResult").boundsInRoot.width>0)
            scale=2f
            val readable=activity.frame(320,740,"agent-answer-detail-320-200")
            assertTrue(readable.tag("readReply").boundsInRoot.height>=48f)
            assertTrue(readable.hasText("Проверьте багаж"))
            assertTrue(readable.tag("detailResult").boundsInRoot.width>0)
            assertTrue(readable.tag("copyResult").boundsInRoot.height>=48f)
            assertTrue(readable.tag("shareResult").boundsInRoot.height>=48f)
            scale=1f
            activity.frame(390,844).tap("openOriginal")
            assertEquals(0,section)
            assertEquals(share+"\n"+question.title,draft)
            assertEquals("",route)
            assertEquals(0,sends)
            assertEquals(listOf(false),agentCalls)
            section=1
            feed=HomeFeed("offline")
            val offline=activity.frame(390,844,"offline-390")
            assertFalse(offline.any{n->n.config.getOrNull(SemanticsProperties.Text)?.any{it.text.contains("Паспорт")}==true})
        } finally {controller.pause().stop().destroy()}
    }
}
