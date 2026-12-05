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

/** Actual unchanged PR35 Home HTTP/SQLite handlers (six task functions match installed AWS), synthetic Core only. */
class ExactHomeTaskIntegrationTest {
    @get:Rule val folder = TemporaryFolder()
    private fun transport(url: HttpUrl, owner: Char): HomeTransport {
        val cookie = Cookie.Builder().name("luch_home_sid").value(owner.toString().repeat(48)).hostOnlyDomain("127.0.0.1").path("/home").build()
        return HomeHttpTransport.loopbackFixture(url, OkHttpClient.Builder().cookieJar(object : CookieJar {
            override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) = Unit
            override fun loadForRequest(url: HttpUrl) = if (cookie.matches(url)) listOf(cookie) else emptyList()
        }).build())
    }
    private fun proof(owner: Char) = SessionProof(HomePrincipal(LUCH_ISSUER, "fixture-subject-$owner", "fixture-user-$owner"),
        "fixture-$owner", "fixture-mobile-session-$owner", 1, 2000000000)
    private fun task(owner: Char, index: Int) = "$owner${index}48b9b6-bb07-4d58-ae8a-5e378c7cc2e6"

    @Test fun exactExistingHomeCancelStatusLostReceiptAndForeignAccountRecovery() = runBlocking {
        val raw = System.getenv("LUCH_TEST_HOME_URL")
        assumeTrue("Set LUCH_TEST_HOME_URL via the exact loopback fixture runner", raw != null)
        val url = raw!!.toHttpUrl(); val root = folder.newFolder()
        fun newWorkspace() = Workspace(MemoryJournal(), taskJournal = FileTaskJournal(root))
        fun gateway(owner: Char) = PrincipalGateway(HomeApi(transport(url, owner)), proof(owner))
        fun Workspace.entry(id: String) = state.value.nativeTasks.entries.single { it.id == id }
        val w = newWorkspace(); w.connect(gateway('c'))
        val normal = task('c', 1); val lost = task('c', 2); val claimed = task('c', 3); val done = task('c', 4)
        assertEquals(4, w.state.value.nativeTasks.entries.size)
        assertTrue(w.state.value.nativeTasks.canCancel)
        w.cancelTask(normal); w.cancelTask(normal)
        assertEquals(NativeTaskPhase.CANCELLED, w.entry(normal).phase)
        assertEquals(CancelKind.CANCELLED, w.entry(normal).memo!!.cancel!!.receipt!!.kind)
        w.cancelTask(lost) // exact core adapter converts a lost provider receipt after commit into HTTP503
        assertEquals(CancelKind.UNCONFIRMED, w.entry(lost).memo!!.cancel!!.receipt!!.kind)
        assertEquals(NativeTaskPhase.UNKNOWN, w.entry(lost).phase)
        val restarted = newWorkspace(); restarted.connect(gateway('c'))
        assertEquals(NativeTaskPhase.CANCELLED, restarted.entry(lost).phase)
        assertEquals(TaskReadback.TERMINAL, restarted.entry(lost).memo!!.cancel!!.readback)
        assertEquals(CancelKind.UNCONFIRMED, restarted.entry(lost).memo!!.cancel!!.receipt!!.kind)
        restarted.cancelTask(lost) // cannot repeat a terminal task
        restarted.cancelTask(claimed); assertEquals(CancelKind.CLAIMED, restarted.entry(claimed).memo!!.cancel!!.receipt!!.kind)
        assertEquals(NativeTaskPhase.UNKNOWN, restarted.entry(claimed).phase)
        restarted.cancelTask(done); assertEquals(CancelKind.ALREADY_DONE, restarted.entry(done).memo!!.cancel!!.receipt!!.kind)
        assertEquals(NativeTaskPhase.FINISHED, restarted.entry(done).phase)
        restarted.refreshTasks(); assertEquals(NativeTaskPhase.COMPLETED, restarted.entry(done).phase)
        assertEquals(NativeTaskPhase.CANCELLED, restarted.entry(normal).phase)
        assertTrue(restarted.state.value.history.isEmpty()) // no model/chat work was replayed
        val other = newWorkspace(); other.connect(gateway('d'))
        assertTrue(other.state.value.nativeTasks.entries.all { it.id.startsWith('d') }); other.cancelTask(normal)
        val directForeign = transport(url, 'd').exchange("home/api/core/native-jobs/cancel", """{"jobId":"$normal"}""".encodeToByteArray(), "fixture-csrf-d", 16384)
        assertEquals(404, directForeign.status); assertFalse(directForeign.bytes.decodeToString().contains(normal))
        // Existing session-scoped logout invalidates C while D remains connected; stale C view cannot be retained.
        val logout = HomeApi(transport(url, 'c')); logout.account(); logout.logout(); restarted.refreshTasks()
        assertNull(restarted.state.value.account); assertTrue(restarted.state.value.nativeTasks.entries.isEmpty())
        assertEquals(Notice.SIGN_IN_REQUIRED, restarted.state.value.notice)
        other.refreshTasks(); assertTrue(other.state.value.nativeTasks.entries.all { it.id.startsWith('d') })
    }
}
