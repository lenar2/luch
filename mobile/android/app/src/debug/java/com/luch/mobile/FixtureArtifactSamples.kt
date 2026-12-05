package com.luch.mobile

import android.content.Context
import kotlinx.serialization.json.*
import java.util.Base64

internal data class FixtureArtifactSample(val index: String, val key: String, val filename: String,
    val format: ArtifactFormat, val preview: PreviewPhase, val data: ByteArray) {
    fun id(account: String) = "${account.last()}${index}48b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
    fun artifact(account: String = "fixture-a") = Artifact(id(account), filename, data)
}

internal fun parseArtifactSamples(source: String): List<FixtureArtifactSample> {
    val root = Json.parseToJsonElement(source).jsonObject
    require(root["schema"]?.jsonPrimitive?.content == "luch.mobile.artifact-preview.v6")
    val rows = root.getValue("artifacts").jsonArray.map { element ->
        val row = element.jsonObject
        fun value(key: String) = row.getValue(key).jsonPrimitive.content
        val data = Base64.getDecoder().decode(value("base64"))
        require(data.size == row.getValue("size").jsonPrimitive.int && sha256(data) == value("sha256") &&
            data.size <= ARTIFACT_MAX && safeArtifactName(value("filename")))
        val index = value("index").also { require(it in listOf("4", "5", "6", "7", "8", "9")) }
        FixtureArtifactSample(index, value("key"), value("filename"), ArtifactFormat.valueOf(value("format")),
            PreviewPhase.valueOf(value("preview")), data)
    }
    require(rows.map { it.index }.distinct().size == rows.size)
    return rows
}
internal fun fixtureArtifactSamples(context: Context) = context.assets.open("artifacts-v6-fixture.json").bufferedReader()
    .use { parseArtifactSamples(it.readText()) }
