package com.luch.mobile

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class FixtureTaskPersistenceTest {
    @Test fun fixedSyntheticTaskStateSurvivesFixtureReplacementAndDoesNotCrossAccounts() {
        val app = ApplicationProvider.getApplicationContext<Context>()
        val prefs = app.getSharedPreferences("m4-persistence-test", Context.MODE_PRIVATE)
        prefs.edit().clear().commit()
        try {
            val first = FixtureNativeTasks(prefs)
            assertEquals("PENDING", first.rows("fixture-a").first().state)
            assertEquals(200, first.cancel("fixture-a", TASK_A).first)
            val fresh = FixtureNativeTasks(prefs)
            assertEquals("CANCELLED_BY_USER", fresh.rows("fixture-a").first().error)
            assertEquals("PENDING", fresh.rows("fixture-b").first().state)
            assertEquals(404, fresh.cancel("fixture-b", TASK_A).first)
            assertEquals(mapOf(TASK_A to "CANCELLED"), prefs.all)
        } finally { prefs.edit().clear().commit() }
    }
}
