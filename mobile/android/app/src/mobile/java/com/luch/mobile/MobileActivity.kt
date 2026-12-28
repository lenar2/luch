package com.luch.mobile

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.util.AtomicFile
import android.util.Base64
import java.io.File
import java.security.MessageDigest
import android.webkit.*
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.*
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.*
import org.json.JSONObject
import org.json.JSONArray
import java.util.UUID

internal fun mergeSharedDraft(before:String,text:String):String =
    if(before==text || before.endsWith("\n$text")) before
    else listOf(before,text).filter { it.isNotBlank() }.joinToString("\n")
// Only material explicitly present in Share. Never resolve a short link, content URI or GPS.
internal fun sharedContent(i:Intent):String? {
    if(i.action!=Intent.ACTION_SEND || i.type !in listOf("text/plain","text/uri-list")) return null
    val pieces=linkedSetOf<String>()
    fun add(value:CharSequence?) {
        val s=value?.toString()?.trim().orEmpty()
        if(s.isNotBlank() && pieces.none { it==s || s in it.split(Regex("\\s+")) }) pieces.add(s)
    }
    add(i.getCharSequenceExtra(Intent.EXTRA_TEXT))
    i.clipData?.let { clip ->
        for(n in 0 until clip.itemCount) {
            val item=clip.getItemAt(n)
            add(item.text)
            item.uri?.let { u ->
                if((u.scheme in listOf("https","http") && !u.host.isNullOrBlank() && u.userInfo==null) ||
                    (u.scheme=="geo" && u.isOpaque)) add(u.toString())
            }
        }
    }
    if(pieces.isEmpty())return null
    val subject=i.getStringExtra(Intent.EXTRA_SUBJECT)?.trim().orEmpty()
    val body=pieces.joinToString("\n")
    return if(subject.isBlank() || body.contains(subject)) body else "$subject\n$body"
}

internal const val SITE = "https://luchone.com"
private const val READ = "$SITE/home/api/state"
internal const val LIVE = "/home/telegram/oauth/agent/app/"
internal fun homeOrigin(url: Uri) = url.scheme == "https" && url.host == "luchone.com" &&
    url.userInfo == null && url.port in listOf(-1,443)

internal data class GoalRow(val id:String, val title:String, val state:String, val result:String, val source:String,
    val version:String = "", val updated:String = "", val earlier:Boolean = false)
// Only an in-memory position, never a second task or a cached result.
// A selection on another account cannot resolve, even when IDs happen to match.
internal data class GoalPosition(val scope:String, val id:String) {
    fun row(feed:HomeFeed):GoalRow? = if(scope.isNotBlank() && feed.status=="ready" && feed.scope==scope)
        feed.rows.singleOrNull { it.id==id && it.id !in feed.removed } else null

    fun addToRefresh(op:JSONObject) {
        if(op.optString("kind")!="refresh" || scope.isBlank() ||
            !runCatching { UUID.fromString(id).toString().equals(id,true) }.getOrDefault(false)) return
        op.put("focus",id).put("scope",scope)
    }
}

// Export only the result and revision the person actually selected. A background
// transition invalidates the entire request via epoch, including the OS handoff.
internal data class ResultExport(val selected:GoalPosition, val row:GoalRow, val action:AnswerExportAction) {
    fun verified(current:GoalPosition?, feed:HomeFeed):String? {
        if(selected!=current || row.result.isBlank() || selected.row(feed)!=row) return null
        return row.result
    }
}

internal data class HomeFeed(val status:String = "loading", val scope:String = "", val user:String = "",
    val rows: List<GoalRow> = emptyList(), val canSend:Boolean = false, val telegram:Boolean = false,
    val cursor:String = "", val chatsAvailable:Boolean = true, val filesAvailable:Boolean = true,
    val visited:Set<String> = emptySet(), val removed:Set<String> = emptySet(),
    val gate:String = "", val resume:String = "", val agentAvailable:Boolean? = null) {
    // The cursor lives only as long as this account's in-memory snapshot.
    fun append(page:HomeFeed):HomeFeed {
        if(page.status!="ready")return page
        if(status!="ready" || cursor.isEmpty() || scope.isEmpty() || scope!=page.scope || user!=page.user)
            return HomeFeed("changed")
        if(page.cursor==cursor || page.cursor in visited) return HomeFeed("conflict")
        val deleted=removed+page.removed
        val merged=rows.filterNot { it.id in deleted }.associateByTo(linkedMapOf()) { it.id }
        for(row in page.rows) {
            if(row.id in deleted) return HomeFeed("conflict")
            val current=merged[row.id]
            if(current!=null && current!=row)return HomeFeed("conflict")
            merged[row.id]=row
        }
        return copy(rows=merged.values.toList(),cursor=page.cursor,visited=visited+cursor,removed=deleted,
            canSend=page.canSend,telegram=page.telegram,gate=page.gate)
    }
    companion object {
        fun read(data:JSONObject): HomeFeed {
            val state = data.getString("status")
            if (state == "retry") return HomeFeed(state,data.getString("scope"),data.getString("user"),canSend=data.getBoolean("canSend"),gate=data.optString("gate"))
            if (state != "ready") return HomeFeed(state)
            val a = data.getJSONArray("items")
            return HomeFeed(state,data.getString("scope"),data.getString("user"),List(a.length()) { i ->
                val t = a.getJSONObject(i)
                GoalRow(t.getString("id"),t.getString("title"),t.getString("state"),t.getString("result"),t.getString("source"),
                    t.optString("version"),t.optString("updated"),t.optBoolean("earlier"))
            },data.getBoolean("canSend"),data.getBoolean("telegram"),data.optString("cursor"),
                data.optJSONObject("channels")?.optBoolean("chats") == true,
                data.optJSONObject("channels")?.optBoolean("files") == true,
                removed=data.optJSONArray("removed")?.let { deleted ->
                    List(deleted.length()) { deleted.getString(it) }.toSet()
                }.orEmpty(),gate=data.optString("gate"),resume=data.optString("resume"),
                agentAvailable=data.optJSONObject("channels")?.takeIf { it.has("agent") }?.optBoolean("agent"))
        }
    }
}

