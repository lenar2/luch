package com.luch.mobile

import android.app.Activity
import android.content.ContentProvider
import android.content.ContentValues
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.AssetFileDescriptor
import android.content.res.Configuration
import android.database.Cursor
import android.net.Uri
import android.os.Bundle
import android.os.CancellationSignal
import android.os.ParcelFileDescriptor
import android.provider.MediaStore
import androidx.activity.ComponentActivity
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.lifecycle.ViewModelProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.shadows.ShadowActivity
import org.robolectric.shadows.ShadowContentResolver
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference

/** Same synthetic account/route fixture as M21; record the actual capture cleanup API
 * invocation while retaining the platform call. This is not a physical grant simulation. */
internal class NativeCaptureTestApplication : NativeVoiceTestApplication() {
    val first = Conversation("device-fixture-a", "chatgpt", "conversation-fixture-a")
    val other = Conversation("second-fixture-a", "claude", "travel-fixture-a")
    override fun createHome() = FixtureHome(conversationOptions = { account ->
        val device = Device("device-$account", "Home device")
        val travel = Device("second-$account", "Travel device")
        linkedMapOf(device to listOf(Conversation(device.id, "chatgpt", "conversation-$account")),
            travel to listOf(Conversation(travel.id, "claude", "travel-$account")))
    })
    private val revoked = ConcurrentHashMap<String, CopyOnWriteArrayList<Int>>()
    override fun revokeUriPermission(uri: Uri, modeFlags: Int) {
        if (uri.authority == "$packageName.exports" && uri.pathSegments.firstOrNull() == "mobile-capture")
            revoked.computeIfAbsent(uri.toString()) { CopyOnWriteArrayList() }.add(modeFlags)
        super.revokeUriPermission(uri, modeFlags)
    }
    fun captureRevocations(uri: Uri): List<Int> = revoked[uri.toString()]?.toList().orEmpty()
}

/** Test-only access tally on the existing app capture authority. All reads and writes
 * delegate to the attached actual LuchFileProvider, never a fake byte-stage port.
 * Only app-created per-capture output URIs are exercised; no device media is read. */
internal class CaptureProviderProbe(private val app: NativeCaptureTestApplication) {
    data class Tally(val type: Int, val query: Int, val read: Int, val write: Int) {
        operator fun minus(other: Tally) = Tally(type-other.type, query-other.query, read-other.read, write-other.write)
        fun values() = listOf(type, query, read, write)
    }
    private class Counts {
        val type = AtomicInteger(); val query = AtomicInteger(); val read = AtomicInteger(); val write = AtomicInteger()
        val reportedType = AtomicReference<String?>()
        fun snapshot() = Tally(type.get(), query.get(), read.get(), write.get())
    }
    private val authority = "${app.packageName}.exports"
    private val counts = ConcurrentHashMap<String, Counts>()
    private fun access(uri: Uri): Counts {
        require(uri.authority == authority && uri.pathSegments.size == 3 && uri.pathSegments.first() == "mobile-capture" &&
            REQUEST_ID.matches(uri.pathSegments[1]) && uri.lastPathSegment in setOf("photo.jpg", "video.mp4"))
        return counts.computeIfAbsent(uri.toString()) { Counts() }
    }
    fun tally(uri: Uri) = access(uri).snapshot()
    fun reportedMime(uri: Uri) = mediaMime(access(uri).reportedType.get())
    private fun <T> opened(uri: Uri, mode: String, actual: () -> T): T {
        val counter = access(uri)
        if (mode == "r") counter.read.incrementAndGet() else counter.write.incrementAndGet()
        return actual()
    }
    init {
        val info = app.packageManager.resolveContentProvider(authority, PackageManager.GET_META_DATA)!!
        val actual = LuchFileProvider().apply { attachInfo(app, info) }
        val probe = object : ContentProvider() {
            override fun onCreate() = true
            override fun getType(uri: Uri): String? {
                val count = access(uri); count.type.incrementAndGet()
                return actual.getType(uri).also { count.reportedType.set(it) }
            }
            override fun query(uri: Uri, projection: Array<out String>?, selection: String?,
                               selectionArgs: Array<out String>?, sortOrder: String?): Cursor {
                access(uri).query.incrementAndGet(); return actual.query(uri, projection, selection, selectionArgs, sortOrder)
            }
            override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor? = opened(uri, mode) { actual.openFile(uri, mode) }
            override fun openFile(uri: Uri, mode: String, signal: CancellationSignal?): ParcelFileDescriptor? =
                opened(uri, mode) { actual.openFile(uri, mode, signal) }
            override fun openAssetFile(uri: Uri, mode: String): AssetFileDescriptor? = opened(uri, mode) { actual.openAssetFile(uri, mode) }
            override fun openAssetFile(uri: Uri, mode: String, signal: CancellationSignal?): AssetFileDescriptor? =
                opened(uri, mode) { actual.openAssetFile(uri, mode, signal) }
            override fun openTypedAssetFile(uri: Uri, mimeTypeFilter: String, opts: Bundle?): AssetFileDescriptor? =
                opened(uri, "r") { actual.openTypedAssetFile(uri, mimeTypeFilter, opts) }
            override fun openTypedAssetFile(uri: Uri, mimeTypeFilter: String, opts: Bundle?, signal: CancellationSignal?): AssetFileDescriptor? =
                opened(uri, "r") { actual.openTypedAssetFile(uri, mimeTypeFilter, opts, signal) }
            override fun insert(uri: Uri, values: ContentValues?) = actual.insert(uri, values)
            override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?) = actual.delete(uri, selection, selectionArgs)
            override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?) =
                actual.update(uri, values, selection, selectionArgs)
        }
        probe.attachInfo(app, info)
        ShadowContentResolver.registerProviderInternal(authority, probe)
    }
}

