package com.luch.mobile

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.net.URI
import java.net.URLDecoder
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64

/** Values of the existing Home language and navigation contract, not executable intents. */
internal enum class HomeLocale(val wire: String) { EN("en"), RU("ru") }
internal enum class MobileDestination(val homeSection: String) { CHAT("assistants"), TASKS("activity"), ACCOUNT("overview") }
internal data class HomeSelection(val section: MobileDestination = MobileDestination.CHAT, val locale: HomeLocale = HomeLocale.EN)

internal const val LUCH_ISSUER = "https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1"
// Current AWS owner exposes canonical Home directly. This merely opens the website; no native auth is inferred.
internal fun existingHomeLogin(selection: HomeSelection): URI = URI(
    "${HomeOrigin.CANONICAL.url}/home/?lang=${selection.locale.wire}#${selection.section.homeSection}")

/** Never print an opaque session handle, code, or PKCE verifier. */
internal class AuthSecret(val value: String) {
    init { require(value.length in 1..4096 && value.all { it.code in 33..126 }) }
    override fun toString() = "[redacted]"
    override fun equals(other: Any?) = other is AuthSecret && value == other.value
    override fun hashCode() = value.hashCode()
}
private val identifier = Regex("[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}")
internal data class HomePrincipal(val issuer: String, val subject: String, val homeUserId: String) {
    init { require(issuer == LUCH_ISSUER && identifier.matches(subject) && identifier.matches(homeUserId)) }
}
/** Authoritative identity + binding, independent of the display username. Generation null = no Core grant. */
internal data class SessionProof(val principal: HomePrincipal, val username: String, val sessionId: String,
                                 val generation: Long?, val expiresAt: Long) {
    init {
        require(username.isNotBlank() && username.length <= 256 && username.none(Char::isISOControl))
        require(identifier.matches(sessionId) && (generation == null || generation > 0) && expiresAt > 0)
    }
    val scopeKey: String get() = sha256(listOf("luch-native-v3", principal.issuer, principal.subject,
        principal.homeUserId, generation?.toString() ?: "unbound").joinToString("\u0000").encodeToByteArray())
    val mediaScope: MediaScope? get() = generation?.let { MediaScope(scopeKey) }
    fun sameSession(other: SessionProof) = principal == other.principal && sessionId == other.sessionId
}
internal data class StoredSession(val credential: AuthSecret, val proof: SessionProof)
private val OAUTH_STATE = Regex("[A-Za-z0-9_-]{43}")
private const val AUTH_TTL = 600L // current Home browser login TTL; not a new server limit
private fun entropy(): String = ByteArray(32).also(SecureRandom()::nextBytes).let {
    Base64.getUrlEncoder().withoutPadding().encodeToString(it)
}
internal fun pkce(verifier: AuthSecret) = Base64.getUrlEncoder().withoutPadding().encodeToString(
    MessageDigest.getInstance("SHA-256").digest(verifier.value.encodeToByteArray()))

internal data class PendingLogin(val state: String, val verifier: AuthSecret, val createdAt: Long, val expiresAt: Long) {
    init { require(OAUTH_STATE.matches(state) && OAUTH_STATE.matches(verifier.value) && createdAt >= 0 && expiresAt - createdAt == AUTH_TTL) }
    fun fresh(now: Long) = now in createdAt until expiresAt
}
/** The browser receives the challenge, never the verifier or any Home session credential. */
internal data class NativeStart(val state: String, val challenge: String, val selection: HomeSelection) {
    init { require(OAUTH_STATE.matches(state) && OAUTH_STATE.matches(challenge)) }
}
internal data class NativeExchange(val state: String, val code: AuthSecret, val verifier: AuthSecret)
internal data class NativeReturn(val state: String, val code: AuthSecret?)

