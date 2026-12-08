package com.luch.mobile

import android.app.Application
import android.Manifest
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.io.File

private class AndroidJournal(context: Context) : PendingJournal {
    private val preferences = context.getSharedPreferences("opaque-pending-ids", Context.MODE_PRIVATE)
    override fun ids(scope: String) = preferences.getStringSet(scope, emptySet()).orEmpty().filter(REQUEST_ID::matches).toSet()
    override fun admitted(scope: String): Map<String, String> {
        val ids = ids(scope)
        return preferences.getStringSet("admitted:$scope", emptySet()).orEmpty().mapNotNull { value ->
            val (id, carrier) = value.split(':', limit = 2).takeIf { it.size == 2 } ?: return@mapNotNull null
            (id to carrier).takeIf { id in ids && CHAT_JOB_ID.matches(carrier) }
        }.groupBy({ it.first }, { it.second }).mapNotNull { (id, values) ->
            values.singleOrNull()?.let { id to it }
        }.toMap()
    }
    private fun encoded(rows: Map<String, String>) = rows.map { (id, carrier) -> "$id:$carrier" }.toSet()
    override fun add(scope: String, id: String) = preferences.edit().putStringSet(scope, ids(scope) + id).commit()
    override fun admit(scope: String, id: String, carrier: String): Boolean {
        require(REQUEST_ID.matches(id) && CHAT_JOB_ID.matches(carrier))
        val rows = admitted(scope)
        if (rows[id]?.let { it != carrier } == true) return false
        return preferences.edit().putStringSet(scope, ids(scope) + id)
            .putStringSet("admitted:$scope", encoded(rows + (id to carrier))).commit()
    }
    override fun remove(scope: String, id: String) = preferences.edit().putStringSet(scope, ids(scope) - id)
        .putStringSet("admitted:$scope", encoded(admitted(scope) - id)).commit()
    override fun completed(scope: String) = newestRecoveredChats(
        preferences.getString("completed-chat:$scope", null).orEmpty().lineSequence()
            .mapNotNull(RecoveredChatReference::decode).toList())
    override fun complete(scope: String, reference: RecoveredChatReference): Boolean {
        val kept = ids(scope)
        val carriers = admitted(scope)
        val existing = completed(scope)
        if (reference.id !in kept || carriers[reference.id]?.let { it != reference.target.carrier } == true ||
            existing.any { it.id == reference.id && it != reference }) return false
        val next = newestRecoveredChats(existing.filterNot { it.id == reference.id } + reference)
        return preferences.edit().putStringSet(scope, kept - reference.id)
            .putStringSet("admitted:$scope", encoded(carriers - reference.id))
            .putString("completed-chat:$scope", next.joinToString("\n", transform = RecoveredChatReference::encode)).commit()
    }
    override fun clearCompleted(scope: String) {
        check(preferences.edit().remove("completed-chat:$scope").commit())
    }
    override fun recoveryCursor(scope: String): String? =
        runCatching { preferences.getString("recovery-cursor:$scope",null)?.takeIf(REQUEST_ID::matches) }.getOrNull()
    override fun markRecoveryAttempt(scope: String, id: String): Boolean {
        require(REQUEST_ID.matches(id))
        return preferences.edit().putString("recovery-cursor:$scope",id).commit()
    }
}

internal enum class DeviceNotice { NONE, SAVED, SAVE_UNAVAILABLE, SHARE_UNAVAILABLE, OPEN_UNAVAILABLE, DICTATION_UNAVAILABLE, CAPTURE_UNAVAILABLE }
internal data class ImportTicket(val epoch: Long, val offer: ShareOffer)
private data class PickerTicket(val editor: SignedInEditorAnchor, val scope: MediaScope, val origin: MediaOrigin)
private data class CaptureTicket(val editor: SignedInEditorAnchor, val scope: MediaScope, val capture: NativeCapture)

/** Injectable only in synthetic acceptance Applications. The installed APK uses AndroidKeyStore
 * and Android's actual speech APIs, never a fixture transcript/read-aloud success. */
internal interface VoiceFixtureEnvironment {
    val voiceDraftStore: VoiceDraftStore
    fun speechOutput(): SpeechOutput
}

internal open class FixtureWorkspaceModel(application: Application, private val legacy: Boolean) : AndroidViewModel(application) {
    private val voiceEnvironment = application as? VoiceFixtureEnvironment
    val workspace = Workspace(AndroidJournal(application), taskJournal = FileTaskJournal(File(application.noBackupFilesDir, "native-tasks-v4")),
        artifactJournal = FileArtifactJournal(File(application.noBackupFilesDir, "saved-artifact-v6/selection.json")),
        voiceDraftStore = voiceEnvironment?.voiceDraftStore ?: EncryptedVoiceDraft.forApp(application),
        conversationChoices = PrivateConversationChoiceStore(File(application.noBackupFilesDir, "last-conversation-v8/choice.json")))
    private val fixture = FixtureHome()
    private val stageStore = MediaStageStore(File(application.noBackupFilesDir, "mobile-media-m2"))
    val media = MediaDraftController(stageStore, viewModelScope, workspace::setMediaPending)
    val import = MutableStateFlow<ImportTicket?>(null)
    val deviceNotice = MutableStateFlow(DeviceNotice.NONE)
    val artifactPreview = MutableStateFlow(ArtifactPreviewState())
    val artifactExportBusy = MutableStateFlow(false)
    private val previewEngine = AndroidArtifactPreview(application)
    private var previewTicket: ArtifactTicket? = null
    private var previewJob: Job? = null
    // Keep the old outstanding ticket until its result arrives, even after switching accounts.
    // This prevents a delayed picker/camera result from being mistaken for a new selection.
    private var picker: PickerTicket? = null
    private var capture: CaptureTicket? = null
    private val dictation = DictationGate()
    val dictationPhase = dictation.phase
    private var returningDictation: String? = null
    private var voiceJob: Job? = null
    private var speechForeground = false
    private var legacySelection = HomeSelection(locale = if (application.resources.configuration.locales[0].language == "ru") HomeLocale.RU else HomeLocale.EN)
    private val playback = AnswerPlayback(::answerCurrent) { voiceEnvironment?.speechOutput() ?: AndroidSpeechOutput(application) }
    val playbackState = playback.state
    private val answerExports = AnswerExportGate(::answerCurrent)
    val answerExportState = answerExports.state
    private var answerExportJob: Job? = null
    private var export: ArtifactTicket? = null
    private var savePending = false

