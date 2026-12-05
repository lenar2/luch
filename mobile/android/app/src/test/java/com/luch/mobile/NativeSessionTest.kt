package com.luch.mobile

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.async
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

internal class MemorySessionVault(var value: AuthDisk = AuthDisk()) : SessionVault {
    var failWrite = false
    var failRead = false
    var erases = 0
    override fun read(): AuthDisk { if (failRead) throw IOException(); return value }
    override fun write(value: AuthDisk) { if (failWrite) throw IOException(); this.value = value }
    override fun erase(): Boolean { erases++; value = AuthDisk(); failWrite = false; failRead = false; return true }
}
private class WorkspaceHost(private val journal: PendingJournal = MemoryJournal()) : SessionHost {
    val workspace = Workspace(journal)
    var attaches = 0
    val purged = mutableListOf<MediaScope>()
    override fun hide(purge: MediaScope?) { purge?.let(purged::add); workspace.disconnect() }
    override suspend fun attach(proof: SessionProof, gateway: MobileGateway): Boolean {
        attaches++
        workspace.connect(gateway)
        return workspace.state.value.account?.journalScope == proof.scopeKey
    }
}
private class Scenario {
    var clock = 1765000000L
    val vault = MemorySessionVault()
    val grants = MemoryFixtureGrants()
    val fixture = FixtureAuthority(grants, now = { clock })
    var inspect: (suspend (AuthSecret) -> AuthorityCheck)? = null
    var exchange: (suspend (NativeExchange) -> AuthSecret)? = null
    var logout: (suspend (AuthSecret) -> Boolean)? = null
    val port = object : NativeAuthority by fixture {
        override suspend fun inspect(credential: AuthSecret) = this@Scenario.inspect?.invoke(credential) ?: fixture.inspect(credential)
        override suspend fun exchange(request: NativeExchange) = this@Scenario.exchange?.invoke(request) ?: fixture.exchange(request)
        override suspend fun logout(credential: AuthSecret) = this@Scenario.logout?.invoke(credential) ?: fixture.logout(credential)
    }
    val journal = MemoryJournal()
    fun host() = WorkspaceHost(journal)
    fun controller(host: SessionHost) = NativeSessionController(vault, port, host, ReturnPolicy(FIXTURE_RETURN)) { clock }
    suspend fun login(controller: NativeSessionController, account: String = "fixture-a"): String {
        val request = controller.start()!!
        val redirect = fixture.approve(request, account)
        controller.receive(redirect)
        return redirect
    }
}

class NativeSessionTest {
    @Test fun explicitLoginUsesS256AndLatestLocaleAndSectionAndNeverReplaysTheReturn() = runTest {
        val s = Scenario(); val h = s.host(); val c = s.controller(h)
        c.restore(); assertEquals(SessionStage.GUEST, c.state.value.stage)
        c.choose(HomeSelection(MobileDestination.TASKS, HomeLocale.RU))
        val start = c.start()!!
        assertEquals(start.state, s.vault.value.pending!!.state)
        assertEquals(pkce(s.vault.value.pending!!.verifier), start.challenge)
        assertNotEquals(s.vault.value.pending!!.verifier.value, start.challenge)
        assertEquals(HomeSelection(MobileDestination.TASKS, HomeLocale.RU), start.selection)
        val latest = HomeSelection(MobileDestination.ACCOUNT, HomeLocale.EN)
        c.choose(latest)
        val returned = s.fixture.approve(start, "fixture-a")
        c.receive(returned); c.receive(returned)
        assertEquals(SessionStage.SIGNED_IN, c.state.value.stage)
        assertEquals(latest, c.state.value.selection)
        assertEquals(latest, s.vault.value.selection)
        assertEquals(1, s.fixture.exchangeCount)
        assertEquals(1, h.attaches)
        val proof = c.state.value.proof!!
        assertEquals("fixture-subject-fixture-a", proof.principal.subject)
        assertEquals(proof.scopeKey, h.workspace.state.value.account!!.journalScope)
        assertNotEquals(sha256(proof.username.encodeToByteArray()), proof.scopeKey)
        assertNull(s.vault.value.pending)
    }

