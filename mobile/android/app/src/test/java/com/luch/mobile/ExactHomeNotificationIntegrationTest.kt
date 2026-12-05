package com.luch.mobile

import kotlinx.coroutines.runBlocking
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

/** Unchanged PR35 Home HTTP/SQLite, subject-bound native byte verifier, separate synthetic E/F accounts. */
class ExactHomeNotificationIntegrationTest {
    @get:Rule val folder = TemporaryFolder()
    private fun transport(url: HttpUrl, owner: Char): HomeTransport {
        val cookie = Cookie.Builder().name("luch_home_sid").value(owner.toString().repeat(48)).hostOnlyDomain("127.0.0.1").path("/home").build()
        return HomeHttpTransport.loopbackFixture(url, OkHttpClient.Builder().cookieJar(object : CookieJar {
            override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) = Unit
            override fun loadForRequest(url: HttpUrl) = if (cookie.matches(url)) listOf(cookie) else emptyList()
        }).build()) // unchanged historical PR35 edge; canonical current origin is separately wire-tested
    }

    @Test fun actualObservedFileTransitionAndColdDirectSavedResultReadsBeyondRecentHistoryWithoutRerun() = runBlocking {
        val raw = System.getenv("LUCH_TEST_HOME_URL")
        assumeTrue("Set LUCH_TEST_HOME_URL using exact fixture runner", raw != null)
        val url = raw!!.toHttpUrl()
        val proof = SessionProof(HomePrincipal(LUCH_ISSUER, "fixture-subject-e", "fixture-user-e"),
            "fixture-e", "fixture-mobile-session-e", 1, 2000000000)
        val binding = NoticeBinding.verified(proof)!!
        val root = folder.newFolder()
        val journal = File(root, "notice.json")
        val os = RecordedNotificationPlatform()
        val paths = mutableListOf<String>()
        fun api(owner: Char): HomeApi {
            val base = transport(url, owner)
            return HomeApi(object : HomeTransport by base {
                override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse {
                    paths += "$owner:$path"
                    return base.exchange(path, json, csrf, limit)
                }
            })
        }
        fun newMobile(): Pair<Workspace, TaskNoticeCoordinator> {
            val n = TaskNoticeCoordinator(NoticeBook(FileNoticeJournal(journal)), os)
            n.activate(binding, HomeLocale.RU)
            return Workspace(MemoryJournal(), taskJournal = FileTaskJournal(File(root, "tasks"))).apply {
                onTaskObservation = { _, scope, observations ->
                    assertEquals(binding.scope, scope); n.observe(binding, observations, HomeLocale.RU)
                }
            } to n
        }
        val fileId = "e348b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
        val (first, _) = newMobile()
        first.connect(PrincipalGateway(api('e'), proof))
        assertEquals(NativeTaskPhase.DISPATCHED, first.state.value.nativeTasks.entries.single().phase)
        assertTrue(os.attempts.isEmpty())
        first.refreshTasks()
        val posted = os.attempts.single().first
        assertEquals(nativeObservation(fileId, ObservedPhase.COMPLETED, file = true), posted.observation)
        first.refreshTasks(); assertEquals(1, os.attempts.size)
        val (restored, n) = newMobile()
        val e = api('e'); restored.connect(PrincipalGateway(e, proof))
        assertTrue(restored.state.value.jobs.isEmpty())
        assertEquals(posted.observation, n.resolve(binding, posted.token))
        restored.openSavedResult(binding.scope, posted.observation)
        val bytes = byteArrayOf(0) + "exact Home fixture file\n".encodeToByteArray() + byteArrayOf(-1)
        assertEquals(ResultViewPhase.FILE, restored.state.value.openedResult!!.phase)
        assertEquals("Отчёт.bin", restored.state.value.artifact!!.filename); assertArrayEquals(bytes, restored.state.value.artifact!!.bytes())
        assertEquals(sha256(bytes), restored.state.value.artifact!!.localSha256)
        // A previously saved Home request older than the bounded 20-row history is still an exact result read.
        val reply = "Saved exact Home M5 reply"
        val chat = TaskObservation(ResultKind.CHAT, "e".repeat(32), ObservedPhase.COMPLETED,
            "e648b9b6-bb07-4d58-ae8a-5e378c7cc2e6", sha256(reply.encodeToByteArray()))
        assertEquals(20, restored.state.value.history.size)
        assertTrue(restored.state.value.history.none { it.id == chat.id })
        restored.openSavedResult(binding.scope, chat)
        assertEquals(ResultViewPhase.CHAT, restored.state.value.openedResult!!.phase)
        assertEquals(reply, restored.state.value.openedResult!!.chat!!.reply)
        val f = api('f'); f.account()
        try { f.savedChat(chat); fail("foreign reply exposed") } catch (x: HttpFailure) { assertEquals(404, x.status) }
        try { f.artifact(fileId); fail("foreign file exposed") } catch (x: HttpFailure) { assertEquals(404, x.status) }
        restored.openSavedResult(binding.scope, chat.copy(id = "f".repeat(32)))
        assertEquals(ResultViewPhase.UNAVAILABLE, restored.state.value.openedResult!!.phase); assertNull(restored.state.value.artifact)
        e.logout()
        restored.openSavedResult(binding.scope, chat)
        assertNull(restored.state.value.openedResult); assertNull(restored.state.value.account)
        assertEquals(Notice.SIGN_IN_REQUIRED, restored.state.value.notice)
        assertTrue(f.account().coreReady)
        assertEquals(1, os.attempts.size)
        assertTrue(paths.none { it.endsWith("/send") || it.endsWith("/cancel") })
        assertEquals(1, paths.count { it == "e:home/api/core/artifacts/$fileId" })
    }
}
