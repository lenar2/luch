package com.luch.mobile

import android.app.Activity
import android.app.Application
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import java.io.IOException
import java.net.URI

// No real domain or registered OAuth client/redirect is claimed by this debug application.
internal val FIXTURE_RETURN = URI("https://native-auth.example.invalid/return")
internal fun existingHomeBrowserIntent(selection: HomeSelection) = Intent(Intent.ACTION_VIEW, Uri.parse(existingHomeLogin(selection).toString()))
    .addCategory(Intent.CATEGORY_BROWSABLE)

internal data class FixtureGrant(val digest: String, val account: String, val sessionId: String, val expiresAt: Long) {
    init { require(RECEIPT.matches(digest) && account in setOf("fixture-a", "fixture-b") && REQUEST_ID.matches(sessionId)) }
    fun proof() = SessionProof(HomePrincipal(LUCH_ISSUER, "fixture-subject-$account", "fixture-user-$account"), account, sessionId, 1, expiresAt)
}
/** Debug-only, two synthetic authority records, no credential/real account/history database. */
internal interface FixtureGrants {
    fun find(digest: String): FixtureGrant?
    fun put(grant: FixtureGrant)
    fun remove(digest: String): Boolean
}
internal class MemoryFixtureGrants : FixtureGrants {
    private val values = mutableMapOf<String, FixtureGrant>()
    override fun find(digest: String) = values.values.firstOrNull { it.digest == digest }
    override fun put(grant: FixtureGrant) { values[grant.account] = grant }
    override fun remove(digest: String): Boolean { find(digest)?.let { values.remove(it.account) }; return true }
}
internal class PersistentFixtureGrants(context: Context) : FixtureGrants {
    // NOT a real account store. Only digest, synthetic label, non-bearer ID and fixture expiry are retained.
    private val prefs = context.getSharedPreferences("m3-synthetic-authority-receipts", Context.MODE_PRIVATE)
    private fun get(account: String): FixtureGrant? = runCatching {
        val parts = prefs.getString(account, null)?.split('|') ?: return null
        require(parts.size == 3)
        FixtureGrant(parts[0], account, parts[1], parts[2].toLong())
    }.getOrNull()
    override fun find(digest: String) = listOfNotNull(get("fixture-a"), get("fixture-b")).firstOrNull { it.digest == digest }
    override fun put(grant: FixtureGrant) {
        check(prefs.edit().putString(grant.account, "${grant.digest}|${grant.sessionId}|${grant.expiresAt}").commit())
    }
    override fun remove(digest: String): Boolean = find(digest)?.let { prefs.edit().remove(it.account).commit() } ?: true
}

/** Synthetic approval, exchange and inspection in the very same offline Home fixture. No HTTP, Google or production credentials. */
internal class FixtureAuthority(private val grants: FixtureGrants, private val home: FixtureHome = FixtureHome(FixtureNativeTasks()),
                                private val now: () -> Long = { System.currentTimeMillis() / 1000 }) : NativeAuthority {
    private data class Approval(val state: String, val challenge: String, val account: String, val expiresAt: Long)
    private val codes = mutableMapOf<String, Approval>()
    var exchangeCount = 0; private set
    var inspectCount = 0; private set
    var logoutCount = 0; private set
    fun approve(start: NativeStart, account: String): String {
        require(account in setOf("fixture-a", "fixture-b"))
        codes.entries.removeAll { it.value.expiresAt <= now() || it.value.state == start.state }
        check(codes.size < 8)
        val code = requestId() + requestId()
        codes[code] = Approval(start.state, start.challenge, account, now() + 600)
        return "$FIXTURE_RETURN?state=${start.state}&code=$code"
    }
    fun deny(state: String) = "$FIXTURE_RETURN?state=$state&error=access_denied"
    override suspend fun exchange(request: NativeExchange): AuthSecret {
        exchangeCount++
        val approval = codes.remove(request.code.value) ?: throw IOException("Synthetic code unavailable")
        if (approval.state != request.state || approval.challenge != pkce(request.verifier) || approval.expiresAt <= now())
            throw IOException("Synthetic code does not match pending login")
        val credential = AuthSecret("fixture-session-" + requestId() + requestId())
        grants.put(FixtureGrant(sha256(credential.value.encodeToByteArray()), approval.account, requestId(), now() + 3600))
        return credential
    }
    override suspend fun inspect(credential: AuthSecret): AuthorityCheck {
        inspectCount++
        val grant = grants.find(sha256(credential.value.encodeToByteArray())) ?: return AuthorityCheck.Ended(EndReason.REVOKED)
        return if (grant.expiresAt <= now()) AuthorityCheck.Ended(EndReason.EXPIRED) else AuthorityCheck.Verified(grant.proof())
    }
    override fun gateway(credential: AuthSecret, proof: SessionProof): MobileGateway {
        val upstream = home.gateway(proof.username)
        // Emulates the existing server's session and binding check at every owned operation.
        return object : MobileGateway {
            suspend fun guard() {
                val checked = (inspect(credential) as? AuthorityCheck.Verified)?.proof ?: throw AccessLost()
                if (!checked.sameSession(proof) || checked.generation != proof.generation) throw AccessLost()
            }
            override suspend fun account(): AccountView { guard(); return upstream.account() }
            override suspend fun devices(): List<Device> { guard(); return upstream.devices() }
            override suspend fun conversations(deviceId: String): List<Conversation> { guard(); return upstream.conversations(deviceId) }
            override suspend fun history(): List<ChatRun> { guard(); return upstream.history() }
            override suspend fun send(message: OutboundMessage): ChatRun { guard(); return upstream.send(message) }
            override suspend fun result(previous: ChatRun): ChatRun { guard(); return upstream.result(previous) }
            override suspend fun recoverChat(id: String): ChatRun { guard(); return upstream.recoverChat(id) }
            override suspend fun savedChat(target: TaskObservation): ChatRun { guard(); return upstream.savedChat(target) }
            override suspend fun jobs(): JobsPage { guard(); return upstream.jobs() }
            override suspend fun cancelWaitingJob(jobId: String): CancelReceipt { guard(); return upstream.cancelWaitingJob(jobId) }
            override suspend fun artifact(jobId: String): Artifact { guard(); return upstream.artifact(jobId) }
        }
    }
    override suspend fun logout(credential: AuthSecret): Boolean {
        logoutCount++
        return grants.remove(sha256(credential.value.encodeToByteArray()))
    }
}

