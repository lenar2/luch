package com.luch.mobile

import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlin.coroutines.EmptyCoroutineContext
import java.io.IOException

internal enum class MediaDraftNotice { NONE, TOO_MANY, IMPORT_UNAVAILABLE, STORE_UNAVAILABLE, CANCEL_REQUESTED }
internal data class MediaDraftState(
    val epoch: Long = 0, val scope: MediaScope? = null,
    val items: List<StagedMedia> = emptyList(), val busy: Boolean = false,
    val copying: Boolean = false,
    val progress: CopyProgress? = null, val notice: MediaDraftNotice = MediaDraftNotice.NONE,
    val unavailable: Boolean = false,
) {
    val blocksSend get() = busy || unavailable || items.isNotEmpty() || notice == MediaDraftNotice.IMPORT_UNAVAILABLE
}

/**
 * UI-dispatcher controller for local selected files, independent of the existing chat machinery.
 * The callback fences the M1 text composer immediately; it must not omit pending attachments.
 */
internal class MediaDraftController(
    private val store: MediaStageStore,
    private val workScope: CoroutineScope,
    private val blockTextSend: (Long, Boolean) -> Unit,
    private val io: CoroutineDispatcher = Dispatchers.IO,
) {
    private val mutable = MutableStateFlow(MediaDraftState())
    val state: StateFlow<MediaDraftState> = mutable.asStateFlow()
    private var generation = 0L
    private var job: Job? = null
    private var control: CopyControl? = null
    private var cancelBatch = false
    private val purges = mutableMapOf<MediaScope, Deferred<Boolean>>()
    private fun closeAsync(close: () -> Unit) = io.dispatch(EmptyCoroutineContext, Runnable { close() })

    private fun current(g: Long, scope: MediaScope, epoch: Long) =
        generation == g && mutable.value.scope == scope && mutable.value.epoch == epoch
    private fun publish(s: MediaDraftState) {
        mutable.value = s
        if (s.scope != null) blockTextSend(s.epoch, s.blocksSend)
    }

    fun detach(purge: Boolean = false) {
        val old = state.value
        generation++
        cancelBatch = true
        control?.requestCancel()?.let(::closeAsync)
        control = null
        job?.cancel()
        job = null
        mutable.value = MediaDraftState()
        if (old.scope != null) {
            blockTextSend(old.epoch, false)
            if (purge) {
                runCatching { store.markPurge(old.scope) }
                purges[old.scope] = workScope.async(io) { runCatching { store.purge(old.scope) }.isSuccess }
            }
        }
    }

    fun bind(scope: MediaScope, epoch: Long) {
        detach()
        val g = ++generation
        publish(MediaDraftState(epoch, scope, busy = true))
        job = workScope.launch {
            try {
                purges[scope]?.let {
                    if (!it.await()) withContext(io) { store.purge(scope) }
                    purges.remove(scope)
                }
                val items = withContext(io) { store.recover(scope) }
                if (current(g, scope, epoch)) publish(MediaDraftState(epoch, scope, items))
            } catch (x: CancellationException) { throw x }
            catch (_: Exception) {
                if (current(g, scope, epoch)) publish(MediaDraftState(epoch, scope,
                    notice = MediaDraftNotice.STORE_UNAVAILABLE, unavailable = true))
            }
        }
    }

    fun retryRecovery() {
        val s = state.value
        if (s.scope != null && !s.busy && s.unavailable) bind(s.scope, s.epoch)
    }

    fun dismissImportFailure() {
        val s = state.value
        if (!s.busy && s.notice == MediaDraftNotice.IMPORT_UNAVAILABLE) publish(s.copy(notice = MediaDraftNotice.NONE))
    }

    /** Source factories hold only the URI grant of this explicit picker/share selection. */
    fun stage(epoch: Long, inputs: List<(CopyControl) -> SelectedMedia?>, after: (() -> Unit)? = null): Boolean {
        val s = state.value
        val scope = s.scope ?: return false
        if (s.epoch != epoch || s.busy || s.unavailable || inputs.isEmpty()) return false
        val remaining = (store.limits.files - s.items.size).coerceAtLeast(0)
        if (remaining == 0) {
            publish(s.copy(notice = MediaDraftNotice.TOO_MANY))
            return false
        }
        val g = generation
        cancelBatch = false
        var notice = if (inputs.size > remaining) MediaDraftNotice.TOO_MANY else MediaDraftNotice.NONE
        publish(s.copy(busy = true, copying = true, progress = null, notice = notice))
        val copyJob = workScope.launch {
            try {
                for (factory in inputs.take(remaining)) {
                    if (!current(g, scope, epoch) || cancelBatch) break
                    val token = CopyControl()
                    control = token
                    val result = withContext(io) {
                        val source = factory(token) ?: return@withContext null
                        store.stage(scope, source, token) { copy ->
                            workScope.launch {
                                if (current(g, scope, epoch) && control === token && !cancelBatch)
                                    publish(state.value.copy(progress = copy))
                            }
                        }
                    }
                    if (!current(g, scope, epoch)) break
                    control = null
                    when (result) {
                        is StageResult.Saved -> publish(state.value.copy(
                            items = (state.value.items.filterNot { it.id == result.item.id } + result.item), progress = null))
                        is StageResult.Rejected -> {
                            notice = if (result.reason == StageReject.TOO_MANY) MediaDraftNotice.TOO_MANY else MediaDraftNotice.STORE_UNAVAILABLE
                            break
                        }
                        null -> notice = MediaDraftNotice.IMPORT_UNAVAILABLE
                    }
                }
            } catch (x: CancellationException) { throw x }
            catch (_: Exception) {
                if (!cancelBatch) notice = MediaDraftNotice.STORE_UNAVAILABLE
            } finally {
                if (current(g, scope, epoch)) {
                    control = null
                    // A storage error may mean an unknown local journal; keep the composer blocked until recovery.
                    publish(state.value.copy(busy = false, copying = false, progress = null, notice = notice,
                        unavailable = notice == MediaDraftNotice.STORE_UNAVAILABLE))
                }
            }
        }
        // Also runs if a picker/camera copy was cancelled before the coroutine started.
        after?.let { cleanup -> copyJob.invokeOnCompletion { closeAsync { runCatching { cleanup() } } } }
        job = copyJob
        return true
    }

    fun cancelCopy() {
        val s = state.value
        if (!s.copying || s.scope == null) return
        cancelBatch = true
        val close = control?.requestCancel()
        publish(s.copy(notice = MediaDraftNotice.CANCEL_REQUESTED))
        if (close != null) closeAsync(close)
    }

    fun remove(id: String) {
        val s = state.value
        val scope = s.scope ?: return
        if (s.busy || s.items.none { it.id == id }) return
        val g = generation
        publish(s.copy(busy = true, notice = MediaDraftNotice.NONE))
        job = workScope.launch {
            try {
                val items = withContext(io) { store.remove(scope, id); store.rows(scope) }
                if (current(g, scope, s.epoch)) publish(s.copy(items = items, busy = false, notice = MediaDraftNotice.NONE))
            } catch (x: CancellationException) { throw x }
            catch (_: Exception) {
                if (current(g, scope, s.epoch)) publish(s.copy(busy = false, unavailable = true,
                    notice = MediaDraftNotice.STORE_UNAVAILABLE))
            }
        }
    }
}