    @Test fun processRestartRevalidatesSamePrincipalAndReloadsCommonHistoryWithoutNewSend() = runTest {
        val s = Scenario(); val h = s.host(); val c = s.controller(h)
        c.restore(); s.login(c)
        val w = h.workspace
        w.loadConversations(); w.selectDevice(w.state.value.devices.single()); w.selectConversation(w.state.value.conversations.single())
        w.editDraft("Same authoritative common history"); w.send()
        val sent = w.state.value.history.single()
        c.choose(HomeSelection(MobileDestination.TASKS, HomeLocale.RU))
        val old = c.state.value.proof!!
        val freshHost = s.host(); val fresh = s.controller(freshHost)
        assertNull(freshHost.workspace.state.value.account)
        fresh.restore()
        assertEquals(SessionStage.SIGNED_IN, fresh.state.value.stage)
        assertEquals(old, fresh.state.value.proof)
        assertEquals(HomeSelection(MobileDestination.TASKS, HomeLocale.RU), fresh.state.value.selection)
        assertEquals(listOf(sent.id), freshHost.workspace.state.value.history.map { it.id })
        assertEquals(1, s.fixture.exchangeCount)
        assertEquals(1, freshHost.attaches)
    }

    @Test fun restartDuringBrowserWaitConsumesOnlyTheMatchingFreshReturn() = runTest {
        val s = Scenario(); val first = s.controller(s.host()); first.restore()
        first.choose(HomeSelection(MobileDestination.TASKS, HomeLocale.RU))
        val start = first.start()!!
        val freshHost = s.host(); val fresh = s.controller(freshHost); fresh.restore()
        assertEquals(SessionStage.BROWSER_PENDING, fresh.state.value.stage)
        assertEquals(0, s.fixture.exchangeCount); assertEquals(0, freshHost.attaches)
        val returned = s.fixture.approve(start, "fixture-b")
        fresh.receive(returned); fresh.receive(returned)
        assertEquals("fixture-b", fresh.state.value.proof!!.username)
        assertEquals(MobileDestination.TASKS, fresh.state.value.selection.section)
        assertEquals(1, s.fixture.exchangeCount)
        val next = s.controller(s.host()); next.restore(); next.receive(returned)
        assertEquals(1, s.fixture.exchangeCount)
    }

    @Test fun expiredBrowserAttemptIsNotReopenedOrExchanged() = runTest {
        val s = Scenario(); val c = s.controller(s.host()); c.restore()
        val start = c.start()!!; val returned = s.fixture.approve(start, "fixture-a")
        s.clock += 601
        val fresh = s.controller(s.host()); fresh.restore()
        assertEquals(SessionNotice.EXPIRED, fresh.state.value.notice)
        fresh.receive(returned)
        assertEquals(0, s.fixture.exchangeCount); assertNull(s.vault.value.pending)
    }

    @Test fun staleRecreatedControllerCannotConsumeDurablyClaimedCallbackOrEraseNewSession() = runTest {
        val s = Scenario(); val old = s.controller(s.host()); old.restore()
        val start = old.start()!!; val returned = s.fixture.approve(start, "fixture-a")
        val fresh = s.controller(s.host()); fresh.restore(); fresh.receive(returned)
        val admitted = s.vault.value.saved!!
        old.receive(returned)
        assertEquals(1, s.fixture.exchangeCount); assertEquals(admitted, s.vault.value.saved)
        assertEquals(SessionStage.UNAVAILABLE, old.state.value.stage)
        old.check(); assertEquals(admitted.proof, old.state.value.proof)
    }

    @Test fun staleCancellationAndStaleSuccessCannotConsumeNewAttempt() = runTest {
        val s = Scenario(); val c = s.controller(s.host()); c.restore()
        val old = c.start()!!; val oldSuccess = s.fixture.approve(old, "fixture-a")
        c.cancel(); assertEquals(SessionNotice.CANCELLED, c.state.value.notice)
        val next = c.start()!!; assertNotEquals(old.state, next.state)
        c.receive(s.fixture.deny(old.state)); c.receive(oldSuccess); c.receive(null)
        assertEquals(SessionStage.BROWSER_PENDING, c.state.value.stage)
        assertEquals(next.state, s.vault.value.pending!!.state); assertEquals(0, s.fixture.exchangeCount)
        c.receive(s.fixture.deny(next.state)); assertEquals(SessionStage.GUEST, c.state.value.stage)
        assertNull(s.vault.value.pending)
    }

