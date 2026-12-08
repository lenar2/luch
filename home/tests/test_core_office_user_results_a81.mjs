import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {
  executeOfficeArtifact, OFFICE_ARTIFACT_DESCRIPTORS, OFFICE_ARTIFACT_REQUIREMENTS,
  OFFICE_ARTIFACT_SKILLS, registerOfficeArtifactPort,
} from "../app/core_office_artifacts_e7.mjs";

const minutes = "meeting_minutes_docx";
const transcript = {
  source_id: "meeting-20261208",
  segments: [
    {id: "s1", kind: "decision", text: "Утвердили план запуска", speaker: "Анна", start_ms: 1000, end_ms: 2300},
    {id: "s2", text: "Предложение: добавить вторую дату", start_ms: 2400},
    {id: "s3", kind: "action", text: "Подготовить черновик письма", speaker: "Иван", start_ms: 3000},
  ],
};
const input = {mode: "supplied", locale: "ru", title: "Протокол встречи", transcript};

function exactArtifact(result, format, mediaType) {
  const {artifact, delivery, status} = result.export;
  const bytes = Buffer.from(artifact.content, "base64");
  assert.equal(artifact.media_type, mediaType);
  assert.match(artifact.file_name, new RegExp("-[a-f0-9]{12}\\." + format + "$"));
  assert.equal(artifact.bytes, bytes.length);
  assert.equal(artifact.sha256, createHash("sha256").update(bytes).digest("hex"));
  assert.equal(delivery.tool, "files_write");
  assert.equal(delivery.destination, "caller_selected_authorized_path");
  assert.equal(delivery.readback_tool, "files_read");
  assert.equal(delivery.expected_sha256, artifact.sha256);
  assert.equal(delivery.write_performed, false);
  assert.equal(status, "export_bytes_prepared");
  return bytes;
}

test("F237 preserves original quotes and creates an editable DOCX without effects", async () => {
  const reply = await executeOfficeArtifact(minutes, input);
  assert.equal(reply.ok, true, JSON.stringify(reply));
  assert.deepEqual(reply.requirement_ids, ["F237"]);
  assert.equal(reply.provider_status, "not_configured");
  const {result} = reply;
  assert.equal(result.source_id, transcript.source_id);
  assert.deepEqual(result.decisions[0].evidence[0], {
    source_id: transcript.source_id, segment_id: "s1", quote: "Утвердили план запуска",
    speaker: "Анна", start_ms: 1000, end_ms: 2300,
  });
  assert.equal(result.proposals[0].text, "добавить вторую дату");
  assert.equal(result.action_items[0].assignee, null);
  assert.equal(result.action_items[0].due_on, null);
  assert.equal(result.status, "needs_review");
  const docx = exactArtifact(result, "docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document");
  const xml = execFileSync("python3", ["-B", "-E", "-S", "-c",
    "import sys, zipfile, io; print(zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())).read('word/document.xml').decode())"],
  {input: docx, encoding: "utf8"});
  assert.match(xml, /Утвердили план запуска/);
  assert.match(xml, /1000 ms.*2300 ms/);
});

test("F237 only accepts one supplied transcript and keeps proposals distinct from decisions", async () => {
  const plain = {mode: "supplied", locale: "en", transcript: {source_id: "notes", text: "Proposal: review on Monday"}};
  const reply = await executeOfficeArtifact(minutes, plain);
  assert.equal(reply.ok, true);
  assert.equal(reply.result.decisions.length, 0);
  assert.equal(reply.result.proposals[0].evidence[0].start_ms, null);
  for (const bad of [
    {...input, mode: "provider"},
    {...input, transcript: {...transcript, text: "second source"}},
    {...input, transcript: {source_id: "voice", result_id: "unverified"}},
  ]) {
    const rejected = await executeOfficeArtifact(minutes, bad);
    assert.equal(rejected.ok, false);
    assert.equal(rejected.error, "invalid_argument");
    assert.equal(rejected.result, undefined);
  }
  const duplicated = await executeOfficeArtifact(minutes, {
    ...input, transcript: {...transcript, segments: [transcript.segments[0], transcript.segments[0]]},
  });
  assert.equal(duplicated.error, "invalid_office_source_data");
});