    init {
        cleanInterruptedCaptures(application)
        clearLocalExports(application)
        clearPrivatePreviews(application)
        workspace.onVoiceContextChanged = ::reconcileVoice
        if (legacy) switchAccount("fixture-a")
        viewModelScope.launch {
            var lastEpoch = workspace.currentEpoch()
            workspace.state.collect { current ->
                val local = media.state.value
                if (local.scope != null && (current.account?.coreReady != true || current.epoch != local.epoch))
                    media.detach(purge = true)
                if (current.epoch != lastEpoch) {
                    lastEpoch = current.epoch
                    clearLocalExports(application)
                    clearPrivatePreviews(application)
                    export = null // keep the outstanding picker slot, never its old bytes
                }
                val ticket = workspace.artifactTicket()
                if (ticket != previewTicket) {
                    previewJob?.cancel()
                    previewTicket = ticket
                    artifactPreview.value = ArtifactPreviewState()
                    if (ticket != null) renderPreview(ticket, 0)
                }
            }
        }
    }

    fun switchAccount(name: String?) {
        if (!legacy) return
        media.detach(purge = name == null)
        resetWorkspace()
        if (name != null) viewModelScope.launch {
            workspace.connect(fixture.gateway(name))
            val account = workspace.state.value.account
            // Fixture subject namespace only. Never infer an issuer binding from a display username.
            if (account?.username == name && account.coreReady)
                media.bind(MediaScope.fixture(name), workspace.currentEpoch())
        }
    }

    private fun resetWorkspace() {
        capture?.capture?.let { old -> viewModelScope.launch(Dispatchers.IO) { old.clean(getApplication()) } }
        stopVoice(hide = true)
        workspace.disconnect()
        export = null
        import.value = null
        deviceNotice.value = DeviceNotice.NONE
        clearLocalExports(getApplication())
        clearPrivatePreviews(getApplication())
        previewJob?.cancel(); previewTicket = null; artifactPreview.value = ArtifactPreviewState()
    }

    fun hideSession(purge: MediaScope?) {
        stopVoice(hide = true)
        purge?.let { workspace.purgeRecoveredChats(it.key) }
        purge?.let { workspace.purgeArtifactSelection(it.key) }
        purge?.let { workspace.purgeVoiceDraft(it.key) }
        purge?.let { workspace.purgeConversationChoice(it.key) }
        val active = media.state.value.scope
        media.detach(purge = purge != null && purge == active)
        // Even a cold-start revocation must remove the previous verified binding's bytes.
        if (purge != null && purge != active) {
            runCatching { stageStore.markPurge(purge) }
            viewModelScope.launch(Dispatchers.IO) { runCatching { stageStore.purge(purge) } }
        }
        resetWorkspace()
    }

    suspend fun attachSession(proof: SessionProof, gateway: MobileGateway): Boolean {
        hideSession(null)
        val before = workspace.currentEpoch()
        workspace.connect(gateway, NoticeBinding.verified(proof))
        val account = workspace.state.value.account ?: return false
        val e = workspace.currentEpoch()
        // Workspace invalidates one extra epoch when the verified Home account is not Core-bound.
        if (e != before + (if (proof.generation == null) 2L else 1L) || account.journalScope != proof.scopeKey ||
            account.coreReady != (proof.generation != null)) return false
        proof.mediaScope?.let { media.bind(it, e) }
        return true
    }

    fun offer(intent: Intent) {
        import.value = shareOffer(intent)?.let { ImportTicket(workspace.currentEpoch(), it) }
    }

    fun acceptOffer() {
        val ticket = import.value ?: return
        if (ticket.epoch != workspace.currentEpoch() || workspace.state.value.account == null || media.state.value.busy) return
        import.value = null
        ticket.offer.text?.let { workspace.appendSharedText(ticket.epoch, it) }
        if (ticket.offer.uris.isNotEmpty()) stage(ticket.epoch, ticket.offer.uris, MediaOrigin.SHARE)
    }

    /** A pending external photo/document selection belongs to the Chat destination that
     * launched it. The M20 context stamp survives ordinary text edits and an ordinary
     * Activity return, but not a committed route or page/locale round trip. */
    private fun pickerEditor(): SignedInEditorAnchor? = voiceSelection()
        .takeIf { it.section == MobileDestination.CHAT }
        ?.let { workspace.state.value.signedInEditorAnchor(it.locale) }

    fun beginPicker(origin: MediaOrigin): Boolean {
        val local = media.state.value
        val scope = local.scope ?: return false
        val editor = pickerEditor() ?: return false
        if (picker != null || capture != null || local.busy || local.unavailable ||
            local.epoch != workspace.currentEpoch() || editor.epoch != local.epoch) return false
        picker = PickerTicket(editor, scope, origin)
        workspace.setMediaPending(local.epoch, true)
        return true
    }

    fun picked(origin: MediaOrigin, uris: List<Uri>) {
        val ticket = picker ?: return
        if (ticket.origin != origin) return
        picker = null
        val epoch = ticket.editor.epoch
        if (epoch != workspace.currentEpoch()) return
        // Consume the old launcher slot, but never query/open its URI after its editor
        // destination has changed. Already admitted M2 snapshots keep their normal
        // per-binding lifetime, and a pending return does not spend the text revision.
        if (ticket.editor != pickerEditor() || ticket.scope != media.state.value.scope ||
            uris.isEmpty() || !stage(epoch, uris, origin))
            workspace.setMediaPending(epoch, media.state.value.blocksSend)
    }

    private fun stage(e: Long, uris: List<Uri>, origin: MediaOrigin, after: (() -> Unit)? = null): Boolean {
        val resolver = getApplication<Application>().contentResolver
        return media.stage(e, uris.distinct().map { uri -> { token: CopyControl ->
            selectedMediaSource(resolver, uri, origin, token)
        } }, after)
    }

    fun prepareCapture(origin: MediaOrigin): Intent? {
        val local = media.state.value
        val scope = local.scope ?: return null
        val editor = pickerEditor() ?: return null
        if (picker != null || capture != null || local.busy || local.unavailable ||
            local.epoch != workspace.currentEpoch() || editor.epoch != local.epoch) return null
        val remaining = stageStore.limits.bytes - local.items.sumOf { it.ref?.bytes ?: 0L }
        if (remaining <= 0L || local.items.size >= stageStore.limits.files) return null
        val prepared = runCatching { prepareNativeCapture(getApplication(), origin, remaining) }.getOrNull()
        if (prepared == null) { deviceNotice.value = DeviceNotice.CAPTURE_UNAVAILABLE; return null }
        capture = CaptureTicket(editor, scope, prepared.first)
        workspace.setMediaPending(local.epoch, true)
        return prepared.second
    }

