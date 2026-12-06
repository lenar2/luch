import java.time.Duration

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "com.luch.mobile"
    compileSdk = 35
    defaultConfig {
        // Isolated fixture: not the registered commercial application identifier.
        applicationId = "com.luch.mobile.fixture"
        minSdk = 26
        targetSdk = 35
        versionCode = 18
        versionName = "M18-fixture"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { compose = true }
    testOptions {
        unitTests.isIncludeAndroidResources = true
        unitTests.all {
            it.testLogging { events("passed", "failed", "skipped") }
            // M16 full acceptance took 9m12s; M17 adds two real native Activity/geometry
            // scenarios. Leave room for normal host variation in the test-only watchdog.
            it.timeout.set(Duration.ofMinutes(12))
            // Separate native Activity suites: Compose/Robolectric can otherwise retain a prior process root/looper.
            it.forkEvery = 1
            it.systemProperty("robolectric.dependency.repo.url", "https://repo.maven.apache.org/maven2")
            // Reuse an explicitly provisioned framework cache after a workstation/session restart.
            System.getenv("LUCH_ROBOLECTRIC_DIR")?.let { dir ->
                it.systemProperty("robolectric.dependency.dir", dir)
                it.systemProperty("robolectric.offline", "true")
            }
            // Optional exact Home source integration, always loopback on the test host.
            System.getenv("LUCH_TEST_HOME_URL")?.let { url -> it.environment("LUCH_TEST_HOME_URL", url) }
            System.getenv("LUCH_M8_VISUAL_DIR")?.let { path -> it.environment("LUCH_M8_VISUAL_DIR", path) }
            System.getenv("LUCH_M9_VISUAL_DIR")?.let { path -> it.environment("LUCH_M9_VISUAL_DIR", path) }
            System.getenv("LUCH_M10_VISUAL_DIR")?.let { path -> it.environment("LUCH_M10_VISUAL_DIR", path) }
            System.getenv("LUCH_M11_VISUAL_DIR")?.let { path -> it.environment("LUCH_M11_VISUAL_DIR", path) }
            System.getenv("LUCH_M12_VISUAL_DIR")?.let { path -> it.environment("LUCH_M12_VISUAL_DIR", path) }
            System.getenv("LUCH_M13_VISUAL_DIR")?.let { path -> it.environment("LUCH_M13_VISUAL_DIR", path) }
            System.getenv("LUCH_M14_VISUAL_DIR")?.let { path -> it.environment("LUCH_M14_VISUAL_DIR", path) }
            System.getenv("LUCH_M15_VISUAL_DIR")?.let { path -> it.environment("LUCH_M15_VISUAL_DIR", path) }
            System.getenv("LUCH_M16_VISUAL_DIR")?.let { path -> it.environment("LUCH_M16_VISUAL_DIR", path) }
            System.getenv("LUCH_M17_VISUAL_DIR")?.let { path -> it.environment("LUCH_M17_VISUAL_DIR", path) }
            System.getenv("LUCH_M18_VISUAL_DIR")?.let { path -> it.environment("LUCH_M18_VISUAL_DIR", path) }
        }
    }
    sourceSets {
        getByName("test").java.srcDir("src/uiTest/java")
        getByName("test").resources.srcDir("../../contracts")
        getByName("androidTest").java.srcDir("src/uiTest/java")
        // Debug-only shared synthetic fixture; same bytes consumed by exact Home loopback tests.
        getByName("debug").assets.srcDir("../../contracts")
    }
}

// The only executable target is a clearly marked fixture, with no production native login endpoint.
androidComponents.beforeVariants { variant ->
    if (variant.buildType != "debug") variant.enable = false
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2025.02.00")
    implementation(composeBom)
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.7.3")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")

    debugImplementation("androidx.compose.ui:ui-test-manifest")
    testImplementation(composeBom)
    testImplementation("junit:junit:4.13.2")
    testImplementation("com.squareup.okhttp3:mockwebserver:4.12.0")
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.9.0")
    testImplementation("androidx.test:core:1.6.1")
    testImplementation("androidx.test.ext:junit:1.2.1")
    testImplementation("androidx.compose.ui:ui-test-junit4")
    testImplementation("org.robolectric:robolectric:4.14.1")
    androidTestImplementation(composeBom)
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test:runner:1.6.2")
}