internal abstract class NativeCaptureContextHarness : NativePickerContextHarness() {
    protected val captureApp get() = app as NativeCaptureTestApplication
    private var launcher: ActivityResultLauncher<Intent>? = null
    private val grantFlags = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
    data class CaptureRun(val launch: ShadowActivity.IntentForResult, val origin: MediaOrigin, val uri: Uri,
                          val file: File, val bytes: ByteArray, val beforeReturn: CaptureProviderProbe.Tally)

    private fun sample(origin: MediaOrigin): ByteArray {
        // Existing M2 synthetic photo/video vectors; selected-byte staging does not decode them.
        val hex = if (origin == MediaOrigin.CAMERA_PHOTO) "ffd800ff01d9" else "00000008667479706d7034320000ff"
        return hex.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
    }

    /** M21's actual host Material popup hang is already scoped by independent A14. The
     * actual attachment affordance is checked, then register the identical camera contract
     * and actual prepareCapture/captured callbacks on this SessionActivity registry. */
    protected fun launchCapture(ui: Ui, model: SessionViewModel, probe: CaptureProviderProbe, origin: MediaOrigin,
                                locale: HomeLocale): CaptureRun {
        ui.waitFor("actual enabled camera attachment affordance") {
            ui.tag("attach-content")?.let { it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
                it.config.getOrNull(SemanticsProperties.Disabled) == null } == true
        }
        ui.assertWithin("attach-content")
        assertEquals(HomeSelection(MobileDestination.CHAT, locale), model.session.state.value.selection)
        val activity = ui.activity as ComponentActivity
        val launchCamera = launcher ?: activity.activityResultRegistry.register("m22-host-native-camera", ActivityResultContracts.StartActivityForResult()) {
            model.captured(it.resultCode == Activity.RESULT_OK)
        }.also { launcher = it }
        val remaining = MediaLimits().bytes - model.media.state.value.items.sumOf { it.ref?.bytes ?: 0L }
        val prepared = model.prepareCapture(origin) ?: error("Actual native capture ticket not admitted")
        launchCamera.launch(prepared); ui.advance()
        val shadow = shadowOf(activity)
        val launch = shadow.nextStartedActivityForResult ?: error("No actual camera ActivityResult launch")
        shadow.nextStartedActivity?.let { recorded ->
            assertEquals(launch.intent.action, recorded.action); assertEquals(launch.intent.dataString, recorded.dataString)
        }
        assertNull(shadow.nextStartedActivity); assertNull(shadow.nextStartedActivityForResult)
        val uri = launch.intent.getParcelableExtra(MediaStore.EXTRA_OUTPUT, Uri::class.java)!!
        val name = if (origin == MediaOrigin.CAMERA_PHOTO) "photo.jpg" else "video.mp4"
        assertEquals(if (origin == MediaOrigin.CAMERA_PHOTO) MediaStore.ACTION_IMAGE_CAPTURE else MediaStore.ACTION_VIDEO_CAPTURE, launch.intent.action)
        assertEquals("content", uri.scheme); assertEquals("${app.packageName}.exports", uri.authority)
        assertEquals(1, launch.intent.clipData!!.itemCount); assertEquals(uri, launch.intent.clipData!!.getItemAt(0).uri)
        assertEquals(grantFlags, launch.intent.flags and grantFlags)
        assertEquals(0, launch.intent.flags and Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION)
        if (origin == MediaOrigin.CAMERA_VIDEO) {
            assertEquals(remaining, launch.intent.getLongExtra(MediaStore.EXTRA_SIZE_LIMIT, -1))
            assertEquals(120, launch.intent.getIntExtra(MediaStore.EXTRA_DURATION_LIMIT, -1))
        }
        val parts = uri.pathSegments
        assertEquals(3, parts.size); assertEquals("mobile-capture", parts[0]); assertTrue(REQUEST_ID.matches(parts[1])); assertEquals(name, parts[2])
        val file = File(app.cacheDir, "mobile-capture/${parts[1]}/$name")
        assertTrue(file.isFile); assertEquals(0L, file.length())
        val bytes = sample(origin); val beforeWrite = probe.tally(uri)
        // Synthetic external camera writes only to the exact app-produced URI through the real resolver.
        app.contentResolver.openOutputStream(uri, "wt")!!.use { it.write(bytes) }
        assertArrayEquals(bytes, file.readBytes())
        val afterWrite = probe.tally(uri)
        assertEquals(1, (afterWrite - beforeWrite).write); assertEquals(0, (afterWrite - beforeWrite).read)
        assertTrue(model.workspace.state.value.mediaPending); assertFalse(model.workspace.state.value.canSend)
        println("M22_CAPTURE_LAUNCH origin=$origin action=${launch.intent.action} requestCode=${launch.requestCode} grants=$grantFlags remaining=$remaining exactOutputBytes=${bytes.size} hash=${sha256(bytes)} registry=actual-host testRegistration=true")
        return CaptureRun(launch, origin, uri, file, bytes, afterWrite)
    }

