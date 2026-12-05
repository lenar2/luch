package com.luch.mobile

import org.junit.Assert.*
import org.junit.Test

internal class RecordedSpeechOutput : SpeechOutput {
    lateinit var events: SpeechEvents
    var locale: HomeLocale? = null
    val utterances = mutableListOf<Pair<String, String>>()
    var closed = 0
    var admit = true
    override fun initialize(locale: HomeLocale, listener: SpeechEvents) { this.locale = locale; events = listener }
    override fun speak(text: String, id: String): Boolean { utterances += id to text; return admit }
    override fun close() { closed++ }
}
internal fun answerVoiceTicket(text: String, locale: HomeLocale = HomeLocale.RU) = VoiceAnswerTicket(
    1, voiceBinding().scope, voiceBinding(), null, AnswerSurface.HISTORY,
    TaskObservation(ResultKind.CHAT, "b".repeat(32), ObservedPhase.COMPLETED,
        "b648b9b6-bb07-4d58-ae8a-5e378c7cc2e6", sha256(text.encodeToByteArray())),
    sha256(text.encodeToByteArray()), locale)

class VoicePlaybackTest {
    @Test fun exactUnicodeChunksAreBoundedAndDoNotCutSurrogateOrDropCharacters() {
        val answer = "Начало 🌿\nexact words " + "😀".repeat(50) + " \nконец"
        for (limit in listOf(2, 3, 10, 30, 4000)) {
            val chunks = speechChunks(answer, limit)
            assertEquals(answer, chunks.joinToString(""))
            assertTrue(chunks.all { it.length <= limit && !Character.isLowSurrogate(it.first()) &&
                !Character.isHighSurrogate(it.last()) })
        }
    }

    @Test fun verifiedSavedBodyPlaysExactlyOneSequentialUtteranceAndLateDoneCannotDuplicate() {
        val text = "Ответ 🌿 with spaces. ".repeat(20)
        val t = answerVoiceTicket(text)
        val engine = RecordedSpeechOutput()
        val p = AnswerPlayback({ it == t }) { engine }
        val generation = p.request(t)!!
        assertEquals(PlaybackPhase.PREPARING, p.state.value.phase); assertTrue(engine.utterances.isEmpty())
        p.verified(generation, text); assertEquals(HomeLocale.RU, engine.locale)
        engine.events.ready(21); engine.events.ready(21)
        assertEquals(1, engine.utterances.size)
        for ((i, chunk) in speechChunks(text, 21).withIndex()) {
            assertEquals(i + 1, engine.utterances.size)
            val (id, actual) = engine.utterances[i]
            assertEquals(chunk, actual)
            engine.events.start(id); assertEquals(PlaybackPhase.SPEAKING, p.state.value.phase)
            engine.events.done(id); engine.events.done(id)
        }
        assertEquals(text, engine.utterances.joinToString("") { it.second })
        assertEquals(PlaybackPhase.FINISHED, p.state.value.phase); assertEquals(1, engine.closed)
        p.verified(generation, text); assertEquals(1, engine.closed)
    }

    @Test fun missingEngineTimeoutMissingReadOrChangedBodyNeverStartSpeech() {
        val t = answerVoiceTicket("Saved exact")
        val engines = mutableListOf<RecordedSpeechOutput>()
        val p = AnswerPlayback({ it == t }) { RecordedSpeechOutput().also { engines += it } }
        var g = p.request(t)!!
        p.readFailed(g); assertEquals(PlaybackPhase.READ_UNAVAILABLE, p.state.value.phase); assertTrue(engines.isEmpty())
        g = p.request(t)!!; p.verified(g, "different")
        assertEquals(PlaybackPhase.READ_UNAVAILABLE, p.state.value.phase); assertTrue(engines.isEmpty())
        g = p.request(t)!!; p.verified(g, "Saved exact")
        engines.single().events.unavailable()
        assertEquals(PlaybackPhase.UNAVAILABLE, p.state.value.phase); assertEquals(1, engines.single().closed)
        g = p.request(t)!!; p.verified(g, "Saved exact"); p.timeout(g)
        assertEquals(PlaybackPhase.UNAVAILABLE, p.state.value.phase)
        engines.last().events.ready(4000)
        assertTrue(engines.all { it.utterances.isEmpty() && it.closed == 1 })
    }

    @Test fun stopNavigationLogoutAndSessionRevocationRejectOldCallbacksAndDoNotAutoResume() {
        val text = "Long saved answer for stop".repeat(40)
        val t = answerVoiceTicket(text); var visible = true
        val engines = mutableListOf<RecordedSpeechOutput>()
        val p = AnswerPlayback({ visible && it == t }) { RecordedSpeechOutput().also { engines += it } }
        var g = p.request(t)!!; p.verified(g, text); engines.last().events.ready(30)
        val first = engines.single(); val id = first.utterances.single().first
        first.events.start(id); p.stop()
        assertEquals(PlaybackPhase.STOPPED, p.state.value.phase); assertEquals(1, first.closed)
        first.events.done(id); first.events.start(id); assertEquals(1, first.utterances.size)
        g = p.request(t)!!; p.verified(g, text); engines.last().events.ready(30)
        visible = false; p.reconcile()
        assertEquals(PlaybackPhase.IDLE, p.state.value.phase); assertEquals(1, engines.last().closed)
        assertFalse(p.active(g)); assertNull(p.request(t))
        visible = true // no start on coming back to the same page or creating another controller
        assertEquals(PlaybackPhase.IDLE, p.state.value.phase)
        assertEquals(PlaybackPhase.IDLE, AnswerPlayback({ true }) { error("no engine") }.state.value.phase)
        assertEquals(2, engines.size)
    }

    @Test fun engineFailureAndAudioInterruptionCloseTheOnlyActiveOutput() {
        val text = "saved"; val t = answerVoiceTicket(text)
        val engine = RecordedSpeechOutput(); val p = AnswerPlayback({ true }) { engine }
        engine.admit = false; p.verified(p.request(t)!!, text); engine.events.ready(100)
        assertEquals(PlaybackPhase.FAILED, p.state.value.phase); assertEquals(1, engine.closed)
        val other = RecordedSpeechOutput(); val next = AnswerPlayback({ true }) { other }
        next.verified(next.request(t)!!, text); other.events.ready(100)
        other.events.error("unrelated"); assertEquals(PlaybackPhase.PREPARING, next.state.value.phase)
        other.events.error(null); assertEquals(PlaybackPhase.FAILED, next.state.value.phase); assertEquals(1, other.closed)
    }
}
