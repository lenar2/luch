package com.luch.mobile

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

class WorkspaceTest {
    private suspend fun select(w: Workspace) {
        w.loadConversations()
        w.selectDevice(w.state.value.devices.single())
        w.selectConversation(w.state.value.conversations.single())
    }

    @Test fun explicitChatResultHistoryAndArtifact() = runTest {
        val fixture = FixtureHome()
        val w = Workspace(MemoryJournal())
        w.connect(fixture.gateway("fixture-a"))
        select(w)
        w.editDraft("A test message")
        w.send()
        val pending = w.state.value.history.single()
        assertEquals(ChatPhase.PENDING, pending.phase)
        assertEquals("", w.state.value.draft)
        w.readResult(pending.id)
        w.readResult(pending.id)
        assertEquals("Fixture result for: A test message", w.state.value.history.single().reply)
        assertTrue(w.state.value.history.single().isProven)
        w.readArtifact(w.state.value.jobs.single().id)
        assertArrayEquals("Synthetic artifact for fixture-a\n".encodeToByteArray(), w.state.value.artifact!!.bytes())
        // A fresh client reads the same server-side fixture history, not a local transcript.
        w.connect(fixture.gateway("fixture-a"))
        assertEquals(pending.id, w.state.value.history.single().id)
        assertTrue(w.state.value.history.single().isProven)
        assertNull(w.state.value.artifact)
    }

    @Test fun lostAcknowledgementReconcilesHistoryWithoutResend() = runTest {
        val fixture = FixtureHome()
        val base = fixture.gateway("fixture-a")
        var sends = 0
        val broken = object : MobileGateway by base {
            override suspend fun send(message: OutboundMessage): ChatRun {
                sends++
                base.send(message)
                throw IOException("simulated lost acknowledgement")
            }
        }
        val journal = MemoryJournal()
        val first = Workspace(journal)
        first.connect(broken)
        select(first)
        first.editDraft("Do once")
        first.send()
        val id = first.state.value.unresolved.single()
        assertEquals(Notice.SEND_NOT_CONFIRMED, first.state.value.notice)
        assertEquals("", first.state.value.draft)
        assertEquals(1, sends)
        val restarted = Workspace(journal)
        restarted.connect(fixture.gateway("fixture-a"))
        assertEquals(id, restarted.state.value.history.single().id)
        assertTrue(restarted.state.value.unresolved.isEmpty())
        restarted.readResult(id)
        restarted.readResult(id)
        assertTrue(restarted.state.value.history.single().isProven)
        assertEquals(1, sends)
    }

    @Test fun missingHistoryIsNotProofOfNoEffect() = runTest {
        val fixture = FixtureHome()
        val base = fixture.gateway("fixture-a")
        var sends = 0
        val interrupted = object : MobileGateway by base {
            override suspend fun send(message: OutboundMessage): ChatRun {
                sends++
                throw IOException("unknown")
            }
        }
        val w = Workspace(MemoryJournal())
        w.connect(interrupted); select(w); w.editDraft("uncertain"); w.send()
        val id = w.state.value.unresolved.single()
        w.refresh()
        assertEquals(setOf(id), w.state.value.unresolved)
        w.editDraft("new message")
        w.send()
        assertEquals(1, sends)
        w.startNewDraft()
        assertEquals("", w.state.value.draft)
        assertTrue(w.state.value.unresolved.isEmpty())
    }

    @Test fun lateAccountAResponseCannotAppearInB() = runTest {
        val fixture = FixtureHome()
        val base = fixture.gateway("fixture-a")
        val admitted = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        val delayed = object : MobileGateway by base {
            override suspend fun send(message: OutboundMessage): ChatRun {
                val run = base.send(message)
                admitted.complete(Unit)
                release.await()
                return run
            }
        }
        val w = Workspace(MemoryJournal())
        w.connect(delayed); select(w); w.editDraft("A-private-fixture")
        val sending = launch { w.send() }
        admitted.await()
        val oldEpoch = w.currentEpoch()
        w.connect(fixture.gateway("fixture-b"))
        w.stageAttachments(oldEpoch, listOf(LocalAttachment("content://fixture/a", "a.txt", "text/plain", 5)))
        release.complete(Unit); sending.join()
        assertEquals("fixture-b", w.state.value.account?.username)
        assertTrue(w.state.value.history.isEmpty())
        assertTrue(w.state.value.unresolved.isEmpty())
        assertTrue(w.state.value.attachments.isEmpty())
        assertNull(w.state.value.selectedConversation)
    }