    @Test fun wrongCallbackOriginOrMalformedQueryLeavesPendingWithoutExchange() = runTest {
        val s = Scenario(); val c = s.controller(s.host()); c.restore()
        val start = c.start()!!; val uri = s.fixture.approve(start, "fixture-a")
        for (invalid in listOf(uri.replace("native-auth.example.invalid", "elsewhere.invalid"),
            uri.replace("/return?", "/return/extra?"), uri + "&code=duplicate", uri + "#fragment", uri + "&access_token=invalid",
            uri.replace("https:", "http:"), uri.replace("https://", "https://someone@"))) c.receive(invalid)
        assertEquals(0, s.fixture.exchangeCount)
        assertEquals(start.state, s.vault.value.pending!!.state)
        c.receive(uri); assertEquals(SessionStage.SIGNED_IN, c.state.value.stage)
    }

    @Test fun lostExchangeReceiptCannotRetryAfterRestart() = runTest {
        val s = Scenario(); val h = s.host(); val c = s.controller(h); c.restore()
        val start = c.start()!!; val returned = s.fixture.approve(start, "fixture-a")
        s.exchange = { r -> s.fixture.exchange(r); throw IOException("lost synthetic receipt") }
        c.receive(returned); c.receive(returned)
        assertEquals(SessionNotice.RETURN_UNCONFIRMED, c.state.value.notice)
        assertNull(s.vault.value.saved); assertNull(s.vault.value.pending); assertEquals(0, h.attaches)
        val fresh = s.controller(s.host()); fresh.restore(); fresh.receive(returned)
        assertEquals(1, s.fixture.exchangeCount)
        assertEquals(SessionStage.GUEST, fresh.state.value.stage)
    }

    @Test fun duplicateCallbackWhileExchangeInFlightAndSignOutFenceLateResult() = runTest {
        val s = Scenario(); val h = s.host(); val c = s.controller(h); c.restore()
        val reached = CompletableDeferred<Unit>(); val continueExchange = CompletableDeferred<Unit>()
        s.exchange = { r -> reached.complete(Unit); continueExchange.await(); s.fixture.exchange(r) }
        val start = c.start()!!; val returned = s.fixture.approve(start, "fixture-a")
        val ongoing = async { c.receive(returned) }; reached.await()
        assertNull(s.vault.value.pending)
        c.receive(returned); c.signOut()
        continueExchange.complete(Unit); ongoing.await()
        assertEquals(1, s.fixture.exchangeCount); assertEquals(0, h.attaches)
        assertEquals(SessionStage.GUEST, c.state.value.stage); assertNull(s.vault.value.saved)
    }

    @Test fun expiredSessionAfterRestartClearsCredentialAndOldMediaScope() = runTest {
        val s = Scenario(); val c = s.controller(s.host()); c.restore(); s.login(c)
        val old = c.state.value.proof!!; s.clock = old.expiresAt
        val h = s.host(); val fresh = s.controller(h); fresh.restore()
        assertEquals(SessionNotice.EXPIRED, fresh.state.value.notice)
        assertEquals(listOf(old.mediaScope), h.purged); assertEquals(0, h.attaches)
        assertEquals(old.principal, s.vault.value.expected); assertNull(s.vault.value.saved)
    }

    @Test fun revokedSessionDuringForegroundCheckClearsWorkspaceAndCannotRestore() = runTest {
        val s = Scenario(); val h = s.host(); val c = s.controller(h); c.restore(); s.login(c)
        val old = c.state.value.proof!!; val credential = s.vault.value.saved!!.credential
        s.fixture.logout(credential)
        c.check()
        assertEquals(SessionNotice.REVOKED, c.state.value.notice); assertNull(c.state.value.proof)
        assertNull(h.workspace.state.value.account); assertTrue(h.workspace.state.value.history.isEmpty())
        assertEquals(listOf(old.mediaScope), h.purged); assertNull(s.vault.value.saved)
        val restart = s.controller(s.host()); restart.restore()
        assertEquals(SessionStage.SIGN_IN_REQUIRED, restart.state.value.stage)
    }

