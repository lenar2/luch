package com.luch.mobile

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.io.IOException

internal enum class Notice {
    NONE, LOADING, SIGN_IN_REQUIRED, NOT_LINKED, DIFFERENT_ACCOUNT, READ_UNAVAILABLE,
    CHOOSE_CONVERSATION, NO_CONVERSATIONS, MESSAGE_TOO_LARGE, MEDIA_NOT_UPLOADED,
    SEND_NOT_CONFIRMED, JOURNAL_UNAVAILABLE, ACCEPTED, RESULT_UNCONFIRMED, FILE_UNAVAILABLE,
    IMPORT_UNAVAILABLE,
}

internal data class WorkspaceState(
    val epoch: Long = 0,
    val account: AccountView? = null,
    val busy: Boolean = false,
    val notice: Notice = Notice.NONE,
    val devices: List<Device> = emptyList(),
    val selectedDevice: Device? = null,
    val conversations: List<Conversation> = emptyList(),
    val selectedConversation: Conversation? = null,
    val draft: String = "",
    val attachments: List<LocalAttachment> = emptyList(),
    val mediaPending: Boolean = false,
    val history: List<ChatRun> = emptyList(),
    val unresolved: Set<String> = emptySet(),
    val jobs: List<CoreJob> = emptyList(),
    val jobsPartial: Boolean = false,
    val artifact: Artifact? = null,
) {
    val canSend get() = !busy && account?.capabilities?.chat == true &&
        selectedConversation != null && draft.isNotBlank() && attachments.isEmpty() && !mediaPending && unresolved.isEmpty()
    val visibleHistory get() = selectedConversation?.let { route -> history.filter { it.conversation == route } } ?: history
}

/** A crash recovery journal of opaque request IDs only, scoped to a verified Home account. */
internal interface PendingJournal {
    fun ids(scope: String): Set<String>
    fun add(scope: String, id: String): Boolean
    fun remove(scope: String, id: String)
}

internal class MemoryJournal : PendingJournal {
    private val values = mutableMapOf<String, Set<String>>()
    override fun ids(scope: String) = values[scope].orEmpty()
    override fun add(scope: String, id: String): Boolean {
        values[scope] = ids(scope) + id
        return true
    }
    override fun remove(scope: String, id: String) { values[scope] = ids(scope) - id }
}

/**
 * UI state machine. All calls are made on one UI dispatcher (suspension is allowed).
 * A changed epoch invalidates all delayed reads, submissions, downloads and picker results.
 * The server owns tasks/history/results; no local message history or backend is introduced.
 */
internal class Workspace(private val journal: PendingJournal, private val newId: () -> String = ::requestId) {
    private val mutable = MutableStateFlow(WorkspaceState())
    val state: StateFlow<WorkspaceState> = mutable.asStateFlow()
    private var gateway: MobileGateway? = null
    private var epoch = 0L

    fun currentEpoch() = epoch
    private fun isCurrent(g: MobileGateway, e: Long) = gateway === g && epoch == e
    private fun update(change: (WorkspaceState) -> WorkspaceState) { mutable.value = change(mutable.value) }
    private fun accessLost() {
        gateway = null
        epoch++
        mutable.value = WorkspaceState(epoch = epoch, notice = Notice.SIGN_IN_REQUIRED)
    }

    fun disconnect() {
        gateway = null
        epoch++
        mutable.value = WorkspaceState(epoch = epoch)
    }

    suspend fun connect(g: MobileGateway) {
        epoch++
        val e = epoch
        gateway = g
        mutable.value = WorkspaceState(epoch = e, busy = true, notice = Notice.LOADING)
        try {
            load(g, e)
        } catch (x: CancellationException) {
            throw x
        } catch (_: AccessLost) {
            if (isCurrent(g, e)) accessLost()
        } catch (_: Exception) {
            if (isCurrent(g, e)) update { it.copy(notice = Notice.READ_UNAVAILABLE) }
        } finally {
            if (isCurrent(g, e)) update { it.copy(busy = false) }
        }
    }

