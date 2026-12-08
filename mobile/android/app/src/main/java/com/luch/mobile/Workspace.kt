package com.luch.mobile

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

internal enum class Notice {
    NONE, LOADING, SIGN_IN_REQUIRED, NOT_LINKED, DIFFERENT_ACCOUNT, READ_UNAVAILABLE,
    CHOOSE_CONVERSATION, NO_CONVERSATIONS, MESSAGE_TOO_LARGE, MEDIA_NOT_UPLOADED,
    SEND_NOT_CONFIRMED, JOURNAL_UNAVAILABLE, ACCEPTED, RESULT_UNCONFIRMED, FILE_UNAVAILABLE,
    IMPORT_UNAVAILABLE, EARLIER_ANSWERS_UNAVAILABLE,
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
    // Opaque tracked requests absent from the current Home history/readback, not fabricated rows.
    val chatRecoveryIds: Set<String> = emptySet(),
    // Earlier verified receipts without a fresh row in the current History snapshot.
    val earlierSavedChats: List<RecoveredChatReference> = emptyList(),
    val jobs: List<CoreJob> = emptyList(),
    val jobsPartial: Boolean = false,
    val nativeTasks: NativeTasksState = NativeTasksState(),
    val artifact: Artifact? = null,
    val openedResult: SavedResultView? = null,
    val artifactSelection: ArtifactMemo? = null,
    val artifactJournalReady: Boolean = true,
    val voiceDraftStatus: VoiceDraftStatus = VoiceDraftStatus.NONE,
    val conversationRemembered: Boolean = true,
    // Publish the existing editor revision with the rendered snapshot. Equal text after a
    // rapid edit/clear or route round trip must not recreate authority for an older action.
    val composerRevision: Long = 0,
    // Unlike the example/dictation revision, this identifies the editor context, not its text.
    // Consecutive edits (including composing text) from the live editor share this stamp.
    val editorContextRevision: Long = 0,
) {
    val canSend get() = !busy && account?.capabilities?.chat == true &&
        selectedConversation != null && draft.isNotBlank() && attachments.isEmpty() && !mediaPending && unresolved.isEmpty()
    val visibleHistory get() = selectedConversation?.let { route -> history.filter { it.conversation == route } } ?: history
    fun canCheckChat(row: ChatRun) = account?.capabilities?.resultRead == true &&
        (row.canReadResult || (row.id in unresolved && !row.isProven))
}

/** Local render-time permission for one signed-in blank-fill, never a send or provider grant. */
internal data class SignedInExampleAnchor(val epoch: Long, val scope: String, val revision: Long,
                                          val conversation: Conversation?, val locale: HomeLocale)

internal fun WorkspaceState.signedInExampleAnchor(locale: HomeLocale): SignedInExampleAnchor? =
    account?.takeIf { it.capabilities.chat && draft.isBlank() && openedResult == null && visibleHistory.isEmpty() }
        ?.let { SignedInExampleAnchor(epoch, it.journalScope, composerRevision, selectedConversation, locale) }

/** Local input destination of a signed-in editor presentation; never a send or provider grant. */
internal data class SignedInEditorAnchor(val epoch: Long, val scope: String, val contextRevision: Long,
                                         val conversation: Conversation?, val locale: HomeLocale)

internal fun WorkspaceState.signedInEditorAnchor(locale: HomeLocale): SignedInEditorAnchor? =
    account?.takeIf { openedResult == null }
        ?.let { SignedInEditorAnchor(epoch, it.journalScope, editorContextRevision, selectedConversation, locale) }

/** Crash recovery of opaque Home request IDs, carrier IDs and terminal references.
 * The existing scope is the verified account/binding; no message or result is persisted here.
 * An admission marker without a carrier is not a receipt. */
internal interface PendingJournal {
    fun ids(scope: String): Set<String>
    fun admitted(scope: String): Map<String, String>
    fun add(scope: String, id: String): Boolean
    fun admit(scope: String, id: String, carrier: String): Boolean
    fun remove(scope: String, id: String): Boolean
    fun completed(scope: String): List<RecoveredChatReference>
    /** One write retires a tracked pending marker and records its verified reference. */
    fun complete(scope: String, reference: RecoveredChatReference): Boolean
    fun clearCompleted(scope: String)
    // Scheduling hint only. Unlike a carrier or terminal receipt, a cursor
    // neither acknowledges admission nor removes an original request.
    fun recoveryCursor(scope: String): String?
    fun markRecoveryAttempt(scope: String, id: String): Boolean
}