    @Test fun wrongSubjectWithSameDisplayNameOnRestoreNeverAttaches() = runTest {
        val s = Scenario(); val c = s.controller(s.host()); c.restore(); s.login(c)
        val old = c.state.value.proof!!
        s.inspect = { AuthorityCheck.Verified(old.copy(principal = old.principal.copy(subject = "another-subject"))) }
        val freshHost = s.host(); val fresh = s.controller(freshHost); fresh.restore()
        assertEquals(SessionNotice.WRONG_ACCOUNT, fresh.state.value.notice)
        assertEquals(0, freshHost.attaches); assertEquals(old.principal, s.vault.value.expected)
        assertNull(s.vault.value.saved)
    }

    @Test fun differentSessionIdAndBindingGenerationAreNotAcceptedAsRecovery() = runTest {
        for (generationChanged in listOf(false, true)) {
            val s = Scenario(); val c = s.controller(s.host()); c.restore(); s.login(c)
            val old = c.state.value.proof!!
            s.inspect = { AuthorityCheck.Verified(if (generationChanged) old.copy(generation = 2) else old.copy(sessionId = "other-session")) }
            val h = s.host(); val fresh = s.controller(h); fresh.restore()
            assertEquals(if (generationChanged) SessionNotice.BINDING_CHANGED else SessionNotice.WRONG_ACCOUNT, fresh.state.value.notice)
            assertEquals(listOf(old.mediaScope), h.purged); assertEquals(0, h.attaches)
        }
    }

    @Test fun wrongAccountOnReauthIsRejectedUntilExplicitAccountSwitch() = runTest {
        val s = Scenario(); val h = s.host(); val c = s.controller(h); c.restore(); s.login(c)
        val a = c.state.value.proof!!
        s.clock = a.expiresAt; c.check()
        val attaches = h.attaches
        s.login(c, "fixture-b")
        assertEquals(SessionNotice.WRONG_ACCOUNT, c.state.value.notice); assertEquals(attaches, h.attaches)
        assertEquals(a.principal, s.vault.value.expected); assertNull(s.vault.value.saved)
        c.signOut(); assertNull(s.vault.value.expected)
        s.login(c, "fixture-b")
        assertEquals("fixture-b", c.state.value.proof!!.username)
        assertNotEquals(a.scopeKey, c.state.value.proof!!.scopeKey)
        assertEquals("fixture-b", h.workspace.state.value.account!!.username)
        assertTrue(h.workspace.state.value.history.isEmpty())
    }

    @Test fun transientVerificationFailureHidesDataButRetainsVerifiedCredentialForReadRetry() = runTest {
        val s = Scenario(); val h = s.host(); val c = s.controller(h); c.restore(); s.login(c)
        val saved = s.vault.value.saved!!
        s.inspect = { throw IOException("synthetic offline") }
        c.check()
        assertEquals(SessionStage.UNAVAILABLE, c.state.value.stage); assertNull(h.workspace.state.value.account)
        assertEquals(saved, s.vault.value.saved); assertTrue(h.purged.isEmpty())
        s.inspect = null; c.check()
        assertEquals(saved.proof, c.state.value.proof); assertEquals(1, s.fixture.exchangeCount)
    }

    @Test fun localLogoutClearsBeforeRemoteAndLostRemoteReceiptNeverRestores() = runTest {
        val s = Scenario(); val h = s.host(); val c = s.controller(h); c.restore(); s.login(c)
        c.choose(HomeSelection(MobileDestination.TASKS, HomeLocale.RU))
        s.logout = {
            assertNull(s.vault.value.saved); assertNull(h.workspace.state.value.account)
            assertNull(s.vault.value.expected); throw IOException("lost synthetic logout receipt")
        }
        c.signOut(); assertEquals(SessionNotice.LOGOUT_UNCONFIRMED, c.state.value.notice)
        val fresh = s.controller(s.host()); fresh.restore()
        assertEquals(SessionStage.GUEST, fresh.state.value.stage)
        assertEquals(HomeSelection(MobileDestination.TASKS, HomeLocale.RU), fresh.state.value.selection)
    }

