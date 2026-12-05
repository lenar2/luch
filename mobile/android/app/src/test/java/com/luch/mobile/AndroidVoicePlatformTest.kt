package com.luch.mobile

import android.Manifest
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioManager
import android.os.Looper
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.speech.tts.Voice
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowTextToSpeech
import java.util.Locale

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class AndroidVoicePlatformTest {
    @get:Rule val folder = TemporaryFolder()
    private val context get() = ApplicationProvider.getApplicationContext<Context>()

    @Test fun explicitSystemIntentContainsLanguageFinalOnlyOfflineHintAndNoCallerData() {
        for (language in HomeLocale.entries) {
            val intent = systemDictationIntent(language)
            assertEquals(RecognizerIntent.ACTION_RECOGNIZE_SPEECH, intent.action)
            assertEquals(language.speechLanguage(), intent.getStringExtra(RecognizerIntent.EXTRA_LANGUAGE))
            assertEquals(RecognizerIntent.LANGUAGE_MODEL_FREE_FORM, intent.getStringExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL))
            assertFalse(intent.getBooleanExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true))
            assertEquals(1, intent.getIntExtra(RecognizerIntent.EXTRA_MAX_RESULTS, -1))
            assertTrue(intent.getBooleanExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, false))
            assertEquals(5, intent.extras!!.keySet().size)
            assertNull(intent.data); assertNull(intent.clipData); assertNull(intent.component)
        }
        val pm = context.packageManager
        val permissions = pm.getPackageInfo(context.packageName, PackageManager.GET_PERMISSIONS).requestedPermissions.orEmpty()
        assertFalse(Manifest.permission.RECORD_AUDIO in permissions)
        assertFalse(Manifest.permission.INTERNET in permissions)
        assertFalse(pm.getActivityInfo(android.content.ComponentName(context, SystemDictationActivity::class.java), 0).exported)
    }

    @Test fun actualPrivateActivityTagsOnlyOneFinalAlternativeAndRefusesPreProcessDeathTicket() {
        val gate = DictationGate()
        val ticket = gate.begin(DictationAnchor(1, voiceBinding().scope, voiceBinding(), 2, null, HomeLocale.RU))!!
        assertTrue(DictationAdmission.admit(ticket.id))
        val launch = dictationLaunch(context, ticket)
        val controller = Robolectric.buildActivity(SystemDictationActivity::class.java, launch).setup()
        try {
            val shadow = shadowOf(controller.get())
            val os = shadow.nextStartedActivityForResult!!
            assertEquals(RecognizerIntent.ACTION_RECOGNIZE_SPEECH, os.intent.action)
            assertEquals("ru-RU", os.intent.getStringExtra(RecognizerIntent.EXTRA_LANGUAGE))
            assertFalse(os.intent.hasExtra("luch-voice-id"))
            shadow.callOnActivityResult(os.requestCode, Activity.RESULT_OK,
                Intent().putStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS, arrayListOf("один текст", "another alternative")))
            val result = parseDictationReturn(shadow.resultIntent)!!
            assertEquals(DictationResult(ticket.id, DictationPhase.EDITABLE, "один текст"), result)
            assertEquals("один текст", gate.accept(result, ticket.anchor, ""))
            assertNull(gate.accept(result, ticket.anchor, ""))
        } finally {
            DictationAdmission.release(ticket.id); controller.pause().stop().destroy()
        }
        val replaced = Robolectric.buildActivity(SystemDictationActivity::class.java, launch).setup()
        try {
            assertTrue(replaced.get().isFinishing)
            assertNull(shadowOf(replaced.get()).nextStartedActivityForResult)
        } finally { replaced.pause().stop().destroy() }
    }

    @Test fun systemCancellationNoMatchDeniedAndUnavailableAreHonest() {
        val id = requestId()
        val fake = Intent().putStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS, arrayListOf("do not insert"))
        assertEquals(DictationResult(id, DictationPhase.CANCELLED), recognitionOutcome(id, Activity.RESULT_CANCELED, fake))
        assertEquals(DictationPhase.NO_MATCH, recognitionOutcome(id, RecognizerIntent.RESULT_NO_MATCH, null).phase)
        assertEquals(DictationPhase.NO_MATCH, recognitionOutcome(id, Activity.RESULT_OK, null).phase)
        assertEquals(DictationPhase.FAILED, recognitionOutcome(id, RecognizerIntent.RESULT_NETWORK_ERROR, fake).phase)
        assertEquals(DictationPhase.DENIED, dictationLaunchFailure(SecurityException("synthetic denied")))
        assertEquals(DictationPhase.UNAVAILABLE, dictationLaunchFailure(ActivityNotFoundException("synthetic absent")))
        assertEquals(DictationPhase.TOO_LONG, recognitionOutcome(id, Activity.RESULT_OK,
            Intent().putStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS, arrayListOf("я".repeat(VOICE_DRAFT_MAX)))).phase)
    }

    @Test fun revokedAdmissionCancelsOsActivityAndCannotBeReused() {
        val gate = DictationGate(); val t = gate.begin(DictationAnchor(2, voiceBinding().scope, voiceBinding(), 3, null, HomeLocale.EN))!!
        assertTrue(DictationAdmission.admit(t.id))
        val c = Robolectric.buildActivity(SystemDictationActivity::class.java, dictationLaunch(context, t)).setup()
        try {
            assertNotNull(shadowOf(c.get()).nextStartedActivityForResult)
            DictationAdmission.release(t.id); shadowOf(Looper.getMainLooper()).idle()
            assertTrue(c.get().isFinishing)
            assertEquals(DictationPhase.INTERRUPTED, parseDictationReturn(shadowOf(c.get()).resultIntent)!!.phase)
        } finally { DictationAdmission.release(t.id); c.pause().stop().destroy() }
    }

    @Test fun systemDialogRotationDoesNotLaunchAgainAndCancelReturnsSameOneShotTicket() {
        val gate = DictationGate(); val t = gate.begin(DictationAnchor(3, voiceBinding().scope, voiceBinding(), 4, null, HomeLocale.EN))!!
        assertTrue(DictationAdmission.admit(t.id))
        val c = Robolectric.buildActivity(SystemDictationActivity::class.java, dictationLaunch(context, t)).setup()
        try {
            val os = shadowOf(c.get()).nextStartedActivityForResult!!
            c.recreate()
            val shadow = shadowOf(c.get())
            assertNull(shadow.nextStartedActivityForResult)
            shadow.callOnActivityResult(os.requestCode, Activity.RESULT_CANCELED, null)
            val result = parseDictationReturn(shadow.resultIntent)!!
            assertEquals(DictationResult(t.id, DictationPhase.CANCELLED), result)
            assertNull(gate.accept(result, t.anchor, "unchanged"))
            assertEquals(DictationPhase.CANCELLED, gate.phase.value)
        } finally { DictationAdmission.release(t.id); c.pause().stop().destroy() }
    }

    @Test fun installedVoiceSelectionRejectsWrongLanguageNetworkAndDownloadRequired() {
        fun voice(name: String, lang: String, network: Boolean = false, features: Set<String> = emptySet(), quality: Int = 300) =
            Voice(name, Locale.forLanguageTag(lang), quality, 300, network, features)
        val russian = voice("ru", "ru-RU"); val english = voice("us", "en-US")
        val otherEnglish = voice("gb", "en-GB", quality = 500)
        val badNetwork = voice("net", "ru-RU", network = true, quality = 500)
        val badDownload = voice("missing", "ru-RU", features = setOf(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED), quality = 500)
        val options = setOf(russian, english, otherEnglish, badNetwork, badDownload)
        assertEquals(russian, installedLocalVoice(options, HomeLocale.RU))
        assertEquals(english, installedLocalVoice(options, HomeLocale.EN))
        assertEquals(otherEnglish, installedLocalVoice(setOf(otherEnglish), HomeLocale.EN))
        assertNull(installedLocalVoice(setOf(badNetwork, badDownload, english), HomeLocale.RU))
        assertNull(installedLocalVoice(emptySet(), HomeLocale.EN))
    }

    @Test fun frameworkTtsAdapterSelectsLocalRuAndFlushesExactTextThenStopsAndShutsDownWithoutFile() {
        val local = Voice("local-ru", Locale.forLanguageTag("ru-RU"), 300, 300, false, emptySet())
        ShadowTextToSpeech.addVoice(local)
        val audio = context.getSystemService(AudioManager::class.java)
        shadowOf(audio).setNextFocusRequestResponse(AudioManager.AUDIOFOCUS_REQUEST_GRANTED)
        val output = AndroidSpeechOutput(context)
        val starts = mutableListOf<String>(); var max = 0; var unavailable = false
        val events = object : SpeechEvents {
            override fun ready(maxChars: Int) { max = maxChars }
            override fun start(id: String) { starts += id }
            override fun done(id: String) {}
            override fun error(id: String?) { fail("Unexpected framework error") }
            override fun unavailable() { unavailable = true }
        }
        output.initialize(HomeLocale.RU, events)
        val engine = shadowOf(ShadowTextToSpeech.getLastTextToSpeechInstance())
        try {
            engine.onInitListener.onInit(TextToSpeech.SUCCESS)
            shadowOf(Looper.getMainLooper()).idle()
            assertFalse(unavailable); assertTrue(max >= 2); assertEquals(local, engine.currentVoice)
            assertTrue(output.speak("Точный сохранённый ответ 🌿", "synthetic-utterance"))
            shadowOf(Looper.getMainLooper()).idle()
            assertEquals("Точный сохранённый ответ 🌿", engine.lastSpokenText)
            assertEquals(TextToSpeech.QUEUE_FLUSH, engine.queueMode)
            assertNull(engine.lastSynthesizeToFile)
        } finally { output.close() }
        assertTrue(engine.isStopped); assertTrue(engine.isShutdown)
        assertNotNull(shadowOf(audio).lastAbandonedAudioFocusRequest)
        assertFalse(output.speak("not spoken after stop", "stale"))
    }

    @Test fun encryptedEditableDraftRoundTripsAndCorruptionWrongContextOrLostKeyCannotRead() {
        val path = folder.newFolder().resolve("draft.bin"); val keys = JcaSessionKeys()
        val owner = voiceBinding(); val record = VoiceDraftRecord(owner, "Приватный синтетический текст 🌿", HomeLocale.RU, true)
        val vault = EncryptedVoiceDraft(path, keys, "test-app")
        assertNull(vault.read()); vault.write(record)
        val encrypted = path.readBytes()
        assertFalse(encrypted.toString(Charsets.ISO_8859_1).contains(record.text))
        assertEquals(record, EncryptedVoiceDraft(path, keys, "test-app").read())
        vault.write(record); assertFalse(encrypted.contentEquals(path.readBytes()))
        assertTrue(runCatching { EncryptedVoiceDraft(path, keys, "wrong-app").read() }.isFailure)
        path.writeBytes(encrypted.copyOf().apply { this[lastIndex] = (this[lastIndex].toInt() xor 1).toByte() })
        assertTrue(runCatching { vault.read() }.isFailure)
        path.writeBytes(encrypted); keys.erase()
        assertTrue(runCatching { vault.read() }.isFailure)
        assertTrue(vault.erase()); assertNull(vault.read()); assertFalse(path.exists())
    }
}