// Android may stop the host while the system recognizer is in front. Keep the
// recognition in memory only, then bind it to a fresh Home read and unchanged draft.
internal class HomeDictation(feed:HomeFeed, private val before:String, locale:HomeLocale, epoch:Long, val readAloud:Boolean=false) {
    private val user=feed.user
    private val gate=DictationGate()
    val ticket=requireNotNull(gate.begin(DictationAnchor(epoch,feed.scope,null,0L,null,locale)))
    private var result:DictationResult?=null
    val returned get()=result!=null
    fun receive(value:DictationResult):Boolean {
        if(value.id!=ticket.id || value.phase!=DictationPhase.EDITABLE || returned) return false
        result=value
        return true
    }
    fun consume(feed:HomeFeed,draft:String):String? {
        val value=result ?: return null
        result=null
        val current=ticket.anchor.takeIf { feed.status=="ready" && feed.scope.isNotBlank() &&
            feed.scope==it.scope && user.isNotBlank() && feed.user==user && before==draft }
        val text=gate.accept(value,current,draft) ?: return null
        return if(draft.isEmpty()) text else draft+"\n"+text
    }
}

// Only the latest question is kept, inside the existing per-scope draft file.
// Its request ID never enters the task submission or task retry paths.
internal data class HomeQuestion(val id:String,val text:String,val completed:Boolean=false,
                                 val unavailable:Boolean=false,val partial:String?=null,val filename:String?=null) {
    val expected:String get()=filename?.let { name ->
        text.trim().let { if(it.isEmpty()) "[$name]" else "$it\n[$name]" }
    } ?: text
    val closed get()=completed || unavailable || partial!=null
    fun encode(user:String)=JSONObject().put("id",id).put("text",text).put("completed",completed).put("unavailable",unavailable)
        .put("partial",partial).put("filename",filename)
        .put("userKey",sha256(user.toByteArray()))
    private fun verifiedRow(data:JSONObject?):JSONObject? {
        if(data==null || data.optString("state")!="verified")return null
        val rows=data.optJSONArray("rows") ?: return null
        if(rows.length()!=1)return null
        val row=rows.optJSONObject(0) ?: return null
        if(row.optString("id")!="agent:$id" || row.optString("source")!="agent" ||
            row.optString("title").trim()!=expected.trim())return null
        return row
    }
    // A missing row on a partial page never means deletion. Keep pending IDs
    // reserved even if an old view claims they were removed.
    fun deletedIn(feed:HomeFeed):Boolean = closed && feed.status=="ready" && feed.agentAvailable==true &&
        "agent:$id" in feed.removed
    fun deletedInReceipt(data:JSONObject?):Boolean {
        if(!closed || data?.optString("state")!="verified" || data.optJSONArray("rows")?.length()!=0)return false
        val removed=data.optJSONArray("removed") ?: return false
        return removed.length()==1 && removed.optString(0)=="agent:$id"
    }
    // Only a confirmed ask that may have reached the server can fall back
    // to a single read. Neither a read nor a preflight error can recurse.
    fun recoverOnce(kind:String,data:JSONObject?):Boolean = !closed && kind=="ask" &&
        (data==null || (data.optString("state")=="unknown" && !data.optBoolean("notSent")))
    fun noAnswer(data:JSONObject?):Boolean = verifiedRow(data)?.optString("state")=="UNAVAILABLE"
    fun answer(data:JSONObject?)=content(data,"ANSWER")
    fun partialAnswer(data:JSONObject?)=content(data,"PARTIAL")
    private fun content(data:JSONObject?,state:String):String? {
        val row=verifiedRow(data) ?: return null
        if(row.optString("state")!=state)return null
        return (row.opt("result") as? String)?.takeIf { it.isNotBlank() }
    }
    companion object {
        fun matchesJournal(saved:JSONObject,user:String):Boolean {
            val identity=sha256(user.toByteArray())
            if(saved.has("userKey") && (user.isBlank() || saved.optString("userKey")!=identity))return false
            // Legacy signed-in records kept the owner inside the question.
            return !saved.has("question") || decode(saved.optJSONObject("question"),user)!=null
        }
        fun decode(item:JSONObject?,user:String):HomeQuestion? {
            if(item==null || user.isBlank() || item.optString("userKey")!=sha256(user.toByteArray()))return null
            val id=item.optString("id")
            val text=item.optString("text")
            val name=item.opt("filename") as? String
            if(!REQUEST_ID.matches(id) || (text.isBlank() && name==null) || (name!=null && !allowedFilename(name)))return null
            val partial=(item.opt("partial") as? String)?.takeIf { it.isNotBlank() }
            return HomeQuestion(id,text,item.optBoolean("completed"),item.optBoolean("unavailable"),partial,name)
        }
    }
}

// Exact Agent receipt for a visible card. No synthetic CORE carrier, task or receipt.
// Neither playback eligibility nor auto-read is persisted across Activity starts.
internal data class HomeVoiceReceipt(
    val scope:String, val user:String, val id:String, val title:String, val version:String,
    val detail:Boolean, override val locale:HomeLocale, override val replyHash:String
):SpeechReceipt {
    fun verified(data:JSONObject?):String? {
        if(data?.optString("state")!="verified")return null
        val rows=data.optJSONArray("rows") ?: return null
        if(rows.length()!=1)return null
        val row=rows.optJSONObject(0) ?: return null
        if(row.optString("source")!="agent" || row.optString("id")!="agent:$id" ||
           row.optString("title").trim()!=title.trim() || row.optString("version")!=version ||
           row.optString("state")!="ANSWER")return null
        return (row.opt("result") as? String)?.takeIf { it.isNotBlank() && sha256(it.encodeToByteArray())==replyHash }
    }
    companion object {
        fun visible(feed:HomeFeed, ru:Boolean, section:Int, position:GoalPosition?,
                    prompt:HomeQuestion?, answer:String?, revision:String):HomeVoiceReceipt? {
            if(feed.status!="ready" || feed.user.isBlank() || feed.scope.isBlank())return null
            val row=when(section) {
                0 -> {
                    if(prompt==null || !prompt.completed || prompt.unavailable || prompt.partial!=null || answer.isNullOrBlank())return null
                    GoalRow("agent:"+prompt.id,prompt.expected,"ANSWER",answer,"agent",revision)
                }
                1 -> position?.row(feed) ?: return null
                else -> return null
            }
            if(row.source!="agent" || row.id in feed.removed || !row.id.startsWith("agent:") ||
                row.state!="ANSWER" || row.result.isBlank() || row.title.isBlank())return null
            return HomeVoiceReceipt(feed.scope,feed.user,row.id.removePrefix("agent:"),row.title,
                row.version,section==1,if(ru)HomeLocale.RU else HomeLocale.EN,sha256(row.result.encodeToByteArray()))
        }
    }
}