/** Only the exact fixture return URI is admitted here. No production App Link is registered. */
internal class ReturnPolicy(private val destination: URI) {
    init { require(destination.scheme == "https" && destination.host != null && destination.rawUserInfo == null &&
        destination.port == -1 && destination.rawQuery == null && destination.rawFragment == null && destination.rawPath.isNotEmpty()) }
    fun parse(value: String?): NativeReturn? = runCatching {
        require(value != null && value.length <= 8192)
        val url = URI(value)
        require(url.scheme == destination.scheme && url.rawAuthority == destination.rawAuthority &&
            url.rawPath == destination.rawPath && url.rawFragment == null)
        val pairs = url.rawQuery?.split('&') ?: error("missing return")
        require(pairs.size == 2)
        val items = linkedMapOf<String, String>()
        pairs.forEach { raw ->
            val part = raw.split('=', limit = 2)
            require(part.size == 2 && part[0] in setOf("state", "code", "error"))
            val decoded = URLDecoder.decode(part[1], "UTF-8")
            require(items.put(part[0], decoded) == null)
        }
        val state = items.getValue("state").also { require(OAUTH_STATE.matches(it)) }
        when (items.keys) {
            setOf("state", "code") -> NativeReturn(state, AuthSecret(items.getValue("code")))
            setOf("state", "error") -> { require(items.getValue("error") == "access_denied"); NativeReturn(state, null) }
            else -> error("unsupported return")
        }
    }.getOrNull()
}

internal data class AuthDisk(val selection: HomeSelection = HomeSelection(), val expected: HomePrincipal? = null,
                             val saved: StoredSession? = null, val pending: PendingLogin? = null) {
    init {
        require(saved == null || (saved.proof.principal == expected && pending == null))
    }
}
internal interface SessionVault {
    fun read(): AuthDisk
    fun write(value: AuthDisk)
    fun compareAndWrite(expected: AuthDisk, next: AuthDisk): Boolean = synchronized(this) {
        if (read() != expected) false else { write(next); true }
    }
    /** Invalidate both credential file and its encryption key. No plaintext fallback. */
    fun erase(): Boolean
}
internal enum class EndReason { EXPIRED, REVOKED }
internal sealed interface AuthorityCheck {
    data class Verified(val proof: SessionProof) : AuthorityCheck
    data class Ended(val reason: EndReason) : AuthorityCheck
}
/** Normalized owner boundary, not a wire API. Only a fixture implementation exists in this revision. */
internal interface NativeAuthority {
    suspend fun exchange(request: NativeExchange): AuthSecret
    suspend fun inspect(credential: AuthSecret): AuthorityCheck
    /** Must use the exact same admitted Home session; may not create another account or grant. */
    fun gateway(credential: AuthSecret, proof: SessionProof): MobileGateway
    suspend fun logout(credential: AuthSecret): Boolean
}
internal interface SessionHost {
    /** Fence all previous workspace callbacks and drafts. A definitive loss also removes that binding's selected bytes. */
    fun hide(purge: MediaScope?)
    suspend fun attach(proof: SessionProof, gateway: MobileGateway): Boolean
}
internal enum class SessionStage { STARTING, GUEST, BROWSER_PENDING, CHECKING, SIGNED_IN, SIGN_IN_REQUIRED, UNAVAILABLE, STORE_ERROR }
internal enum class SessionNotice { NONE, CANCELLED, EXPIRED, REVOKED, WRONG_ACCOUNT, BINDING_CHANGED, RETURN_UNCONFIRMED, VERIFY_UNAVAILABLE, LOGOUT_UNCONFIRMED, STORAGE }
internal data class NativeSessionState(val stage: SessionStage = SessionStage.STARTING,
                                       val selection: HomeSelection = HomeSelection(), val proof: SessionProof? = null,
                                       val notice: SessionNotice = SessionNotice.NONE)

/** The per-session adapter is supplied by the existing authority. M1's username-only journal is not a subject. */
internal class PrincipalGateway(private val upstream: MobileGateway, private val proof: SessionProof) : MobileGateway by upstream {
    override suspend fun account(): AccountView {
        val account = upstream.account()
        if (account.username != proof.username || account.differentCoreAccount ||
            account.coreReady != (proof.generation != null)) throw AccessLost()
        return account.copy(journalScope = proof.scopeKey)
    }
}