    @Test fun localMediaIsNotSilentlyDiscardedOrUploaded() = runTest {
        val fixture = FixtureHome()
        val w = Workspace(MemoryJournal())
        w.connect(fixture.gateway("fixture-a")); select(w)
        val e = w.currentEpoch()
        w.stageAttachments(e, listOf(
            LocalAttachment("content://fixture/photo", "photo.jpg", "image/jpeg", 200),
            LocalAttachment("content://fixture/video", "clip.mp4", "video/mp4", null),
            LocalAttachment("content://fixture/doc", "doc.pdf", "application/pdf", 400),
        ))
        w.editDraft("Use these files")
        assertFalse(w.state.value.canSend)
        w.send()
        assertTrue(w.state.value.history.isEmpty())
        assertEquals("Use these files", w.state.value.draft)
        assertEquals(listOf(MediaKind.PHOTO, MediaKind.VIDEO, MediaKind.DOCUMENT), w.state.value.attachments.map { it.kind })
        w.state.value.attachments.forEach { w.removeAttachment(it.uri) }
        w.send()
        assertEquals(1, w.state.value.history.size)
    }

    @Test fun lateDownloadNeverBecomesExportableAfterAccountSwitch() = runTest {
        val fixture = FixtureHome()
        val base = fixture.gateway("fixture-a")
        val fetched = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        val delayed = object : MobileGateway by base {
            override suspend fun artifact(jobId: String): Artifact {
                val file = base.artifact(jobId); fetched.complete(Unit); release.await(); return file
            }
        }
        val w = Workspace(MemoryJournal())
        w.connect(delayed)
        val oldEpoch = w.currentEpoch()
        val read = launch { w.readArtifact(w.state.value.jobs.single().id) }
        fetched.await()
        w.connect(fixture.gateway("fixture-b"))
        release.complete(Unit); read.join()
        assertNull(w.state.value.artifact)
        assertNull(w.currentArtifact(oldEpoch))
        assertEquals("fixture-b", w.state.value.account?.username)
    }

    @Test fun oversizedUtf8DoesNotSubmit() = runTest {
        val w = Workspace(MemoryJournal())
        w.connect(FixtureHome().gateway("fixture-a")); select(w)
        w.editDraft("Я".repeat(1500))
        w.send()
        assertEquals(Notice.MESSAGE_TOO_LARGE, w.state.value.notice)
        assertTrue(w.state.value.history.isEmpty())
        assertEquals(1500, w.state.value.draft.length)
    }

    @Test fun losingAuthorizationClearsPreviouslyReadPrivateState() = runTest {
        val fixture = FixtureHome()
        val base = fixture.gateway("fixture-a")
        var revoked = false
        val gateway = object : MobileGateway by base {
            override suspend fun account(): AccountView {
                if (revoked) throw AccessLost()
                return base.account()
            }
        }
        val w = Workspace(MemoryJournal())
        w.connect(gateway); select(w); w.editDraft("private"); w.send()
        w.readArtifact(w.state.value.jobs.single().id)
        assertNotNull(w.state.value.artifact)
        revoked = true; w.refresh()
        assertNull(w.state.value.account)
        assertTrue(w.state.value.history.isEmpty())
        assertNull(w.state.value.artifact)
        assertEquals(Notice.SIGN_IN_REQUIRED, w.state.value.notice)
    }

    @Test fun cannotSubmitWhenPendingIdentityCannotBeSaved() = runTest {
        val w = Workspace(object : PendingJournal {
            override fun ids(scope: String) = emptySet<String>()
            override fun admitted(scope: String) = emptyMap<String, String>()
            override fun add(scope: String, id: String) = false
            override fun admit(scope: String, id: String, carrier: String) = false
            override fun remove(scope: String, id: String) = false
            override fun completed(scope: String) = emptyList<RecoveredChatReference>()
            override fun complete(scope: String, reference: RecoveredChatReference) = false
            override fun clearCompleted(scope: String) = Unit
            override fun recoveryCursor(scope: String): String? = null
            override fun markRecoveryAttempt(scope: String, id: String) = false
        })
        w.connect(FixtureHome().gateway("fixture-a")); select(w); w.editDraft("keep me"); w.send()
        assertEquals(Notice.JOURNAL_UNAVAILABLE, w.state.value.notice)
        assertEquals("keep me", w.state.value.draft)
        assertTrue(w.state.value.history.isEmpty())
    }
}