    fun captured(success: Boolean) {
        val ticket = capture ?: return
        capture = null
        val clean = { ticket.capture.clean(getApplication<Application>()) }
        val epoch = ticket.editor.epoch
        // A camera's output belongs to the same launching Chat as a pending picker.
        // Consume an outgoing ticket and clean its own temporary file/grant without
        // reading that URI. Ordinary edits/Activity return keep the existing anchor.
        if (success && epoch == workspace.currentEpoch() && ticket.editor == pickerEditor() &&
            ticket.scope == media.state.value.scope &&
            stage(epoch, listOf(ticket.capture.uri), ticket.capture.origin, clean)) return
        viewModelScope.launch(Dispatchers.IO) { clean() }
        // The epoch fence ignores an old account. On the current epoch, retain any
        // already-admitted attachments and their actual media/send fence.
        workspace.setMediaPending(epoch, media.state.value.blocksSend)
    }

    fun captureUnavailable() {
        captured(false)
        deviceNotice.value = DeviceNotice.CAPTURE_UNAVAILABLE
    }

    protected open fun voiceSelection() = legacySelection
    protected open fun voiceSessionCurrent(binding: NoticeBinding?) = legacy && binding == null
    protected open suspend fun verifyDictationSession(anchor: DictationAnchor) = voiceSessionCurrent(anchor.binding)
    private fun currentDictationAnchor(): DictationAnchor? =
        voiceSelection().takeIf { it.section == MobileDestination.CHAT }?.let { workspace.dictationAnchor(it.locale) }
    private fun answerCurrent(ticket: VoiceAnswerTicket): Boolean {
        val selected = voiceSelection()
        val rightSurface = selected.section == MobileDestination.CHAT ||
            selected.section == MobileDestination.TASKS && ticket.surface == AnswerSurface.DETAIL
        return speechForeground && rightSurface && selected.locale == ticket.locale &&
            voiceSessionCurrent(ticket.binding) && workspace.matchesAnswer(ticket)
    }

    fun moveLegacyPage(page: MobileDestination) {
        if (legacy && legacySelection.section != page) {
            stopVoice(hide = true)
            legacySelection = legacySelection.copy(section = page)
        }
    }
    fun voiceResumed() { speechForeground = true }
    fun voicePaused() {
        speechForeground = false
        // The parent also pauses when the user explicitly opens the external recognition dialog.
        // Stop playback, but keep the one outstanding dictation ticket for its tagged result.
        stopSpeech()
        stopAnswerExport()
    }
    fun prepareDictation(context: Context): Intent? {
        val anchor = currentDictationAnchor() ?: return null
        if (!speechForeground || !voiceSessionCurrent(anchor.binding)) return null
        val ticket = dictation.begin(anchor) ?: return null
        if (!DictationAdmission.admit(ticket.id) || !workspace.beginDictation(anchor)) {
            DictationAdmission.release(ticket.id)
            dictation.cancel(DictationPhase.UNAVAILABLE)
            return null
        }
        stopSpeech(hide = true)
        return dictationLaunch(context, ticket)
    }
    fun receiveDictation(result: DictationResult?) {
        val ticket = dictation.pending ?: return
        if (result?.id != ticket.id || returningDictation == ticket.id) return
        if (result.phase in setOf(DictationPhase.IDLE, DictationPhase.LISTENING)) return
        returningDictation = ticket.id
        viewModelScope.launch {
            try {
                if (!verifyDictationSession(ticket.anchor) || dictation.pending != ticket) {
                    if (dictation.pending == ticket) cancelDictation(DictationPhase.INTERRUPTED)
                    return@launch
                }
                val current = currentDictationAnchor()?.takeIf { voiceSessionCurrent(it.binding) }
                val text = dictation.accept(result, current, workspace.state.value.draft)
                DictationAdmission.release(ticket.id)
                if (current == ticket.anchor) workspace.finishDictation(ticket.anchor, text)
                else workspace.interruptDictation()
            } finally { if (returningDictation == ticket.id) returningDictation = null }
        }
    }
    fun cancelDictation(phase: DictationPhase = DictationPhase.CANCELLED) {
        val ticket = dictation.cancel(phase) ?: return
        DictationAdmission.release(ticket.id)
        workspace.interruptDictation()
    }
    fun reconcileVoice() {
        dictation.pending?.let { if (currentDictationAnchor() != it.anchor) cancelDictation(DictationPhase.INTERRUPTED) }
        if (dictation.phase.value == DictationPhase.EDITABLE && workspace.state.value.draft.isBlank()) dictation.reset()
        val prior = playback.state.value
        playback.reconcile()
        if (prior.active && !playback.state.value.active) { voiceJob?.cancel(); voiceJob = null }
        if (answerExports.reconcile()) { answerExportJob?.cancel(); answerExportJob = null }
    }

