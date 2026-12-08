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
  }
});

test("F203 artifact round-trips through the existing common files provider", {
  skip: !process.env.LUCH_FILES_PROVIDER_REFERENCE,
}, async () => {
  const {executeFiles} = await import(pathToFileURL(process.env.LUCH_FILES_PROVIDER_REFERENCE));
  const reply = await executeOfficeArtifact(proposalName, proposalInput);
  assert.equal(reply.ok, true);
  const exported = reply.result.export;
  const expected = decode(exported);
  const {artifact, delivery} = exported;
  const dir = await mkdtemp(join(tmpdir(), "luch-e7-f203-"));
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
});