internal interface SessionFixtureEnvironment {
    val authority: FixtureAuthority
    val vault: SessionVault
}
private var defaultFixture: SessionFixtureEnvironment? = null
internal fun sessionFixture(app: Application): SessionFixtureEnvironment {
    // The test Application can install an isolated vault/key for JVM tests. Shipping fixture uses AndroidKeyStore.
    (app as? SessionFixtureEnvironment)?.let { return it }
    return defaultFixture ?: object : SessionFixtureEnvironment {
        override val authority = FixtureAuthority(PersistentFixtureGrants(app),
            FixtureHome(FixtureNativeTasks(app.getSharedPreferences("m4-synthetic-job-states", Context.MODE_PRIVATE)),
                fixtureArtifactSamples(app)))
        override val vault = EncryptedSessionVault.forApp(app)
    }.also { defaultFixture = it }
}

internal fun fixtureBrowserIntent(context: Context, start: NativeStart) = Intent(context, FixtureApprovalActivity::class.java).apply {
    putExtra("state", start.state); putExtra("challenge", start.challenge)
    putExtra("section", start.selection.section.name); putExtra("locale", start.selection.locale.wire)
}
internal fun parseFixtureStart(intent: Intent): NativeStart? = runCatching {
    NativeStart(intent.getStringExtra("state") ?: error("missing state"), intent.getStringExtra("challenge") ?: error("missing challenge"),
        HomeSelection(MobileDestination.valueOf(intent.getStringExtra("section") ?: ""),
            HomeLocale.entries.single { it.wire == intent.getStringExtra("locale") }))
}.getOrNull()

/** Explicitly non-exported native stand-in for the future external user-agent. Takes no passwords, Google tokens or cookies. */
class FixtureApprovalActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val start = parseFixtureStart(intent) ?: run { finish(); return }
        val auth = sessionFixture(application).authority
        fun complete(value: String) { setResult(Activity.RESULT_OK, Intent().setData(Uri.parse(value))); finish() }
        setContent {
            BackHandler { complete(auth.deny(start.state)) }
            LuchTheme {
                ApprovalPage(start.selection.locale, onApprove = { complete(auth.approve(start, it)) }, onCancel = { complete(auth.deny(start.state)) })
            }
        }
    }
}
@Composable private fun ApprovalPage(locale: HomeLocale, onApprove: (String) -> Unit, onCancel: () -> Unit) {
    val ru = locale == HomeLocale.RU
    Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        LuchWordmark(100.dp)
        Text(if (ru) "Тест авторизации" else "Authorization fixture", style = MaterialTheme.typography.titleLarge)
        Text(if (ru) "Локальная имитация окна согласия. Google и рабочий аккаунт не подключаются." else
            "Local consent stand-in. No Google or production account is connected.")
        Button(onClick = { onApprove("fixture-a") }, modifier = Modifier.fillMaxWidth()) { Text("Fixture A") }
        Button(onClick = { onApprove("fixture-b") }, modifier = Modifier.fillMaxWidth()) { Text("Fixture B") }
        TextButton(onClick = onCancel) { Text(if (ru) "Отмена" else "Cancel") }
    }
}
