package com.luch.mobile

import android.app.Activity
import android.content.ClipData
import android.content.ContentProvider
import android.content.ContentValues
import android.content.Intent
import android.content.pm.ProviderInfo
import android.content.res.AssetFileDescriptor
import android.content.res.Configuration
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.os.Bundle
import android.os.CancellationSignal
import android.provider.MediaStore
import android.provider.OpenableColumns
import androidx.activity.ComponentActivity
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.lifecycle.ViewModelProvider
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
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
import java.util.concurrent.atomic.AtomicInteger

/** Host-only selected-byte provider with the existing M2 synthetic vectors. It records
 * actual resolver metadata/open calls; never reads any device media or arbitrary path. */
internal class PickerByteFixture(private val app: NativeVoiceTestApplication) : AutoCloseable {
    private val authority = "fixture.luch.m21.selected-media"
    private val folder = File(app.cacheDir, "m21-picked-fixtures-${requestId()}").apply { check(mkdirs()) }
    data class Sample(val key: String, val name: String, val mime: String, val bytes: ByteArray, val uri: Uri,
                      val typeCalls: AtomicInteger = AtomicInteger(), val queries: AtomicInteger = AtomicInteger(),
                      val opens: AtomicInteger = AtomicInteger()) {
        fun accesses() = listOf(typeCalls.get(), queries.get(), opens.get())
    }
    private val samples = linkedMapOf<String, Sample>()
    init {
        val fixture = javaClass.classLoader!!.getResourceAsStream("media-v2-fixture.json")!!.bufferedReader().use { it.readText() }
        Json.parseToJsonElement(fixture).jsonObject["items"]!!.jsonArray.forEachIndexed { index, row ->
            val r = row.jsonObject
            val key = listOf("photo", "video", "document")[index]
            val bytes = r.mString("hex").chunked(2).map { it.toInt(16).toByte() }.toByteArray()
            assertEquals(r.mString("sha256"), sha256(bytes))
            samples[key] = Sample(key, r.mString("name"), r.mString("mime"), bytes, Uri.parse("content://$authority/$key"))
            File(folder, key).writeBytes(bytes)
        }
        val provider = object : ContentProvider() {
            private fun sample(uri: Uri): Sample = samples[uri.lastPathSegment] ?: error("Unknown synthetic selection")
            override fun onCreate() = true
            override fun getType(uri: Uri): String = sample(uri).let { it.typeCalls.incrementAndGet(); it.mime }
            override fun query(uri: Uri, projection: Array<out String>?, selection: String?,
                               selectionArgs: Array<out String>?, sortOrder: String?): Cursor = sample(uri).let {
                it.queries.incrementAndGet()
                MatrixCursor(arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE)).apply {
                    addRow(arrayOf(it.name, it.bytes.size.toLong()))
                }
            }
            override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor = sample(uri).let {
                assertEquals("r", mode); it.opens.incrementAndGet()
                ParcelFileDescriptor.open(File(folder, it.key), ParcelFileDescriptor.MODE_READ_ONLY)
            }
            override fun openFile(uri: Uri, mode: String, signal: CancellationSignal?): ParcelFileDescriptor {
                signal?.throwIfCanceled(); return openFile(uri, mode)
            }
            override fun openAssetFile(uri: Uri, mode: String): AssetFileDescriptor =
                AssetFileDescriptor(openFile(uri, mode), 0, sample(uri).bytes.size.toLong())
            override fun openAssetFile(uri: Uri, mode: String, signal: CancellationSignal?): AssetFileDescriptor {
                signal?.throwIfCanceled(); return openAssetFile(uri, mode)
            }
            override fun openTypedAssetFile(uri: Uri, mimeTypeFilter: String, opts: Bundle?): AssetFileDescriptor = openAssetFile(uri, "r")
            override fun openTypedAssetFile(uri: Uri, mimeTypeFilter: String, opts: Bundle?, signal: CancellationSignal?): AssetFileDescriptor {
                signal?.throwIfCanceled(); return openAssetFile(uri, "r")
            }
            override fun insert(uri: Uri, values: ContentValues?) = null
            override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?) = 0
            override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?) = 0
        }
        // The metadata shadow can find a registered but unattached provider. The API35
        // ContentResolver open goes through its real Transport and requires an attached
        // same-app ProviderInfo, even in this local host fixture.
        provider.attachInfo(app, ProviderInfo().apply {
            this.authority = this@PickerByteFixture.authority; name = provider.javaClass.name
            packageName = app.packageName; applicationInfo = app.applicationInfo
            exported = false; grantUriPermissions = true
        })
        ShadowContentResolver.registerProviderInternal(authority, provider)
    }
    operator fun get(key: String) = samples.getValue(key)
    fun result(vararg keys: String): Intent = Intent().apply {
        require(keys.isNotEmpty())
        if (keys.size == 1) data = samples.getValue(keys.single()).uri
        else clipData = ClipData.newRawUri("Synthetic picker selection", samples.getValue(keys.first()).uri).apply {
            keys.drop(1).forEach { addItem(ClipData.Item(samples.getValue(it).uri)) }
        }
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    override fun close() { folder.deleteRecursively() }
}

