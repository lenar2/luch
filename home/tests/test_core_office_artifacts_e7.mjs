import test from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdtemp, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {
  executeOfficeArtifact, OFFICE_ARTIFACT_DESCRIPTORS, OFFICE_ARTIFACT_NAMES,
  OFFICE_ARTIFACT_REQUIREMENTS, OFFICE_ARTIFACT_SKILLS, registerOfficeArtifactPort,
} from "../app/core_office_artifacts_e7.mjs";

const officeDir = fileURLToPath(new URL("../business-workspace/office/", import.meta.url));
const proposalName = "business_opportunity_proposal_draft";
const manifestName = "supplied_document_manifest_lookup";
const bundleName = "business_document_bundle_export";
const documentCreate = "office_document_create";
const documentEdit = "office_document_edit";
const documentRead = "docx_supplied_text_review";
const documentSpec = {
  title: "Сводка работы",
  blocks: [
    {kind: "heading", level: 1, text: "Отчёт"},
    {kind: "paragraph", text: "Исходный текст"},
    {kind: "table", rows: [["Позиция", "Примечание"], ["Отчёт", ""]]},
  ],
};
const proposalInput = {
  workspace_ref: "test-workspace", opportunity_ref: "opp42", brief_revision_ref: "brief7",
  opportunity_title: "Editable proposal", locale: "en", intro: "Consider this supplied scope.",
  currency: "USD", currency_minor_exponent: 2,
  requirements: [
    {requirement_ref: "r1", text: "Editable report", mandatory: true, source_ref: "brief#report"},
    {requirement_ref: "r2", text: "Additional inputs", mandatory: true, source_ref: "brief#optional-inputs"},
  ],
  deliverables: [{deliverable_ref: "d1", title: "Report", scope: "Editable document", quantity: 2, unit_price_minor: 12500}],
  responses: [{requirement_ref: "r1", status: "included", response_text: "Two report views", deliverable_refs: ["d1"]}],
  delivery_terms: "Seven days after receipt of the supplied records.", payment_terms: "Terms for review.",
  valid_through: "2026-12-20",
  negotiation_history: [{
    event_ref: "e1", occurred_at: "2026-12-08T10:00:00+07:00",
    kind: "brief_received", summary: "Private negotiation note", source_ref: "receipt-1",
  }],
};
const manifestInput = {
  manifest: {
    schema: "luch.local-document-bundle.v1",
    workspace_ref: "test-workspace", title: "Supplied files", total_supplied_bytes: 300, note: "Supplied manifest.",
    entries: [
      {path_in_bundle: "Reports/Q4 Summary.docx", source_ref: "file-42", format: "docx", bytes: 182,
        sha256: "a".repeat(64), recognized_format: "docx", container_entries: 6},
      {path_in_bundle: "Notes/summary.txt", source_ref: "https://example.invalid/original.txt", format: "txt", bytes: 118,
        sha256: "b".repeat(64), recognized_format: "txt"},
    ],
  },
  query: "summary", match_mode: "name_contains", case_sensitive: false, format: null,
  source_links: [{source_ref: "file-42", url: "https://example.invalid/source/42"}],
};
const textBytes = Buffer.from("Editable supplied summary.\n", "utf8");
const bundleInput = {
  workspace_ref: "test-workspace", bundle_title: "Supplied bundle",
  entries: [{
    folder_parts: ["Reports"], file_stem: "Summary", source_ref: "https://example.invalid/summary",
    file: {format: "txt", content_base64: textBytes.toString("base64")},
  }],
};

const chain = () => ({min: chain, max: chain, int: chain, regex: chain, optional: chain});
const z = {
  string: chain, number: chain, null: chain, boolean: chain, enum: chain, union: chain, array: chain,
  object: fields => ({
    ...chain(), shape: fields,
    strict() { return {...this, strictObject: true}; },
  }),
};

function decode(exported) {
  const {artifact, delivery} = exported;
  const bytes = Buffer.from(artifact.content, "base64");
  assert.equal(bytes.length, artifact.bytes);
  assert.equal(createHash("sha256").update(bytes).digest("hex"), artifact.sha256);
  assert.equal(delivery.write_performed, false);
  return bytes;
}