internal class MemoryJournal : PendingJournal {
    private val values = mutableMapOf<String, Set<String>>()
    private val carriers = mutableMapOf<String, Map<String, String>>()
    private val recoveryCursors = mutableMapOf<String, String>()
    private val saved = mutableMapOf<String, List<RecoveredChatReference>>()
    override fun ids(scope: String) = values[scope].orEmpty()
    override fun admitted(scope: String) = carriers[scope].orEmpty()
    override fun add(scope: String, id: String): Boolean {
        values[scope] = ids(scope) + id
        return true
    }
    override fun admit(scope: String, id: String, carrier: String): Boolean {
        require(REQUEST_ID.matches(id) && CHAT_JOB_ID.matches(carrier))
        if (admitted(scope)[id]?.let { it != carrier } == true) return false
        values[scope] = ids(scope) + id
        carriers[scope] = admitted(scope) + (id to carrier)
        return true
    }
    override fun remove(scope: String, id: String): Boolean {
        values[scope] = ids(scope) - id
        carriers[scope] = admitted(scope) - id
        return true
    }
    override fun completed(scope: String) = saved[scope].orEmpty()
    override fun complete(scope: String, reference: RecoveredChatReference): Boolean {
        val existing = completed(scope)
        if (reference.id !in ids(scope) ||
            admitted(scope)[reference.id]?.let { it != reference.target.carrier } == true ||
            existing.any { it.id == reference.id && it != reference }) return false
        saved[scope] = newestRecoveredChats(existing.filterNot { it.id == reference.id } + reference)
        return remove(scope, reference.id)
    }
    override fun clearCompleted(scope: String) { saved.remove(scope) }
    override fun recoveryCursor(scope: String) = recoveryCursors[scope]
    override fun markRecoveryAttempt(scope: String, id: String): Boolean {
        require(REQUEST_ID.matches(id))
        recoveryCursors[scope] = id
        return true
    }
}

/**
 * UI state machine. All calls are made on one UI dispatcher (suspension is allowed).
 * A changed epoch invalidates all delayed reads, submissions, downloads and picker results.
 * The server owns tasks/history/results; no local message history or backend is introduced.
 */
