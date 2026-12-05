package com.luch.mobile

import android.app.Application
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
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private class AndroidJournal(context: Context) : PendingJournal {
    private val preferences = context.getSharedPreferences("opaque-pending-ids", Context.MODE_PRIVATE)
    override fun ids(scope: String) = preferences.getStringSet(scope, emptySet()).orEmpty().filter(REQUEST_ID::matches).toSet()
    override fun add(scope: String, id: String) = preferences.edit().putStringSet(scope, ids(scope) + id).commit()
    override fun remove(scope: String, id: String) { preferences.edit().putStringSet(scope, ids(scope) - id).commit() }
}

internal enum class DeviceNotice { NONE, SAVED, SAVE_UNAVAILABLE, SHARE_UNAVAILABLE, DICTATION_UNAVAILABLE }
internal data class ImportTicket(val epoch: Long, val offer: ShareOffer)
private data class ExportTicket(val epoch: Long, val artifact: Artifact)

internal class FixtureViewModel(application: Application) : AndroidViewModel(application) {
    val workspace = Workspace(AndroidJournal(application))
    private val fixture = FixtureHome()
    val import = MutableStateFlow<ImportTicket?>(null)
    val deviceNotice = MutableStateFlow(DeviceNotice.NONE)
    var pickerEpoch: Long? = null
    var voiceEpoch: Long? = null
    private var export: ExportTicket? = null

    init { switchAccount("fixture-a") }

    fun switchAccount(name: String?) {
        workspace.disconnect()
        pickerEpoch = null
        voiceEpoch = null
        export = null
        import.value = null
        deviceNotice.value = DeviceNotice.NONE
        clearLocalExports(getApplication())
        if (name != null) viewModelScope.launch { workspace.connect(fixture.gateway(name)) }
    }

    fun offer(intent: Intent) {
        import.value = shareOffer(intent)?.let { ImportTicket(workspace.currentEpoch(), it) }
    }

    fun acceptOffer() {
        val ticket = import.value ?: return
        import.value = null
        if (ticket.epoch != workspace.currentEpoch() || workspace.state.value.account == null) return
        ticket.offer.text?.let { workspace.appendSharedText(ticket.epoch, it) }
        if (ticket.offer.uris.isNotEmpty()) stage(ticket.epoch, ticket.offer.uris)
    }

    fun picked(uris: List<Uri>) {
        val e = pickerEpoch ?: return
        pickerEpoch = null
        if (uris.isNotEmpty()) stage(e, uris)
    }

    private fun stage(e: Long, uris: List<Uri>) = viewModelScope.launch {
        val items = withContext(Dispatchers.IO) {
            val resolver = getApplication<Application>().contentResolver
            uris.distinct().mapNotNull { selectedAttachment(resolver, it) }
        }
        workspace.stageAttachments(e, items)
    }

    fun dictated(text: String?) {
        val e = voiceEpoch ?: return
        voiceEpoch = null
        text?.let { workspace.appendSharedText(e, it) }
    }

    fun prepareSave(): String? {
        val e = workspace.currentEpoch()
        val artifact = workspace.currentArtifact(e) ?: return null
        export = ExportTicket(e, artifact)
        return artifact.filename
    }

    fun saved(uri: Uri?) {
        val ticket = export ?: return
        export = null
        val current = workspace.currentArtifact(ticket.epoch)
        if (uri == null || current?.jobId != ticket.artifact.jobId || current.localSha256 != ticket.artifact.localSha256) return
        viewModelScope.launch {
            val success = withContext(Dispatchers.IO) {
                runCatching { saveArtifact(getApplication<Application>().contentResolver, uri, ticket.artifact) }.isSuccess
            }
            if (workspace.currentEpoch() == ticket.epoch) deviceNotice.value =
                if (success) DeviceNotice.SAVED else DeviceNotice.SAVE_UNAVAILABLE
        }
    }

    fun share(context: Context) {
        val e = workspace.currentEpoch()
        val artifact = workspace.currentArtifact(e) ?: return
        viewModelScope.launch {
            val prepared = withContext(Dispatchers.IO) {
                runCatching { prepareArtifactShare(getApplication(), artifact) }.getOrNull()
            }
            val current = workspace.currentArtifact(e)
            if (current?.jobId != artifact.jobId || current.localSha256 != artifact.localSha256) {
                prepared?.discard()
                return@launch
            }
            if (prepared == null || runCatching {
                    context.startActivity(Intent.createChooser(prepared.intent, null))
                }.isFailure) {
                prepared?.discard()
                deviceNotice.value = DeviceNotice.SHARE_UNAVAILABLE
            }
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
    private fun consumeShare(intent: Intent) {
        model.offer(intent)
        // Rotation/recreation cannot silently replay a share.
        setIntent(Intent(this, FixtureActivity::class.java))
    }
}

@Composable
private fun FixtureSurface(model: FixtureViewModel) {
    val workspace = model.workspace
    val state by workspace.state.collectAsStateWithLifecycle()
    val offered by model.import.collectAsStateWithLifecycle()
    val deviceNotice by model.deviceNotice.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val photos = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        model.picked(listOfNotNull(uri))
    }
    val documents = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { model.picked(it) }
    val dictation = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        model.dictated(if (result.resultCode == android.app.Activity.RESULT_OK)
            result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull() else null)
    }
    val save = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream")) { model.saved(it) }
    val pendingIds = state.history.filter { it.phase == ChatPhase.PENDING && it.canReadResult }.map { it.id }
    LaunchedEffect(lifecycle, workspace, state.epoch, pendingIds) {
        if (pendingIds.isEmpty()) return@LaunchedEffect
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
        state = state, workspace = workspace, offered = offered?.offer, deviceNotice = deviceNotice,
        onAccount = model::switchAccount, onAcceptShare = model::acceptOffer, onDiscardShare = { model.import.value = null },
        onPhotos = {
            model.pickerEpoch = workspace.currentEpoch()
            photos.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageAndVideo))
        },
        onFiles = {
            model.pickerEpoch = workspace.currentEpoch()
            documents.launch(arrayOf("*/*"))
        },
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
        onSave = { model.prepareSave()?.let { save.launch(it) } }, onShare = { model.share(context) },
    )
}
