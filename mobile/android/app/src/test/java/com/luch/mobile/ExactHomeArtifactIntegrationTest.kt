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
import java.io.IOException

/** Original PR35 HTTP/SQLite and Core native byte receipt verifier, no external provider. */
class ExactHomeArtifactIntegrationTest {
    @get:Rule val folder = TemporaryFolder()
    private fun transport(url: HttpUrl, owner: Char): HomeTransport {
        val cookie = Cookie.Builder().name("luch_home_sid").value(owner.toString().repeat(48)).hostOnlyDomain("127.0.0.1").path("/home").build()
        return HomeHttpTransport.loopbackFixture(url, OkHttpClient.Builder().cookieJar(object : CookieJar {
            override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) = Unit
            override fun loadForRequest(url: HttpUrl) = if (cookie.matches(url)) listOf(cookie) else emptyList()
        }).build()) // original immutable owner checkout has its historical Origin
    }
    @Test fun exactOwnedPngPdfOfficeTextAndUnknownBytesLostResponseAndRestartSameVerifiedUuid() = runBlocking {
        val raw = System.getenv("LUCH_TEST_HOME_URL")
        assumeTrue("Set LUCH_TEST_HOME_URL through exact loopback fixture runner", raw != null)
        val url = raw!!.toHttpUrl()
        val proof = SessionProof(HomePrincipal(LUCH_ISSUER, "fixture-subject-7", "fixture-user-7"),
            "fixture-7", "fixture-mobile-session-7", 1, 2000000000)
        val binding = NoticeBinding.verified(proof)!!
        val root = folder.newFolder(); val journal = File(root, "selected.json")
        val paths = mutableListOf<String>()
        val samples = sharedArtifactSamples()
        val png = samples.single { it.key == "png" }
        val pngId = png.id("fixture-7")
        var lost = false
        fun api(owner: Char, lose: Boolean = false): HomeApi {
            val base = transport(url, owner)
            return HomeApi(object : HomeTransport by base {
                override suspend fun exchange(path: String, json: ByteArray?, csrf: String?, limit: Int): WireResponse {
                    paths += "$owner:$path"
                    val response = base.exchange(path, json, csrf, limit)
                    if (lose && path.endsWith(pngId) && !lost) {
                        assertEquals(200, response.status); lost = true
                        throw IOException("synthetic acknowledgement lost after exact verified artifact response")
                    }
                    return response
                }
            })
        }
        fun fresh() = Workspace(MemoryJournal(), artifactJournal = FileArtifactJournal(journal))
        val first = fresh()
        first.connect(PrincipalGateway(api('7', true), proof), binding)
        assertEquals(samples.size, first.state.value.jobs.size)
        for (sample in samples.filter { it.key != "png" }) {
            val id = sample.id("fixture-7")
            assertTrue(first.openArtifactDetail(id))
            val file = first.state.value.artifact!!
            assertEquals(id, file.jobId); assertEquals(sample.filename, file.filename)
            assertArrayEquals(sample.data, file.bytes()); assertEquals(sha256(sample.data), file.localSha256)
            assertEquals(ResultViewPhase.FILE, first.state.value.openedResult!!.phase)
            assertTrue(first.authorizeArtifact(first.artifactTicket()!!))
            first.closeSavedResult()
        }
        first.openArtifactDetail(pngId)
        assertTrue(lost); assertNull(first.state.value.artifact)
        assertEquals(ArtifactMemo(pngId), FileArtifactJournal(journal).read()!!.memo)
        val seven = api('7')
        val restored = fresh(); restored.connect(PrincipalGateway(seven, proof), binding)
        assertTrue(restored.state.value.jobs.isEmpty()); assertNull(restored.state.value.artifact)
        assertEquals(pngId, restored.state.value.artifactSelection!!.jobId)
        restored.resumeArtifact()
        val same = restored.state.value.artifact!!
        assertEquals(pngId, same.jobId); assertArrayEquals(png.data, same.bytes()); assertEquals(png.filename, same.filename)
        assertEquals(ArtifactStamp.of(same), FileArtifactJournal(journal).read()!!.memo.stamp)
        val ticket = restored.artifactTicket()!!
        assertTrue(restored.authorizeArtifact(ticket))
        val eight = api('8'); eight.account()
        try { eight.artifact(pngId); fail("foreign bytes") } catch (x: HttpFailure) { assertEquals(404, x.status) }
        val own = eight.artifact(png.id("fixture-8")); assertArrayEquals(png.data, own.bytes())
        seven.logout()
        assertFalse(restored.authorizeArtifact(ticket)); assertNull(restored.state.value.artifact); assertNull(restored.state.value.account)
        assertTrue(eight.account().coreReady)
        assertEquals(2, paths.count { it == "7:home/api/core/artifacts/$pngId" })
        assertEquals(7, paths.count { it.startsWith("7:home/api/core/artifacts/") })
        assertTrue(paths.none { it.endsWith("/send") || it.endsWith("/cancel") || it.endsWith("/chats/result") || it.contains("?") })
    }
}