    /** The tap was on this exact rendered ticket, not merely an ID that might be reused after a
     * session/route change. Home's existing savedChat then post-body account reads verify it using
     * the admitted session; no separate login, send or task execution. */
    fun exportAnswer(context: Context, ticket: VoiceAnswerTicket, action: AnswerExportAction, selection: String?) {
        val host = context.answerHost() ?: return
        fun foreground() = !host.isDestroyed && !host.isFinishing &&
            host.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)
        if (!foreground() || workspace.state.value.busy) return
        val request = answerExports.begin(ticket, action, selection) ?: return
        answerExportJob = viewModelScope.launch {
            try {
                // This only bounds the user's readback, not any server task execution.
                val text = withTimeoutOrNull(30_000) { workspace.readVerifiedAnswer(ticket) }
                if (!foreground() || !answerCurrent(ticket)) return@launch
                answerExports.finish(request, text) { kind, body -> deliverSavedAnswer(host, kind, body) }
            } finally { answerExports.abandon(request) }
        }
    }
    fun stopAnswerExport() {
        answerExports.clear()
        answerExportJob?.cancel(); answerExportJob = null
    }
    fun readAloud(ticket: VoiceAnswerTicket) {
        // Same rendered, verified identity as Copy/Share. Never rebuild a ticket from a
        // cached button's ID after a different account, locale, receipt or surface arrives.
        if (workspace.state.value.busy || !answerCurrent(ticket)) return
        if (playback.state.value.active && playback.state.value.ticket == ticket) return
        cancelDictation()
        stopSpeech(hide = true)
        val run = playback.request(ticket) ?: return
        voiceJob = viewModelScope.launch {
            val text = workspace.readAnswerForSpeech(ticket)
            if (text == null) playback.readFailed(run)
            else if (playback.active(run)) {
                playback.verified(run, text)
                delay(10_000) // only the OS engine initialization, never another task/poll
                playback.timeout(run)
            }
        }
    }
    fun stopSpeech(hide: Boolean = false) {
        voiceJob?.cancel(); voiceJob = null
        playback.stop(hide)
    }
    fun stopAnswer(ticket: VoiceAnswerTicket) {
        if (playback.state.value.ticket == ticket && playback.state.value.active && answerCurrent(ticket)) stopSpeech()
    }
    fun stopVoice(hide: Boolean = false) {
        cancelDictation(DictationPhase.INTERRUPTED)
        if (hide) dictation.reset()
        stopSpeech(hide)
        stopAnswerExport()
    }

    protected open fun artifactSessionCurrent(ticket: ArtifactTicket) = workspace.matchesArtifact(ticket)
    protected open suspend fun verifyExportSession(ticket: ArtifactTicket) = artifactSessionCurrent(ticket)
    protected open suspend fun waitPreviewSession(ticket: ArtifactTicket) = artifactSessionCurrent(ticket)
    protected open fun exportLeaseMillis(ticket: ArtifactTicket) = EXPORT_LEASE_MILLIS

    private suspend fun recheckArtifact(ticket: ArtifactTicket): Boolean {
        workspace.state.first { !it.busy || !ticket.matches(it) }
        return artifactSessionCurrent(ticket) && workspace.authorizeArtifact(ticket) && artifactSessionCurrent(ticket)
    }

    private fun renderPreview(ticket: ArtifactTicket, page: Int) {
        previewJob?.cancel()
        artifactPreview.value = ArtifactPreviewState(ticket.artifact, loading = true)
        previewJob = viewModelScope.launch {
            val rendered = withContext(Dispatchers.IO) { previewEngine.render(ticket.artifact, page) }
            if (previewTicket != ticket || !waitPreviewSession(ticket) || !recheckArtifact(ticket)) {
                rendered.bitmap?.recycle() // never presented
                if (previewTicket == ticket) {
                    artifactPreview.value = ArtifactPreviewState()
                    if (workspace.matchesArtifact(ticket)) workspace.clearArtifact()
                }
                return@launch
            }
            if (previewTicket == ticket) artifactPreview.value = ArtifactPreviewState(ticket.artifact, presentation = rendered)
            else rendered.bitmap?.recycle()
        }
    }

    fun previewPage(index: Int) {
        val ticket = previewTicket ?: return
        val view = artifactPreview.value.presentation ?: return
        if (view.phase != PreviewPhase.PDF_PAGE || index !in 0 until view.pages || index == view.page ||
            artifactPreview.value.loading || !artifactSessionCurrent(ticket)) return
        renderPreview(ticket, index)
    }

    fun cleanupExports() { pruneLocalExports(getApplication()) }

    fun prepareSave(): Intent? {
        if (savePending || artifactExportBusy.value) return null
        val ticket = workspace.artifactTicket() ?: return null
        if (!artifactSessionCurrent(ticket)) return null
        val format = artifactPreview.value.takeIf { it.artifact === ticket.artifact }?.presentation?.format ?: ArtifactFormat.UNKNOWN
        savePending = true
        export = ticket
        return artifactSaveIntent(ticket.artifact, format)
    }

    fun saved(uri: Uri?) {
        val ticket = export
        export = null
        savePending = false
        if (ticket == null || uri == null || !workspace.matchesArtifact(ticket) || artifactExportBusy.value) return
        artifactExportBusy.value = true
        viewModelScope.launch {
            try {
                if (!waitPreviewSession(ticket) || !verifyExportSession(ticket) || !recheckArtifact(ticket)) {
                    deviceNotice.value = DeviceNotice.SAVE_UNAVAILABLE; return@launch
                }
                val success = withContext(Dispatchers.IO) {
                    runCatching { saveArtifact(getApplication<Application>().contentResolver, uri, ticket.artifact) {
                        ticket.matches(workspace.state.value)
                    } }.isSuccess
                }
                if (artifactSessionCurrent(ticket)) deviceNotice.value =
                    if (success) DeviceNotice.SAVED else DeviceNotice.SAVE_UNAVAILABLE
            } finally { artifactExportBusy.value = false }
        }
    }

    fun handoff(context: Context, action: ArtifactHandoff) {
        if (artifactExportBusy.value || savePending) return
        val ticket = workspace.artifactTicket() ?: return
        if (!artifactSessionCurrent(ticket)) return
        artifactExportBusy.value = true
        val failure = if (action == ArtifactHandoff.OPEN) DeviceNotice.OPEN_UNAVAILABLE else DeviceNotice.SHARE_UNAVAILABLE
        viewModelScope.launch {
            var prepared: PreparedShare? = null
            var launched = false
            try {
                if (!verifyExportSession(ticket)) return@launch
                val lifetime = exportLeaseMillis(ticket)
                if (lifetime <= 0) return@launch
                withContext(Dispatchers.IO) {
                    prepared = runCatching { prepareArtifactHandoff(getApplication(), ticket.artifact, action, lifetime) }.getOrNull()
                }
                // Session may have been revoked/switched during local staging. No OS grant until this
                // fresh check of the exact current artifact, and no launch from a destroyed/background Activity.
                if (prepared == null || !recheckArtifact(ticket) || prepared?.limitRemaining(exportLeaseMillis(ticket)) != true ||
                    (context as? androidx.lifecycle.LifecycleOwner)?.lifecycle?.currentState?.isAtLeast(Lifecycle.State.RESUMED) == false ||
                    (context as? android.app.Activity)?.let { it.isFinishing || it.isDestroyed } == true) {
                    if (workspace.matchesArtifact(ticket)) deviceNotice.value = failure
                    return@launch
                }
                launched = runCatching { context.startActivity(Intent.createChooser(prepared!!.intent, null)) }.isSuccess
                if (!launched) deviceNotice.value = failure
            } finally {
                if (!launched) prepared?.discard()
                artifactExportBusy.value = false
            }
        }
    }

    override fun onCleared() {
        stopVoice(hide = true)
        workspace.onVoiceContextChanged = null
        media.detach()
        previewJob?.cancel()
        clearPrivatePreviews(getApplication())
        capture?.capture?.clean(getApplication())
        super.onCleared()
    }
}

/** Original M1/M2 acceptance Activity, still compiled and regression-tested, no longer the launcher. */
internal class FixtureViewModel(application: Application) : FixtureWorkspaceModel(application, true)

