package com.luch.mobile

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.io.IOException

class ArtifactRecoveryTest {
    @get:Rule val folder = TemporaryFolder()
    private val proofA = noticeProof().copy(username = "fixture-a")
    private val proofB = noticeProof("b").copy(username = "fixture-b")
    private val bindA = NoticeBinding.verified(proofA)!!
    private val bindB = NoticeBinding.verified(proofB)!!
    private fun fixtureProof(g: MobileGateway, proof: SessionProof = proofA) = PrincipalGateway(g, proof)
    private fun journalFile() = File(folder.newFolder(), "artifact.json")

    @Test fun lostResponsePersistsExactIdAndColdVerifiedReopenWorksOutsideRecentList() = runTest {
        val disk = journalFile(); val fixture = FixtureHome(); val source = fixture.gateway("fixture-a")
        val lost = object : MobileGateway by source {
            override suspend fun artifact(jobId: String): Artifact {
                source.artifact(jobId); throw IOException("synthetic response interrupted")
            }
        }
        val first = Workspace(MemoryJournal(), artifactJournal = FileArtifactJournal(disk))
        first.connect(fixtureProof(lost), bindA)
        val id = first.state.value.jobs.single().id
        first.openArtifactDetail(id)
        assertNull(first.state.value.artifact)
        assertEquals(ResultViewPhase.UNAVAILABLE, first.state.value.openedResult!!.phase)
        assertEquals(ArtifactResume(bindA, ArtifactMemo(id)), FileArtifactJournal(disk).read())
        val base = fixture.gateway("fixture-a")
        val hidden = object : MobileGateway by base {
            override suspend fun jobs() = JobsPage(emptyList(), true, sources = mapOf("companion" to JobSource(true, true)))
        }
        val next = Workspace(MemoryJournal(), artifactJournal = FileArtifactJournal(disk))
        next.connect(fixtureProof(hidden), bindA)
        assertTrue(next.state.value.jobs.isEmpty()); assertNull(next.state.value.artifact)
        assertEquals(id, next.state.value.artifactSelection!!.jobId)
        assertTrue(next.resumeArtifact())
        val actual = next.state.value.artifact!!
        assertEquals(id, actual.jobId); assertArrayEquals("Synthetic artifact for fixture-a\n".encodeToByteArray(), actual.bytes())
        assertEquals(ArtifactStamp.of(actual), FileArtifactJournal(disk).read()!!.memo.stamp)
        val record = disk.readText()
        assertFalse(record.contains(actual.filename) || record.contains("Synthetic artifact") || record.contains(proofA.sessionId))
        assertEquals(2, fixture.artifactReads); assertEquals(0, fixture.sends)
    }

    @Test fun sameUuidChangedBytesOrNameDoNotOverwritePreviousVerifiedEqualityStamp() = runTest {
        val disk = journalFile(); val fixture = FixtureHome(); val base = fixture.gateway("fixture-a")
        var changed = 0
        val gateway = object : MobileGateway by base {
            override suspend fun artifact(jobId: String): Artifact {
                val old = base.artifact(jobId)
                return when (changed) {
                    1 -> Artifact(old.jobId, old.filename, old.bytes() + byteArrayOf(1))
                    2 -> Artifact(old.jobId, "different.txt", old.bytes())
                    else -> old
                }
            }
        }
        val w = Workspace(MemoryJournal(), artifactJournal = FileArtifactJournal(disk)); w.connect(fixtureProof(gateway), bindA)
        val id = w.state.value.jobs.single().id; w.openArtifactDetail(id)
        val expected = FileArtifactJournal(disk).read()!!
        w.closeSavedResult()
        for (mode in 1..2) {
            changed = mode; w.resumeArtifact()
            assertNull(w.state.value.artifact); assertEquals(ResultViewPhase.UNAVAILABLE, w.state.value.openedResult!!.phase)
            assertEquals(expected, FileArtifactJournal(disk).read())
            w.closeSavedResult()
        }
        changed = 0; w.resumeArtifact(); assertEquals(ResultViewPhase.FILE, w.state.value.openedResult!!.phase)
        assertEquals(expected.memo.stamp, ArtifactStamp.of(w.state.value.artifact!!)); assertEquals(0, fixture.sends)
    }

