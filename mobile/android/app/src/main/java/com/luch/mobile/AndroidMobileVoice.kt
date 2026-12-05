package com.luch.mobile

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import androidx.activity.ComponentActivity
import androidx.activity.addCallback
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import java.util.Locale

/** ActivityResult protocol: deliberately final-only. The installed recognition app controls
 * the mic/its own permissions and service settings. PREFER_OFFLINE is only a provider hint. */
internal fun systemDictationIntent(locale: HomeLocale) = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
    putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
    putExtra(RecognizerIntent.EXTRA_LANGUAGE, locale.speechLanguage())
    putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false)
    putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
    putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
}
internal fun recognitionOutcome(id: String, resultCode: Int, data: Intent?): DictationResult {
    if (resultCode != Activity.RESULT_OK) return DictationResult(id, when (resultCode) {
        Activity.RESULT_CANCELED -> DictationPhase.CANCELLED // OS may cancel/deny without distinguishing the reason
        RecognizerIntent.RESULT_NO_MATCH -> DictationPhase.NO_MATCH
        else -> DictationPhase.FAILED
    })
    return try {
        val text = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
        when {
            text.isNullOrBlank() -> DictationResult(id, DictationPhase.NO_MATCH)
            text.encodeToByteArray().size > VOICE_DRAFT_MAX -> DictationResult(id, DictationPhase.TOO_LONG)
            else -> DictationResult(id, DictationPhase.EDITABLE, text)
        }
    } catch (_: Exception) { DictationResult(id, DictationPhase.FAILED) }
}
internal fun dictationLaunchFailure(error: Exception) =
    if (error is SecurityException) DictationPhase.DENIED else DictationPhase.UNAVAILABLE
/** Only this process can admit a dialog; a recreated process cannot accept or relaunch an old ticket. */
internal object DictationAdmission {
    val active = MutableStateFlow<String?>(null)
    fun admit(id: String) = active.compareAndSet(null, id)
    fun release(id: String) { active.compareAndSet(id, null) }
}
private const val VOICE_ID = "luch-voice-id"
private const val VOICE_LOCALE = "luch-voice-locale"
private const val VOICE_RESULT = "luch-voice-result"
private const val VOICE_TEXT = "luch-voice-text"
internal fun dictationLaunch(context: Context, ticket: DictationTicket) = Intent(context, SystemDictationActivity::class.java).apply {
    putExtra(VOICE_ID, ticket.id)
    putExtra(VOICE_LOCALE, ticket.anchor.locale.wire)
}
internal fun dictationReturn(result: DictationResult) = Intent().apply {
    putExtra(VOICE_ID, result.id); putExtra(VOICE_RESULT, result.phase.name)
    if (result.text != null) putExtra(VOICE_TEXT, result.text)
}
internal fun parseDictationReturn(intent: Intent?): DictationResult? = runCatching {
    val id = intent?.getStringExtra(VOICE_ID) ?: return null
    require(REQUEST_ID.matches(id))
    DictationResult(id, DictationPhase.valueOf(intent.getStringExtra(VOICE_RESULT) ?: ""),
        intent.getStringExtra(VOICE_TEXT))
}.getOrNull()

/** Non-exported ID-tagging trampoline, not a recorder. It sends no draft, account or answer to
 * the recognizer. An OS cancellation, old ActivityResult or process death cannot submit text. */
class SystemDictationActivity : ComponentActivity() {
    private var ticket: String? = null
    private var ended = false
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val id = intent.getStringExtra(VOICE_ID)
        val locale = HomeLocale.entries.firstOrNull { it.wire == intent.getStringExtra(VOICE_LOCALE) }
        if (id == null || !REQUEST_ID.matches(id) || DictationAdmission.active.value != id || locale == null) {
            runCatching { finishActivity(RECOGNIZE) } // stale wrapper restored by Android, not a new invocation
            finish(); return
        }
        ticket = id
        onBackPressedDispatcher.addCallback(this) {
            runCatching { finishActivity(RECOGNIZE) }
            finishWith(DictationResult(id, DictationPhase.CANCELLED))
        }
        lifecycleScope.launch {
            DictationAdmission.active.collect {
                if (it != id && !ended) {
                    // Best effort to close the external system UI; LUCH has no background mic.
                    runCatching { finishActivity(RECOGNIZE) }
                    finishWith(DictationResult(id, DictationPhase.INTERRUPTED))
                }
            }
        }
        if (savedInstanceState == null) {
            try { startActivityForResult(systemDictationIntent(locale), RECOGNIZE) }
            catch (x: Exception) { finishWith(DictationResult(id, dictationLaunchFailure(x))) }
        }
        // Rotation restores the OS request. Never make another microphone invocation.
    }
    @Deprecated("OS activity result")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        val id = ticket ?: return
        if (requestCode == RECOGNIZE && !ended && DictationAdmission.active.value == id)
            finishWith(recognitionOutcome(id, resultCode, data))
    }
    private fun finishWith(result: DictationResult) {
        if (ended) return
        ended = true
        setResult(Activity.RESULT_OK, dictationReturn(result))
        finish()
    }
    companion object { private const val RECOGNIZE = 707 }
}