internal class SessionViewModel(application: Application) : FixtureWorkspaceModel(application, false) {
    private val environment = sessionFixture(application)
    private val notices = TaskNoticeCoordinator(NoticeBook(FileNoticeJournal(File(application.noBackupFilesDir,
        "task-notices-v5/observations.json"))), AndroidTaskNoticePlatform(application, SessionActivity::class.java))
    val noticeAccess = MutableStateFlow(NoticeAccess())
    val staleNotice = MutableStateFlow(false)
    val firstIntent = FirstIntentDraft()
    private data class ObservationWindow(val epoch: Long, val scope: String, val values: LinkedHashSet<TaskObservation> = linkedSetOf())
    private var deferred: ObservationWindow? = null
    private var activeNoticeBinding: NoticeBinding? = null
    private var openingNotice = false
    // Explicit read of an existing History selection; not an execution/cancellation job.
    // The list disappears when READING is rendered, so its composition cannot own this read.
    private var historyDetailRead: Job? = null
    val session: NativeSessionController = NativeSessionController(environment.vault, environment.authority, object : SessionHost {
        override fun hide(purge: MediaScope?) {
            deferred = null
            if (purge != null) invalidateNotices()
            hideSession(purge)
            historyDetailRead?.cancel()
            historyDetailRead = null
        }
        override suspend fun attach(proof: SessionProof, gateway: MobileGateway) = attachSession(proof, gateway)
    }, ReturnPolicy(FIXTURE_RETURN))
    init {
        workspace.onTaskObservation = ::observeTasks
        viewModelScope.launch {
            session.state.collect { s ->
                firstIntent.reconcileExample(currentFirstIntentOwner())
                when (s.stage) {
                    SessionStage.SIGNED_IN -> { reconcileVoice(); syncNotices() }
                    SessionStage.STARTING, SessionStage.CHECKING -> { stopSpeech(hide = true); stopAnswerExport() }
                    // A temporarily unverified session cannot open or create notices. Retain its opaque
                    // targets for a verified restart; contrast a definitive logout/revoke below.
                    SessionStage.UNAVAILABLE -> { stopVoice(hide = true); deferred = null }
                    else -> {
                        stopVoice(hide = true)
                        deferred = null
                        invalidateNotices()
                    }
                }
            }
        }
        viewModelScope.launch { session.restore() }
        viewModelScope.launch {
            workspace.state.collect {
                firstIntent.reconcileExample(currentFirstIntentOwner())
                if (it.notice == Notice.SIGN_IN_REQUIRED) session.workspaceLost()
            }
        }
    }
    private fun invalidateNotices() {
        activeNoticeBinding = null
        noticeAccess.value = notices.activate(null, session.state.value.selection.locale)
    }
    private fun verifiedBinding(): NoticeBinding? {
        val s = session.state.value
        val proof = s.proof ?: return null
        if (s.stage != SessionStage.SIGNED_IN || proof.expiresAt <= System.currentTimeMillis() / 1000 ||
            workspace.state.value.account?.journalScope != proof.scopeKey || workspace.state.value.account?.coreReady != true) return null
        return NoticeBinding.verified(proof)
    }
    override fun voiceSelection() = session.state.value.selection
    override fun voiceSessionCurrent(binding: NoticeBinding?) = binding != null && verifiedBinding() == binding
    override suspend fun verifyDictationSession(anchor: DictationAnchor): Boolean {
        // ActivityResult may be delivered during the normal foreground verification. Wait for
        // that exact session, then do a fresh authority check before making the final text visible.
        session.state.first { it.stage !in setOf(SessionStage.STARTING, SessionStage.CHECKING) }
        if (!voiceSessionCurrent(anchor.binding)) return false
        session.check()
        session.state.first { it.stage !in setOf(SessionStage.STARTING, SessionStage.CHECKING) }
        return voiceSessionCurrent(anchor.binding)
    }
    fun chooseVoiceAware(choice: HomeSelection) {
        val previous = session.state.value.selection
        if (choice != previous) {
            firstIntent.invalidateExample()
            stopVoice(hide = true)
            if (choice.section != previous.section) closeResultRead()
        }
        session.choose(choice)
        if (session.state.value.selection != previous) workspace.advanceComposerContext()
    }
    fun fillSignedInExample(anchor: SignedInExampleAnchor, observed: NativeSessionState): Boolean {
        val current = session.state.value
        val binding = observed.proof?.let { NoticeBinding.verified(it) } ?: return false
        // Compare the actual live session/selection, not only the collected Compose values.
        // verifiedBinding also fences expiry, unbound/mismatched owners and observed session loss.
        if (observed.stage != SessionStage.SIGNED_IN || current.selection != observed.selection ||
            current.selection.section != MobileDestination.CHAT || current.selection.locale != anchor.locale ||
            binding.scope != anchor.scope || verifiedBinding() != binding) return false
        return workspace.fillSignedInExample(anchor)
    }
    fun editSignedInDraft(anchor: SignedInEditorAnchor, observed: NativeSessionState, text: String): Boolean {
        val current = session.state.value
        val before = observed.proof ?: return false
        val live = current.proof ?: return false
        // This is local unsent input, including a signed-in but not yet bound editor.
        // Require the same actual presentation owner/selection, not a new provider grant
        // or a fresh revision for every keystroke. Normal session loss hides/detaches it.
        if (observed.stage != SessionStage.SIGNED_IN || current.stage != SessionStage.SIGNED_IN ||
            !live.sameSession(before) || before.scopeKey != anchor.scope || live.scopeKey != anchor.scope ||
            current.selection != observed.selection || current.selection.section != MobileDestination.CHAT ||
            current.selection.locale != anchor.locale) return false
        return workspace.editSignedInDraft(anchor, text)
    }
    /** The observed History presentation owns one exact existing row. A ViewModel read
     * survives list-to-detail replacement/rotation, but not a different selection or owner. */
    fun openHistoryResult(anchor: SignedInEditorAnchor, observed: NativeSessionState, target: TaskObservation) {
        val binding = observed.proof?.let { NoticeBinding.verified(it) } ?: return
        fun allowed(): Boolean {
            val current = session.state.value
            val s = workspace.state.value
            if (observed.stage != SessionStage.SIGNED_IN || current.selection != observed.selection ||
                current.selection.section != MobileDestination.TASKS || current.selection.locale != anchor.locale ||
                verifiedBinding() != binding || binding.scope != anchor.scope || s.busy ||
                s.signedInEditorAnchor(anchor.locale) != anchor || !target.terminal) return false
            return when (target.kind) {
                ResultKind.CHAT -> s.history.any { it.taskObservation() == target } ||
                    s.earlierSavedChats.any { it.target == target }
                ResultKind.NATIVE -> s.nativeTasks.entries.any { it.taskObservation() == target } ||
                    target.file && s.artifactSelection?.jobId == target.id
            }
        }
        if (!allowed()) return
        historyDetailRead = viewModelScope.launch {
            if (allowed()) workspace.openSavedResult(binding.scope, target)
        }
    }
    private fun closeResultRead() {
        workspace.closeSavedResult()
        historyDetailRead?.cancel()
        historyDetailRead = null
    }
    fun closeHistoryResult(epoch: Long, target: TaskObservation) {
        val s = workspace.state.value
        if (s.epoch == epoch && s.openedResult?.target == target) closeResultRead()
    }
    fun editFirstIntent(owner: FirstIntentEntryOwner?, generation: Long, value: String) {
        // An outgoing text-field callback must not write over the accepted replacement,
        // or into another pre-sign-in owner. Ordinary edits use the unchanged generation.
        if (owner != null && owner == currentFirstIntentOwner() && generation == firstIntent.editorGeneration.value && !firstExamplePending())
            firstIntent.edit(value)
    }
    private fun currentFirstIntentOwner() = firstIntentEntryOwner(session.state.value, workspace.state.value)
    fun chooseFirstExample(owner: FirstIntentEntryOwner?, observedText: String) =
        firstIntent.chooseExample(owner, observedText, currentFirstIntentOwner())
    fun replaceFirstExample(request: FirstIntentExampleRequest) = firstIntent.replaceExample(request, currentFirstIntentOwner())
    fun dismissFirstExample(request: FirstIntentExampleRequest) = firstIntent.dismissExample(request)
    fun firstExamplePending() = firstIntent.exampleRequest.value != null
    fun firstExampleReviewCurrent(review: FirstIntentExampleReview) = firstIntent.reviewCurrent(review, currentFirstIntentOwner())
    fun finishFirstExampleReview(review: FirstIntentExampleReview) { firstIntent.finishReview(review, currentFirstIntentOwner()) }
    fun beginFixtureSignIn() = session.start()?.also(firstIntent::started)
    fun cancelFixtureSignIn() { firstIntent.cancel(); session.cancel() }