    private suspend fun operate(failure: Notice, action: suspend (MobileGateway, Long) -> Unit) {
        val g = gateway ?: return
        val e = epoch
        if (state.value.busy) return
        update { it.copy(busy = true, notice = Notice.NONE) }
        try {
            action(g, e)
        } catch (x: CancellationException) {
            throw x
        } catch (_: AccessLost) {
            if (isCurrent(g, e)) accessLost()
        } catch (_: Exception) {
            if (isCurrent(g, e)) update { it.copy(notice = failure) }
        } finally {
            if (isCurrent(g, e)) update { it.copy(busy = false) }
        }
    }

    private fun reconcile(scope: String, rows: List<ChatRun>): Set<String> {
        val shown = rows.map(ChatRun::id).toSet()
        val pending = journal.ids(scope)
        pending.intersect(shown).forEach { journal.remove(scope, it) }
        // The Home history is bounded. Absence is NOT proof an operation did not happen.
        return pending - shown
    }

    private suspend fun load(g: MobileGateway, e: Long) {
        val account = g.account()
        if (!isCurrent(g, e)) return
        if (!account.coreReady) {
            // Same Home name does not authorize another Core binding. Clear sensitive local state.
            epoch++
            mutable.value = WorkspaceState(epoch = epoch, account = account, notice =
                if (account.differentCoreAccount) Notice.DIFFERENT_ACCOUNT else Notice.NOT_LINKED)
            return
        }
        val rows = g.history()
        if (!isCurrent(g, e)) return
        val previous = state.value
        val same = previous.account?.journalScope == account.journalScope
        update {
            (if (same) it else WorkspaceState(epoch = e, busy = true)).copy(
                account = account, history = rows,
                unresolved = reconcile(account.journalScope, rows),
                notice = Notice.NONE,
                artifact = null, // a refreshed view never keeps a stale downloaded file
                devices = if (account.capabilities.chat) it.devices else emptyList(),
                selectedDevice = if (account.capabilities.chat) it.selectedDevice else null,
                conversations = if (account.capabilities.chat) it.conversations else emptyList(),
                selectedConversation = if (account.capabilities.chat) it.selectedConversation else null,
                jobs = emptyList(), jobsPartial = false,
            )
        }
        if (account.capabilities.jobList) {
            try {
                val page = g.jobs()
                if (isCurrent(g, e)) update { it.copy(jobs = page.jobs, jobsPartial = page.partial) }
            } catch (x: CancellationException) {
                throw x
            } catch (x: AccessLost) {
                throw x
            } catch (_: Exception) {
                if (isCurrent(g, e)) update { it.copy(jobsPartial = true, notice = Notice.READ_UNAVAILABLE) }
            }
        }
    }

    suspend fun refresh() = operate(Notice.READ_UNAVAILABLE) { g, e -> load(g, e) }

    suspend fun loadConversations() = operate(Notice.READ_UNAVAILABLE) { g, e ->
        if (state.value.account?.capabilities?.chat != true) return@operate
        update { it.copy(devices = emptyList(), selectedDevice = null, conversations = emptyList(), selectedConversation = null) }
        val devices = g.devices()
        if (isCurrent(g, e)) update { it.copy(devices = devices,
            notice = if (devices.isEmpty()) Notice.NO_CONVERSATIONS else Notice.CHOOSE_CONVERSATION) }
    }

    suspend fun selectDevice(device: Device) = operate(Notice.READ_UNAVAILABLE) { g, e ->
        if (device !in state.value.devices) return@operate
        update { it.copy(selectedDevice = device, conversations = emptyList(), selectedConversation = null) }
        val routes = g.conversations(device.id)
        if (isCurrent(g, e)) update { it.copy(conversations = routes,
            notice = if (routes.isEmpty()) Notice.NO_CONVERSATIONS else Notice.CHOOSE_CONVERSATION) }
    }

    fun selectConversation(route: Conversation) {
        if (!state.value.busy && route in state.value.conversations) {
            update { it.copy(selectedConversation = route, notice = Notice.NONE) }
        }
    }

    fun editDraft(text: String) { if (state.value.account != null) update { it.copy(draft = text) } }

    /** Local M2 staging/uncertainty must never silently become a text-only M1 send. */
    fun setMediaPending(e: Long, pending: Boolean) {
        if (e == epoch && state.value.account != null) update { it.copy(mediaPending = pending) }
    }