/** Never call setLanguage(), which may request an uninstalled voice's download. Prefer the
 * exact explicit locale, with another installed local voice of the same language as fallback. */
internal fun installedLocalVoice(voices: Set<Voice>, locale: HomeLocale): Voice? {
    val requested = Locale.forLanguageTag(locale.speechLanguage())
    return voices.filter { voice ->
        voice.locale.language == requested.language && !voice.isNetworkConnectionRequired &&
            TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED !in voice.features &&
            TextToSpeech.Engine.KEY_FEATURE_NETWORK_SYNTHESIS !in voice.features
    }.sortedWith(compareByDescending<Voice> { it.locale == requested }.thenByDescending { it.quality }
        .thenBy { it.latency }.thenBy { it.name }).firstOrNull()
}

/** Android's installed TTS engine only, no service call by LUCH, audio file or playback service.
 * Android advertises voice locality/installation; do not infer availability from an API stub. */
internal class AndroidSpeechOutput(private val context: Context) : SpeechOutput {
    private val ui = Handler(Looper.getMainLooper())
    private var tts: TextToSpeech? = null
    private var focus: AudioFocusRequest? = null
    private var closed = false
    override fun initialize(locale: HomeLocale, listener: SpeechEvents) {
        check(tts == null && !closed)
        // Post even if a provider reports init failure synchronously during construction.
        tts = TextToSpeech(context.applicationContext) { status -> ui.post {
            if (closed) return@post
            try {
            val engine = tts
            if (status != TextToSpeech.SUCCESS || engine == null) { listener.unavailable(); return@post }
            val voice = runCatching { installedLocalVoice(engine.voices.orEmpty(), locale) }.getOrNull()
            if (voice == null || runCatching {
                    engine.setVoice(voice) == TextToSpeech.SUCCESS &&
                        engine.voice?.let { installedLocalVoice(setOf(it), locale) != null && it.name == voice.name } == true
                }.getOrDefault(false).not()) { listener.unavailable(); return@post }
            val attrs = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
            val audio = context.getSystemService(AudioManager::class.java)
            val request = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                .setAudioAttributes(attrs).setOnAudioFocusChangeListener({ change ->
                    if (change < 0 && !closed) listener.error(null)
                }, ui).build()
            if (audio == null || audio.requestAudioFocus(request) != AudioManager.AUDIOFOCUS_REQUEST_GRANTED) {
                listener.unavailable(); return@post
            }
            focus = request
            if (engine.setAudioAttributes(attrs) != TextToSpeech.SUCCESS ||
                engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(id: String) { ui.post { if (!closed) listener.start(id) } }
                    override fun onDone(id: String) { ui.post { if (!closed) listener.done(id) } }
                    @Deprecated("Legacy engine callback")
                    override fun onError(id: String) { ui.post { if (!closed) listener.error(id) } }
                    override fun onError(id: String, errorCode: Int) { ui.post { if (!closed) listener.error(id) } }
                    override fun onStop(id: String, interrupted: Boolean) { ui.post { if (!closed) listener.error(id) } }
                }) != TextToSpeech.SUCCESS) {
                listener.unavailable(); return@post
            }
            listener.ready(TextToSpeech.getMaxSpeechInputLength())
            } catch (_: Exception) { if (!closed) listener.unavailable() }
        } }
    }
    override fun speak(text: String, id: String) = !closed &&
        tts?.speak(text, TextToSpeech.QUEUE_FLUSH, Bundle(), id) == TextToSpeech.SUCCESS
    override fun close() {
        if (closed) return
        closed = true
        tts?.let { engine -> runCatching { engine.stop() }; runCatching { engine.shutdown() } }
        tts = null
        focus?.let { runCatching { context.getSystemService(AudioManager::class.java)?.abandonAudioFocusRequest(it) } }
        focus = null
    }
}