async function fileReadback(exported, prefix) {
  const {executeFiles} = await import(pathToFileURL(process.env.LUCH_FILES_PROVIDER_REFERENCE));
  const expected = decode(exported);
  const {artifact, delivery} = exported;
  const dir = await mkdtemp(join(tmpdir(), prefix));
  const path = join(dir, artifact.file_name);
  try {
    const saved = await executeFiles(delivery.tool, {...delivery.arguments, path, content: artifact.content});
    assert.equal(saved.result.sha256, artifact.sha256);
    const read = await executeFiles(delivery.readback_tool, {operation: "read", path, encoding: "base64"});
    assert.equal(read.result.truncated, false);
    assert.equal(read.result.sha256, artifact.sha256);
    assert.deepEqual(Buffer.from(read.result.data, "base64"), expected);
  } finally {
    await rm(dir, {recursive: true, force: true});
  }
}

test("F203 uses the exact existing generator, with editable document and briefing evidence", async () => {
  const reply = await executeOfficeArtifact(proposalName, proposalInput);
  assert.equal(reply.ok, true, JSON.stringify(reply));
  assert.deepEqual(reply.requirement_ids, ["F203"]);
  assert.equal(reply.provider_status, "not_configured");
  assert.equal(reply.result.total_minor, 25000);
  assert.deepEqual(reply.result.uncleared_mandatory_requirements, ["r2"]);
  assert.equal(reply.result.requirement_responses[0].requirement.source_ref, "brief#report");
  assert.equal(reply.result.supplied_negotiation_history[0].source_ref, "receipt-1");
  const bytes = decode(reply.result.export);
  const original = execFileSync("python3", ["-B", "-E", "-S", "-c",
    "import json,sys; from proposal_return_documents import business_opportunity_proposal_draft; " +
    "sys.stdout.buffer.write(business_opportunity_proposal_draft(json.load(sys.stdin))[1].data)"],
    {cwd: officeDir, input: JSON.stringify(proposalInput)});
  assert.deepEqual(bytes, original);
  const xml = execFileSync("python3", ["-B", "-E", "-S", "-c",
    "from io import BytesIO; from zipfile import ZipFile; import sys; " +
    "z=ZipFile(BytesIO(sys.stdin.buffer.read())); assert z.testzip() is None; " +
    "sys.stdout.buffer.write(z.read('word/document.xml'))"], {input: bytes, encoding: "utf8"});
  assert.match(xml, /250\.00 USD/);
  assert.match(xml, /Two report views/);
  assert.doesNotMatch(xml, /Private negotiation note/);
});

test("F203 rejects unsupported inputs and links outside the supplied brief", async () => {
  assert.deepEqual(OFFICE_ARTIFACT_REQUIREMENTS[proposalName], ["F203"]);
  assert.equal(OFFICE_ARTIFACT_SKILLS[proposalName], "luch-lead-intelligence");
  assert.equal((await executeOfficeArtifact(proposalName, {...proposalInput, destination: "/fixture"})).error, "unknown_argument");
  const responses = [{...proposalInput.responses[0], deliverable_refs: ["other-deliverable"]}];
  assert.equal((await executeOfficeArtifact(proposalName, {...proposalInput, responses})).error, "invalid_office_source_data");
  assert.equal((await executeOfficeArtifact("arbitrary", {})).error, "unknown_office_artifact_operation");
});

test("F215 selects the same supplied manifest records and returns only supplied source links", async () => {
  const reply = await executeOfficeArtifact(manifestName, manifestInput);
  assert.equal(reply.ok, true, JSON.stringify(reply));
  assert.deepEqual(reply.requirement_ids, ["F215"]);
  assert.equal(OFFICE_ARTIFACT_SKILLS[manifestName], "luch-office-intelligence");
  assert.equal(reply.result.status, "matched_in_supplied_manifest");
  assert.equal(reply.result.supplied_document_count, 2);
  const {source_links, ...originalInput} = manifestInput;
  const native = JSON.parse(execFileSync("python3", ["-B", "-E", "-S", "-c",
    "import json,sys; from local_business_organizer import supplied_document_manifest_lookup; " +
    "print(json.dumps(supplied_document_manifest_lookup(json.load(sys.stdin))))"],
    {cwd: officeDir, input: JSON.stringify(originalInput), encoding: "utf8"}));
  assert.deepEqual(reply.result.matches.map(({source_link, source_link_status, ...match}) => match), native.matches);
  assert.deepEqual(reply.result.matches.map(match => [match.source_ref, match.source_link]), [
    ["https://example.invalid/original.txt", "https://example.invalid/original.txt"],
    ["file-42", "https://example.invalid/source/42"],
  ]);
  const exact = {...manifestInput, query: "Q4 Summary.docx", match_mode: "exact_name", case_sensitive: true, format: "docx"};
  assert.equal((await executeOfficeArtifact(manifestName, exact)).result.matches.length, 1);
  const none = await executeOfficeArtifact(manifestName, {...exact, format: "pdf"});
  assert.equal(none.result.status, "not_found_in_supplied_manifest");
  assert.deepEqual(none.result.matches, []);
});

