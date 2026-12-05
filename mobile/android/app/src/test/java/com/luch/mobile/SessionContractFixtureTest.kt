package com.luch.mobile

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test
import java.net.URI

/** Execute the shared cross-platform fixture, not an actual registered redirect. */
class SessionContractFixtureTest {
    @Test fun exactSharedReturnPolicyPkceAndNavigationVectors() {
        val source = javaClass.classLoader!!.getResourceAsStream("session-v3-fixture.json")!!.bufferedReader().use { it.readText() }
        val root = Json.parseToJsonElement(source).jsonObject
        fun JsonObject.string(key: String) = getValue(key).jsonPrimitive.content
        assertEquals(LUCH_ISSUER, root.string("issuer")); assertEquals(FIXTURE_RETURN.toString(), root.string("fixtureReturn"))
        val pkceFields = root.getValue("pkce").jsonObject
        assertEquals(pkceFields.string("challenge"), pkce(AuthSecret(pkceFields.string("verifier"))))
        val policy = ReturnPolicy(URI(root.string("fixtureReturn")))
        val state = root.string("state")
        for (case in root.getValue("returnCases").jsonArray.map { it.jsonObject }) {
            val returned = policy.parse(case.string("url").replace("\$STATE", state))
            when (case.string("outcome")) {
                "code" -> { assertEquals(state, returned?.state); assertEquals("fixture-code", returned?.code?.value) }
                "cancel" -> { assertEquals(state, returned?.state); assertNull(returned?.code) }
                "reject" -> assertNull(returned)
                else -> fail("Unknown fixture case")
            }
        }
        val sections = root.getValue("sections").jsonObject
        for (page in MobileDestination.entries) for (locale in HomeLocale.entries) {
            val uri = existingHomeLogin(HomeSelection(page, locale))
            assertEquals(sections.string(page.name), uri.fragment)
            assertEquals("lang=${locale.wire}", uri.query)
        }
    }
}