    override fun artifactSessionCurrent(ticket: ArtifactTicket) =
        ticket.binding != null && verifiedBinding() == ticket.binding && workspace.matchesArtifact(ticket)

    override suspend fun waitPreviewSession(ticket: ArtifactTicket): Boolean {
        session.state.first { it.stage !in setOf(SessionStage.STARTING, SessionStage.CHECKING) }
        return artifactSessionCurrent(ticket)
    }

    override suspend fun verifyExportSession(ticket: ArtifactTicket): Boolean {
        if (!artifactSessionCurrent(ticket)) return false
        session.check()
        return waitPreviewSession(ticket)
    }
    override fun exportLeaseMillis(ticket: ArtifactTicket): Long {
        if (!artifactSessionCurrent(ticket)) return 0
        val proof = session.state.value.proof ?: return 0
        return (proof.expiresAt - System.currentTimeMillis() / 1000).coerceIn(0L, EXPORT_LEASE_MILLIS / 1000) * 1000L
    }

    private fun syncNotices() {
        val s = session.state.value
        if (s.stage != SessionStage.SIGNED_IN) return
        val binding = verifiedBinding()
        val pending = deferred?.takeIf { it.epoch == workspace.currentEpoch() && it.scope == binding?.scope }
        deferred = null
        val access = notices.activate(binding, s.selection.locale)
        activeNoticeBinding = binding.takeIf { access.journalReady }
        noticeAccess.value = if (binding != null && pending != null && access.journalReady)
            notices.observe(binding, pending.values.toList(), s.selection.locale) else access
    }

    private fun observeTasks(epoch: Long, scope: String, values: List<TaskObservation>) {
        if (epoch != workspace.currentEpoch()) return
        val s = session.state.value
        val binding = verifiedBinding()
        if (binding != null && binding.scope == scope) {
            if (activeNoticeBinding != binding || deferred != null) syncNotices()
            if (activeNoticeBinding == binding) noticeAccess.value = notices.observe(binding, values, s.selection.locale)
        } else if (s.stage == SessionStage.CHECKING) {
            // Only observations already read during this exact attachment/verification; no extra poll/queue.
            val window = deferred?.takeIf { it.epoch == epoch && it.scope == scope }
                ?: ObservationWindow(epoch, scope).also { deferred = it }
            values.forEach { if (window.values.size < 4096) window.values.add(it) }
        }
    }

    fun notificationPermissionChanged() = syncNotices()
    fun dismissStaleNotice() { staleNotice.value = false }