/** One UI dispatcher. Durable consume-before-exchange and an epoch fence prevent duplicate/stale returns. */
internal class NativeSessionController(private val vault: SessionVault, private val authority: NativeAuthority,
    private val host: SessionHost, private val returns: ReturnPolicy, private val now: () -> Long = { System.currentTimeMillis() / 1000 }) {
    private val mutable = MutableStateFlow(NativeSessionState())
    val state: StateFlow<NativeSessionState> = mutable.asStateFlow()
    private var disk = AuthDisk()
    private var epoch = 0L
    private var superseded = false
    private fun show(stage: SessionStage, notice: SessionNotice = SessionNotice.NONE, proof: SessionProof? = null) {
        mutable.value = NativeSessionState(stage, disk.selection, proof, notice)
    }
    private fun commit(next: AuthDisk): Boolean = try {
        if (!vault.compareAndWrite(disk, next)) {
            // A replacement controller may already have consumed this return. Never erase its newer record.
            epoch++; host.hide(null); superseded = true
            show(SessionStage.UNAVAILABLE, SessionNotice.VERIFY_UNAVAILABLE)
            false
        } else { disk = next; true }
    } catch (_: Exception) {
        // No callback, credential or stale workspace may survive a failed security-state write.
        epoch++
        host.hide(disk.saved?.proof?.mediaScope)
        runCatching { vault.erase() }
        disk = AuthDisk(selection = disk.selection)
        show(SessionStage.STORE_ERROR, SessionNotice.STORAGE)
        false
    }
    private fun clearSession(notice: SessionNotice, purge: Boolean = true) {
        epoch++
        host.hide(if (purge) disk.saved?.proof?.mediaScope else null)
        if (commit(disk.copy(saved = null, pending = null))) show(SessionStage.SIGN_IN_REQUIRED, notice)
    }
    suspend fun restore() {
        if (state.value.stage != SessionStage.STARTING) return
        disk = try { vault.read() } catch (_: Exception) {
            host.hide(null); show(SessionStage.STORE_ERROR, SessionNotice.STORAGE); return
        }
        when {
            disk.saved != null -> validate(attachWorkspace = true)
            disk.pending?.fresh(now()) == true -> show(SessionStage.BROWSER_PENDING)
            disk.pending != null -> if (commit(disk.copy(pending = null))) show(SessionStage.SIGN_IN_REQUIRED, SessionNotice.EXPIRED)
            disk.expected != null -> show(SessionStage.SIGN_IN_REQUIRED)
            else -> show(SessionStage.GUEST)
        }
    }
    fun choose(selection: HomeSelection) {
        if (superseded || state.value.stage == SessionStage.STARTING || state.value.stage == SessionStage.STORE_ERROR) return
        if (selection != disk.selection && commit(disk.copy(selection = selection))) mutable.value = state.value.copy(selection = selection)
    }
    /** Only explicit UI action starts a new login. No automatic browser reopen on restart. */
    fun start(): NativeStart? {
        if (state.value.stage !in setOf(SessionStage.GUEST, SessionStage.SIGN_IN_REQUIRED)) return null
        val at = now()
        val attempt = PendingLogin(entropy(), AuthSecret(entropy()), at, at + AUTH_TTL)
        epoch++
        if (!commit(disk.copy(pending = attempt, saved = null))) return null
        show(SessionStage.BROWSER_PENDING)
        return NativeStart(attempt.state, pkce(attempt.verifier), disk.selection)
    }
    fun cancel() {
        if (state.value.stage != SessionStage.BROWSER_PENDING) return
        epoch++
        if (commit(disk.copy(pending = null))) show(if (disk.expected == null) SessionStage.GUEST else SessionStage.SIGN_IN_REQUIRED, SessionNotice.CANCELLED)
    }
    suspend fun receive(raw: String?) {
        if (state.value.stage != SessionStage.BROWSER_PENDING) return
        val result = returns.parse(raw) ?: return
        val attempt = disk.pending ?: return
        if (result.state != attempt.state) return // includes a previous browser's denial
        if (!attempt.fresh(now())) { clearSession(SessionNotice.EXPIRED); return }
        if (result.code == null) { cancel(); return }
        val e = ++epoch
        // The code may be consumed on the server even when its reply is lost. Persist consumption first.
        if (!commit(disk.copy(pending = null))) return
        show(SessionStage.CHECKING)
        try {
            val credential = authority.exchange(NativeExchange(attempt.state, result.code, attempt.verifier))
            if (e != epoch) { discardGrant(credential); return }
            when (val verified = authority.inspect(credential)) {
                is AuthorityCheck.Ended -> if (e == epoch) clearSession(verified.reason.notice())
                is AuthorityCheck.Verified -> if (e != epoch) discardGrant(credential) else {
                    val proof = verified.proof
                    if (proof.expiresAt <= now()) { clearSession(SessionNotice.EXPIRED); discardGrant(credential); return }
                    if (disk.expected != null && proof.principal != disk.expected) { clearSession(SessionNotice.WRONG_ACCOUNT); discardGrant(credential); return }
                    val saved = StoredSession(credential, proof)
                    if (commit(disk.copy(expected = proof.principal, saved = saved))) attach(saved, e) else discardGrant(credential)
                }
            }
        } catch (x: CancellationException) { throw x }
        catch (_: Exception) { if (e == epoch) { host.hide(null); show(SessionStage.SIGN_IN_REQUIRED, SessionNotice.RETURN_UNCONFIRMED) } }
    }
    /** Restart/foreground/read-retry verifies with the authority before exposing any saved account. */
    suspend fun check() {
        if (superseded) {
            superseded = false; show(SessionStage.STARTING); restore(); return
        }
        if (state.value.stage == SessionStage.BROWSER_PENDING && disk.pending?.fresh(now()) != true) {
            clearSession(SessionNotice.EXPIRED); return
        }
        if (state.value.stage !in setOf(SessionStage.SIGNED_IN, SessionStage.UNAVAILABLE)) return
        validate(attachWorkspace = state.value.stage != SessionStage.SIGNED_IN)
    }
    suspend fun workspaceLost() {
        if (state.value.stage != SessionStage.SIGNED_IN) return
        host.hide(null)
        validate(attachWorkspace = true)
    }
    private suspend fun validate(attachWorkspace: Boolean) {
        val saved = disk.saved ?: run { show(SessionStage.SIGN_IN_REQUIRED); return }
        val e = ++epoch
        show(SessionStage.CHECKING)
        if (saved.proof.expiresAt <= now()) { clearSession(SessionNotice.EXPIRED); return }
        try {
            when (val checked = authority.inspect(saved.credential)) {
                is AuthorityCheck.Ended -> if (e == epoch) clearSession(checked.reason.notice())
                is AuthorityCheck.Verified -> if (e == epoch) {
                    val p = checked.proof
                    when {
                        p.expiresAt <= now() -> clearSession(SessionNotice.EXPIRED)
                        !saved.proof.sameSession(p) || p.principal != disk.expected -> clearSession(SessionNotice.WRONG_ACCOUNT)
                        p.generation != saved.proof.generation -> clearSession(SessionNotice.BINDING_CHANGED)
                        else -> {
                            val updated = saved.copy(proof = p)
                            if (updated != saved && !commit(disk.copy(saved = updated))) return
                            if (attachWorkspace || p.username != saved.proof.username) attach(updated, e) else show(SessionStage.SIGNED_IN, proof = p)
                        }
                    }
                }
            }
        } catch (x: CancellationException) { throw x }
        catch (_: Exception) { if (e == epoch) { host.hide(null); show(SessionStage.UNAVAILABLE, SessionNotice.VERIFY_UNAVAILABLE) } }
    }
    private suspend fun attach(saved: StoredSession, e: Long) {
        val success = try { host.attach(saved.proof, PrincipalGateway(authority.gateway(saved.credential, saved.proof), saved.proof)) }
        catch (x: CancellationException) { throw x }
        catch (_: Exception) { false }
        if (e != epoch) return
        if (success) show(SessionStage.SIGNED_IN, proof = saved.proof)
        else { host.hide(null); show(SessionStage.UNAVAILABLE, SessionNotice.VERIFY_UNAVAILABLE) }
    }
    /** Explicit logout/use-another-account, not global Core/provider revocation. Local fence precedes remote call. */
    suspend fun signOut() {
        if (superseded || state.value.stage in setOf(SessionStage.STARTING, SessionStage.STORE_ERROR)) return
        val previous = disk.saved
        val e = ++epoch
        host.hide(previous?.proof?.mediaScope)
        if (!commit(AuthDisk(selection = disk.selection))) return
        show(SessionStage.GUEST)
        if (previous != null) {
            val done = try { authority.logout(previous.credential) } catch (x: CancellationException) { throw x } catch (_: Exception) { false }
            if (e == epoch && !done) show(SessionStage.GUEST, SessionNotice.LOGOUT_UNCONFIRMED)
        }
    }
    fun resetLocal() {
        if (state.value.stage != SessionStage.STORE_ERROR) return
        epoch++; host.hide(null)
        if (vault.erase()) { disk = AuthDisk(selection = disk.selection); show(SessionStage.GUEST) }
    }
    private suspend fun discardGrant(credential: AuthSecret) {
        // Only the just-issued native mobile session, never the existing browser/provider account.
        try { authority.logout(credential) } catch (x: CancellationException) { throw x } catch (_: Exception) { /* server expiry owns an unconfirmed cleanup */ }
    }
    private fun EndReason.notice() = if (this == EndReason.EXPIRED) SessionNotice.EXPIRED else SessionNotice.REVOKED
}