@SuppressLint("SetJavaScriptEnabled")
class MobileActivity : ComponentActivity() {
    private var russian by mutableStateOf(false)
    private fun setLanguage(ru:Boolean) {
        stopVoice()
        readAloud=false
        russian=ru
        getPreferences(MODE_PRIVATE).edit().putBoolean("russian",ru).apply()
    }
    private lateinit var worker: WebView
    private var browser by mutableStateOf<WebView?>(null)
    private var feed by mutableStateOf(HomeFeed())
    private var draft by mutableStateOf("")
    private var incoming by mutableStateOf<String?>(null)
    private var unresolved by mutableStateOf<String?>(null)
    private var question by mutableStateOf<HomeQuestion?>(null)
    private var answer by mutableStateOf<String?>(null)
    private var revision by mutableStateOf("")
    private var readAloud by mutableStateOf(false)
    private var autoReadId:String?=null
    private var pendingPlayback:Long?=null
    private var resumed=false
    private val player=ReceiptPlayback<HomeVoiceReceipt>({it==currentReceipt()}) { AndroidSpeechOutput(this) }
    private fun currentReceipt():HomeVoiceReceipt? {
        if(!foreground || !resumed || worker.url!=READ || browser!=null || incoming!=null || unresolved!=null ||
           owner!=feed.scope || verifiedUser!=feed.user || speech!=null)return null
        return HomeVoiceReceipt.visible(feed,russian,section,position,question,answer,revision)
    }
    private fun stopVoice() {
        autoReadId=null
        player.stop(hide=true)
        // Abort only a passive read started for the speaker. Never touch an in-flight ask.
        if(pendingPlayback!=null) {
            pendingPlayback=null
            epoch++
            working=false
        }
    }
    private fun playVerified(run:Long,text:String) {
        player.verified(run,text)
        lifecycleScope.launch { delay(10_000);player.timeout(run) }
    }
    private fun readDisplayed(expected:HomeVoiceReceipt?) {
        if(player.state.value.active) {stopVoice();return}
        if(working || worker.url!=READ)return
        val ticket=currentReceipt()?.takeIf { it==expected } ?: return
        val run=player.request(ticket) ?: return
        pendingPlayback=run
        query("speak",speaking=ticket,playRun=run)
    }
    private fun forgetQuestion() {
        stopVoice()
        readAloud=false
        revision=""
        question=null
        answer=null
        if(notice.startsWith("agent"))notice=""
    }
    private var working by mutableStateOf(false)
    private var section by mutableStateOf(0)
    private var waitingSection by mutableStateOf(false)
    private var position by mutableStateOf<GoalPosition?>(null)
    private var notice by mutableStateOf("")
    private var owner = ""
    private var verifiedUser = ""
    // Only private, non-backup storage. No cookies or account names on disk.
    private fun record(scope:String=owner):AtomicFile {
        val key=MessageDigest.getInstance("SHA-256").digest(scope.ifBlank { "local-guest" }.toByteArray()).joinToString("") { "%02x".format(it) }
        return AtomicFile(File(noBackupFilesDir,"goal-$key"))
    }
    private fun persist():Boolean {
        if(owner.isBlank() && (unresolved!=null || question!=null)) return false
        val file=record()
        if(draft.isEmpty() && unresolved==null && question==null) { file.delete();return true }
        return runCatching {
            val stream=file.startWrite()
            try {
                val saved=JSONObject().put("draft",draft).put("pending",unresolved)
                if(owner.isNotBlank())saved.put("userKey",sha256(verifiedUser.toByteArray()))
                question?.let { saved.put("question",it.encode(verifiedUser)) }
                stream.write(saved.toString().toByteArray())
                file.finishWrite(stream)
            } catch (e:Exception) { file.failWrite(stream);throw e }
        }.isSuccess
    }
    private fun restore():Boolean {
        val saved=runCatching { JSONObject(String(record().readFully())) }.getOrNull() ?: return false
        if(!HomeQuestion.matchesJournal(saved,verifiedUser))return false
        val id=saved.optString("pending").takeIf { it.isNotBlank() }
        val text=saved.getString("draft")
        if(id!=null && owner.isEmpty())return false
        if(id!=null || draft.isBlank()) draft=text
        unresolved=id
        question=HomeQuestion.decode(saved.optJSONObject("question"),verifiedUser)
        return id!=null
    }
    private var localAvailable by mutableStateOf(false)
    // Only the device draft is available before authentication. Signed-in drafts
    // must wait for the fresh scope returned by Home.
    private fun restoreLocal() {
        if(owner.isEmpty() && draft.isEmpty() && unresolved==null) restore()
    }
    private fun importLocal() {
        if(working || owner.isBlank() || owner!=feed.scope || feed.status!="ready" || unresolved!=null) return
        val local=record("")
        val text=runCatching { JSONObject(String(local.readFully())).getString("draft") }.getOrNull() ?: return
        val before=draft
        discardSpeech()
        stopVoice();readAloud=false
        draft=mergeSharedDraft(before,text)
        if(!persist()) { draft=before;notice="storage";return }
        local.delete();localAvailable=false;notice=""
    }
    private var epoch = 0L
    private var foreground = false
    private val agentSource by lazy { assets.open("HomeAgent.js").bufferedReader().use { it.readText() } }
    private val source by lazy { assets.open("HomeContinuity.js").bufferedReader().use { it.readText() } }
    private var mic:PermissionRequest? = null
    private var file:ValueCallback<Array<Uri>>? = null
    private val pick = registerForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { files ->
        val callback = file
        file = null
        callback?.onReceiveValue(files.filter { it.scheme=="content" && it.authority != "$packageName.exports" }
            .takeIf { it.isNotEmpty() && trustedPage() }?.toTypedArray())
    }
    private val allow = registerForActivityResult(ActivityResultContracts.RequestPermission()) { allowed ->
        val request = mic
        mic = null
        request?.let { if (allowed && isLive(it)) it.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE)) else it.deny() }
    }

    private var selection by mutableStateOf<FileAttempt?>(null)
    private var attachment by mutableStateOf<QuestionAttachment?>(null)
    private var staging:String?=null
    private fun dropFile() {
        selection=null
        attachment?.bytes?.clear()
        attachment=null
    }
    private val openDocument=registerForActivityResult(ActivityResultContracts.OpenDocument()) { selectedFile(it,false) }
    private val openPhoto=registerForActivityResult(ActivityResultContracts.PickVisualMedia()) { selectedFile(it,true) }
    private fun chooseFile(photo:Boolean) {
        if(!foreground || !resumed || browser!=null || incoming!=null || working || unresolved!=null ||
           question?.closed==false || attachment!=null || selection!=null || speech!=null || section!=0)return
        val attempt=FileAttempt(FileOwner(owner,verifiedUser),photo)
        if(!attempt.owner.matches(feed))return
        stopVoice()
        selection=attempt
        notice=""
        try {
            if(photo)openPhoto.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
            else openDocument.launch(arrayOf("*/*"))
        } catch (_:Exception) {selection=null;notice="fileFailed"}
    }
    private fun selectedFile(uri:Uri?,photo:Boolean) {
        val attempt=selection?.takeIf { it.photo==photo } ?: return
        if(uri==null) {selection=null;return}
        if(uri.scheme!="content" || uri.authority=="$packageName.exports") {
            selection=null;notice="fileFailed";return
        }
        // Result delivery can precede onStart. The file stays hidden until
        // a fresh Home feed confirms both the original account and scope.
        lifecycleScope.launch {
            val value=try {
                withContext(Dispatchers.IO) { readQuestionFile(contentResolver,uri,attempt) }
            } catch (e:CancellationException) {throw e}
              catch (_:AttachmentLimit) {if(selection===attempt)notice="fileSize";null}
              catch (_:OutOfMemoryError) {if(selection===attempt)notice="fileMemory";null}
              catch (_:Exception) {if(selection===attempt)notice="fileFailed";null}
            if(selection!==attempt || (feed.status=="ready" && !attempt.owner.matches(feed))) {
                value?.bytes?.clear()
                return@launch
            }
            selection=null
            attachment=value
        }
    }

    private var speech:HomeDictation?=null
    private fun discardSpeech() {
        speech?.let { DictationAdmission.release(it.ticket.id) }
        speech=null
        if(notice=="voiceWaiting")notice=""
    }
    private val dictateLauncher=registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { reply ->
        val attempt=speech ?: return@registerForActivityResult
        val value=if(reply.resultCode==android.app.Activity.RESULT_OK) parseDictationReturn(reply.data) else null
        if(attempt.returned || (value!=null && value.id!=attempt.ticket.id)) return@registerForActivityResult
        DictationAdmission.release(attempt.ticket.id)
        if(value==null || !attempt.receive(value)) {
            discardSpeech()
            notice=when(value?.phase) {
                null,DictationPhase.CANCELLED -> ""
                DictationPhase.NO_MATCH -> "voiceEmpty"
                DictationPhase.DENIED,DictationPhase.UNAVAILABLE -> "voiceUnavailable"
                else -> "voiceFailed"
            }
        } else notice="voiceWaiting"
        // ActivityResult may be delivered during super.onStart or after it.
        if(foreground && browser==null && (speech!=null || feed.status=="loading")) refresh()
    }
    private fun dictate(spoken:Boolean=false) {
        if(speech!=null || !foreground || working || browser!=null || section!=0 ||
            incoming!=null || unresolved!=null || owner.isBlank() || owner!=feed.scope || feed.status!="ready")return
        if(!persist()) {notice="storage";return}
        val locale=if(russian) HomeLocale.RU else HomeLocale.EN
        stopVoice()
        val attempt=HomeDictation(feed,draft,locale,epoch,spoken)
        if(!DictationAdmission.admit(attempt.ticket.id)) {notice="voiceUnavailable";return}
        speech=attempt
        notice=""
        try { dictateLauncher.launch(dictationLaunch(this,attempt.ticket)) }
        catch (_:Exception) {discardSpeech();notice="voiceUnavailable"}
    }

    private fun createWorker() {
        worker = newPage()
        worker.webViewClient = object:WebViewClient() {
            override fun shouldOverrideUrlLoading(v:WebView,r:WebResourceRequest) = r.url.toString()!=READ
            override fun onPageFinished(v:WebView,url:String) { if (url==READ && feed.status!="offline" && foreground && !working && browser==null) query(if(unresolved==null) "refresh" else "resolve") }
            override fun onReceivedError(v:WebView,r:WebResourceRequest,e:WebResourceError) {
                if(r.isForMainFrame && foreground && browser==null) {restoreLocal();feed=HomeFeed("offline")}
            }
            override fun onRenderProcessGone(view:WebView,detail:RenderProcessGoneDetail):Boolean {
                if(view!==worker)return true
                // Losing the renderer cannot establish whether a chat was sent.
                // Keep its ID for a history lookup, never recreate the request.
                epoch++;working=false;staging=null
                stopVoice()
                if(question?.closed==false) {
                    dropFile()
                    notice="agentPending"
                } else if(attachment!=null)notice="fileInterrupted"
                view.destroy()
                if(!isDestroyed) {
                    createWorker()
                    feed=HomeFeed("offline")
                    if(foreground && browser==null)refresh()
                }
                return true
            }
        }
    }

    override fun onCreate(savedInstanceState:Bundle?) {
        super.onCreate(savedInstanceState)
        russian=getPreferences(MODE_PRIVATE).getBoolean("russian",resources.configuration.locales[0].language=="ru")
        pruneLocalExports(this)
        restoreLocal()
        if (savedInstanceState == null) receive(intent)
        createWorker()
        setContent {
            val ru = russian
            // A navigation tap during a slow answer must still load the requested library.
            LaunchedEffect(section,working,waitingSection) {
                if(waitingSection && !working) {
                    waitingSection=false
                    if(section!=0 && foreground && browser==null && feed.status=="ready") refresh()
                }
            }
            BackHandler(browser!=null || section!=0) {
                stopVoice()
                if(browser!=null) closePage() else section=0
            }
            LuchTheme {
                val playback by player.state.collectAsState()
                val shown=remember(feed,ru,section,position,question,answer,revision) {
                    HomeVoiceReceipt.visible(feed,ru,section,position,question,answer,revision)
                }
                val voice=HomeVoiceControls(readAloud,{readAloud=it},{dictate(true)},playback.phase,{readDisplayed(shown)},::stopVoice)
                val selected=attachment?.takeIf { it.owner.matches(feed) }
                val reading=selection
                val files=FileControls(selected?.preview,reading!=null,::chooseFile) {
                    if((reading!=null && reading===selection) ||
                       (selected!=null && !working && selected===attachment)) {dropFile();notice=""}
                }
                val reviewedDraft=draft
                val reviewedFeed=feed
                val reviewedQuestion=question
                val confirm:(Boolean)->Unit={ ask ->
                    if(!ask || (reviewedDraft==draft && selected===attachment && feed===reviewedFeed && question==reviewedQuestion))
                        agent(ask)
                }
                HomeScreen(ru,feed,draft,{ discardSpeech(); if(it.isBlank())readAloud=false;draft=it;notice=if(persist()) "" else "storage" },working || selection!=null,unresolved!=null,section,
                    {
                        stopVoice()
                        readAloud=false
                        discardSpeech()
                        section=it
                        waitingSection=it!=0 && working
                        if(it!=0 && !working) refresh()
                    }, browser, ::openPage, ::closePage, { refresh(check=true) },
                    ::send, incoming,{ use ->
                        var consumed=!use
                        if(use) {
                            val value = incoming.orEmpty()
                            val previous=draft
                            draft=mergeSharedDraft(previous,value)
                            consumed=persist()
                            if(!consumed) {
                                draft=previous
                                notice="storage"
                            } else {
                                notice=""
                                section=0
                                position=null
                                if(browser!=null)closePage()
                            }
                        }
                        if(consumed)incoming=null
                    },notice,::older,localAvailable,::importLocal,position,::exportResult,{dictate()},question,answer,confirm,::setLanguage,voice,files) { next ->
                        stopVoice()
                        notice=""
                        if(next==null || next.row(feed)!=null)position=next
                    }
            }
        }
    }

    override fun onNewIntent(intent:Intent) { super.onNewIntent(intent); receive(intent) }
    private fun receive(i:Intent) {
        incoming=sharedContent(i) ?: return
        dropFile()
        stopVoice();readAloud=false
        discardSpeech()
        setIntent(Intent(Intent.ACTION_MAIN))
    }
    private fun newPage() = WebView(this).apply {
        settings.javaScriptEnabled=true
        settings.domStorageEnabled=true
        settings.allowFileAccess=false
        settings.mixedContentMode=WebSettings.MIXED_CONTENT_NEVER_ALLOW
        CookieManager.getInstance().setAcceptThirdPartyCookies(this,false)
    }

    private fun older() {
        if(working || browser!=null || unresolved!=null || section!=1 || feed.cursor.isEmpty() ||
           feed.status!="ready" || owner.isBlank() || feed.scope!=owner) return
        query("older")
    }
    private fun exportResult(row:GoalRow,action:AnswerExportAction) {
        val current=position ?: return
        if(working || !foreground || browser!=null || owner!=current.scope || unresolved!=null ||
           row.result.isBlank() || current.row(feed)!=row) return
        notice=""
        query("refresh",export=ResultExport(current,row,action))
    }

    // Send at most 64 KiB of ASCII base64 in one call. The private document
    // acknowledges the exact page count before we enqueue another. This stage
    // has no fetch, no task ID and no access to the browser used for sign-in.
    private fun stageFile(selected:QuestionAttachment) {
        val generation=++epoch
        val slot="p029_attachment_$generation"
        val text=draft
        val header=JSONObject().put("name",selected.name).put("size",selected.bytes.size).put("parts",JSONArray())
        fun current()=generation==epoch && selected===attachment && staging==slot && working &&
            foreground && resumed && section==0 && browser==null && incoming==null && text==draft &&
            worker.url==READ && owner==selected.owner.scope && verifiedUser==selected.owner.user &&
            selected.owner.matches(feed)
        suspend fun append(command:String):Boolean {
            if(!current())return false
            val accepted=CompletableDeferred<Boolean>()
            worker.evaluateJavascript("location.href==='$READ'&&($command)") { accepted.complete(it=="true") }
            return accepted.await() && current()
        }
        staging=slot
        working=true
        notice="fileStaging"
        lifecycleScope.launch {
            val ok=try {
                withTimeoutOrNull(45_000L) {
                    if(!append("!!(window.$slot=$header)"))return@withTimeoutOrNull false
                    for(index in 0 until selected.bytes.blocks) {
                        val page=selected.bytes.encoded(index)
                        if(!append("window.$slot?.parts?.length===$index&&window.$slot.parts.push('$page')===${index+1}"))
                            return@withTimeoutOrNull false
                    }
                    current()
                }==true
            } catch (e:CancellationException) {throw e}
              catch (_:OutOfMemoryError) {false}
              catch (_:Exception) {false}
            if(generation!=epoch)return@launch
            val complete=ok && current()
            working=false
            if(complete)agent(true,slot)
            else notice="fileInterrupted"
            // The final script consumes the array synchronously. Discard any
            // leftover pages if the draft changed or journal write failed.
            clearStaging()
        }
    }
    private fun clearStaging() {
        val slot=staging ?: return
        staging=null
        runCatching { worker.evaluateJavascript("delete window.$slot",null) }
        if(notice=="fileStaging")notice="fileInterrupted"
    }

    // Only the explicit confirmation in the composer can call this with ask=true.
    private fun agent(ask:Boolean,fileSlot:String?=null) {
        if(working || selection!=null || !foreground || browser!=null || incoming!=null || section!=0 ||
            feed.status!="ready" || owner.isBlank() || feed.scope!=owner || verifiedUser!=feed.user ||
            unresolved!=null || worker.url!=READ) return
        val prior=question
        if(ask) {
            val selected=attachment
            if(prior?.closed==false || (draft.isBlank() && selected==null) || !resumed)return
            if(selected!=null && !selected.owner.matches(feed))return
            if(draft.encodeToByteArray().size>4096 || draft.contains('\u0000')) {notice="agentLong";return}
            if(selected!=null && fileSlot==null) {stageFile(selected);return}
            if((selected!=null)!=(fileSlot!=null))return
            question=HomeQuestion(requestId(),draft,filename=selected?.name)
            if(!persist()) {question=prior;notice="storage";return}
            stopVoice()
            autoReadId=question?.id?.takeIf { readAloud && resumed }
            readAloud=false
        } else if(prior==null || prior.unavailable || prior.partial!=null) return
        discardSpeech()
        player.stop(hide=true)
        answer=null
        revision=""
        notice="agentWait"
        query(if(ask)"ask" else "read",fileSlot=fileSlot)
    }

    private fun send() {
        if(working || attachment!=null || selection!=null || !feed.canSend || draft.isBlank() || feed.scope!=owner) return
        if(unresolved!=null && feed.status!="retry")return
        discardSpeech()
        stopVoice();readAloud=false
        val original=unresolved
        if(original==null)unresolved=UUID.randomUUID().toString()
        if(!persist()) { unresolved=original;feed=HomeFeed("storage");return }
        query("send",reusing=original!=null)
    }
    private fun refresh(check:Boolean=false) {
        if (working || browser!=null) return
        if (worker.url!=READ || feed.status=="offline") {
            feed=HomeFeed()
            worker.loadUrl(READ)
        } else query(if(unresolved==null) "refresh" else "resolve",check=check)
    }

    // Only the JSON document can execute this private request. No JavascriptInterface on any page.
    private fun query(kind:String, fileId:String?=null, reusing:Boolean=false, check:Boolean=false,
                      export:ResultExport?=null, speaking:HomeVoiceReceipt?=null, playRun:Long?=null,fileSlot:String?=null) {
        if (working || worker.url!=READ || !foreground) return
        if(speaking==null && kind!="ask" && kind!="read")stopVoice()
        val prompt=if(kind=="ask" || kind=="read") { question ?: return } else null
        working=true
        val generation=++epoch
        val op=if(speaking!=null) JSONObject().put("kind","speak").put("owner",owner).put("user",verifiedUser)
            .put("id",speaking.id).put("text",speaking.title).put("version",speaking.version)
        else if(prompt!=null) JSONObject().put("kind",kind).put("owner",owner).put("user",verifiedUser)
            .put("id",prompt.id).put("text",prompt.text).put("filename",prompt.filename).put("expected",prompt.expected)
            .put("lang",if(russian)"ru" else "en")
        else JSONObject().put("kind",kind).put("channels",section!=0).put("reusing",reusing).apply {
            if(owner.isNotBlank()) put("knownUser",verifiedUser)
            if(section!=0) position?.addToRefresh(this)
            if(check && !feed.canSend && owner.isNotBlank()) put("recheck",true).put("scope",owner)
            if (kind=="older") put("scope",owner).put("user",feed.user).put("cursor",feed.cursor)
            else if (kind=="artifact") put("scope",owner).put("id",fileId)
                .put("version",feed.rows.firstOrNull { it.id=="file:$fileId" }?.version.orEmpty())
            else if (kind!="refresh") put("scope",owner).put("id",unresolved).put("text",draft)
        }
        val slot="p029_$generation"
        val program=when {
            prompt!=null || speaking!=null -> agentSource
            section==1 && kind=="refresh" -> "(op=>($source)(op,($agentSource)))"
            else -> source
        }
        // Consume the staged pages once. A missing slot must fail closed,
        // never silently downgrade a file question to a plain text request.
        val argument=if(fileSlot==null)op.toString() else
            "(()=>{const a=window.$fileSlot;delete window.$fileSlot;return Object.assign($op,{attachment:a})})()"
        val script="if(location.href==='$READ'){window.$slot=null;($program)($argument).then(x=>{if(window.$slot===null)window.$slot=x});true}else{false}"
        worker.evaluateJavascript(script) { result ->
            // Unsupported syntax on a factory WebView must not look like a network outage.
            if (result!="true" && epoch==generation && working) {
                epoch++;working=false
                pendingPlayback=null
                stopVoice()
                feed=HomeFeed(if (result=="false") "changed" else "runtime")
            }
        }
        lifecycleScope.launch {
            // The first verified history read can add one bounded 42 s
            // notification/read window for pending questions only.
            val data=withTimeoutOrNull(when(kind) {
                "ask" -> 142000L
                "read" -> 64000L
                else -> 26000L
            }) {
                val ready=CompletableDeferred<JSONObject>()
                while(!ready.isCompleted && epoch==generation) {
                    delay(if(kind=="ask")350L else 140L)
                    if(epoch!=generation)return@withTimeoutOrNull null
                    worker.evaluateJavascript("window.$slot || null") { value ->
                        if (value != "null" && !value.isNullOrBlank()) runCatching { ready.complete(JSONObject(value)) }
                    }
                }
                if(epoch!=generation)return@withTimeoutOrNull null
                ready.await()
            }
            worker.evaluateJavascript("delete window.$slot",null)
            if (epoch!=generation) return@launch
            working=false
            if(speaking!=null && playRun!=null) {
                pendingPlayback=null
                if(!player.active(playRun))return@launch
                if(data?.optString("state")=="changed") {
                    dropFile();forgetQuestion()
                    owner="";verifiedUser="";draft="";position=null;feed=HomeFeed("changed")
                    return@launch
                }
                val verified=speaking.verified(data)
                if(verified==null) {
                    player.readFailed(playRun)
                    if(question?.deletedInReceipt(data)==true) {
                        forgetQuestion()
                        if(!persist())notice="storage"
                    }
                    if(data?.optString("state")=="verified" && data.optJSONArray("removed")?.optString(0)=="agent:"+speaking.id) {
                        val removed="agent:"+speaking.id
                        feed=feed.copy(rows=feed.rows.filterNot { it.id==removed },removed=feed.removed+removed)
                        if(position?.id==removed)position=null
                    }
                } else playVerified(playRun,verified)
                return@launch
            }
            if(prompt!=null) {
                if(!foreground || worker.url!=READ || question!=prompt || owner!=op.optString("owner") ||
                    verifiedUser!=op.optString("user"))return@launch
                if(fileSlot!=null && data?.optBoolean("notSent")!=true)dropFile()
                val result=prompt.answer(data)
                val partial=prompt.partialAnswer(data)
                when {
                    data?.optString("state")=="changed" -> {
                        if(kind=="ask" && data?.optBoolean("notSent")==true) {
                            question=null
                            persist()
                        }
                        dropFile();forgetQuestion()
                        owner="";verifiedUser="";draft="";position=null
                        feed=HomeFeed("changed")
                    }
                    kind=="read" && prompt.deletedInReceipt(data) -> {
                        forgetQuestion()
                        if(!persist())notice="storage"
                    }
                    partial!=null || prompt.noAnswer(data) -> {
                        autoReadId=null
                        // The attempt has ended. Keep the question, current edit and any clarification.
                        // A partial answer is display-only, never an instruction to submit a follow-up.
                        question=prompt.copy(completed=false,unavailable=partial==null,partial=partial)
                        answer=null
                        notice=if(persist())"" else "storage"
                    }
                    result!=null -> {
                        question=prompt.copy(completed=true)
                        answer=result
                        revision=data?.optJSONArray("rows")?.optJSONObject(0)?.optString("version").orEmpty()
                        if(draft==prompt.text && !prompt.completed)draft=""
                        notice=if(persist())"" else "storage"
                        val requested=autoReadId==prompt.id
                        autoReadId=null
                        if(requested && section==0 && !prompt.completed) {
                            // This is the verified Agent result of the confirmed turn, never the draft.
                            currentReceipt()?.let { ticket ->
                                player.request(ticket)?.let { playVerified(it,result) }
                            }
                        }
                    }
                    kind=="ask" && data?.optBoolean("notSent")==true -> {
                        autoReadId=null
                        question=null
                        notice=if(!persist()) "storage" else if(data?.optString("state")=="budget") "agentBudget" else "agentUnsent"
                    }
                    prompt.recoverOnce(kind,data) && section==0 && resumed && browser==null &&
                        incoming==null && unresolved==null && feed.status=="ready" -> {
                        notice="agentRecover"
                        query("read")
                    }
                    else -> {
                        autoReadId=null
                        notice="agentPending"
                    }
                }
                return@launch
            }
            if(kind=="artifact" && data?.optString("status")=="artifact" &&
                data.optString("scope")==owner && fileId!=null && data.optString("id")==fileId && foreground) {
                val share=runCatching { withContext(Dispatchers.IO) {
                    val artifact=Artifact(fileId,data.getString("name"),Base64.decode(data.getString("data"),Base64.NO_WRAP))
                    prepareArtifactShare(this@MobileActivity,artifact)
                } }.getOrNull()
                if(share==null) notice="missing"
                else if (generation!=epoch || !foreground) share.discard()
                else runCatching { startActivity(Intent.createChooser(share.intent,null)) }
                    .onFailure { share.discard();notice="missing" }
                return@launch
            }
            if(kind=="artifact" && data?.optString("status")=="missing") {notice="missing";return@launch}
            val received=runCatching { HomeFeed.read(requireNotNull(data)) }.getOrElse {
                HomeFeed(if (unresolved!=null) "unknown" else "offline")
            }
            val result=if(kind=="older")feed.append(received) else received
            if(result.status in setOf("changed","guest","link") || (result.status=="ready" &&
                (selection?.owner?.matches(result)==false || attachment?.owner?.matches(result)==false)))dropFile()
            if (result.status in setOf("changed","guest","link") ||
                (result.status=="ready" && verifiedUser.isNotBlank() && verifiedUser!=result.user) ||
                (result.scope.isNotBlank() && owner.isNotBlank() && owner!=result.scope)) {
                if (owner.isNotBlank()) { draft=""; unresolved=null }
                forgetQuestion()
                owner=""
                verifiedUser=""
                position=null
                clearLocalExports(this@MobileActivity)
            }
            if(result.status in setOf("guest","offline","changed","link","runtime")) restoreLocal()
            if(result.status=="ready") {
                val restoring=owner.isEmpty()
                if(restoring) {
                    localAvailable=runCatching { record("").openRead().use { true } }.getOrDefault(false)
                    draft=""
                }
                owner=result.scope
                verifiedUser=result.user
                val needsResolution=restoring && restore()
                if(question?.deletedIn(result)==true) {
                    forgetQuestion()
                    if(!persist())notice="storage"
                }
                if(needsResolution) { discardSpeech(); feed=HomeFeed();query("resolve");return@launch }
                if(unresolved!=null && data?.optString("focus")==unresolved) {
                    position=GoalPosition(owner,requireNotNull(unresolved)).takeIf { it.row(result)!=null }
                    draft=""; unresolved=null; persist();section=1
                } else if(position!=null && section!=0) {
                    // The user can leave a detail while its read is in flight.
                    // Never reselect it from a late response or a different account.
                    position=position?.takeIf { selected ->
                        selected.row(result)!=null &&
                            (op.optString("focus")!=selected.id || result.resume==selected.id)
                    }
                }
            }
            if(!reusing && result.status in setOf("invalid","unsent")) { unresolved=null; persist() }
            // The activity restores the per-owner journal only after a fresh
            // Home check. Read that unfinished turn quietly on return. A
            // refreshed feed has already cancelled any previous auto-read.
            val recover=kind=="refresh" && result.status=="ready" && section==0 && foreground &&
                question?.closed==false && unresolved==null && speech==null && incoming==null &&
                selection==null && attachment==null && browser==null && export==null
            if(kind=="refresh" && speech?.returned==true) {
                if(result.status=="ready" && owner==result.scope && unresolved==null && section==0) {
                    val wantsSpeech=speech?.readAloud==true
                    val merged=speech?.consume(result,draft)
                    discardSpeech()
                    if(merged==null) notice="voiceFailed"
                    else {
                        draft=merged
                        readAloud=wantsSpeech
                        notice=if(persist()) "" else "storage"
                    }
                } else if(result.status in setOf("changed","guest","link","ready")) {
                    discardSpeech()
                    notice="voiceFailed"
                }
            }
            feed=result
            if(recover) {
                autoReadId=null
                notice="agentRecover"
                query("read")
                return@launch
            }
            if(export!=null && foreground && position==export.selected) {
                val text=export.verified(position,result)
                notice=if(text==null) "resultChanged" else runCatching {
                    deliverSavedAnswer(this@MobileActivity,export.action,text)
                    if(export.action==AnswerExportAction.COPY) "copied" else ""
                }.getOrDefault("exportFailed")
            }
        }
    }

    private fun trustedPage() = browser?.url?.let { homeOrigin(Uri.parse(it)) } == true
    private fun isLive(req:PermissionRequest) = foreground && homeOrigin(req.origin) && trustedPage() &&
        Uri.parse(browser?.url).encodedPath==LIVE && req.resources.contentEquals(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))

    private fun openPage(path:String) {
        if(browser!=null || !path.startsWith("/") || path.startsWith("//")) return
        notice=""
        discardSpeech()
        stopVoice();readAloud=false
        if(path.contains("#files=")) {
            val id=path.substringAfter("#files=")
            if(feed.rows.any { it.id=="file:$id" && it.source=="file" } && owner.isNotBlank()) query("artifact",id)
            return
        }
        clearStaging()
        dropFile()
        epoch++;working=false
        val localDraft=if(owner.isBlank())draft else ""
        if(owner.isNotEmpty() || feed.status=="guest") { persist();forgetQuestion();owner="";verifiedUser="";draft="";unresolved=null }
        feed=HomeFeed()
        clearLocalExports(this@MobileActivity)
        val v=newPage()
        browser=v
        var guestDraft=if(path in setOf("/","/ru/")) localDraft else ""
        v.webViewClient=object:WebViewClient() {
            override fun onPageFinished(view:WebView,url:String) {
                if(guestDraft.isBlank() || url!=SITE+path || browser!==view) return
                val value=JSONArray().put(guestDraft).toString()
                guestDraft=""
                view.evaluateJavascript("""
                    (() => {
                      if(location.href!=='$SITE$path')return false;
                      const el=document.getElementById('guest-text');
                      const draft=$value[0];
                      if(!el||el.value||el.disabled||draft.length>el.maxLength)return false;
                      el.value=draft;
                      el.dispatchEvent(new Event('input',{bubbles:true}));
                      return true;
                    })()
                """.trimIndent()) { if(it!="true" && browser===view)notice="draft" }
            }
            override fun shouldOverrideUrlLoading(view:WebView,r:WebResourceRequest):Boolean {
                val u=r.url
                if(homeOrigin(u)) return false
                if (r.isForMainFrame && r.hasGesture() && u.scheme=="https" && u.userInfo==null)
                    runCatching { startActivity(Intent(Intent.ACTION_VIEW,u)) }
                return true
            }
            override fun onPageStarted(view:WebView,url:String,icon:android.graphics.Bitmap?) {
                revoke(); notice=""
                if(!homeOrigin(Uri.parse(url))) { view.stopLoading();notice="offline" }
            }
            override fun onReceivedError(view:WebView,r:WebResourceRequest,e:WebResourceError) {
                if(r.isForMainFrame) notice="offline"
            }
        }
        v.webChromeClient=object:WebChromeClient() {
            override fun onPermissionRequest(r:PermissionRequest) {
                if (mic!=null || !isLive(r)) { r.deny();return }
                if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED) r.grant(r.resources)
                else { mic=r; allow.launch(Manifest.permission.RECORD_AUDIO) }
            }
            override fun onPermissionRequestCanceled(r:PermissionRequest) { if(mic===r) mic=null }
            override fun onShowFileChooser(view:WebView,callback:ValueCallback<Array<Uri>>,params:FileChooserParams):Boolean {
                if(!trustedPage() || file!=null) return false
                file=callback
                pick.launch(params.acceptTypes.filter { it.contains('/') }.ifEmpty { listOf("*/*") }.toTypedArray())
                return true
            }
        }
        v.loadUrl(SITE+path)
    }
    private fun revoke() { mic?.deny();mic=null;file?.onReceiveValue(null);file=null }
    private fun stopLive(background:Boolean=false) {
        mic?.deny()
        mic=null
        browser?.evaluateJavascript("if(window.LUCHLive && window.LUCHLive.instance)window.LUCHLive.instance.stop(undefined,$background);",null)
    }
    private fun closePage() {
        stopLive(); revoke()
        browser?.let { it.stopLoading(); it.destroy() }
        browser=null
        restoreLocal()
        notice=""
        feed=HomeFeed()
        refresh()
    }
    override fun onStart() {
        super.onStart();foreground=true
        if(browser==null && !working && speech?.returned!=false) { restoreLocal();refresh() }
    }
    override fun onResume() {super.onResume();resumed=true}
    override fun onPause() {
        resumed=false
        stopVoice()
        super.onPause()
    }
    override fun onStop() {
        foreground=false
        clearStaging()
        if(question?.closed==false && question?.filename!=null)dropFile()
        stopLive(background=true)
        if(browser==null) {
            epoch++;working=false
            if(owner.isNotBlank() || feed.status=="guest") { persist();forgetQuestion();owner="";verifiedUser="";draft="";unresolved=null }
            feed=HomeFeed()
        }
        super.onStop()
    }
    override fun onDestroy() {
        stopVoice()
        epoch++
        discardSpeech()
        dropFile()
        revoke();browser?.destroy();worker.destroy()
        super.onDestroy()
    }
}
