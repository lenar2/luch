package com.luch.mobile

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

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
    val nativeTasks: NativeTasksState = NativeTasksState(),
    val artifact: Artifact? = null,
    val openedResult: SavedResultView? = null,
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
internal class Workspace(private val journal: PendingJournal, private val newId: () -> String = ::requestId,
                         taskJournal: NativeTaskJournal = MemoryTaskJournal()) {
    private val mutable = MutableStateFlow(WorkspaceState())
    val state: StateFlow<WorkspaceState> = mutable.asStateFlow()
    private var gateway: MobileGateway? = null
    private var epoch = 0L
    private val taskRecovery = TaskRecovery(taskJournal)
    /** Synchronous fresh-read observation only. The session host owns admission and notification policy. */
    var onTaskObservation: ((Long, String, List<TaskObservation>) -> Unit)? = null

    fun currentEpoch() = epoch
    private fun isCurrent(g: MobileGateway, e: Long) = gateway === g && epoch == e
    private fun update(change: (WorkspaceState) -> WorkspaceState) { mutable.value = change(mutable.value) }
    private fun observed(scope: String, values: List<TaskObservation>) {
        if (state.value.account?.journalScope == scope && state.value.account?.coreReady == true && values.isNotEmpty())
            runCatching { onTaskObservation?.invoke(epoch, scope, values) }
    }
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
        var historyAvailable = true
        val rows = try { g.history() } catch (x: CancellationException) { throw x }
        catch (x: AccessLost) { throw x } catch (_: Exception) { historyAvailable = false; emptyList() }
        if (!isCurrent(g, e)) return
        val previous = state.value
        val same = previous.account?.journalScope == account.journalScope
        update {
            (if (same) it else WorkspaceState(epoch = e, busy = true)).copy(
                account = account, history = if (historyAvailable) rows else if (same) it.history else emptyList(),
                unresolved = if (historyAvailable) reconcile(account.journalScope, rows) else journal.ids(account.journalScope),
                notice = if (historyAvailable) Notice.NONE else Notice.READ_UNAVAILABLE,
                artifact = null, // a refreshed view never keeps a stale downloaded file
                openedResult = null,
                devices = if (account.capabilities.chat) it.devices else emptyList(),
                selectedDevice = if (account.capabilities.chat) it.selectedDevice else null,
                conversations = if (account.capabilities.chat) it.conversations else emptyList(),
                selectedConversation = if (account.capabilities.chat) it.selectedConversation else null,
                jobs = if (same && account.capabilities.jobList) it.jobs else emptyList(), jobsPartial = false,
                nativeTasks = if (same && account.capabilities.jobList) it.nativeTasks else NativeTasksState(),
            )
        }
        if (historyAvailable) observed(account.journalScope, rows.mapNotNull { it.taskObservation() })
        if (account.capabilities.jobList) {
            loadNativeTasks(g, e, account.journalScope)
        }
    }

    private suspend fun loadNativeTasks(g: MobileGateway, e: Long, scope: String): Boolean {
        val before = taskRecovery.readBefore(scope)
        return try {
            val page = g.jobs()
            if (isCurrent(g, e) && state.value.account?.journalScope == scope) {
                val projected = taskRecovery.accept(scope, before, page)
                update { s -> s.copy(jobs = page.jobs, jobsPartial = page.partial, nativeTasks = projected,
                    artifact = s.artifact?.takeUnless { file -> projected.entries.any { it.id == file.jobId && it.freshness == TaskFreshness.CONFLICT } }) }
                val sourceAvailable = page.sources["companion"]?.available == true
                if (sourceAvailable)
                    observed(scope, projected.entries.mapNotNull { it.taskObservation() })
                sourceAvailable
            } else false
        } catch (x: CancellationException) { throw x }
        catch (x: AccessLost) { throw x }
        catch (_: Exception) {
            if (isCurrent(g, e) && state.value.account?.journalScope == scope)
                update { it.copy(jobs = emptyList(), jobsPartial = true, nativeTasks = taskRecovery.unavailable(scope, it.nativeTasks)) }
            false
        }
    }

    /** Read the existing bounded status snapshot; never submit/replay/cancel as a side effect of recovery. */
    suspend fun refreshTasks() = operate(Notice.READ_UNAVAILABLE) { g, e ->
        val account = state.value.account ?: return@operate
        if (account.coreReady && account.capabilities.jobList) loadNativeTasks(g, e, account.journalScope)
    }

    /** Explicit waiting-job cancellation only, with a durable one-shot intent under the verified binding. */
    suspend fun cancelTask(id: String) {
        val s = state.value
        val account = s.account ?: return
        val chosen = s.nativeTasks.entries.firstOrNull { it.id == id } ?: return
        if (s.busy || !account.coreReady || !account.capabilities.jobList || !s.nativeTasks.mayCancel(chosen)) return
        operate(Notice.READ_UNAVAILABLE) { g, e ->
            val started = taskRecovery.begin(account.journalScope, chosen)
            if (started == null) {
                update { it.copy(nativeTasks = it.nativeTasks.copy(journalReady = false)) }; return@operate
            }
            update { it.copy(nativeTasks = taskRecovery.sending(it.nativeTasks, started)) }
            fun receipt(value: CancelReceipt) {
                if (isCurrent(g, e) && state.value.account?.journalScope == account.journalScope) {
                    update { it.copy(nativeTasks = taskRecovery.received(account.journalScope, it.nativeTasks, started, value)) }
                    val exact = state.value.nativeTasks.entries.singleOrNull { it.id == id }?.taskObservation()
                    if (exact != null && exact.phase == ObservedPhase.CANCELLED) observed(account.journalScope, listOf(exact))
                }
            }
            try { receipt(g.cancelWaitingJob(id)) }
            catch (x: CancellationException) { receipt(CancelReceipt(id, CancelKind.UNCONFIRMED)); throw x }
            catch (x: AccessLost) { throw x }
            catch (_: Exception) { receipt(CancelReceipt(id, CancelKind.UNCONFIRMED)) }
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
            row.taskObservation()?.let { observed(account.journalScope, listOf(it)) }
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
        if (isCurrent(g, e)) {
            merge(latest)
            latest.taskObservation()?.let { observed(s.account.journalScope, listOf(it)) }
        }
    }

    suspend fun readArtifact(id: String) = operate(Notice.FILE_UNAVAILABLE) { g, e ->
        val s = state.value
        if (s.account?.capabilities?.artifactRead != true || s.nativeTasks.entries.none { it.id == id && it.mayReadFile }) return@operate
        update { it.copy(artifact = null) }
        val file = g.artifact(id)
        if (isCurrent(g, e) && file.jobId == id) update { it.copy(artifact = file) }
    }

    /** Notification detail is a re-read of a previously observed terminal identity, never an action invocation. */
    suspend fun openSavedResult(scope: String, target: TaskObservation): Boolean {
        val s = state.value
        if (!target.terminal || s.busy || gateway == null || s.account?.coreReady != true ||
            s.account.journalScope != scope) return false
        operate(Notice.READ_UNAVAILABLE) { g, e ->
            val reading = SavedResultView(target)
            update { it.copy(openedResult = reading, artifact = null) }
            fun current() = isCurrent(g, e) && state.value.account?.journalScope == scope &&
                state.value.openedResult == reading
            fun unavailable() {
                if (current()) update { it.copy(openedResult = reading.copy(phase = ResultViewPhase.UNAVAILABLE), artifact = null) }
            }
            // Same-session readback after the response body, before exposing reply/bytes/status.
            // This complements the owner-side post-body session check (A38) and our local epoch fence.
            suspend fun authorizedAfterRead(): Boolean {
                if (!current()) return false
                val latest = g.account()
                if (!current()) return false
                if (!latest.coreReady || latest.journalScope != scope || latest.differentCoreAccount) throw AccessLost()
                if (target.file && !latest.capabilities.artifactRead ||
                    target.kind == ResultKind.NATIVE && !target.file && !latest.capabilities.jobList) throw ProtocolFailure()
                return true
            }
            try {
                when {
                    target.kind == ResultKind.CHAT -> {
                        val row = g.savedChat(target)
                        if (!target.matches(row)) throw ProtocolFailure()
                        if (authorizedAfterRead()) update { it.copy(openedResult = reading.copy(phase = ResultViewPhase.CHAT, chat = row)) }
                    }
                    target.file -> {
                        if (!s.account.capabilities.artifactRead) throw ProtocolFailure()
                        // This existing GET verifies subject, exact UUID and byte receipt independently of recent list retention.
                        val file = g.artifact(target.id)
                        if (file.jobId != target.id) throw ProtocolFailure()
                        if (authorizedAfterRead()) update { it.copy(openedResult = reading.copy(phase = ResultViewPhase.FILE), artifact = file) }
                    }
                    else -> {
                        if (!s.account.capabilities.jobList) throw ProtocolFailure()
                        val sourceAvailable = loadNativeTasks(g, e, scope)
                        if (!current()) return@operate
                        if (!sourceAvailable) throw ProtocolFailure()
                        val row = state.value.nativeTasks.entries.singleOrNull { it.id == target.id }
                        if (row == null || row.taskObservation() != target || row.freshness != TaskFreshness.CURRENT) throw ProtocolFailure()
                        if (authorizedAfterRead()) update { it.copy(openedResult = reading.copy(phase = ResultViewPhase.STATUS, status = row.phase)) }
                    }
                }
            } catch (x: CancellationException) { unavailable(); throw x }
            catch (x: AccessLost) { throw x }
            catch (_: Exception) { unavailable() }
        }
        return true
    }

    fun closeSavedResult() = update { if (it.openedResult == null) it else it.copy(openedResult = null, artifact = null) }

    fun currentArtifact(e: Long): Artifact? = state.value.takeIf { e == epoch && it.account?.coreReady == true }?.artifact
    fun clearArtifact() = update { it.copy(artifact = null) }
}