internal abstract class NativePickerContextHarness : SignedInExampleHarness() {
    private val launchers = mutableMapOf<MediaOrigin, () -> Unit>()
    private val registrations = mutableListOf<ActivityResultLauncher<*>>()

    /** The host's Material Popup window hangs during manual native layout before launching.
     * Verify the actual editor affordance, then use a test-only registration on this very
     * SessionActivity's real ActivityResultRegistry, with the exact existing platform
     * contracts and beginPicker/picked callbacks used by FixtureSurface. Result delivery
     * goes through ActivityResultRegistry + contract parsing, not a direct picked() call.
     * This is not a physical system picker/menu acceptance claim. */
    protected fun launchPicker(ui: Ui, origin: MediaOrigin, locale: HomeLocale): ShadowActivity.IntentForResult {
        ui.waitFor("actual enabled attachment affordance") {
            ui.tag("attach-content")?.let { it.config.getOrNull(SemanticsActions.OnClick)?.action != null &&
                it.config.getOrNull(SemanticsProperties.Disabled) == null } == true
        }
        ui.assertWithin("attach-content")
        val activity = ui.activity as ComponentActivity
        val model = ViewModelProvider(activity)[SessionViewModel::class.java]
        assertEquals(HomeSelection(MobileDestination.CHAT, locale), model.session.state.value.selection)
        val launchAction = launchers.getOrPut(origin) {
            val key = "m21-host-native-${origin.name}"
            if (origin == MediaOrigin.DOCUMENT_PICKER) {
                val launcher = activity.activityResultRegistry.register(key, ActivityResultContracts.OpenMultipleDocuments()) {
                    model.picked(MediaOrigin.DOCUMENT_PICKER, it)
                }
                registrations.add(launcher)
                val run: () -> Unit = { launcher.launch(arrayOf("*/*")) }; run
            } else {
                require(origin == MediaOrigin.PHOTO_PICKER)
                val launcher = activity.activityResultRegistry.register(key, ActivityResultContracts.PickMultipleVisualMedia(6)) {
                    model.picked(MediaOrigin.PHOTO_PICKER, it)
                }
                registrations.add(launcher)
                val run: () -> Unit = { launcher.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageAndVideo)) }; run
            }
        }
        assertTrue("actual user selection ticket admitted", model.beginPicker(origin))
        launchAction(); ui.advance()
        val shadow = shadowOf(ui.activity)
        val launch = shadow.nextStartedActivityForResult ?: error("No actual ActivityResult picker launch")
        shadow.nextStartedActivity?.let { recorded ->
            assertEquals(launch.intent.action, recorded.action); assertEquals(launch.intent.dataString, recorded.dataString)
        }
        assertNull(shadow.nextStartedActivity); assertNull(shadow.nextStartedActivityForResult)
        if (origin == MediaOrigin.DOCUMENT_PICKER) {
            assertEquals(Intent.ACTION_OPEN_DOCUMENT, launch.intent.action)
            assertTrue(launch.intent.getBooleanExtra(Intent.EXTRA_ALLOW_MULTIPLE, false))
        } else assertTrue(launch.intent.action in setOf(MediaStore.ACTION_PICK_IMAGES, Intent.ACTION_OPEN_DOCUMENT,
            "androidx.activity.result.contract.action.PICK_IMAGES", "com.google.android.gms.provider.action.PICK_IMAGES"))
        println("M21_PICKER_LAUNCH origin=$origin action=${launch.intent.action} requestCode=${launch.requestCode} registry=actual-host testRegistration=true")
        return launch
    }
    protected fun closeLaunchers() { registrations.forEach { it.unregister() }; registrations.clear(); launchers.clear() }

    protected fun choose(ui: Ui, model: SessionViewModel, route: Conversation) {
        ui.clickTag("conversation-chooser")
        ui.clickTag("choose-device-${route.deviceId}")
        ui.clickTag("choose-conversation-${route.provider}-0")
        ui.waitFor("explicit committed route ${route.thread}") {
            NativeTestWindows.dialog() == null && model.workspace.state.value.selectedConversation == route
        }
    }

    protected fun ready(ui: Ui, model: SessionViewModel) {
        ui.waitFor("owned current media scope") {
            ui.tag("composer") != null && model.media.state.value.scope != null && !model.media.state.value.busy
        }
        assertEquals(model.workspace.currentEpoch(), model.media.state.value.epoch)
    }

    protected fun seedDraft(ui: Ui, model: SessionViewModel, locale: HomeLocale, text: String) {
        val anchor = model.workspace.dictationAnchor(locale)!!
        assertTrue(model.workspace.beginDictation(anchor)); model.workspace.finishDictation(anchor, "Synthetic local draft seed")
        ui.waitFor("existing managed local record") { ui.editable("composer") == "Synthetic local draft seed" }
        ui.edit("composer", text)
        assertEquals(text, app.voiceDraftStore.read()!!.text)
    }
    protected fun journalBytes() = File(app.noBackupFilesDir, "m7-test-voice/draft.bin").readBytes()
    protected fun store() = MediaStageStore(File(app.noBackupFilesDir, "mobile-media-m2"))
    protected fun settle(ui: Ui, model: SessionViewModel) {
        ui.waitFor("actual picker callback and selected-byte staging settled") {
            !model.media.state.value.busy && model.workspace.state.value.mediaPending == model.media.state.value.blocksSend
        }
    }
    protected fun returned(ui: Ui, model: SessionViewModel, ticket: ShadowActivity.IntentForResult, result: Intent?,
                           code: Int = Activity.RESULT_OK) {
        shadowOf(ui.activity).callOnActivityResult(ticket.requestCode, code, result)
        settle(ui, model)
    }
    protected fun verifyDraft(ui: Ui, model: SessionViewModel, scope: MediaScope, route: Conversation, text: String,
                              locale: HomeLocale, bytes: ByteArray, owner: String = "fixture-a") {
        assertOwned(model, scope.key, route, text, locale, owner = owner)
        assertEquals(text, ui.editable("composer")); assertEquals(text, app.voiceDraftStore.read()!!.text)
        assertArrayEquals(bytes, journalBytes())
    }
    protected fun checkRows(scope: MediaScope, actual: List<StagedMedia>, samples: List<PickerByteFixture.Sample>, origins: List<MediaOrigin>) {
        assertEquals(samples.size, actual.size)
        actual.zip(samples).forEachIndexed { index, (row, selected) ->
            assertEquals(selected.name, row.meta.name); assertEquals(selected.mime, row.meta.mime)
            assertEquals(origins[index], row.meta.origin); assertEquals(StagePhase.READY, row.phase)
            val ref = row.ref!!; assertEquals(selected.bytes.size.toLong(), ref.bytes); assertEquals(scope.key, ref.scopeKey)
            assertEquals(sha256(selected.bytes), ref.sha256)
            assertArrayEquals(selected.bytes, store().open(scope, ref).use { it.readBytes() })
            assertEquals(1, selected.opens.get())
        }
        assertEquals(actual, store().rows(scope))
    }
    protected fun observeRejection(ui: Ui, model: SessionViewModel, scope: MediaScope, route: Conversation,
                                  text: String, locale: HomeLocale, bytes: ByteArray, samples: List<PickerByteFixture.Sample>,
                                  case: String, owner: String = "fixture-a", raster: String? = null) {
        val rows = model.media.state.value.items
        val stored = store().rows(scope)
        val after = model.workspace.state.value
        val exactDraft = after.draft == text; val exactJournal = bytes.contentEquals(journalBytes())
        println("M21_PICKER_RETURN case=$case sameOwner=${after.account?.journalScope == scope.key} currentRoute=${after.selectedConversation == route} draftChars=${after.draft.length} exactDraft=$exactDraft journalEqual=$exactJournal rows=${rows.size} stored=${stored.size} providerAccess=${samples.map { it.accesses() }} refs=${rows.map { it.ref?.sha256 }} mediaPending=${after.mediaPending} canSend=${after.canSend} sends=${app.home.sends}")
        raster?.let { ui.raster(it) }
        verifyDraft(ui, model, scope, route, text, locale, bytes, owner)
        assertTrue("stale picker must not attach old selected bytes to the current editor", rows.isEmpty())
        assertTrue("stale picker must not create private media records", stored.isEmpty())
        samples.forEach { assertEquals("stale return must not query or open its provider", listOf(0, 0, 0), it.accesses()) }
        assertFalse(after.mediaPending); assertTrue(after.canSend)
        assertNull(ui.tag("send")!!.config.getOrNull(SemanticsProperties.Disabled))
        assertNoDispatch(ui)
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeConversationTestApplication::class, qualifiers = "w320dp-h720dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativePhonePickerContextTest : NativePickerContextHarness() {
    @Test fun delayedDocumentReturnAfterChatHistoryChatCannotAttachToCurrentDraft() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        val fixture = app as NativeConversationTestApplication
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.RU))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val provider = PickerByteFixture(app)
        try {
            val activity = parent.get(); val ui = Ui(activity, 320, 720)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ready(ui, model); choose(ui, model, fixture.first)
            val scope = model.media.state.value.scope!!
            seedDraft(ui, model, HomeLocale.RU, "  Мой первый черновик 🌿\n")
            val ticket = launchPicker(ui, MediaOrigin.DOCUMENT_PICKER, HomeLocale.RU)
            assertTrue(model.workspace.state.value.mediaPending)
            val oldNode = ui.tag("composer")!!.id
            ui.clickTag("nav-tasks"); ui.waitFor("actual outgoing Chat disposed") { ui.tag("composer") == null }
            ui.clickTag("nav-chat"); ui.waitFor("actual current Chat") { ui.tag("composer") != null }
            assertNotEquals(oldNode, ui.tag("composer")!!.id)
            val text = "  Точный новый черновик\nNew owner text 🌿\n"
            ui.edit("composer", text)
            val bytes = journalBytes()
            verifyDraft(ui, model, scope, fixture.first, text, HomeLocale.RU, bytes)
            println("M21_PICKER_CONTEXT case=page-aba oldNode=$oldNode currentNode=${ui.tag("composer")!!.id} sameAccount=true sameRoute=true")
            ui.raster("m21-page-before-ru-320x720-font200")
            returned(ui, model, ticket, provider.result("document"))
            observeRejection(ui, model, scope, fixture.first, text, HomeLocale.RU, bytes, listOf(provider["document"]),
                "page-aba", raster = "m21-page-after-ru-320x720-font200")
        } finally { closeLaunchers(); parent.pause().stop().destroy(); provider.close(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeConversationTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativePositivePickerContextTest : NativePickerContextHarness() {
    @Test fun sameContextDocumentPhotoVideoAndCancellationKeepExactOwnedDraftAndSelectedBytes() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        val fixture = app as NativeConversationTestApplication
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val provider = PickerByteFixture(app)
        try {
            val activity = parent.get(); val ui = Ui(activity, 900, 1000)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ready(ui, model); choose(ui, model, fixture.first)
            val scope = model.media.state.value.scope!!
            seedDraft(ui, model, HomeLocale.EN, "  Current local draft\nСтрока 🌿\n")
            val first = launchPicker(ui, MediaOrigin.DOCUMENT_PICKER, HomeLocale.EN)
            assertTrue(model.workspace.state.value.mediaPending)
            // Text edits do not change the picker destination. Real normal Activity lifecycle
            // return through ActivityResultRegistry must still admit its explicitly chosen bytes.
            val text = "  Current draft edited during selection\nСтрока 🌿\n"
            ui.edit("composer", text); val bytes = journalBytes()
            parent.pause()
            shadowOf(activity).callOnActivityResult(first.requestCode, Activity.RESULT_OK, provider.result("document"))
            parent.resume().visible().windowFocusChanged(true)
            settle(ui, model); ready(ui, model)
            val doc = provider["document"]
            checkRows(scope, model.media.state.value.items, listOf(doc), listOf(MediaOrigin.DOCUMENT_PICKER))
            verifyDraft(ui, model, scope, fixture.first, text, HomeLocale.EN, bytes)
            assertTrue(model.workspace.state.value.mediaPending); assertFalse(model.workspace.state.value.canSend)
            val photo = launchPicker(ui, MediaOrigin.PHOTO_PICKER, HomeLocale.EN)
            returned(ui, model, photo, provider.result("photo", "video"))
            val samples = listOf(doc, provider["photo"], provider["video"])
            val rows = model.media.state.value.items
            checkRows(scope, rows, samples, listOf(MediaOrigin.DOCUMENT_PICKER, MediaOrigin.PHOTO_PICKER, MediaOrigin.PHOTO_PICKER))
            verifyDraft(ui, model, scope, fixture.first, text, HomeLocale.EN, bytes)
            ui.clickTag("review-local-files")
            ui.waitFor("actual local media review") { ui.shown(doc.name) && ui.shown(provider["photo"].name) }
            ui.raster("m21-positive-selected-en-900x1000-font200")
            ui.clickTag("close-local-files")
            val accesses = samples.map { it.accesses() }
            val cancel = launchPicker(ui, MediaOrigin.DOCUMENT_PICKER, HomeLocale.EN)
            returned(ui, model, cancel, provider.result("document"), Activity.RESULT_CANCELED)
            assertEquals(rows, model.media.state.value.items); assertEquals(rows, store().rows(scope))
            assertEquals(accesses, samples.map { it.accesses() }); verifyDraft(ui, model, scope, fixture.first, text, HomeLocale.EN, bytes)
            assertFalse(model.workspace.state.value.canSend)
            println("M21_PICKER_POSITIVE sameContext=true lifecycleReturn=true samples=${rows.size} refs=${rows.map { it.ref!!.sha256 }} opens=${samples.map { it.opens.get() }} cancelPreserved=true draftExact=true sends=${app.home.sends}")
            ui.clickTag("review-local-files")
            repeat(3) {
                val count = model.media.state.value.items.size
                ui.clickTag("media-remove-${model.media.state.value.items.first().id}")
                ui.waitFor("explicit removal") { !model.media.state.value.busy && model.media.state.value.items.size == count - 1 }
            }
            ui.waitFor("back to current editor") { NativeTestWindows.dialog() == null && ui.tag("composer") != null }
            assertTrue(store().rows(scope).isEmpty()); assertTrue(model.workspace.state.value.canSend)
            verifyDraft(ui, model, scope, fixture.first, text, HomeLocale.EN, bytes)
            assertNoDispatch(ui)
        } finally { closeLaunchers(); parent.pause().stop().destroy(); provider.close(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeConversationTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletRoutePickerContextTest : NativePickerContextHarness() {
    @Test fun delayedPhotoVideoReturnAfterExplicitConversationChangeCannotAttachToCurrentDraft() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        val fixture = app as NativeConversationTestApplication
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val provider = PickerByteFixture(app)
        try {
            val activity = parent.get(); val ui = Ui(activity, 900, 1000)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ready(ui, model); choose(ui, model, fixture.first); val scope = model.media.state.value.scope!!
            seedDraft(ui, model, HomeLocale.EN, "  First conversation draft\n🌿\n")
            val ticket = launchPicker(ui, MediaOrigin.PHOTO_PICKER, HomeLocale.EN)
            assertTrue(model.workspace.state.value.mediaPending)
            choose(ui, model, fixture.other)
            val text = "  Current second conversation\nExact current draft 🌿\n"
            ui.edit("composer", text); val bytes = journalBytes()
            verifyDraft(ui, model, scope, fixture.other, text, HomeLocale.EN, bytes)
            ui.raster("m21-route-before-en-900x1000-font200")
            returned(ui, model, ticket, provider.result("photo", "video"))
            observeRejection(ui, model, scope, fixture.other, text, HomeLocale.EN, bytes, listOf(provider["photo"], provider["video"]),
                "route-change", raster = "m21-route-after-en-900x1000-font200")
        } finally { closeLaunchers(); parent.pause().stop().destroy(); provider.close(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = NativeConversationTestApplication::class, qualifiers = "w900dp-h1000dp-port-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
internal class NativeTabletAccountPickerContextTest : NativePickerContextHarness() {
    @Test fun delayedDocumentReturnAfterActualSyntheticAccountChangeCannotReadIntoNewOwnerAndFreshSelectionWorks() {
        app.resources.updateConfiguration(Configuration(app.resources.configuration).apply { fontScale = 2f }, app.resources.displayMetrics)
        val fixture = app as NativeConversationTestApplication
        app.signedIn("fixture-a", HomeSelection(MobileDestination.CHAT, HomeLocale.EN))
        val parent = Robolectric.buildActivity(SessionActivity::class.java).setup()
        val provider = PickerByteFixture(app)
        try {
            val activity = parent.get(); val ui = Ui(activity, 900, 1000)
            val model = ViewModelProvider(activity)[SessionViewModel::class.java]
            ready(ui, model); choose(ui, model, fixture.first); val a = model.media.state.value.scope!!
            seedDraft(ui, model, HomeLocale.EN, "  A's existing local draft 🌿\n")
            val ticket = launchPicker(ui, MediaOrigin.DOCUMENT_PICKER, HomeLocale.EN)
            assertTrue(model.workspace.state.value.mediaPending)
            // The existing explicit synthetic sign-out / fixture approval in the same Activity.
            model.signOut()
            ui.waitFor("signed-out workspace") { ui.tag("first-intent-editor") != null && model.workspace.state.value.account == null }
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
            returned(ui, model, ticket, provider.result("document"))
            observeRejection(ui, model, b, routeB, text, HomeLocale.EN, bytes, listOf(provider["document"]),
                "account-change", owner = "fixture-b", raster = "m21-account-after-en-900x1000-font200")
            assertTrue(store().rows(a).isEmpty())
            // The old launch slot was consumed. A new deliberate B selection works normally.
            val fresh = launchPicker(ui, MediaOrigin.DOCUMENT_PICKER, HomeLocale.EN)
            returned(ui, model, fresh, provider.result("document"))
            checkRows(b, model.media.state.value.items, listOf(provider["document"]), listOf(MediaOrigin.DOCUMENT_PICKER))
            verifyDraft(ui, model, b, routeB, text, HomeLocale.EN, bytes, "fixture-b")
            assertNoDispatch(ui)
        } finally { closeLaunchers(); parent.pause().stop().destroy(); provider.close(); app.vault.erase(); app.voiceDraftStore.erase() }
    }
}