test("F215 preserves opaque references and surfaces conflicting or invalid links", async () => {
  const base = {...manifestInput, query: "Q4 Summary.docx", match_mode: "exact_name"};
  const opaque = await executeOfficeArtifact(manifestName, {...base, source_links: []});
  assert.equal(opaque.result.matches[0].source_ref, "file-42");
  assert.equal(opaque.result.matches[0].source_link_status, "source_reference_only");
  const conflicts = await executeOfficeArtifact(manifestName, {
    ...base, source_links: [...base.source_links, {source_ref: "file-42", url: "https://example.invalid/another"}],
  });
  assert.equal(conflicts.result.matches[0].source_link_status, "conflicting_supplied_links");
  assert.equal(conflicts.result.matches[0].source_link, null);
  const unsafe = await executeOfficeArtifact(manifestName, {
    ...base, source_links: [{source_ref: "file-42", url: "https://identity:password@example.invalid/source"}],
  });
  assert.equal(unsafe.error, "invalid_https_url");
  const bad = structuredClone(base);
  bad.manifest.entries[0].path_in_bundle = "../escape.docx";
  assert.equal((await executeOfficeArtifact(manifestName, bad)).error, "invalid_office_source_data");
});

test("F215 rejects noncanonical paths and case-only duplicates while preserving distinct directories", async () => {
  const record = {
    ...manifestInput.manifest.entries[0], path_in_bundle: "docs/report.txt",
    source_ref: "source-one", format: "txt", recognized_format: "txt",
  };
  const lookup = entries => executeOfficeArtifact(manifestName, {
    ...manifestInput,
    manifest: {...manifestInput.manifest, entries},
    query: "report.txt", match_mode: "exact_name", format: "txt", source_links: [],
  });
  for (const alias of ["docs//report.txt", "docs/./report.txt"]) {
    const aliased = {...record, path_in_bundle: alias, source_ref: "source-alias"};
    assert.equal((await lookup([aliased])).error, "invalid_office_source_data", alias);
    assert.equal((await lookup([record, aliased])).error, "invalid_office_source_data", alias);
  }
  const caseDuplicate = {...record, path_in_bundle: "DOCS/REPORT.txt", source_ref: "source-case"};
  assert.equal((await lookup([record, caseDuplicate])).error, "invalid_office_source_data");
  const distinct = await lookup([record, {...record, path_in_bundle: "other/report.txt", source_ref: "source-two"}]);
  assert.equal(distinct.ok, true, JSON.stringify(distinct));
  assert.deepEqual(distinct.result.matches.map(row => [row.path_in_bundle, row.source_ref]), [
    ["docs/report.txt", "source-one"], ["other/report.txt", "source-two"],
  ]);
});