    @Test fun staleValidationResultAfterLogoutDoesNotAttachOrExposeAccount() = runTest {
        val s = Scenario(); val c = s.controller(s.host()); c.restore(); s.login(c)
        val expected = c.state.value.proof!!; val h = s.host(); val fresh = s.controller(h)
        val reached = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        s.inspect = { reached.complete(Unit); release.await(); AuthorityCheck.Verified(expected) }
        val waiting = async { fresh.restore() }; reached.await()
        fresh.signOut(); release.complete(Unit); waiting.await()
        assertEquals(0, h.attaches); assertEquals(SessionStage.GUEST, fresh.state.value.stage)
        assertNull(s.vault.value.saved)
    }

    @Test fun storageFailureBeforeExchangeConsumesNoCodeAndRequiresReset() = runTest {
        val s = Scenario(); val c = s.controller(s.host()); c.restore()
        val pending = c.start()!!; val returned = s.fixture.approve(pending, "fixture-a")
        s.vault.failWrite = true
        c.receive(returned)
        assertEquals(0, s.fixture.exchangeCount); assertEquals(SessionStage.STORE_ERROR, c.state.value.stage)
        assertEquals(1, s.vault.erases); assertNull(s.vault.value.pending)
        c.resetLocal(); assertEquals(SessionStage.GUEST, c.state.value.stage)
    }

    @Test fun corruptStoredRecordDoesNotAuthorizeOrOpenBrowserSilently() = runTest {
        val s = Scenario(); val h = s.host(); val c = s.controller(h)
        s.vault.failRead = true; c.restore()
        assertEquals(SessionStage.STORE_ERROR, c.state.value.stage); assertEquals(0, h.attaches)
        assertNull(c.start()); c.resetLocal(); assertNotNull(c.start())
    }

    @Test fun principalGatewayDeniesWrongHomeAccountBeforeHistoryAndUsesStableBindingScope() = runTest {
        val foundation = FixtureHome()
        val proof = SessionProof(HomePrincipal(LUCH_ISSUER, "issuer-subject", "existing-home-user"), "fixture-a", "mobile-session", 7, 1765003600)
        val wrong = PrincipalGateway(foundation.gateway("fixture-b"), proof)
        val workspace = Workspace(MemoryJournal()); workspace.connect(wrong)
        assertEquals(Notice.SIGN_IN_REQUIRED, workspace.state.value.notice); assertNull(workspace.state.value.account)
        workspace.connect(PrincipalGateway(foundation.gateway("fixture-a"), proof))
        assertEquals(proof.scopeKey, workspace.state.value.account!!.journalScope)
        assertEquals(proof.scopeKey, proof.copy(sessionId = "later-session", expiresAt = proof.expiresAt + 1).scopeKey)
        assertNotEquals(proof.scopeKey, proof.copy(generation = 8).scopeKey)
    }

    @Test fun verifiedHomeLoginWithoutCoreGrantDoesNotReadHistoryOrEnableTasks() = runTest {
        val s = Scenario(); val h = s.host()
        var historyReads = 0
        val unbound = object : NativeAuthority by s.fixture {
            override suspend fun inspect(credential: AuthSecret): AuthorityCheck {
                val checked = s.fixture.inspect(credential) as AuthorityCheck.Verified
                return AuthorityCheck.Verified(checked.proof.copy(generation = null))
            }
            override fun gateway(credential: AuthSecret, proof: SessionProof): MobileGateway {
                val upstream = FixtureHome().gateway(proof.username)
                return object : MobileGateway by upstream {
                    override suspend fun account() = upstream.account().copy(coreReady = false, capabilities = Capabilities())
                    override suspend fun history(): List<ChatRun> { historyReads++; return emptyList() }
                }
            }
        }
        val c = NativeSessionController(s.vault, unbound, h, ReturnPolicy(FIXTURE_RETURN)) { s.clock }
        c.restore(); s.login(c)
        assertEquals(SessionStage.SIGNED_IN, c.state.value.stage); assertNull(c.state.value.proof!!.generation)
        assertNull(c.state.value.proof!!.mediaScope); assertEquals(Notice.NOT_LINKED, h.workspace.state.value.notice)
        assertFalse(h.workspace.state.value.canSend); assertEquals(0, historyReads)
    }
}