internal class Workspace(private val journal: PendingJournal, private val newId: () -> String = ::requestId,
                         taskJournal: NativeTaskJournal = MemoryTaskJournal(),
                         private val artifactJournal: ArtifactJournal = MemoryArtifactJournal(),
                         voiceDraftStore: VoiceDraftStore = MemoryVoiceDraftStore(),
                         private val conversationChoices: ConversationChoiceStore = MemoryConversationChoiceStore()) {
    private val mutable = MutableStateFlow(WorkspaceState())
    val state: StateFlow<WorkspaceState> = mutable.asStateFlow()
    private var gateway: MobileGateway? = null
    private var epoch = 0L
    private var artifactBinding: NoticeBinding? = null
    private val taskRecovery = TaskRecovery(taskJournal)
    private val voiceDraft = VoiceDraft(voiceDraftStore)
    private var composerRevision = 0L
    private var editorContextRevision = 0L
    // A failed cursor write must not pin subsequent refreshes in this process.
    // The durable journal remains the only source of retained IDs/carriers.
    private val attemptedRecovery = mutableMapOf<String, String>()
    // Synchronous UI fence: even two rapid route/editor changes cannot revive an old callback.
    var onVoiceContextChanged: (() -> Unit)? = null
    /** Synchronous fresh-read observation only. The session host owns admission and notification policy. */
    var onTaskObservation: ((Long, String, List<TaskObservation>) -> Unit)? = null

    fun currentEpoch() = epoch
    private fun isCurrent(g: MobileGateway, e: Long) = gateway === g && epoch == e
    private fun replace(next: WorkspaceState) {
        val before = mutable.value
        val composerChanged = before.epoch != next.epoch || before.account != next.account ||
            before.selectedConversation != next.selectedConversation || before.draft != next.draft ||
            before.openedResult != next.openedResult
        if (composerChanged) composerRevision++
        if (before.epoch != next.epoch || before.account?.journalScope != next.account?.journalScope ||
            before.selectedConversation != next.selectedConversation || before.openedResult != next.openedResult)
            editorContextRevision++
        mutable.value = if (next.composerRevision == composerRevision && next.editorContextRevision == editorContextRevision) next
            else next.copy(composerRevision = composerRevision, editorContextRevision = editorContextRevision)
        if (composerChanged || before.history != next.history) onVoiceContextChanged?.invoke()
    }
    private fun update(change: (WorkspaceState) -> WorkspaceState) { replace(change(mutable.value)) }
    private fun observed(scope: String, values: List<TaskObservation>) {
        if (state.value.account?.journalScope == scope && state.value.account?.coreReady == true && values.isNotEmpty())
            runCatching { onTaskObservation?.invoke(epoch, scope, values) }
    }
    private fun accessLost() {
        (state.value.account?.journalScope ?: artifactBinding?.scope)?.let(::purgeRecoveredChats)
        gateway = null
        epoch++
        artifactBinding = null
        voiceDraft.detach()
        replace(WorkspaceState(epoch = epoch, notice = Notice.SIGN_IN_REQUIRED))
    }

    fun disconnect() {
        gateway = null
        epoch++
        artifactBinding = null
        voiceDraft.detach()
        replace(WorkspaceState(epoch = epoch))
    }

    suspend fun connect(g: MobileGateway, binding: NoticeBinding? = null) {
        epoch++
        val e = epoch
        gateway = g
        artifactBinding = binding
        voiceDraft.detach()
        replace(WorkspaceState(epoch = e, busy = true, notice = Notice.LOADING))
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

    private fun matchesCarrier(scope: String, row: ChatRun): Boolean =
        journal.admitted(scope)[row.id]?.let { it == row.carrierId } ?: true

    private fun rememberChat(scope: String, row: ChatRun): Boolean {
        if (!matchesCarrier(scope, row)) return false
        return when {
            row.isProven && row.carrierId != null -> row.id !in journal.ids(scope) ||
                RecoveredChatReference.of(row)?.let { journal.complete(scope, it) } == true
            row.canReadResult -> journal.admitted(scope)[row.id] == row.carrierId ||
                journal.admit(scope, row.id, row.carrierId!!)
            // In particular, ADMITTING and UNKNOWN without a carrier cannot retire an
            // interrupted submit marker. There has been no proof of admission.
            else -> true
        }
    }

    private fun recoveryState(s: WorkspaceState, scope: String): WorkspaceState {
        val ids = journal.ids(scope)
        val seen = s.history.map(ChatRun::id).toSet()
        val earlier = if (s.account?.capabilities?.resultRead == true)
            journal.completed(scope).filter { it.id !in seen && it.id !in ids }
                .sortedByDescending(RecoveredChatReference::createdSeconds)
        else emptyList()
        return s.copy(unresolved = ids - journal.admitted(scope).keys,
            chatRecoveryIds = ids - seen, earlierSavedChats = earlier)
    }

    fun purgeRecoveredChats(scope: String) { runCatching { journal.clearCompleted(scope) } }

    /** Read the original IDs outside Home's latest twenty; never replay the saved message.
     * Keep failed/absent IDs as opaque recovery entries, with a manual check for every ID. */
    private suspend fun recoverMissing(g: MobileGateway, e: Long, account: AccountView,
                                       recent: List<ChatRun>,
                                       completed: Map<String, RecoveredChatReference>): List<ChatRun> {
        if (!account.capabilities.resultRead) return emptyList()
        val scope = account.journalScope
        val recentIds = recent.map(ChatRun::id).toSet()
        val pendingIds = journal.ids(scope)
        val ids = (pendingIds - recentIds).sorted()
        val last = attemptedRecovery[scope] ?: runCatching { journal.recoveryCursor(scope) }.getOrNull()
        val start = last?.let { cursor -> ids.indexOfFirst { it > cursor }.takeIf { it >= 0 } } ?: 0
        val pending = (ids.drop(start) + ids.take(start)).take(CHAT_HISTORY_READ_LIMIT)
        // Fill spare slots only. A resolved receipt cannot consume a pending request's turn.
        // History still exposes each earlier reference for an explicit read if the batch is full.
        val earlier = completed.values.toList().asReversed()
            .filter { it.id !in recentIds && it.id !in pendingIds }
            .take(CHAT_HISTORY_READ_LIMIT - pending.size)
        val batch = pending.map { it to null } + earlier.map { it.id to it }
        return readVerifiedChatBatch(g, e, scope, batch)
    }

    private suspend fun readVerifiedChatBatch(g: MobileGateway, e: Long, scope: String,
                                             batch: List<Pair<String, RecoveredChatReference?>>): List<ChatRun> {
        if (batch.isEmpty()) return emptyList()
        // A recovery batch must not multiply the existing 85s wire timeout by
        // the number of retained IDs. Unread IDs remain offered individually.
        val verified = mutableListOf<ChatRun>()
        val accepted = withTimeoutOrNull(HOME_CALL_TIMEOUT_MILLIS) {
            recoverMissingBatch(g, e, scope, batch, verified)
        }
        // The outer deadline may interrupt a later wire call. Keep only the
        // prefix that already passed its own existing post-body account check.
        // A definitive loss, wrong scope, or unavailable verification still
        // withholds the batch; no old account data is committed on a timeout.
        return if (accepted != false && isCurrent(g,e)) verified.toList() else emptyList()
    }

    /** Explicit foreground read of the observed group of indistinguishable retained receipts. */
    suspend fun readEarlierSavedAnswers(owner: SignedInEditorAnchor, targets: Set<TaskObservation>): Set<String> {
        if (targets.size !in 2..CHAT_HISTORY_READ_LIMIT) return emptySet()
        var verifiedIds = emptySet<String>()
        operate(Notice.EARLIER_ANSWERS_UNAVAILABLE) { g, e ->
            val current = state.value
            val account = current.account ?: return@operate
            if (current.signedInEditorAnchor(owner.locale) != owner ||
                !account.coreReady || !account.capabilities.resultRead) return@operate
            val group = current.earlierSavedChats.filter { it.target in targets }
            if (group.size != targets.size || group.map { it.createdSeconds }.distinct().size != 1) return@operate
            val rows = readVerifiedChatBatch(g, e, owner.scope, group.map { it.id to it })
            currentCoroutineContext().ensureActive()
            if (!isCurrent(g, e) || state.value.signedInEditorAnchor(owner.locale) != owner) return@operate
            verifiedIds = rows.map(ChatRun::id).toSet()
            update { s ->
                val history = (s.history.filterNot { it.id in verifiedIds } + rows).sortedBy { it.createdSeconds }
                recoveryState(s.copy(history = history,
                    notice = if (rows.size == group.size) Notice.NONE else Notice.EARLIER_ANSWERS_UNAVAILABLE), owner.scope)
            }
        }
        return verifiedIds
    }

    private suspend fun recoverMissingBatch(g: MobileGateway, e: Long, scope: String,
                                            batch: List<Pair<String, RecoveredChatReference?>>,
                                            verified: MutableList<ChatRun>): Boolean {
        for ((id, reference) in batch) {
            currentCoroutineContext().ensureActive()
            if (!isCurrent(g, e)) return false
            // Persist the opaque circular position before the attempted read:
            // even cancellation or process death during a slow response cannot
            // make the same head monopolize every later refresh.
            if (reference == null) {
                if (runCatching { journal.markRecoveryAttempt(scope, id) }.getOrDefault(false))
                    attemptedRecovery.remove(scope)
                else attemptedRecovery[scope] = id
            }
            val row = try { if (reference == null) g.recoverChat(id) else g.savedChat(reference.target) }
            catch (x: CancellationException) { throw x }
            catch (x: AccessLost) { throw x }
            catch (_: Exception) { continue }
            if (!isCurrent(g, e)) return false
            val prior = state.value.takeIf { it.account?.journalScope == scope }?.history?.singleOrNull { it.id == id }
            if (row.id != id || reference?.matches(row) == false || !matchesCarrier(scope,row) ||
                (prior != null && (prior.conversation != row.conversation || prior.message != row.message))) continue
            // Check the existing verified account after this body, before
            // moving on to another possibly budget-consuming exact read.
            val latest = try { g.account() }
            catch (x: CancellationException) { throw x }
            catch (x: AccessLost) { throw x }
            catch (_: Exception) { return reference != null }
            if (!isCurrent(g, e)) return false
            if (!latest.coreReady || latest.differentCoreAccount || latest.journalScope != scope) throw AccessLost()
            if (!latest.capabilities.resultRead) return false
            verified += row
        }
        return true
    }

    private suspend fun load(g: MobileGateway, e: Long) {
        val account = g.account()
        if (!isCurrent(g, e)) return
        if (!account.coreReady) {
            // Same Home name does not authorize another Core binding. Clear sensitive local state.
            purgeRecoveredChats(account.journalScope)
            epoch++
            voiceDraft.detach()
            replace(WorkspaceState(epoch = epoch, account = account, notice =
                if (account.differentCoreAccount) Notice.DIFFERENT_ACCOUNT else Notice.NOT_LINKED))
            return
        }
        var historyAvailable = true
        val rows = try { g.history() } catch (x: CancellationException) { throw x }
        catch (x: AccessLost) { throw x } catch (_: Exception) { historyAvailable = false; emptyList() }
        if (!isCurrent(g, e)) return
        val scope = account.journalScope
        val completed = journal.completed(scope).associateBy(RecoveredChatReference::id)
        val recent = rows.filter { matchesCarrier(scope, it) && completed[it.id]?.matches(it) != false }
        // A failed history snapshot is not a successful empty recent window.
        // Keep the existing unavailable/cached behavior, without new observations
        // or an automatic series of requests during an offline refresh.
        val recovered = if (historyAvailable) recoverMissing(g, e, account, recent, completed) else emptyList()
        if (!isCurrent(g, e)) return
        val verifiedRows = recent + recovered
        val fresh = verifiedRows.sortedBy { it.createdSeconds }
        var journalReady = true
        verifiedRows.forEach { if (!rememberChat(scope, it)) journalReady = false }
        val previous = state.value
        val same = previous.account?.journalScope == account.journalScope
        val restored = if (same) previous.artifactSelection to previous.artifactJournalReady
            else restoreArtifactSelection(account.journalScope)
        val restoredDraft = if (same) previous.draft to previous.voiceDraftStatus
            else voiceDraft.restore(artifactBinding?.takeIf { it.scope == account.journalScope && account.capabilities.chat })
        update {
            val history = if (historyAvailable) fresh else if (same) it.history else emptyList()
            recoveryState((if (same) it else WorkspaceState(epoch = e, busy = true)).copy(
                account = account, history = history,
                notice = if (!journalReady) Notice.JOURNAL_UNAVAILABLE else if (historyAvailable) Notice.NONE else Notice.READ_UNAVAILABLE,
                artifact = null, // a refreshed view never keeps a stale downloaded file
                openedResult = null,
                artifactSelection = restored.first, artifactJournalReady = restored.second,
                draft = restoredDraft.first, voiceDraftStatus = restoredDraft.second,
                devices = if (account.capabilities.chat) it.devices else emptyList(),
                selectedDevice = if (account.capabilities.chat) it.selectedDevice else null,
                conversations = if (account.capabilities.chat) it.conversations else emptyList(),
                selectedConversation = if (account.capabilities.chat) it.selectedConversation else null,
                jobs = if (same && account.capabilities.jobList) it.jobs else emptyList(), jobsPartial = false,
                nativeTasks = if (same && account.capabilities.jobList) it.nativeTasks else NativeTasksState(),
            ), scope)
        }
        observed(scope, fresh.filterNot { it.id in completed }.mapNotNull { it.taskObservation() })
        if (account.capabilities.jobList) {
            loadNativeTasks(g, e, account.journalScope)
        }
        if (account.capabilities.chat && isCurrent(g, e) && state.value.selectedConversation == null)
            restoreConversation(g, e, account)
    }

    /** Re-select only a previously explicit exact conversation under this same verified session.
     * A missing, different, or unavailable route stays unselected; no implicit provider switch. */
    private suspend fun restoreConversation(g: MobileGateway, e: Long, account: AccountView) {
        val binding = artifactBinding?.takeIf { it.scope == account.journalScope } ?: return
        try {
            val saved = conversationChoices.read() ?: return
            if (saved.binding != binding) { conversationChoices.write(null); return }
            val devices = g.devices()
            if (!isCurrent(g, e)) return
            val device = devices.singleOrNull { it.id == saved.route.deviceId }
            val choices = device?.let { g.conversations(it.id) }.orEmpty()
            if (!isCurrent(g, e)) return
            val latest = g.account()
            if (!isCurrent(g, e)) return
            if (!latest.coreReady || latest.differentCoreAccount || latest.journalScope != account.journalScope) throw AccessLost()
            val route = choices.singleOrNull { it == saved.route }.takeIf { latest.capabilities.chat }
            update { it.copy(devices = devices, selectedDevice = device, conversations = choices,
                selectedConversation = route, notice = if (route == null) Notice.CHOOSE_CONVERSATION else it.notice) }
        } catch (x: CancellationException) { throw x }
        catch (x: AccessLost) { throw x }
        catch (_: Exception) {
            if (isCurrent(g, e)) update { it.copy(selectedConversation = null, conversationRemembered = false) }
        }
    }
    fun purgeConversationChoice(scope: String) {
        runCatching { if (conversationChoices.read()?.binding?.scope == scope) conversationChoices.write(null) }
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

    suspend fun loadConversations(accept: () -> Boolean = { true }) = operate(Notice.READ_UNAVAILABLE) { g, e ->
        if (!accept() || state.value.account?.capabilities?.chat != true) return@operate
        // Opening the chooser is an explicit new editor context (old dictation results must
        // not reach it), but browsing choices doesn't silently discard the committed route.
        composerRevision++; onVoiceContextChanged?.invoke()
        update { it.copy(devices = emptyList(), selectedDevice = null, conversations = emptyList()) }
        val devices = g.devices()
        if (isCurrent(g, e) && accept()) update { it.copy(devices = devices,
            selectedConversation = it.selectedConversation?.takeIf { route -> devices.any { d -> d.id == route.deviceId } },
            notice = if (devices.isEmpty()) Notice.NO_CONVERSATIONS else Notice.CHOOSE_CONVERSATION) }
    }

    suspend fun selectDevice(device: Device, accept: () -> Boolean = { true }) = operate(Notice.READ_UNAVAILABLE) { g, e ->
        if (!accept() || device !in state.value.devices) return@operate
        composerRevision++; onVoiceContextChanged?.invoke()
        update { it.copy(selectedDevice = device, conversations = emptyList()) }
        val routes = g.conversations(device.id)
        if (isCurrent(g, e) && accept()) update { it.copy(conversations = routes,
            selectedConversation = it.selectedConversation?.takeIf { route -> route.deviceId != device.id || route in routes },
            notice = if (routes.isEmpty()) Notice.NO_CONVERSATIONS else Notice.CHOOSE_CONVERSATION) }
    }

    fun selectConversation(route: Conversation) {
        if (!state.value.busy && route in state.value.conversations) {
            val binding = artifactBinding?.takeIf { it.scope == state.value.account?.journalScope }
            val remembered = binding == null || runCatching { conversationChoices.write(ConversationChoice(binding, route)); true }.getOrDefault(false)
            update { it.copy(selectedConversation = route, notice = Notice.NONE, conversationRemembered = remembered) }
        }
    }

    fun editDraft(text: String) {
        if (state.value.account != null) {
            val saved = voiceDraft.changed(text)
            update { it.copy(draft = text, voiceDraftStatus = saved) }
        }
    }

    /** The host owns explicit page/language navigation. Publish a new context stamp without
     * touching the editor or its local unsent record, even when navigation returns to the
     * same rendered values before Compose processes an intermediate frame. */
    fun advanceComposerContext() {
        composerRevision++
        editorContextRevision++
        replace(mutable.value)
    }

    /** Same UI dispatcher, no suspension between checking the destination and touching the
     * unsent record. Text edits deliberately do not consume this anchor. */
    fun editSignedInDraft(expected: SignedInEditorAnchor, text: String): Boolean {
        if (state.value.signedInEditorAnchor(expected.locale) != expected) return false
        editDraft(text)
        return true
    }

    /** Called on the same UI dispatcher as editDraft. Check and fill without suspension or
     * a second dispatch: a retained click cannot act on a newer draft/account/route. */
    fun fillSignedInExample(expected: SignedInExampleAnchor): Boolean {
        if (state.value.signedInExampleAnchor(expected.locale) != expected) return false
        editDraft(firstUseCopy(expected.locale).example)
        return true
    }

    fun dictationAnchor(locale: HomeLocale): DictationAnchor? {
        val s = state.value
        val owner = s.account?.takeIf { it.coreReady && it.capabilities.chat } ?: return null
        if (s.openedResult != null) return null
        return DictationAnchor(s.epoch, owner.journalScope, artifactBinding, composerRevision, s.selectedConversation, locale)
    }
    fun beginDictation(anchor: DictationAnchor): Boolean {
        if (dictationAnchor(anchor.locale) != anchor) return false
        val saved = voiceDraft.begin(state.value.draft, anchor.locale)
        update { it.copy(voiceDraftStatus = saved) }
        return true
    }
    /** Only one final, accepted by the UI controller. Existing draft text is never replaced by
     * the provider, and this method cannot submit or create a Home task. */
    fun finishDictation(anchor: DictationAnchor, text: String?) {
        if (dictationAnchor(anchor.locale) != anchor) return
        val draft = if (text.isNullOrBlank()) state.value.draft
            else listOf(state.value.draft, text).filter(String::isNotBlank).joinToString("\n")
        val saved = voiceDraft.finish(draft)
        update { it.copy(draft = draft, voiceDraftStatus = saved) }
    }
    fun interruptDictation() {
        val saved = voiceDraft.finish(state.value.draft)
        update { it.copy(voiceDraftStatus = saved) }
    }
    fun purgeVoiceDraft(scope: String) = voiceDraft.purge(scope)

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
            editDraft(listOf(state.value.draft, text).filter(String::isNotBlank).joinToString("\n"))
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
            // M7: an already-spent recognized draft must never reappear after a lost response.
            if (!voiceDraft.consume()) {
                journal.remove(account.journalScope, outgoing.id)
                update { it.copy(notice = Notice.JOURNAL_UNAVAILABLE, voiceDraftStatus = VoiceDraftStatus.NOT_SAVED) }
                return@operate
            }
            update { recoveryState(it.copy(draft = "", artifact = null, voiceDraftStatus = VoiceDraftStatus.NONE), account.journalScope) }
            val row = g.send(outgoing)
            if (!isCurrent(g, e)) return@operate
            val saved = rememberChat(account.journalScope, row)
            merge(row)
            row.taskObservation()?.let { observed(account.journalScope, listOf(it)) }
            update { recoveryState(it, account.journalScope).copy(
                notice = if (!saved) Notice.JOURNAL_UNAVAILABLE else if (row.phase == ChatPhase.PENDING || row.isProven) Notice.ACCEPTED else Notice.RESULT_UNCONFIRMED) }
        }
    }

    /** Must be explicit; abandons a local uncertainty marker, never retries the previous text or ID. */
    fun startNewDraft() {
        val s = state.value
        if (s.busy || s.account == null) return
        if (!voiceDraft.consume()) {
            update { it.copy(notice = Notice.JOURNAL_UNAVAILABLE, voiceDraftStatus = VoiceDraftStatus.NOT_SAVED) }; return
        }
        var ready = true
        s.unresolved.forEach { if (!journal.remove(s.account.journalScope, it)) ready = false }
        update { recoveryState(it, s.account.journalScope).copy(draft = "",
            notice = if (ready) Notice.NONE else Notice.JOURNAL_UNAVAILABLE, voiceDraftStatus = VoiceDraftStatus.NONE) }
    }

    suspend fun readResult(id: String) = operate(Notice.RESULT_UNCONFIRMED) { g, e ->
        val s = state.value
        val account = s.account?.takeIf { it.capabilities.resultRead && it.coreReady } ?: return@operate
        val scope = account.journalScope
        val row = s.history.firstOrNull { it.id == id }
        val exactRecovery = row?.canReadResult != true
        if (exactRecovery && id !in journal.ids(scope)) return@operate
        val latest = if (exactRecovery) g.recoverChat(id) else g.result(row!!)
        if (!isCurrent(g, e) || state.value.account?.journalScope != scope) return@operate
        if (latest.id != id || !matchesCarrier(scope, latest) ||
            row != null && (latest.conversation != row.conversation || latest.message != row.message))
            throw ProtocolFailure()
        if (exactRecovery) {
            val verified = g.account()
            if (!isCurrent(g, e) || state.value.account?.journalScope != scope) return@operate
            if (!verified.coreReady || verified.differentCoreAccount || verified.journalScope != scope) throw AccessLost()
            if (!verified.capabilities.resultRead) throw ProtocolFailure()
        }
        val saved = rememberChat(scope, latest)
        merge(latest)
        update { recoveryState(it, scope).copy(notice = if (saved) it.notice else Notice.JOURNAL_UNAVAILABLE) }
        latest.taskObservation()?.let { observed(scope, listOf(it)) }
    }

    suspend fun readArtifact(id: String) = operate(Notice.FILE_UNAVAILABLE) { g, e ->
        val s = state.value
        if (s.account?.capabilities?.artifactRead != true || s.nativeTasks.entries.none { it.id == id && it.mayReadFile }) return@operate
        update { it.copy(artifact = null) }
        val memo = selectArtifact(id)
        val file = g.artifact(id)
        if (!isCurrent(g, e) || state.value.artifactSelection != memo) return@operate
        if (!memo.matches(file)) throw ProtocolFailure()
        val latest = g.account()
        if (!isCurrent(g, e) || state.value.artifactSelection != memo) return@operate
        if (!latest.coreReady || latest.differentCoreAccount || latest.journalScope != s.account.journalScope) throw AccessLost()
        if (!latest.capabilities.artifactRead) throw ProtocolFailure()
        acceptArtifact(memo, file)
    }

    private fun restoreArtifactSelection(scope: String): Pair<ArtifactMemo?, Boolean> {
        val binding = artifactBinding?.takeIf { it.scope == scope } ?: return null to true
        return try {
            val stored = artifactJournal.read()
            if (stored != null && stored.binding != binding) {
                // A verified replacement binding must not inherit another session's selected file.
                null to artifactJournal.replace(stored, null)
            } else stored?.memo to true
        } catch (_: Exception) { null to false }
    }

    private fun persistArtifactMemo(memo: ArtifactMemo?): Boolean {
        val binding = artifactBinding ?: return true // historical offline acceptance Activity has no native session
        if (state.value.account?.journalScope != binding.scope) return false
        return runCatching {
            val prior = artifactJournal.read()
            if (prior != null && prior.binding == binding && prior.memo.jobId == memo?.jobId &&
                prior.memo.stamp != null && memo.stamp != prior.memo.stamp) return@runCatching false
            artifactJournal.replace(prior, memo?.let { ArtifactResume(binding, it) })
        }.getOrDefault(false)
    }

    private fun selectArtifact(id: String): ArtifactMemo {
        val memory = state.value.artifactSelection?.takeIf { it.jobId == id }
        val durable = artifactBinding?.let { binding ->
            runCatching { artifactJournal.read()?.takeIf { it.binding == binding && it.memo.jobId == id }?.memo }.getOrNull()
        }
        if (memory?.stamp != null && durable?.stamp != null && memory.stamp != durable.stamp) throw ProtocolFailure()
        val memo = if (durable?.stamp != null) durable else memory ?: durable ?: ArtifactMemo(id)
        val ready = persistArtifactMemo(memo)
        update { it.copy(artifactSelection = memo, artifactJournalReady = ready, artifact = null) }
        return memo
    }

    private fun acceptArtifact(memo: ArtifactMemo, file: Artifact) {
        check(memo.matches(file))
        val exact = memo.copy(stamp = ArtifactStamp.of(file))
        val ready = persistArtifactMemo(exact)
        update { it.copy(artifactSelection = exact, artifactJournalReady = ready, artifact = file) }
    }

    /** A user-selected current row opens its actual file detail; a prior durable selection may be
     * re-read independently of recent-list retention. Neither path invokes the execution tool. */
    suspend fun openArtifactDetail(id: String): Boolean {
        val s = state.value
        val scope = s.account?.journalScope ?: return false
        val target = s.nativeTasks.entries.singleOrNull { it.id == id && it.mayReadFile }?.taskObservation() ?: return false
        return openSavedResult(scope, target)
    }
    suspend fun resumeArtifact(): Boolean {
        val s = state.value
        val memo = s.artifactSelection ?: return false
        val scope = s.account?.journalScope ?: return false
        return openSavedResult(scope, TaskObservation(ResultKind.NATIVE, memo.jobId, ObservedPhase.COMPLETED, file = true))
    }
    fun forgetArtifact() {
        if (state.value.busy) return
        val ready = persistArtifactMemo(null)
        update { it.copy(artifactSelection = null, artifactJournalReady = ready, artifact = null,
            openedResult = it.openedResult?.takeUnless { r -> r.target.file }) }
    }
    /** Definitive M3 loss includes a cold-start revocation before the workspace was attached. */
    fun purgeArtifactSelection(scope: String) {
        runCatching {
            val prior = artifactJournal.read()
            if (prior?.binding?.scope == scope) artifactJournal.replace(prior, null)
        }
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
                if (target.kind == ResultKind.CHAT && !latest.capabilities.resultRead ||
                    target.file && !latest.capabilities.artifactRead ||
                    target.kind == ResultKind.NATIVE && !target.file && !latest.capabilities.jobList) throw ProtocolFailure()
                return true
            }
            try {
                when {
                    target.kind == ResultKind.CHAT -> {
                        if (!s.account.capabilities.resultRead) throw ProtocolFailure()
                        val reference = journal.completed(scope).firstOrNull { it.id == target.id }
                        val row = g.savedChat(target)
                        if (!target.matches(row) || reference?.matches(row) == false) throw ProtocolFailure()
                        if (authorizedAfterRead()) update { it.copy(openedResult = reading.copy(phase = ResultViewPhase.CHAT, chat = row)) }
                    }
                    target.file -> {
                        if (!s.account.capabilities.artifactRead) throw ProtocolFailure()
                        val memo = selectArtifact(target.id)
                        // This existing GET verifies subject, exact UUID and byte receipt independently of recent list retention.
                        val file = g.artifact(target.id)
                        if (!memo.matches(file)) throw ProtocolFailure()
                        if (authorizedAfterRead() && state.value.artifactSelection == memo) {
                            acceptArtifact(memo, file)
                            update { it.copy(openedResult = reading.copy(phase = ResultViewPhase.FILE)) }
                        }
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

    private fun answerRow(id: String, surface: AnswerSurface): ChatRun? {
        val s = state.value
        return when (surface) {
            AnswerSurface.HISTORY -> if (s.openedResult == null)
                s.visibleHistory.singleOrNull { it.id == id } else null
            AnswerSurface.DETAIL -> s.openedResult?.takeIf { it.phase == ResultViewPhase.CHAT && it.target.id == id }
                ?.chat?.takeIf { s.openedResult.target.matches(it) }
        }?.takeIf { it.isProven }
    }
    fun answerTicket(id: String, surface: AnswerSurface, locale: HomeLocale): VoiceAnswerTicket? {
        val s = state.value
        val owner = s.account?.takeIf { it.coreReady && it.capabilities.resultRead } ?: return null
        val row = answerRow(id, surface) ?: return null
        val target = row.taskObservation()?.takeIf { it.terminal } ?: return null
        return VoiceAnswerTicket(s.epoch, owner.journalScope, artifactBinding, s.selectedConversation,
            surface, target, sha256(row.reply!!.encodeToByteArray()), locale)
    }
    fun matchesAnswer(ticket: VoiceAnswerTicket) =
        answerTicket(ticket.target.id, ticket.surface, ticket.locale) == ticket
    /** Same exact saved answer, including its body, re-read via admitted chat_result. A missing,
     * changed or unauthorized receipt never reaches TTS or an explicit OS export. No send/replay. */
    suspend fun readVerifiedAnswer(ticket: VoiceAnswerTicket): String? {
        if (state.value.busy || !matchesAnswer(ticket)) return null
        var verified: String? = null
        operate(Notice.READ_UNAVAILABLE) { g, e ->
            val selected = answerRow(ticket.target.id, ticket.surface) ?: return@operate
            val row = g.savedChat(ticket.target)
            if (!isCurrent(g, e) || !matchesAnswer(ticket)) return@operate
            if (!ticket.target.matches(row) || row.conversation != selected.conversation || row.reply != selected.reply ||
                sha256(row.reply!!.encodeToByteArray()) != ticket.replyHash) throw ProtocolFailure()
            val latest = g.account()
            if (!isCurrent(g, e) || !matchesAnswer(ticket)) return@operate
            if (!latest.coreReady || latest.differentCoreAccount || latest.journalScope != ticket.scope) throw AccessLost()
            if (!latest.capabilities.resultRead) throw ProtocolFailure()
            verified = row.reply
        }
        return verified?.takeIf { matchesAnswer(ticket) }
    }

    suspend fun readAnswerForSpeech(ticket: VoiceAnswerTicket) = readVerifiedAnswer(ticket)

    fun currentArtifact(e: Long): Artifact? = state.value.takeIf { e == epoch && it.account?.coreReady == true }?.artifact
    fun artifactTicket(): ArtifactTicket? {
        val s = state.value
        val account = s.account?.takeIf { it.coreReady && it.capabilities.artifactRead } ?: return null
        val file = s.artifact ?: return null
        return ArtifactTicket(s.epoch, account.journalScope, artifactBinding, file)
    }
    fun matchesArtifact(ticket: ArtifactTicket) = ticket.matches(state.value) && artifactBinding == ticket.binding
    private fun withholdArtifact() = update { s ->
        s.copy(artifact = null, openedResult = s.openedResult?.let {
            if (it.target.file) it.copy(phase = ResultViewPhase.UNAVAILABLE) else it
        }, notice = Notice.FILE_UNAVAILABLE)
    }
    /** Re-check the same live Home account after decoding/staging and before presentation or a
     * user-granted export. A failure never leaves the previous bytes exportable. */
    suspend fun authorizeArtifact(ticket: ArtifactTicket): Boolean {
        if (!matchesArtifact(ticket) || state.value.busy) return false
        var verified = false
        operate(Notice.FILE_UNAVAILABLE) { g, e ->
            try {
                val latest = g.account()
                if (!isCurrent(g, e) || !matchesArtifact(ticket)) return@operate
                if (!latest.coreReady || latest.differentCoreAccount || latest.journalScope != ticket.scope) throw AccessLost()
                if (!latest.capabilities.artifactRead) { withholdArtifact(); return@operate }
                verified = true
            } catch (x: CancellationException) { throw x }
            catch (x: AccessLost) { throw x }
            catch (_: Exception) { if (isCurrent(g, e) && matchesArtifact(ticket)) withholdArtifact() }
        }
        return verified && matchesArtifact(ticket)
    }
    fun clearArtifact() = update { it.copy(artifact = null) }
}
