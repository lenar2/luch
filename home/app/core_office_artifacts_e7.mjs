import {execFile} from "node:child_process";
import {fileURLToPath} from "node:url";
import {
  bool, checked, digest, en, FRAME, integer, list, nullable, owned, pattern,
  READ_ONLY, shape, str, SuppliedInputError,
} from "./core_getcourse_supplied_data.mjs";

const adapter = fileURLToPath(new URL("../business-workspace/office/core_supplied_office.py", import.meta.url));
const text = str(FRAME);
const rows = (items, min = 0) => list(items, FRAME, min);
const date = pattern(10, "^\\d{4}-\\d{2}-\\d{2}$");
const minor = integer(0, 10 ** 15);
const proposal = shape({
  workspace_ref: text,
  opportunity_ref: text,
  brief_revision_ref: text,
  opportunity_title: text,
  locale: en("ru", "en"),
  intro: text,
  currency: pattern(3, "^[A-Z]{3}$"),
  currency_minor_exponent: integer(0, 3),
  requirements: rows(shape({requirement_ref: text, text, mandatory: bool, source_ref: text}), 1),
  deliverables: rows(shape({
    deliverable_ref: text, title: text, scope: text,
    quantity: integer(1, 1000000), unit_price_minor: minor,
  }), 1),
  responses: rows(shape({
    requirement_ref: text,
    status: en("included", "clarification", "not_offered"),
    response_text: text,
    deliverable_refs: rows(text),
  })),
  delivery_terms: text,
  payment_terms: text,
  valid_through: nullable(date),
  negotiation_history: rows(shape({
    event_ref: text, occurred_at: text,
    kind: en("brief_received", "question_received", "reply_recorded", "scope_changed", "decision_recorded"),
    summary: text, source_ref: text,
  })),
});

const operations = [{
  name: "business_opportunity_proposal_draft",
  requirement: "F203",
  skill: "luch-lead-intelligence",
  title: "Prepare an editable opportunity proposal",
  description: "Build a DOCX draft from the supplied brief, exact requirement responses, deliverables, prices and terms. Return source references and an editable file for the existing artifact route.",
  inputSchema: proposal,
  artifact: {
    extension: "docx",
    filename: "opportunity-proposal",
    mediaType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  },
}];

export const OFFICE_ARTIFACT_DESCRIPTORS = operations.map(op => ({
  name: op.name, title: op.title, description: op.description, inputSchema: op.inputSchema, annotations: READ_ONLY,
}));
export const OFFICE_ARTIFACT_NAMES = operations.map(op => op.name);
export const OFFICE_ARTIFACT_REQUIREMENTS = Object.fromEntries(operations.map(op => [op.name, [op.requirement]]));
export const OFFICE_ARTIFACT_SKILLS = Object.fromEntries(operations.map(op => [op.name, op.skill]));

// The executable, script and operation are set by this module. Caller data
// travels as one bounded JSON message on stdin.
function runOffice(name, args) {
  const request = JSON.stringify({operation: name, arguments: args});
  if (Buffer.byteLength(request, "utf8") > FRAME) return Promise.resolve({ok: false, error: "input_too_large"});
  return new Promise(resolve => {
    const child = execFile("python3", ["-B", "-E", "-S", adapter], {
      encoding: "utf8",
      env: {PATH: process.env.PATH ?? "/usr/bin:/bin", LANG: "C.UTF-8"},
      maxBuffer: FRAME,
      timeout: 10000,
    }, (error, stdout) => {
      if (error?.code === "ENOENT") return resolve({ok: false, error: "office_engine_not_configured", status: "not_configured"});
      if (error?.code === "ERR_CHILD_PROCESS_STDIO_MAXBUFFER") return resolve({ok: false, error: "result_too_large"});
      if (error) return resolve({ok: false, error: "office_engine_unavailable"});
      try {
        resolve(JSON.parse(stdout));
      } catch {
        resolve({ok: false, error: "invalid_office_engine_result"});
      }
    });
    child.stdin.on("error", () => {});
    child.stdin.end(request, "utf8");
  });
}