    /** A cold/warm OS tap waits for verified restoration, verifies again, then reads only its durable owned target. */
    fun receiveTaskNotice(token: String?) {
        if (token == null) { staleNotice.value = true; return }
        if (openingNotice) return
        openingNotice = true
        viewModelScope.launch {
            try {
                session.state.first { it.stage !in setOf(SessionStage.STARTING, SessionStage.CHECKING) }
                val previous = verifiedBinding() ?: run { staleNotice.value = true; return@launch }
                session.check()
                session.state.first { it.stage !in setOf(SessionStage.STARTING, SessionStage.CHECKING) }
                if (verifiedBinding() != previous) { staleNotice.value = true; return@launch }
                syncNotices()
                if (notices.resolve(previous, token) == null) { staleNotice.value = true; return@launch }
                val epoch = workspace.currentEpoch()
                workspace.state.first { !it.busy || it.epoch != epoch }
                if (workspace.currentEpoch() != epoch || verifiedBinding() != previous) {
                    staleNotice.value = true; return@launch
                }
                // A concurrent already-in-flight read may have invalidated this target/permission or
                // resolved the exact native carrier to a saved chat reply while we were waiting.
                syncNotices()
                val target = notices.resolve(previous, token) ?: run { staleNotice.value = true; return@launch }
                // Explicit language choice survives the notification's section handoff.
                stopVoice(hide = true)
                chooseVoiceAware(session.state.value.selection.copy(section = target.destination))
                if (verifiedBinding() != previous || session.state.value.selection.section != target.destination ||
                    notices.resolve(previous, token) != target) {
                    staleNotice.value = true; return@launch
                }
                staleNotice.value = false
                notices.dismiss(token)
                if (!workspace.openSavedResult(previous.scope, target)) staleNotice.value = true
            } finally { openingNotice = false }
        }
    }
    fun returned(intent: Intent?) {
        // ActivityResult may be redelivered on process recreation before the vault read finishes.
        viewModelScope.launch {
            session.state.first { it.stage != SessionStage.STARTING }
            val raw = intent?.dataString
            val previous = session.state.value.stage
            val returned = ReturnPolicy(FIXTURE_RETURN).parse(raw)
            session.receive(raw)
            // Only the exact accepted attempt can transfer its local pre-auth text into the
            // verified, empty editor. Duplicate/stale/rejected returns cannot touch a workspace.
            if (previous == SessionStage.BROWSER_PENDING && returned != null &&
                session.state.value.stage !in setOf(SessionStage.BROWSER_PENDING, SessionStage.CHECKING)) {
                val current = session.state.value
                val proof = current.proof
                val verified = returned.code != null && current.stage == SessionStage.SIGNED_IN && proof != null &&
                    proof.expiresAt > System.currentTimeMillis() / 1000 &&
                    workspace.state.value.account?.journalScope == proof.scopeKey
                firstIntent.returned(returned.state, verified)?.let { draft ->
                    workspace.appendSharedText(workspace.currentEpoch(), draft)
                }
            }
        }
    }
    fun foreground() { viewModelScope.launch { session.check(); syncNotices() } }
    fun refreshSession() { viewModelScope.launch {
        session.check()
        val binding = verifiedBinding()
        if (session.state.value.stage == SessionStage.SIGNED_IN) {
            val opened = workspace.state.value.openedResult
            if (opened != null && binding != null) workspace.openSavedResult(binding.scope, opened.target)
            else workspace.refresh()
            syncNotices()
        }
    } }
    fun signOut() { viewModelScope.launch {
        firstIntent.clear()
        stopVoice(hide = true)
        staleNotice.value = false
        invalidateNotices()
        session.signOut()
    } }
    fun receiveShare(intent: Intent, cold: Boolean) {
        viewModelScope.launch {
            val current = if (cold) session.state.first { it.stage !in setOf(SessionStage.STARTING, SessionStage.CHECKING) }
                else session.state.value
            // Never retain an incoming URI/text across a fresh or different-account sign-in.
            if (current.stage == SessionStage.SIGNED_IN) offer(intent)
        }
    }
}

class FixtureActivity : ComponentActivity() {
    private val model by viewModels<FixtureViewModel>()
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enablePearlEdgeToEdge()
        if (savedInstanceState == null) consumeShare(intent)
        setContent { FixtureSurface(model) }
    }
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        consumeShare(intent)
    }
    override fun onResume() { super.onResume(); model.voiceResumed(); model.cleanupExports() }
    override fun onPause() { model.voicePaused(); super.onPause() }
    private fun consumeShare(intent: Intent) {
        model.offer(intent)
        // Rotation/recreation cannot silently replay a share.
        setIntent(Intent(this, FixtureActivity::class.java))
    }
}

/** M3 debug launcher. Native auth is an explicitly labelled fixture; no production redirect filter. */
class SessionActivity : ComponentActivity() {
    private val model by viewModels<SessionViewModel>()
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enablePearlEdgeToEdge()
        if (savedInstanceState == null || intent.action == TASK_NOTICE_ACTION) consumeShare(intent, true)
        setContent { FixtureSurface(model, model) }
    }
    override fun onResume() { super.onResume(); model.voiceResumed(); model.cleanupExports(); model.foreground() }
    override fun onPause() { model.voicePaused(); super.onPause() }
    override fun onNewIntent(intent: Intent) { super.onNewIntent(intent); consumeShare(intent, false) }
    private fun consumeShare(intent: Intent, cold: Boolean) {
        when (intent.action) {
            TASK_NOTICE_ACTION -> model.receiveTaskNotice(taskNoticeToken(intent))
            Intent.ACTION_SEND, Intent.ACTION_SEND_MULTIPLE -> model.receiveShare(intent, cold)
        }
        setIntent(Intent(this, SessionActivity::class.java))
    }
}

internal fun ComponentActivity.enablePearlEdgeToEdge() {
    val paper = android.graphics.Color.rgb(243, 247, 245)
    enableEdgeToEdge(statusBarStyle = SystemBarStyle.light(android.graphics.Color.TRANSPARENT, paper),
        navigationBarStyle = SystemBarStyle.light(paper, paper))
}
internal fun publicEntryIntent(uri: java.net.URI) = Intent(Intent.ACTION_VIEW, Uri.parse(uri.toString()))
    .addCategory(Intent.CATEGORY_BROWSABLE)
private tailrec fun Context.answerHost(): ComponentActivity? = when (this) {
    is ComponentActivity -> this
    is ContextWrapper -> if (baseContext !== this) baseContext.answerHost() else null
    else -> null
}
internal fun copyFirstIntent(context: Context, text: String) {
    if (text.isBlank()) return
    writeSensitiveText(context, text)
}

