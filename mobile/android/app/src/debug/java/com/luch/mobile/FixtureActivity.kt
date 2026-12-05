package com.luch.mobile

import android.app.Application
import android.Manifest
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.speech.RecognizerIntent
import androidx.activity.ComponentActivity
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
import java.io.File

private class AndroidJournal(context: Context) : PendingJournal {
    private val preferences = context.getSharedPreferences("opaque-pending-ids", Context.MODE_PRIVATE)
    override fun ids(scope: String) = preferences.getStringSet(scope, emptySet()).orEmpty().filter(REQUEST_ID::matches).toSet()
    override fun add(scope: String, id: String) = preferences.edit().putStringSet(scope, ids(scope) + id).commit()
    override fun remove(scope: String, id: String) { preferences.edit().putStringSet(scope, ids(scope) - id).commit() }
}

internal enum class DeviceNotice { NONE, SAVED, SAVE_UNAVAILABLE, SHARE_UNAVAILABLE, OPEN_UNAVAILABLE, DICTATION_UNAVAILABLE, CAPTURE_UNAVAILABLE }
internal data class ImportTicket(val epoch: Long, val offer: ShareOffer)
private data class PickerTicket(val epoch: Long, val origin: MediaOrigin)
private data class CaptureTicket(val epoch: Long, val capture: NativeCapture)

internal open class FixtureWorkspaceModel(application: Application, private val legacy: Boolean) : AndroidViewModel(application) {
    val workspace = Workspace(AndroidJournal(application), taskJournal = FileTaskJournal(File(application.noBackupFilesDir, "native-tasks-v4")),
        artifactJournal = FileArtifactJournal(File(application.noBackupFilesDir, "saved-artifact-v6/selection.json")))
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
    var voiceEpoch: Long? = null
    private var export: ArtifactTicket? = null
    private var savePending = false

    init {
        cleanInterruptedCaptures(application)
        clearLocalExports(application)
        clearPrivatePreviews(application)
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
        workspace.disconnect()
        voiceEpoch = null
        export = null
        import.value = null
        deviceNotice.value = DeviceNotice.NONE
        clearLocalExports(getApplication())
        clearPrivatePreviews(getApplication())
        previewJob?.cancel(); previewTicket = null; artifactPreview.value = ArtifactPreviewState()
    }