function artifactResult(artifact, spec) {
  if (artifact?.extension !== spec.extension || typeof artifact.content !== "string" ||
      typeof artifact.sha256 !== "string" || !Number.isSafeInteger(artifact.bytes) || artifact.bytes < 1) return null;
  const bytes = Buffer.from(artifact.content, "base64");
  if (bytes.toString("base64") !== artifact.content || bytes.length !== artifact.bytes || digest(bytes) !== artifact.sha256) return null;
  return {
    artifact: {
      file_name: spec.filename + "-" + artifact.sha256.slice(0, 12) + "." + spec.extension,
      media_type: spec.mediaType,
      encoding: "base64",
      bytes: artifact.bytes,
      sha256: artifact.sha256,
      content: artifact.content,
    },
    delivery: {
      tool: "files_write",
      arguments: {operation: "create", encoding: "base64"},
      content_from: "artifact.content",
      destination: "caller_selected_authorized_path",
      readback_tool: "files_read",
      expected_sha256: artifact.sha256,
      write_performed: false,
    },
    status: "export_bytes_prepared",
  };
}

export async function executeOfficeArtifact(name, args) {
  const operation = operations.find(op => op.name === name);
  if (!operation) return {ok: false, error: "unknown_office_artifact_operation"};
  try {
    checked(operation.inputSchema, args);
  } catch (error) {
    if (error instanceof SuppliedInputError) return {ok: false, error: error.code, field: error.field};
    throw error;
  }
  const prepared = await runOffice(operation.name, args);
  if (prepared?.ok === false) return prepared;
  if (prepared?.ok !== true || !prepared.result || typeof prepared.result !== "object" || Array.isArray(prepared.result)) {
    return {ok: false, error: "invalid_office_engine_result"};
  }
  const result = {...prepared.result};
  if (operation.artifact) {
    const delivery = artifactResult(prepared.artifact, operation.artifact);
    if (!delivery) return {ok: false, error: "office_artifact_integrity_failed"};
    result.export = delivery;
  }
  const response = {
    ok: true, operation: name, requirement_ids: [operation.requirement],
    evidence: "provided_data_only", provider_status: "not_configured",
    provider_status_scope: "offline_preparation_without_provider_connection",
    result,
  };
  const wire = {content: [{type: "text", text: JSON.stringify(response)}]};
  if (Buffer.byteLength(JSON.stringify(wire), "utf8") > FRAME) return {ok: false, error: "result_too_large"};
  return response;
}

function zodSchema(z, schema) {
  if (schema.anyOf) return z.union(schema.anyOf.map(member => zodSchema(z, member)));
  if (schema.enum) return z.enum(schema.enum);
  if (schema.type === "null") return z.null();
  if (schema.type === "boolean") return z.boolean();
  if (schema.type === "object") {
    const shape = Object.fromEntries(Object.entries(schema.properties).map(([name, member]) => {
      const field = zodSchema(z, member);
      return [name, schema.required.includes(name) ? field : field.optional()];
    }));
    return z.object(shape).strict();
  }
  if (schema.type === "array") return z.array(zodSchema(z, schema.items)).min(schema.minItems).max(schema.maxItems);
  if (schema.type === "string") {
    const field = z.string().min(schema.minLength).max(schema.maxLength);
    return owned(schema, "pattern") ? field.regex(new RegExp(schema.pattern, "u")) : field;
  }
  return z.number().int().min(schema.minimum).max(schema.maximum);
}

export function registerOfficeArtifactPort(server, {z, jsonText, appToolMeta}) {
  for (const descriptor of OFFICE_ARTIFACT_DESCRIPTORS) {
    server.registerTool(descriptor.name, {
      title: descriptor.title,
      description: descriptor.description,
      inputSchema: zodSchema(z, descriptor.inputSchema),
      annotations: descriptor.annotations,
      _meta: appToolMeta,
    }, async args => {
      const response = await executeOfficeArtifact(descriptor.name, args);
      return response.ok ? jsonText(response) : {isError: true, content: [{type: "text", text: JSON.stringify(response)}]};
    });
  }
}