test("F237 exposes one common typed descriptor through the existing port registrar", async () => {
  assert.deepEqual(OFFICE_ARTIFACT_REQUIREMENTS[minutes], ["F237"]);
  assert.equal(OFFICE_ARTIFACT_SKILLS[minutes], "luch-office-intelligence");
  const descriptor = OFFICE_ARTIFACT_DESCRIPTORS.find(d => d.name === minutes);
  assert.equal(descriptor.inputSchema.additionalProperties, false);
  assert.equal(descriptor.annotations.readOnlyHint, true);
  const chain = () => ({min: chain, max: chain, int: chain, regex: chain, optional: chain});
  const z = {
    string: chain, number: chain, null: chain, boolean: chain, enum: chain, union: chain, array: chain,
    object: () => ({...chain(), strict: chain}),
  };
  for (const port of [9253, 9254]) {
    const registered = new Map();
    registerOfficeArtifactPort({registerTool(name, config, handler) {
      registered.set(name, {config, handler});
    }}, {z, jsonText: value => value, appToolMeta: {fixturePort: port}});
    const {config, handler} = registered.get(minutes);
    assert.equal(config._meta.fixturePort, port);
    assert.equal((await handler(input)).result.source_id, transcript.source_id);
  }
});

const pdf = "pdf_document_export";
const editable = {
  title: "Рабочий документ",
  blocks: [
    {kind: "heading", level: 1, text: "Материалы встречи"},
    {kind: "paragraph", text: "Старая версия"},
    {kind: "table", rows: [["Тема", "Срок"], ["План", ""]]},
  ],
};

test("F248 delivers a real PDF from the exact source returned after an ordinary document edit", async () => {
  const change = {kind: "paragraph", text: "Утверждённый текст — agenda"};
  const edited = await executeOfficeArtifact("office_document_edit", {
    spec: editable, index: 1, block: change,
  });
  assert.equal(edited.ok, true, JSON.stringify(edited));
  const supplied = edited.result.editable_source;
  const reply = await executeOfficeArtifact(pdf, supplied);
  assert.equal(reply.ok, true, JSON.stringify(reply));
  assert.deepEqual(reply.requirement_ids, ["F248"]);
  assert.deepEqual(reply.result.editable_source, supplied);
  assert.deepEqual(OFFICE_ARTIFACT_REQUIREMENTS[pdf], ["F248"]);
  assert.equal(OFFICE_ARTIFACT_SKILLS[pdf], "luch-office-intelligence");

  const bytes = exactArtifact(reply.result, "pdf", "application/pdf");
  assert.equal(bytes.subarray(0, 5).toString("ascii"), "%PDF-");
  const rendered = execFileSync("pdftotext", ["-enc", "UTF-8", "-", "-"], {input: bytes, encoding: "utf8"});
  assert.match(rendered, /Рабочий документ/);
  assert.match(rendered, /Материалы встречи/);
  assert.match(rendered, /Утверждённый текст — agenda/);
  assert.doesNotMatch(rendered, /Старая версия/);
});

test("F248 rejects file paths and reports an unavailable PDF renderer truthfully", async () => {
  const rejected = await executeOfficeArtifact(pdf, {...editable, path: "/unrelated/example.docx"});
  assert.equal(rejected.ok, false);
  assert.equal(rejected.error, "unknown_argument");
  assert.equal(rejected.result, undefined);

  // The standard-library-only mode deliberately hides the optional renderer.
  const adapter = new URL("../business-workspace/office/core_supplied_office.py", import.meta.url);
  const stdout = execFileSync("python3", ["-B", "-E", "-S", decodeURIComponent(adapter.pathname)], {
    input: JSON.stringify({operation: pdf, arguments: editable}), encoding: "utf8",
  });
  assert.deepEqual(JSON.parse(stdout), {
    ok: false, error: "office_engine_not_configured", status: "not_configured",
  });
});
