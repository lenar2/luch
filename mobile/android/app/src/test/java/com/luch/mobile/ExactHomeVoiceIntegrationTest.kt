package com.luch.mobile

import kotlinx.coroutines.runBlocking
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test

/** Unchanged original PR35 server and SQLite with two M7-only synthetic owners. No model invocation. */
class ExactHomeVoiceIntegrationTest {
    @Test fun exactOwnedTerminalReadForVoiceFromRecentAndOldDetailNeverExecutesOrCrossesOwner() = runBlocking {
        val raw = System.getenv("LUCH_TEST_HOME_URL")
        assumeTrue("Set LUCH_TEST_HOME_URL from exact fixture runner", raw != null)
        val url = raw!!.toHttpUrl()
        val paths = mutableListOf<String>()
        fun api(owner: Char): HomeApi {
            val cookie = Cookie.Builder().name("luch_home_sid").value(owner.toString().repeat(48)).hostOnlyDomain("127.0.0.1").path("/home").build()
            val base = HomeHttpTransport.loopbackFixture(url, OkHttpClient.Builder().cookieJar(object : CookieJar {
                override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) = Unit
                override fun loadForRequest(url: HttpUrl) = if (cookie.matches(url)) listOf(cookie) else emptyList()
            }).build())
            return HomeApi(object : HomeTransport by base {
                override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse {
                    paths += "$owner:$path"
                    return base.exchange(path, json, csrf, limit)
                }
            })
        }
        val owner = api('9')
        val proof = voiceProof("fixture-9"); val binding = voiceBinding(proof)
        val w = Workspace(MemoryJournal())
        w.connect(PrincipalGateway(owner, proof), binding)
        assertEquals(20, w.state.value.history.size)
        val recent = w.state.value.history.maxBy { it.createdSeconds }
        val recentTicket = w.answerTicket(recent.id, AnswerSurface.HISTORY, HomeLocale.RU)!!
        assertEquals("M7 recent saved reply 20", w.readAnswerForSpeech(recentTicket))

        val saved = "Сохранённый точный ответ M7 🌿\nExact saved answer."
        val target = TaskObservation(ResultKind.CHAT, "9".repeat(32), ObservedPhase.COMPLETED,
            "9648b9b6-bb07-4d58-ae8a-5e378c7cc2e6", sha256(saved.encodeToByteArray()))
        assertTrue(w.state.value.history.none { it.id == target.id })
        assertTrue(w.openSavedResult(binding.scope, target))
        val ticket = w.answerTicket(target.id, AnswerSurface.DETAIL, HomeLocale.RU)!!
        val reread = w.readAnswerForSpeech(ticket)
        assertEquals(saved, reread); assertEquals(sha256(saved.encodeToByteArray()), ticket.replyHash)
        val engine = RecordedSpeechOutput(); val playback = AnswerPlayback(w::matchesAnswer) { engine }
        val run = playback.request(ticket)!!; playback.verified(run, reread!!)
        engine.events.ready(20)
        while (playback.state.value.active) engine.events.done(engine.utterances.last().first)
        assertEquals(saved, engine.utterances.joinToString("") { it.second })
        val exported = mutableListOf<Pair<AnswerExportAction, String>>()
        val exports = AnswerExportGate(w::matchesAnswer)
        for (action in AnswerExportAction.entries) {
            exports.finish(exports.begin(ticket, action)!!, w.readVerifiedAnswer(ticket)) { kind, body -> exported += kind to body }
        }
        assertEquals(listOf(AnswerExportAction.COPY to saved, AnswerExportAction.SHARE to saved), exported)
        val other = api('0'); other.account()
        try { other.savedChat(target); fail("another owner's saved reply") }
        catch (x: HttpFailure) { assertEquals(404, x.status) }
        val revoker = api('9'); revoker.account(); revoker.logout()
        exports.finish(exports.begin(ticket, AnswerExportAction.SHARE)!!, w.readVerifiedAnswer(ticket)) { _, _ -> fail("revoked export") }
        assertNull(w.state.value.account); assertFalse(w.matchesAnswer(ticket)); assertEquals(AnswerExportState(), exports.state.value)
        assertTrue(other.account().coreReady)
        assertTrue(paths.none { it.endsWith("/send") || it.endsWith("/cancel") })
        assertEquals(6, paths.count { it == "9:home/api/core/chats/result" })
    }
}