test("F216 preserves editable DOCX and text bytes and hands its exact manifest to F215", async () => {
  const draft = await executeOfficeArtifact(proposalName, proposalInput);
  assert.equal(draft.ok, true);
  const input = {
    ...bundleInput,
    entries: [...bundleInput.entries, {
      folder_parts: ["Proposals"], file_stem: "Draft", source_ref: "proposal-source",
      file: {format: "docx", content_base64: draft.result.export.artifact.content},
    }],
  };
  const result = await executeOfficeArtifact(bundleName, input);
  assert.equal(result.ok, true, JSON.stringify(result));
  assert.deepEqual(result.requirement_ids, ["F216"]);
  const {manifest, export: exported} = result.result;
  assert.equal(exported.artifact.media_type, "application/zip");
  assert.equal(OFFICE_ARTIFACT_SKILLS[bundleName], "luch-office-intelligence");
  const zip = decode(exported);
  const original = execFileSync("python3", ["-B", "-E", "-S", "-c",
    "import json,sys; from document_bundle import business_document_bundle_export; " +
    "sys.stdout.buffer.write(business_document_bundle_export(json.load(sys.stdin))[1].data)"],
    {cwd: officeDir, input: JSON.stringify(input)});
  assert.deepEqual(zip, original);
  const extracted = JSON.parse(execFileSync("python3", ["-B", "-E", "-S", "-c",
    "import base64,json,sys; from io import BytesIO; from zipfile import ZipFile; " +
    "z=ZipFile(BytesIO(sys.stdin.buffer.read())); assert z.testzip() is None; " +
    "print(json.dumps({name:base64.b64encode(z.read(name)).decode() for name in z.namelist()}))"],
    {input: zip, encoding: "utf8"}));
  assert.deepEqual(Object.keys(extracted), ["Proposals/Draft.docx", "Reports/Summary.txt", "manifest.json"]);
  assert.equal(extracted["Proposals/Draft.docx"], draft.result.export.artifact.content);
  assert.deepEqual(Buffer.from(extracted["Reports/Summary.txt"], "base64"), textBytes);
  assert.deepEqual(JSON.parse(Buffer.from(extracted["manifest.json"], "base64")), manifest);
  assert.equal(manifest.entries[0].sha256, draft.result.export.artifact.sha256);
  const lookup = await executeOfficeArtifact(manifestName, {
    manifest, query: "Summary.txt", case_sensitive: true, match_mode: "exact_name", format: "txt",
  });
  assert.equal(lookup.ok, true);
  assert.deepEqual(lookup.result.matches.map(row => row.source_link), ["https://example.invalid/summary"]);
});

test("F216 rejects invalid archive paths and duplicates, and edited input updates the export", async () => {
  const entry = bundleInput.entries[0];
  const invalid = await executeOfficeArtifact(bundleName, {...bundleInput, entries: [{...entry, folder_parts: [".."]}]});
  assert.equal(invalid.error, "invalid_argument");
  const duplicate = await executeOfficeArtifact(bundleName, {
    ...bundleInput, entries: [entry, {...entry, file_stem: "summary"}],
  });
  assert.equal(duplicate.error, "invalid_office_source_data");
  const initial = await executeOfficeArtifact(bundleName, bundleInput);
  assert.equal(initial.ok, true);
  const edited = await executeOfficeArtifact(bundleName, {
    ...bundleInput,
    entries: [{...entry, file: {...entry.file, content_base64: Buffer.from("Edited summary.\n").toString("base64")}}],
  });
  assert.equal(edited.ok, true);
  assert.notEqual(initial.result.export.artifact.sha256, edited.result.export.artifact.sha256);
  assert.equal(edited.result.manifest.entries[0].source_ref, entry.source_ref);
});

test("F217 creates, edits, exports and reads an ordinary DOCX through the existing functions", async () => {
  const created = await executeOfficeArtifact(documentCreate, documentSpec);
  assert.equal(created.ok, true, JSON.stringify(created));
  assert.deepEqual(created.requirement_ids, ["F217"]);
  assert.deepEqual(created.result.editable_source, documentSpec);
  const original = execFileSync("python3", ["-B", "-E", "-S", "-c",
    "import json,sys; from document_docx import create_docx; " +
    "sys.stdout.buffer.write(create_docx(json.load(sys.stdin)).data)"],
    {cwd: officeDir, input: JSON.stringify(documentSpec)});
  assert.deepEqual(decode(created.result.export), original);

  const replacement = {kind: "paragraph", text: "Обновлённый текст"};
  const args = {spec: created.result.editable_source, index: 1, block: replacement};
  const edited = await executeOfficeArtifact(documentEdit, args);
  assert.equal(edited.ok, true, JSON.stringify(edited));
  assert.deepEqual(edited.result.editable_source.blocks, [documentSpec.blocks[0], replacement, documentSpec.blocks[2]]);
  const editedNative = execFileSync("python3", ["-B", "-E", "-S", "-c",
    "import json,sys; from document_docx import edit_docx_block; " +
    "sys.stdout.buffer.write(edit_docx_block(**json.load(sys.stdin))[1].data)"],
    {cwd: officeDir, input: JSON.stringify(args)});
  assert.deepEqual(decode(edited.result.export), editedNative);
  assert.notEqual(created.result.export.artifact.sha256, edited.result.export.artifact.sha256);
  if (process.env.LUCH_FILES_PROVIDER_REFERENCE) await fileReadback(edited.result.export, "luch-e8-f217-");

  const {content, sha256} = edited.result.export.artifact;
  const review = await executeOfficeArtifact(documentRead, {file: {format: "docx", content_base64: content}});
  assert.equal(review.ok, true, JSON.stringify(review));
  assert.equal(review.result.file.sha256, sha256);
  assert.equal(review.result.truncated, false);
  assert.ok(review.result.blocks.some(block => block.text === replacement.text));
  assert.deepEqual(review.result.blocks.find(block => block.kind === "table").rows, documentSpec.blocks[2].rows);
});