    fun stageAttachments(e: Long, items: List<LocalAttachment>) {
        if (e != epoch || state.value.account == null) return
        update { it.copy(attachments = (it.attachments + items).distinctBy(LocalAttachment::uri),
            notice = if (items.isEmpty()) Notice.IMPORT_UNAVAILABLE else Notice.MEDIA_NOT_UPLOADED) }
    }

    fun appendSharedText(e: Long, text: String) {
        if (e == epoch && state.value.account != null && text.isNotBlank()) {
            update { it.copy(draft = listOf(it.draft, text).filter(String::isNotBlank).joinToString("\n")) }
        }
    }

    fun removeAttachment(uri: String) = update {
        it.copy(attachments = it.attachments.filterNot { a -> a.uri == uri },
            notice = if (it.attachments.size <= 1 && it.notice == Notice.MEDIA_NOT_UPLOADED) Notice.NONE else it.notice)
    }

    private fun merge(row: ChatRun) = update { s ->
        val previous = s.history.firstOrNull { it.id == row.id }
        // A terminal, proven result is never regressed by a delayed status snapshot.
        val value = if (previous?.isProven == true && !row.isProven) previous else row
        s.copy(history = (s.history.filterNot { it.id == row.id } + value).sortedBy { it.createdSeconds })
    }

    suspend fun send() {
        val snapshot = state.value
        val account = snapshot.account ?: return
        if (snapshot.attachments.isNotEmpty() || snapshot.mediaPending) {
            update { it.copy(notice = Notice.MEDIA_NOT_UPLOADED) }
            return
        }
        if (!snapshot.canSend) return
        val route = snapshot.selectedConversation ?: return
        val outgoing = OutboundMessage(newId(), route, snapshot.draft.trim())
        if (outgoing.wireBody().size > HOME_BODY_MAX) {
            update { it.copy(notice = Notice.MESSAGE_TOO_LARGE) }
            return
        }
        operate(Notice.SEND_NOT_CONFIRMED) { g, e ->
            // Commit the request identity BEFORE sending; neither reconnect nor a process restart replays it.
            if (!journal.add(account.journalScope, outgoing.id)) {
                update { it.copy(notice = Notice.JOURNAL_UNAVAILABLE) }
                return@operate
            }
            update { it.copy(draft = "", unresolved = it.unresolved + outgoing.id, artifact = null) }
            val row = g.send(outgoing)
            if (!isCurrent(g, e)) return@operate
            journal.remove(account.journalScope, outgoing.id)
            merge(row)
            update { it.copy(unresolved = it.unresolved - outgoing.id,
                notice = if (row.phase == ChatPhase.PENDING || row.isProven) Notice.ACCEPTED else Notice.RESULT_UNCONFIRMED) }
        }
    }

    /** Must be explicit; abandons a local uncertainty marker, never retries the previous text or ID. */
    fun startNewDraft() {
        val s = state.value
        if (s.busy || s.account == null) return
        s.unresolved.forEach { journal.remove(s.account.journalScope, it) }
        update { it.copy(unresolved = emptySet(), draft = "", notice = Notice.NONE) }
    }

    suspend fun readResult(id: String) = operate(Notice.RESULT_UNCONFIRMED) { g, e ->
        val s = state.value
        if (s.account?.capabilities?.resultRead != true) return@operate
        val row = s.history.firstOrNull { it.id == id && it.canReadResult } ?: return@operate
        val latest = g.result(row)
        if (isCurrent(g, e)) merge(latest)
    }

    suspend fun readArtifact(id: String) = operate(Notice.FILE_UNAVAILABLE) { g, e ->
        val s = state.value
        if (s.account?.capabilities?.artifactRead != true || s.jobs.none { it.id == id && it.mayReadFile }) return@operate
        update { it.copy(artifact = null) }
        val file = g.artifact(id)
        if (isCurrent(g, e) && file.jobId == id) update { it.copy(artifact = file) }
    }

    fun currentArtifact(e: Long): Artifact? = state.value.takeIf { e == epoch && it.account?.coreReady == true }?.artifact
    fun clearArtifact() = update { it.copy(artifact = null) }
}