    fun hideSession(purge: MediaScope?) {
        purge?.let { workspace.purgeArtifactSelection(it.key) }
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

    fun beginPicker(origin: MediaOrigin): Boolean {
        val local = media.state.value
        if (picker != null || capture != null || local.scope == null || local.busy || local.unavailable ||
            local.epoch != workspace.currentEpoch()) return false
        picker = PickerTicket(local.epoch, origin)
        workspace.setMediaPending(local.epoch, true)
        return true
    }

    fun picked(origin: MediaOrigin, uris: List<Uri>) {
        val ticket = picker ?: return
        if (ticket.origin != origin) return
        picker = null
        if (ticket.epoch != workspace.currentEpoch()) return
        if (uris.isEmpty() || !stage(ticket.epoch, uris, origin))
            workspace.setMediaPending(ticket.epoch, media.state.value.blocksSend)
    }

    private fun stage(e: Long, uris: List<Uri>, origin: MediaOrigin, after: (() -> Unit)? = null): Boolean {
        val resolver = getApplication<Application>().contentResolver
        return media.stage(e, uris.distinct().map { uri -> { token: CopyControl ->
            selectedMediaSource(resolver, uri, origin, token)
        } }, after)
    }

    fun prepareCapture(origin: MediaOrigin): Intent? {
        val local = media.state.value
        if (picker != null || capture != null || local.scope == null || local.busy || local.unavailable ||
            local.epoch != workspace.currentEpoch()) return null
        val remaining = stageStore.limits.bytes - local.items.sumOf { it.ref?.bytes ?: 0L }
        if (remaining <= 0L || local.items.size >= stageStore.limits.files) return null
        val prepared = runCatching { prepareNativeCapture(getApplication(), origin, remaining) }.getOrNull()
        if (prepared == null) { deviceNotice.value = DeviceNotice.CAPTURE_UNAVAILABLE; return null }
        capture = CaptureTicket(local.epoch, prepared.first)
        workspace.setMediaPending(local.epoch, true)
        return prepared.second
    }

    fun captured(success: Boolean) {
        val ticket = capture ?: return
        capture = null
        val clean = { ticket.capture.clean(getApplication<Application>()) }
        if (success && ticket.epoch == workspace.currentEpoch() &&
            stage(ticket.epoch, listOf(ticket.capture.uri), ticket.capture.origin, clean)) return
        viewModelScope.launch(Dispatchers.IO) { clean() }
        workspace.setMediaPending(ticket.epoch, media.state.value.blocksSend)
    }

    fun captureUnavailable() {
        captured(false)
        deviceNotice.value = DeviceNotice.CAPTURE_UNAVAILABLE
    }

    fun dictated(text: String?) {
        val e = voiceEpoch ?: return
        voiceEpoch = null
        text?.let { workspace.appendSharedText(e, it) }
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
    private data class ObservationWindow(val epoch: Long, val scope: String, val values: LinkedHashSet<TaskObservation> = linkedSetOf())
    private var deferred: ObservationWindow? = null
    private var activeNoticeBinding: NoticeBinding? = null
    private var openingNotice = false
    val session: NativeSessionController = NativeSessionController(environment.vault, environment.authority, object : SessionHost {
        override fun hide(purge: MediaScope?) {
            deferred = null
            if (purge != null) invalidateNotices()
            hideSession(purge)
        }
        override suspend fun attach(proof: SessionProof, gateway: MobileGateway) = attachSession(proof, gateway)
    }, ReturnPolicy(FIXTURE_RETURN))
    init {
        workspace.onTaskObservation = ::observeTasks
        viewModelScope.launch {
            session.state.collect { s ->
                when (s.stage) {
                    SessionStage.SIGNED_IN -> syncNotices()
                    SessionStage.STARTING, SessionStage.CHECKING -> Unit
                    // A temporarily unverified session cannot open or create notices. Retain its opaque
                    // targets for a verified restart; contrast a definitive logout/revoke below.
                    SessionStage.UNAVAILABLE -> { deferred = null }
                    else -> {
                        deferred = null
                        invalidateNotices()
                    }
                }
            }
        }
        viewModelScope.launch { session.restore() }
        viewModelScope.launch {
            workspace.state.collect { if (it.notice == Notice.SIGN_IN_REQUIRED) session.workspaceLost() }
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
                session.choose(session.state.value.selection.copy(section = target.destination))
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
            session.receive(intent?.dataString)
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
        enableEdgeToEdge()
        if (savedInstanceState == null) consumeShare(intent)
        setContent { FixtureSurface(model) }
    }
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        consumeShare(intent)
    }
    override fun onResume() { super.onResume(); model.cleanupExports() }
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
        enableEdgeToEdge()
        if (savedInstanceState == null || intent.action == TASK_NOTICE_ACTION) consumeShare(intent, true)
        setContent { FixtureSurface(model, model) }
    }
    override fun onResume() { super.onResume(); model.cleanupExports(); model.foreground() }
    override fun onNewIntent(intent: Intent) { super.onNewIntent(intent); consumeShare(intent, false) }
    private fun consumeShare(intent: Intent, cold: Boolean) {
        when (intent.action) {
            TASK_NOTICE_ACTION -> model.receiveTaskNotice(taskNoticeToken(intent))
            Intent.ACTION_SEND, Intent.ACTION_SEND_MULTIPLE -> model.receiveShare(intent, cold)
        }
        setIntent(Intent(this, SessionActivity::class.java))
    }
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
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val sessionState = native?.session?.state?.collectAsStateWithLifecycle()?.value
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
        sessionState, onChoose = { choice ->
            if (choice.section != sessionState.selection.section) workspace.closeSavedResult()
            native.session.choose(choice)
        },
        onStart = { native.session.start()?.let { start ->
            if (runCatching { approval.launch(fixtureBrowserIntent(context, start)) }.isFailure) native.session.cancel()
        } }, onCancel = native.session::cancel, onRetry = native::refreshSession,
        onSignOut = native::signOut, onReset = native.session::resetLocal,
        onOpenWeb = { webUnavailable = runCatching { context.startActivity(existingHomeBrowserIntent(sessionState.selection)) }.isFailure },
        webUnavailable = webUnavailable,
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
        model.dictated(if (result.resultCode == android.app.Activity.RESULT_OK)
            result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull() else null)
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
            model.voiceEpoch = workspace.currentEpoch()
            if (runCatching {
                    dictation.launch(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                        putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
                    })
                }.isFailure) {
                model.voiceEpoch = null
                model.deviceNotice.value = DeviceNotice.DICTATION_UNAVAILABLE
            }
        },
        artifactPreview = artifactPreview, artifactExportBusy = artifactExportBusy, onPreviewPage = model::previewPage,
        onSave = { model.prepareSave()?.let { intent -> if (runCatching { save.launch(intent) }.isFailure) model.saved(null) } },
        onShare = { model.handoff(context, ArtifactHandoff.SHARE) }, onOpen = { model.handoff(context, ArtifactHandoff.OPEN) },
        session = sessionControls,
    )
}