    @Test fun wrongAccountOrReplacementSessionDoesNotRecoverOldFileOrTicket() = runTest {
        val disk = journalFile(); val fixture = FixtureHome()
        val w = Workspace(MemoryJournal(), artifactJournal = FileArtifactJournal(disk))
        w.connect(fixtureProof(fixture.gateway("fixture-a")), bindA)
        w.openArtifactDetail(w.state.value.jobs.single().id)
        val old = w.artifactTicket()!!; val saved = FileArtifactJournal(disk).read()!!
        w.connect(fixtureProof(fixture.gateway("fixture-b"), proofB), bindB)
        assertNull(w.state.value.artifactSelection); assertNull(w.state.value.artifact)
        assertFalse(w.matchesArtifact(old)); assertFalse(w.authorizeArtifact(old)); assertFalse(w.resumeArtifact())
        assertNull(FileArtifactJournal(disk).read())
        // Same subject but a new session cannot inherit the old session's implicit selection.
        val j = FileArtifactJournal(disk); assertTrue(j.replace(null, saved))
        val renewed = proofA.copy(sessionId = "replacement-session")
        val fresh = Workspace(MemoryJournal(), artifactJournal = j)
        fresh.connect(fixtureProof(fixture.gateway("fixture-a"), renewed), NoticeBinding.verified(renewed))
        assertNull(fresh.state.value.artifactSelection); assertFalse(fresh.resumeArtifact()); assertNull(j.read())
    }

    @Test fun normalTaskListFileReadChecksSessionAfterBodyBeforeDisplayingUniqueBytes() = runTest {
        val fixture = FixtureHome(); val base = fixture.gateway("fixture-a"); var revoked = false
        val gateway = object : MobileGateway by base {
            override suspend fun account(): AccountView {
                if (revoked) throw AccessLost()
                return base.account()
            }
            override suspend fun artifact(jobId: String): Artifact = base.artifact(jobId).also { revoked = true }
        }
        val w = Workspace(MemoryJournal()); w.connect(gateway)
        w.readArtifact(w.state.value.jobs.single().id)
        assertNull(w.state.value.artifact); assertNull(w.state.value.account); assertEquals(Notice.SIGN_IN_REQUIRED, w.state.value.notice)
        assertEquals(1, fixture.artifactReads)
    }

    @Test fun revokedOrUnavailableBeforePreviewOrExportWithholdsPreviouslyReadBytes() = runTest {
        val fixture = FixtureHome(); val base = fixture.gateway("fixture-a")
        var offline = false; var revoked = false
        val gateway = object : MobileGateway by base {
            override suspend fun account(): AccountView {
                if (revoked) throw AccessLost()
                if (offline) throw IOException("synthetic unavailable verification")
                return base.account()
            }
        }
        val w = Workspace(MemoryJournal()); w.connect(gateway)
        val id = w.state.value.jobs.single().id
        w.openArtifactDetail(id); val first = w.artifactTicket()!!
        offline = true
        assertFalse(w.authorizeArtifact(first)); assertNull(w.state.value.artifact)
        assertEquals(ResultViewPhase.UNAVAILABLE, w.state.value.openedResult!!.phase)
        offline = false; w.resumeArtifact(); val next = w.artifactTicket()!!
        assertFalse(w.matchesArtifact(first)); assertTrue(w.authorizeArtifact(next))
        revoked = true; assertFalse(w.authorizeArtifact(next)); assertNull(w.state.value.artifact); assertNull(w.state.value.account)
        assertEquals(2, fixture.artifactReads); assertEquals(0, fixture.sends)
    }