@Composable
private fun FixtureSurface(model: FixtureWorkspaceModel, native: SessionViewModel? = null) {
    val workspace = model.workspace
    val state by workspace.state.collectAsStateWithLifecycle()
    val media by model.media.state.collectAsStateWithLifecycle()
    val offered by model.import.collectAsStateWithLifecycle()
    val deviceNotice by model.deviceNotice.collectAsStateWithLifecycle()
    val artifactPreview by model.artifactPreview.collectAsStateWithLifecycle()
    val artifactExportBusy by model.artifactExportBusy.collectAsStateWithLifecycle()
    val dictationPhase by model.dictationPhase.collectAsStateWithLifecycle()
    val playbackState by model.playbackState.collectAsStateWithLifecycle()
    val answerExportState by model.answerExportState.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val sessionState = native?.session?.state?.collectAsStateWithLifecycle()?.value
    val firstDraft = native?.firstIntent?.text?.collectAsStateWithLifecycle()?.value.orEmpty()
    val firstEditorGeneration = native?.firstIntent?.editorGeneration?.collectAsStateWithLifecycle()?.value ?: 0L
    val firstExampleRequest = native?.firstIntent?.exampleRequest?.collectAsStateWithLifecycle()?.value
    val firstExampleReview = native?.firstIntent?.exampleReview?.collectAsStateWithLifecycle()?.value
    val noticeAccess = native?.noticeAccess?.collectAsStateWithLifecycle()?.value ?: NoticeAccess()
    val staleNotice = native?.staleNotice?.collectAsStateWithLifecycle()?.value ?: false
    val notificationPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        native?.notificationPermissionChanged()
    }
    val approval = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        // A missing/unrelated cancellation never clears a newer attempt.
        native?.returned(result.data)
    }
    var webUnavailable by remember { mutableStateOf(false) }
    val sessionControls = if (native != null && sessionState != null) SessionControls(
        sessionState, onChoose = native::chooseVoiceAware,
        onStart = { native.beginFixtureSignIn()?.let { start ->
            if (runCatching { approval.launch(fixtureBrowserIntent(context, start)) }.isFailure) native.cancelFixtureSignIn()
        } }, onCancel = native::cancelFixtureSignIn, onRetry = native::refreshSession,
        onSignOut = native::signOut, onReset = native.session::resetLocal,
        onOpenWeb = { webUnavailable = runCatching { context.startActivity(publicEntryIntent(existingWebSignIn(sessionState.selection.locale))) }.isFailure },
        webUnavailable = webUnavailable,
        firstDraft = firstDraft, firstEditorGeneration = firstEditorGeneration,
        onFirstDraft = { text -> native.editFirstIntent(firstIntentEntryOwner(sessionState, state), firstEditorGeneration, text) },
        exampleRequest = firstExampleRequest, onChooseExample = {
            native.chooseFirstExample(firstIntentEntryOwner(sessionState, state), firstDraft)
        }, onReplaceExample = native::replaceFirstExample, onDismissExample = native::dismissFirstExample,
        examplePending = native::firstExamplePending,
        exampleReview = firstExampleReview, exampleReviewCurrent = native::firstExampleReviewCurrent,
        onExampleReviewPresented = native::finishFirstExampleReview,
        onFillSignedInExample = { anchor -> native.fillSignedInExample(anchor, sessionState) },
        onEditSignedInDraft = { anchor, text -> native.editSignedInDraft(anchor, sessionState, text) },
        onOpenHistoryResult = { anchor, target -> native.openHistoryResult(anchor, sessionState, target) },
        onCloseHistoryResult = native::closeHistoryResult,
        onOpenGuest = { copy -> webUnavailable = runCatching {
            if (copy) copyFirstIntent(context, native.firstIntent.text.value)
            context.startActivity(publicEntryIntent(existingGuestEntry(sessionState.selection.locale)))
        }.isFailure },
        onOpenGuestBrowser = { webUnavailable = runCatching {
            context.startActivity(publicEntryIntent(existingGuestBrowser(sessionState.selection.locale)))
        }.isFailure },
        noticeAccess = noticeAccess, staleNotice = staleNotice, onDismissNotice = native::dismissStaleNotice,
        onEnableNotices = {
            if (!notificationRuntimeGranted(context))
                notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
            else runCatching { context.startActivity(taskNotificationSettings(context)) }
            Unit
        },
        onNoticeSettings = { runCatching { context.startActivity(taskNotificationSettings(context)) }; Unit },
    ) else null
    val photos = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(6)) { uris ->
        model.picked(MediaOrigin.PHOTO_PICKER, uris)
    }
    val documents = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) {
        model.picked(MediaOrigin.DOCUMENT_PICKER, it)
    }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        model.captured(it.resultCode == android.app.Activity.RESULT_OK)
    }
    val dictation = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        model.receiveDictation(if (result.resultCode == android.app.Activity.RESULT_OK) parseDictationReturn(result.data) else null)
    }
    val save = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        model.saved(if (it.resultCode == android.app.Activity.RESULT_OK) it.data?.data else null)
    }
    val pendingIds = state.history.filter { it.phase == ChatPhase.PENDING && it.canReadResult }.map { it.id }
    val admitted = sessionState == null || sessionState.stage == SessionStage.SIGNED_IN
    val expiresAt = sessionState?.proof?.expiresAt
    LaunchedEffect(expiresAt) {
        if (expiresAt != null) {
            delay((expiresAt - System.currentTimeMillis() / 1000).coerceIn(0L, 14L * 86400) * 1000L)
            native?.foreground()
        }
    }
    LaunchedEffect(lifecycle, workspace, state.epoch, pendingIds, admitted) {
        if (pendingIds.isEmpty() || !admitted) return@LaunchedEffect
        lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            var index = 0
            while (true) {
                delay(3_000)
                // Only a result/status read for an already-known job, never a repeated submit.
                val candidates = workspace.state.value.history.filter { it.phase == ChatPhase.PENDING && it.canReadResult }
                if (candidates.isEmpty()) break
                workspace.readResult(candidates[index++ % candidates.size].id)
            }
        }
    }
    MobileScreen(
        state = state, workspace = workspace, media = media, offered = offered?.offer, deviceNotice = deviceNotice,
        onAccount = model::switchAccount, onAcceptShare = model::acceptOffer, onDiscardShare = { model.import.value = null },
        onPhotos = {
            if (model.beginPicker(MediaOrigin.PHOTO_PICKER)) {
                if (runCatching { photos.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageAndVideo)) }.isFailure)
                    model.picked(MediaOrigin.PHOTO_PICKER, emptyList())
            }
        },
        onFiles = {
            if (model.beginPicker(MediaOrigin.DOCUMENT_PICKER)) {
                if (runCatching { documents.launch(arrayOf("*/*")) }.isFailure)
                    model.picked(MediaOrigin.DOCUMENT_PICKER, emptyList())
            }
        },
        onCamera = { origin ->
            model.prepareCapture(origin)?.let { intent ->
                if (runCatching { camera.launch(intent) }.isFailure) model.captureUnavailable()
            }
        },
        onRemoveMedia = model.media::remove, onCancelMedia = model.media::cancelCopy,
        onRetryMedia = model.media::retryRecovery, onDismissMediaFailure = model.media::dismissImportFailure,
        onDictate = {
            model.deviceNotice.value = DeviceNotice.NONE
            model.prepareDictation(context)?.let { request ->
                if (runCatching { dictation.launch(request) }.isFailure)
                    model.cancelDictation(DictationPhase.UNAVAILABLE)
            }
        },
        voice = VoiceControls(dictationPhase, playbackState, { model.cancelDictation() }, model::readAloud,
            model::stopAnswer, { model.stopSpeech() }, model::moveLegacyPage),
        reply = ReplyControls(answerExportState, workspace::answerTicket,
            { ticket, action, selection -> model.exportAnswer(context, ticket, action, selection) }),
        artifactPreview = artifactPreview, artifactExportBusy = artifactExportBusy, onPreviewPage = model::previewPage,
        onSave = { model.prepareSave()?.let { intent -> if (runCatching { save.launch(intent) }.isFailure) model.saved(null) } },
        onShare = { model.handoff(context, ArtifactHandoff.SHARE) }, onOpen = { model.handoff(context, ArtifactHandoff.OPEN) },
        session = sessionControls,
    )
}