    protected fun closeCaptureLaunchers() { launcher?.unregister(); launcher = null; closeLaunchers() }
    protected fun cleaned(ui: Ui, run: CaptureRun) {
        ui.waitFor("capture temporary output removed and original permission revoke requested") {
            !run.file.exists() && !run.file.parentFile!!.exists() && captureApp.captureRevocations(run.uri).contains(grantFlags)
        }
    }
    protected fun returnCapture(ui: Ui, model: SessionViewModel, run: CaptureRun, code: Int = Activity.RESULT_OK) {
        shadowOf(ui.activity).callOnActivityResult(run.launch.requestCode, code, Intent())
        settle(ui, model); cleaned(ui, run)
    }
    protected fun checkCaptured(scope: MediaScope, run: CaptureRun, row: StagedMedia, probe: CaptureProviderProbe) {
        val name = if (run.origin == MediaOrigin.CAMERA_PHOTO) "photo.jpg" else "video.mp4"
        // Host MimeTypeMap can truthfully fall back to octet-stream; the production
        // selectedMediaSource must preserve the actual provider metadata, not our guess.
        assertEquals(run.origin, row.meta.origin); assertEquals(name, row.meta.name); assertEquals(probe.reportedMime(run.uri), row.meta.mime)
        assertEquals(StagePhase.READY, row.phase)
        val ref = row.ref!!; assertEquals(scope.key, ref.scopeKey); assertEquals(run.bytes.size.toLong(), ref.bytes)
        assertEquals(sha256(run.bytes), ref.sha256)
        assertArrayEquals(run.bytes, store().open(scope, ref).use { it.readBytes() })
        val delta = probe.tally(run.uri) - run.beforeReturn
        assertEquals(1, delta.read); assertTrue(delta.type >= 1); assertTrue(delta.query >= 1); assertEquals(0, delta.write)
        assertFalse(run.file.exists()); assertFalse(run.file.parentFile!!.exists())
    }
    protected fun observeStale(ui: Ui, model: SessionViewModel, probe: CaptureProviderProbe, run: CaptureRun,
                               scope: MediaScope, route: Conversation, text: String, locale: HomeLocale, bytes: ByteArray,
                               expected: List<StagedMedia>, case: String, owner: String = "fixture-a", raster: String? = null) {
        val rows = model.media.state.value.items; val stored = store().rows(scope); val after = model.workspace.state.value
        val delta = probe.tally(run.uri) - run.beforeReturn
        println("M22_CAPTURE_RETURN case=$case sameOwner=${after.account?.journalScope == scope.key} currentRoute=${after.selectedConversation == route} draftChars=${after.draft.length} exactDraft=${after.draft == text} journalEqual=${bytes.contentEquals(journalBytes())} expectedRows=${expected.size} rows=${rows.size} stored=${stored.size} preexistingPreserved=${rows.take(expected.size) == expected} providerDelta=${delta.values()} newRefs=${rows.drop(expected.size).map { it.ref?.sha256 }} tempGone=${!run.file.exists() && !run.file.parentFile!!.exists()} revokeFlags=${captureApp.captureRevocations(run.uri)} mediaPending=${after.mediaPending} canSend=${after.canSend} sends=${app.home.sends}")
        raster?.let { ui.raster(it) }
        verifyDraft(ui, model, scope, route, text, locale, bytes, owner)
        assertEquals("outgoing capture must not add selected bytes to the current editor", expected, rows)
        assertEquals("all existing private records must remain exact", expected, stored)
        assertEquals("stale result must not query or open its temporary URI", listOf(0,0,0,0), delta.values())
        assertFalse(run.file.exists()); assertFalse(run.file.parentFile!!.exists())
        assertEquals(expected.isNotEmpty(), after.mediaPending)
        assertEquals(expected.isEmpty(), after.canSend)
        if (expected.isEmpty()) assertNull(ui.tag("send")!!.config.getOrNull(SemanticsProperties.Disabled))
        else assertNotNull(ui.tag("send")!!.config.getOrNull(SemanticsProperties.Disabled))
        assertNoDispatch(ui)
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeCaptureTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativePhoneCaptureContextTest : NativeCaptureContextHarness() {
    @Test fun delayedPhotoCaptureAfterChatHistoryChatCannotAttachToCurrentDraft() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 320, 720); val probe = CaptureProviderProbe(captureApp)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ready(ui, model); choose(ui, model, captureApp.first); val scope = model.media.state.value.scope!!
            seedDraft(ui, model, HomeLocale.RU, "  Мой первый черновик 🌿\n")
            val ticket = launchCapture(ui, model, probe, MediaOrigin.CAMERA_PHOTO, HomeLocale.RU)
            val oldNode = ui.tag("composer")!!.id
            ui.clickTag("nav-tasks"); ui.waitFor("actual outgoing Chat disposed") { ui.tag("composer") == null }
            ui.clickTag("nav-chat"); ui.waitFor("actual current Chat") { ui.tag("composer") != null }
            assertNotEquals(oldNode, ui.tag("composer")!!.id)
            val text = "  Точный новый черновик\nNew owner text 🌿\n"
            ui.edit("composer", text); val bytes = journalBytes()
            verifyDraft(ui, model, scope, captureApp.first, text, HomeLocale.RU, bytes)
            println("M22_CAPTURE_CONTEXT case=page-aba oldNode=$oldNode currentNode=${ui.tag("composer")!!.id} sameAccount=true sameRoute=true")
            ui.raster("m22-page-before-ru-320x720-font200")
            returnCapture(ui, model, ticket)
            observeStale(ui, model, probe, ticket, scope, captureApp.first, text, HomeLocale.RU, bytes, emptyList(),
                "page-aba", raster = "m22-page-after-ru-320x720-font200")
        } finally { closeCaptureLaunchers(); parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeCaptureTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletRouteCaptureContextTest : NativeCaptureContextHarness() {
    @Test fun delayedVideoAfterRouteChangeMustKeepOnlyPreexistingAttachmentAndItsSendFence() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup(); val document = PickerByteFixture(app)
        try {
            val activity = parent.get(); val ui = Ui(activity, 900, 1000); val probe = CaptureProviderProbe(captureApp)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ready(ui, model); choose(ui, model, captureApp.first); val scope = model.media.state.value.scope!!
            seedDraft(ui, model, HomeLocale.EN, "  Existing exact local file and draft 🌿\n")
            val selected = launchPicker(ui, MediaOrigin.DOCUMENT_PICKER, HomeLocale.EN)
            returned(ui, model, selected, document.result("document"))
            val existing = model.media.state.value.items
            checkRows(scope, existing, listOf(document["document"]), listOf(MediaOrigin.DOCUMENT_PICKER))
            val ticket = launchCapture(ui, model, probe, MediaOrigin.CAMERA_VIDEO, HomeLocale.EN)
            choose(ui, model, captureApp.other)
            val text = "  Current second conversation\nKeep the existing file 🌿\n"
            ui.edit("composer", text); val bytes = journalBytes()
            verifyDraft(ui, model, scope, captureApp.other, text, HomeLocale.EN, bytes)
            ui.raster("m22-route-before-en-900x1000-font200")
            returnCapture(ui, model, ticket)
            observeStale(ui, model, probe, ticket, scope, captureApp.other, text, HomeLocale.EN, bytes, existing,
                "route-with-existing", raster = "m22-route-after-en-900x1000-font200")
            checkRows(scope, model.media.state.value.items, listOf(document["document"]), listOf(MediaOrigin.DOCUMENT_PICKER))
        } finally { closeCaptureLaunchers(); parent.pause().stop().destroy(); document.close(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeCaptureTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativePositiveCaptureContextTest : NativeCaptureContextHarness() {
    @Test fun sameContextPhotoAndVideoStageExactBytesOnceAfterOrdinaryEditAndPauseCancelKeepsRows() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 900, 1000); val probe = CaptureProviderProbe(captureApp)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ready(ui, model); choose(ui, model, captureApp.first); val scope = model.media.state.value.scope!!
            seedDraft(ui, model, HomeLocale.EN, "  Current local draft\nСтрока 🌿\n")
            val emptyCancel = launchCapture(ui, model, probe, MediaOrigin.CAMERA_PHOTO, HomeLocale.EN)
            returnCapture(ui, model, emptyCancel, Activity.RESULT_CANCELED)
            assertEquals(listOf(0,0,0,0), (probe.tally(emptyCancel.uri)-emptyCancel.beforeReturn).values())
            assertTrue(store().rows(scope).isEmpty()); assertFalse(model.workspace.state.value.mediaPending); assertTrue(model.workspace.state.value.canSend)
            val photo = launchCapture(ui, model, probe, MediaOrigin.CAMERA_PHOTO, HomeLocale.EN)
            val text = "  Current draft edited during capture\nСтрока 🌿\n"
            ui.edit("composer", text); val bytes = journalBytes()
            parent.pause()
            shadowOf(activity).callOnActivityResult(photo.launch.requestCode, Activity.RESULT_OK, Intent())
            parent.resume().visible().windowFocusChanged(true)
            settle(ui, model); cleaned(ui, photo); ready(ui, model)
            val first = model.media.state.value.items.single(); checkCaptured(scope, photo, first, probe)
            verifyDraft(ui, model, scope, captureApp.first, text, HomeLocale.EN, bytes)
            val video = launchCapture(ui, model, probe, MediaOrigin.CAMERA_VIDEO, HomeLocale.EN)
            returnCapture(ui, model, video)
            val rows = model.media.state.value.items; assertEquals(2, rows.size); assertEquals(first, rows.first())
            checkCaptured(scope, photo, rows[0], probe); checkCaptured(scope, video, rows[1], probe)
            assertEquals(rows, store().rows(scope)); verifyDraft(ui, model, scope, captureApp.first, text, HomeLocale.EN, bytes)
            ui.clickTag("review-local-files")
            ui.waitFor("actual local capture review") { ui.shown("photo.jpg") && ui.shown("video.mp4") }
            ui.raster("m22-positive-captures-en-900x1000-font200")
            ui.clickTag("close-local-files")
            val cancel = launchCapture(ui, model, probe, MediaOrigin.CAMERA_VIDEO, HomeLocale.EN)
            returnCapture(ui, model, cancel, Activity.RESULT_CANCELED)
            assertEquals(listOf(0,0,0,0), (probe.tally(cancel.uri)-cancel.beforeReturn).values())
            assertEquals(rows, model.media.state.value.items); assertEquals(rows, store().rows(scope)); assertTrue(model.workspace.state.value.mediaPending)
            assertFalse(model.workspace.state.value.canSend); verifyDraft(ui, model, scope, captureApp.first, text, HomeLocale.EN, bytes)
            println("M22_CAPTURE_POSITIVE sameContext=true lifecycleReturn=true samples=${rows.size} refs=${rows.map { it.ref!!.sha256 }} readDeltas=${listOf(photo,video).map { (probe.tally(it.uri)-it.beforeReturn).values() }} emptyCancelClean=true existingCancelClean=true draftJournalExact=true sends=${app.home.sends}")
            ui.clickTag("review-local-files")
            repeat(2) {
                val count = model.media.state.value.items.size
                ui.clickTag("media-remove-${model.media.state.value.items.first().id}")
                ui.waitFor("explicit removal") { !model.media.state.value.busy && model.media.state.value.items.size == count - 1 }
            }
            ui.waitFor("back to current editor") { NativeTestWindows.dialog() == null && ui.tag("composer") != null }
            assertTrue(store().rows(scope).isEmpty()); assertTrue(model.workspace.state.value.canSend)
            verifyDraft(ui, model, scope, captureApp.first, text, HomeLocale.EN, bytes); assertNoDispatch(ui)
        } finally { closeCaptureLaunchers(); parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeCaptureTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletAccountCaptureContextTest : NativeCaptureContextHarness() {
    @Test fun delayedCaptureAfterActualSyntheticAccountChangeCannotReadIntoNewOwnerAndFreshCaptureWorks() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        try {
            val activity = parent.get(); val ui = Ui(activity, 900, 1000); val probe = CaptureProviderProbe(captureApp)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ready(ui, model); choose(ui, model, captureApp.first); val a = model.media.state.value.scope!!
            seedDraft(ui, model, HomeLocale.EN, "  A's existing local draft 🌿\n")
            val ticket = launchCapture(ui, model, probe, MediaOrigin.CAMERA_PHOTO, HomeLocale.EN)
            model.signOut()
            ui.waitFor("signed-out workspace") { ui.tag("first-intent-editor") != null && model.workspace.state.value.account == null }
            cleaned(ui, ticket) // existing resetWorkspace cleans the original temporary output
            ui.scrollBy(1600f); ui.clickTag("fixture-sign-in")
            val shadow = shadowOf(activity); val approval = shadow.nextStartedActivityForResult!!
            shadow.nextStartedActivity?.let { recorded ->
                assertEquals(approval.intent.component, recorded.component); assertEquals(approval.intent.action, recorded.action)
                assertEquals(approval.intent.dataString, recorded.dataString)
            }
            assertNull(shadow.nextStartedActivity); assertNull(shadow.nextStartedActivityForResult)
            val start = parseFixtureStart(approval.intent)!!
            shadow.callOnActivityResult(approval.requestCode, Activity.RESULT_OK, Intent().setData(Uri.parse(app.authority.approve(start, "fixture-b"))))
            ui.waitFor("new B account") { model.workspace.state.value.account?.username == "fixture-b" && ui.tag("composer") != null }
            ready(ui, model); val b = model.media.state.value.scope!!; assertNotEquals(a, b)
            val routeB = Conversation("device-fixture-b", "chatgpt", "conversation-fixture-b")
            choose(ui, model, routeB)
            val text = "  B's exact unsent text\nНовая строка 🌿\n"
            seedDraft(ui, model, HomeLocale.EN, text); val bytes = journalBytes()
            returnCapture(ui, model, ticket)
            observeStale(ui, model, probe, ticket, b, routeB, text, HomeLocale.EN, bytes, emptyList(), "account-change",
                owner = "fixture-b", raster = "m22-account-after-en-900x1000-font200")
            assertTrue(store().rows(a).isEmpty())
            val fresh = launchCapture(ui, model, probe, MediaOrigin.CAMERA_VIDEO, HomeLocale.EN)
            returnCapture(ui, model, fresh)
            checkCaptured(b, fresh, model.media.state.value.items.single(), probe)
            assertEquals(model.media.state.value.items, store().rows(b))
            verifyDraft(ui, model, b, routeB, text, HomeLocale.EN, bytes, "fixture-b"); assertNoDispatch(ui)
        } finally { closeCaptureLaunchers(); parent.pause().stop().destroy(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}