    @Test fun delayedPostDecodeAuthorizationCannotPublishOrGrantOldSelectionAfterAccountSwitch() = runTest {
        val fixture = FixtureHome(); val base = fixture.gateway("fixture-a")
        var wait = false; val arrived = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        val delayed = object : MobileGateway by base {
            override suspend fun account(): AccountView {
                val account = base.account()
                if (wait) { arrived.complete(Unit); release.await() }
                return account
            }
        }
        val w = Workspace(MemoryJournal()); w.connect(fixtureProof(delayed), bindA)
        w.openArtifactDetail(w.state.value.jobs.single().id); val ticket = w.artifactTicket()!!
        wait = true
        var verified = true
        val checking = launch { verified = w.authorizeArtifact(ticket) }
        arrived.await()
        w.connect(fixtureProof(fixture.gateway("fixture-b"), proofB), bindB)
        release.complete(Unit); checking.join()
        assertFalse(verified); assertFalse(w.matchesArtifact(ticket)); assertNull(w.state.value.artifact)
        assertEquals("fixture-b", w.state.value.account!!.username); assertEquals(0, fixture.sends)
    }

    @Test fun coldDefinitiveRevocationPurgesOnlyThePreviousSelectionEvenWithoutWorkspace() = runTest {
        val disk = journalFile(); val fixture = FixtureHome(); val j = FileArtifactJournal(disk)
        val w = Workspace(MemoryJournal(), artifactJournal = j)
        w.connect(fixtureProof(fixture.gateway("fixture-a")), bindA); w.openArtifactDetail(w.state.value.jobs.single().id)
        val saved = j.read()!!
        val cold = Workspace(MemoryJournal(), artifactJournal = FileArtifactJournal(disk))
        cold.purgeArtifactSelection(bindB.scope); assertEquals(saved, j.read())
        cold.purgeArtifactSelection(bindA.scope); assertNull(j.read())
        cold.connect(fixtureProof(fixture.gateway("fixture-a")), bindA); assertFalse(cold.resumeArtifact())
    }

    @Test fun localJournalFailureDoesNotInventRecoveryOrBlockAnExplicitOwnedRead() = runTest {
        val fixture = FixtureHome()
        val broken = object : ArtifactJournal {
            override fun read(): ArtifactResume? = throw IOException("unavailable")
            override fun replace(expected: ArtifactResume?, next: ArtifactResume?) = false
        }
        val w = Workspace(MemoryJournal(), artifactJournal = broken)
        w.connect(fixtureProof(fixture.gateway("fixture-a")), bindA)
        assertFalse(w.state.value.artifactJournalReady); assertNull(w.state.value.artifactSelection)
        w.openArtifactDetail(w.state.value.jobs.single().id)
        assertNotNull(w.state.value.artifact); assertFalse(w.state.value.artifactJournalReady)
        assertEquals(0, fixture.sends)
    }

    @Test fun transientRestoreFailureCannotReplaceAnExistingSameUuidStampWhenStorageRecovers() = runTest {
        val fixture = FixtureHome(); val j = MemoryArtifactJournal()
        val first = Workspace(MemoryJournal(), artifactJournal = j)
        first.connect(fixtureProof(fixture.gateway("fixture-a")), bindA)
        val id = first.state.value.jobs.single().id
        first.openArtifactDetail(id); val expected = j.read()!!
        var failOnce = true
        val flaky = object : ArtifactJournal by j {
            override fun read(): ArtifactResume? {
                if (failOnce) { failOnce = false; throw IOException("temporary restore unavailable") }
                return j.read()
            }
        }
        val base = fixture.gateway("fixture-a")
        val changed = object : MobileGateway by base {
            override suspend fun artifact(jobId: String): Artifact =
                base.artifact(jobId).let { Artifact(it.jobId, it.filename, it.bytes() + byteArrayOf(1)) }
        }
        val next = Workspace(MemoryJournal(), artifactJournal = flaky)
        next.connect(fixtureProof(changed), bindA)
        assertNull(next.state.value.artifactSelection); assertFalse(next.state.value.artifactJournalReady)
        next.openArtifactDetail(id)
        assertNull(next.state.value.artifact); assertEquals(ResultViewPhase.UNAVAILABLE, next.state.value.openedResult!!.phase)
        assertEquals(expected, j.read()); assertEquals(0, fixture.sends)
    }
}
