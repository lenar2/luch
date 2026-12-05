package com.luch.mobile

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class NotificationContractFixtureTest {
    @get:Rule val folder = TemporaryFolder()
    @Test fun executableSharedTransitionVectorsUseTheNativeDurableNotificationBook() {
        val source = javaClass.getResourceAsStream("/notifications-v5-fixture.json")!!.bufferedReader().use { it.readText() }
        val root = Json.parseToJsonElement(source).jsonObject
        assertEquals("luch.mobile.notifications.v5", root.getValue("schema").jsonPrimitive.content)
        val observations = root.getValue("observations").jsonObject.mapValues { (_, element) ->
            val o = element.jsonObject
            fun value(name: String) = o[name]?.jsonPrimitive?.content
            TaskObservation(ResultKind.valueOf(value("kind")!!), value("id")!!, ObservedPhase.valueOf(value("phase")!!),
                value("carrier"), value("receipt"), o["file"]?.jsonPrimitive?.boolean == true)
        }
        val bindings = mapOf("a1" to noticeA, "b1" to noticeB,
            "a2" to NoticeBinding.verified(noticeProof(session = "second-session-a"))!!)
        for (case in root.getValue("cases").jsonArray) {
            val c = case.jsonObject; val name = c.getValue("name").jsonPrimitive.content
            val file = File(folder.newFolder(), "observations.json"); val p = RecordedNotificationPlatform()
            fun coordinator() = TaskNoticeCoordinator(NoticeBook(FileNoticeJournal(file)), p)
            var client = coordinator()
            for (step in c.getValue("steps").jsonArray) {
                val s = step.jsonObject
                if (s["restart"]?.jsonPrimitive?.boolean == true) client = coordinator()
                val binding = s.getValue("session").takeUnless { it == JsonNull }?.jsonPrimitive?.content?.let(bindings::getValue)
                p.allowed = s.getValue("permission").jsonPrimitive.boolean
                assertTrue(name, client.activate(binding, HomeLocale.RU).journalReady)
                val values = s.getValue("events").jsonArray.map { observations.getValue(it.jsonPrimitive.content) }
                if (binding != null) assertTrue(name, client.observe(binding, values, HomeLocale.RU).journalReady)
                val saved = FileNoticeJournal(file).read()
                assertEquals(name, s.getValue("posts").jsonPrimitive.int, p.attempts.size)
                assertEquals(name, s.getValue("tokens").jsonPrimitive.int, saved.tokens.size)
                s["tap"]?.jsonPrimitive?.content?.let { expected ->
                    assertEquals(name, observations.getValue(expected), client.resolve(binding!!, saved.tokens.single()))
                }
            }
        }
    }
}