test("F217 confines edit and read to the typed source and supplied DOCX bytes", async () => {
  const badBlock = {kind: "paragraph", text: "New text", provider_path: "file"};
  const invalid = await executeOfficeArtifact(documentEdit, {spec: documentSpec, index: 1, block: badBlock});
  assert.equal(invalid.error, "invalid_argument");
  const outOfBounds = await executeOfficeArtifact(documentEdit, {spec: documentSpec, index: 3, block: documentSpec.blocks[1]});
  assert.equal(outOfBounds.error, "invalid_office_source_data");
  const wrongFormat = await executeOfficeArtifact(documentRead, {file: {format: "xlsx", content_base64: "YQ=="}});
  assert.equal(wrongFormat.error, "invalid_argument");
  const external = await executeOfficeArtifact(documentCreate, {...documentSpec, path: "other"});
  assert.equal(external.error, "unknown_argument");
  for (const name of [documentCreate, documentEdit, documentRead]) {
    assert.deepEqual(OFFICE_ARTIFACT_REQUIREMENTS[name], ["F217"]);
    assert.equal(OFFICE_ARTIFACT_SKILLS[name], "luch-office-intelligence");
  }
});

test("both wrapped port fixtures keep the same strict schema and existing admission", async () => {
  for (const _port of [9253, 9254]) {
    const handlers = new Map();
    let allowed = false;
    registerOfficeArtifactPort({
      registerTool(name, metadata, handler) {
        handlers.set(name, {metadata, call: args => allowed ? handler(args) : {denied: true}});
      },
    }, {z, jsonText: value => value, appToolMeta: {fixture: true}});
    assert.deepEqual([...handlers.keys()], OFFICE_ARTIFACT_NAMES);
    const proposal = handlers.get(proposalName);
    assert.equal(proposal.metadata.inputSchema.strictObject, true);
    assert.equal(proposal.metadata.annotations, OFFICE_ARTIFACT_DESCRIPTORS[0].annotations);
    assert.deepEqual(await proposal.call(proposalInput), {denied: true});
    allowed = true;
    assert.equal((await proposal.call(proposalInput)).ok, true);
    assert.equal((await proposal.call({...proposalInput, command: "fixture"})).isError, true);
    const lookup = handlers.get(manifestName);
    assert.equal(lookup.metadata.inputSchema.strictObject, true);
    assert.equal((await lookup.call(manifestInput)).result.matches.length, 2);
    const bundle = handlers.get(bundleName);
    assert.equal(bundle.metadata.inputSchema.strictObject, true);
    assert.equal((await bundle.call(bundleInput)).result.manifest.entries.length, 1);
    for (const name of [documentCreate, documentEdit, documentRead]) {
      assert.equal(handlers.get(name).metadata.inputSchema.strictObject, true);
    }
    assert.equal((await handlers.get(documentCreate).call(documentSpec)).ok, true);
  }
});

test("F203 artifact round-trips through the existing common files provider", {
  skip: !process.env.LUCH_FILES_PROVIDER_REFERENCE,
}, async () => {
  const reply = await executeOfficeArtifact(proposalName, proposalInput);
  assert.equal(reply.ok, true);
  await fileReadback(reply.result.export, "luch-e7-f203-");
});

test("F216 ZIP round-trips through the existing common files provider", {
  skip: !process.env.LUCH_FILES_PROVIDER_REFERENCE,
}, async () => {
  const reply = await executeOfficeArtifact(bundleName, bundleInput);
  assert.equal(reply.ok, true);
  await fileReadback(reply.result.export, "luch-e7-f216-");
});
