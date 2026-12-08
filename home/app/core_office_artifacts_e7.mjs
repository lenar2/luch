import {execFile} from "node:child_process";
import {fileURLToPath} from "node:url";
import {
  bool, checked, digest, en, FRAME, integer, list, nullable, owned, pattern,
  READ_ONLY, sha, shape, str, suppliedHttps, SuppliedInputError,
} from "./core_getcourse_supplied_data.mjs";

const adapter = fileURLToPath(new URL("../business-workspace/office/core_supplied_office.py", import.meta.url));
const text = str(FRAME);
const rows = (items, min = 0) => list(items, FRAME, min);
const date = pattern(10, "^\\d{4}-\\d{2}-\\d{2}$");
const minor = integer(0, 10 ** 15);
const nonnegative = integer(0, Number.MAX_SAFE_INTEGER);
const documentText = {...text, minLength: 0};
const manifestName = "supplied_document_manifest_lookup";
const bundleName = "business_document_bundle_export";
const xlsxReadName = "xlsx_supplied_cell_review";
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

const manifestEntry = shape({
  path_in_bundle: text, source_ref: text, format: text, bytes: nonnegative, sha256: sha,
  recognized_format: text, container_entries: nonnegative,
}, ["path_in_bundle", "source_ref", "format", "bytes", "sha256", "recognized_format"]);
const manifestLookup = shape({
  manifest: shape({
    schema: en("luch.local-document-bundle.v1"),
    workspace_ref: text, title: text, entries: rows(manifestEntry), total_supplied_bytes: nonnegative, note: text,
  }),
  query: text,
  match_mode: en("exact_name", "name_contains"),
  case_sensitive: bool,
  format: nullable(text),
  source_links: rows(shape({source_ref: text, url: pattern(FRAME, "^https://")})),
}, ["manifest", "query", "match_mode", "case_sensitive", "format"]);

const archiveSegment = pattern(81, "^[A-Za-z0-9][A-Za-z0-9_-]{0,80}$");
const bundleInput = shape({
  workspace_ref: text,
  bundle_title: text,
  entries: list(shape({
    folder_parts: list(archiveSegment, 5),
    file_stem: archiveSegment,
    source_ref: text,
    file: shape({
      format: en("docx", "xlsx", "pptx", "pdf", "txt", "png", "jpeg", "webp", "wav"),
      content_base64: text,
    }),
  }), 200, 1),
});

const suppliedFile = format => shape({format: en(format), content_base64: text});
const documentBlock = {anyOf: [
  shape({kind: en("paragraph"), text: documentText}),
  shape({kind: en("heading"), level: integer(1, 3), text: documentText}),
  shape({kind: en("table"), rows: list(list(documentText, 20, 1), 200, 1)}),
]};
const documentSpec = shape({title: documentText, blocks: list(documentBlock, 500, 1)});
const documentArtifact = {
  extension: "docx",
  filename: "document",
  mediaType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
};
const workbookCell = (kind, value, format) => shape({type: en(kind), value, format}, ["type", "value"]);
const workbookNumericFormat = en("general", "integer", "decimal", "percent", "RUB", "USD", "EUR");
const suppliedCell = {anyOf: [
  {type: "null"},
  workbookCell("text", {...documentText, maxLength: 32767}, en("general")),
  workbookCell("boolean", bool, en("general")),
  workbookCell("number", {type: "number", minimum: -(10 ** 15), maximum: 10 ** 15}, workbookNumericFormat),
  workbookCell("date", date, en("date")),
  workbookCell("formula", pattern(256, "^="), en(...workbookNumericFormat.enum, "date")),
]};
const workbookSpec = shape({
  sheets: list(shape({name: str(31), rows: list(list(suppliedCell, 64), 1000)}), 8, 1),
});

const meetingName = "meeting_minutes_docx";
const pdfName = "pdf_document_export";
const transcriptId = pattern(128, "^[A-Za-z0-9._:-]{1,128}$");
const transcriptText = str(96000);
const elapsedMs = nullable(integer(0, 2147483647));
const minuteSegment = shape({
  id: transcriptId,
  text: transcriptText,
  kind: en("decision", "proposal", "action", "note"),
  item_key: transcriptId,
  speaker: nullable(str(128)),
  start_ms: elapsedMs,
  end_ms: elapsedMs,
  assignee: nullable(str(128)),
  due_on: nullable(date),
}, ["id", "text"]);
const minutesInput = shape({
  mode: en("supplied"),
  locale: en("ru", "en"),
  title: str(200),
  meeting_date: nullable(date),
  transcript: {
    anyOf: [
      shape({source_id: transcriptId, text: transcriptText}),
      shape({source_id: transcriptId, segments: list(minuteSegment, 512, 1)}),
    ],
  },
}, ["mode", "locale", "transcript"]);


const slideCoordinates = {x: integer(0, 999), y: integer(0, 999), w: integer(1, 1000), h: integer(1, 1000)};
const slideGeometry = ["kind", "x", "y", "w", "h"];
const hexColor = pattern(6, "^[0-9A-Fa-f]{6}$");
const slideText = {type: "string", minLength: 0, maxLength: 4000};
const textStyle = {text: slideText, size: integer(8, 72), color: hexColor};
const chartValue = {type: "number", minimum: -(10 ** 15), maximum: 10 ** 15};
const chartSeries = shape({name: str(200), values: list(chartValue, 24, 1), color: hexColor}, ["name", "values"]);
const presentationShape = {anyOf: [
  shape({kind: en("text"), ...slideCoordinates, ...textStyle, fill: {type: "null"}}, slideGeometry),
  shape({kind: en("rect"), ...slideCoordinates, ...textStyle, fill: nullable(hexColor)}, slideGeometry),
  shape({kind: en("chart"), ...slideCoordinates, chart_type: en("column", "line"), categories: list(str(200), 24, 1), series: list(chartSeries, 4, 1), number_format: en("general", "percent")}, [...slideGeometry, "chart_type", "categories", "series"]),
]};
const presentationSlide = shape({background: hexColor, shapes: list(presentationShape, 40, 1)}, ["shapes"]);
const presentationSpec = shape({slides: list(presentationSlide, 20, 1)});
const presentationArtifact = {extension: "pptx", filename: "presentation", mediaType: "application/vnd.openxmlformats-officedocument.presentationml.presentation"};

const operations = [
  {
    name: "office_presentation_create",
    requirement: "F224",
    skill: "luch-office-intelligence",
    title: "Create an editable PowerPoint presentation",
    description: "Compile supplied slides with editable text, rectangles and native column or line charts with embedded Excel data. Use explicit slide geometry. Return retained editable source and PPTX bytes for the existing verified file route.",
    inputSchema: presentationSpec,
    artifact: presentationArtifact,
  },
  {
    name: "office_presentation_edit",
    requirement: "F224",
    skill: "luch-office-intelligence",
    title: "Replace a slide in a retained editable presentation",
    description: "Replace one zero-based slide in supplied retained editable source, including native charts; preserve other slides. Return updated source and the actual PPTX bytes through the existing file route.",
    inputSchema: shape({spec: presentationSpec, index: integer(0, 19), slide: presentationSlide}),
    artifact: presentationArtifact,
  },
  {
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
  },
  {
    name: meetingName,
    requirement: "F237",
    skill: "luch-office-intelligence",
    title: "Prepare meeting minutes from a supplied transcript",
    description: "Use the supplied text or exact transcript segments. Preserve quotes, speaker and timestamps. Separate decisions, proposals and action drafts; leave unknown owners and deadlines blank. Return an editable DOCX.",
    inputSchema: minutesInput,
    artifact: {
      extension: "docx",
      filename: "meeting-minutes",
      mediaType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    },
  },
  {
    name: pdfName,
    requirement: "F248",
    skill: "luch-office-intelligence",
    title: "Export an editable document as PDF",
    description: "Render the supplied editable document blocks as a PDF. Return the editable source and exact PDF bytes for the existing verified file route.",
    inputSchema: documentSpec,
    artifact: {extension: "pdf", filename: "document", mediaType: "application/pdf"},
  },
  {
    name: manifestName,
    requirement: "F215",
    skill: "luch-office-intelligence",
    title: "Find a document in a supplied manifest",
    description: "Find literal names in the supplied bundle manifest. Return matching metadata and exact source references, with a supplied HTTPS link when one is established.",
    inputSchema: manifestLookup,
  },
  {
    name: bundleName,
    requirement: "F216",
    skill: "luch-office-intelligence",
    title: "Export supplied documents in an editable ZIP bundle",
    description: "Package explicitly supplied file bytes into archive folders using the existing bundle builder. Return the exact manifest and ZIP for the existing artifact route.",
    inputSchema: bundleInput,
    artifact: {extension: "zip", filename: "document-bundle", mediaType: "application/zip"},
  },
  {
    name: "office_document_create",
    requirement: "F217",
    skill: "luch-office-intelligence",
    title: "Create an editable DOCX from supplied blocks",
    description: "Compile a title and typed paragraph, heading and table blocks. Return editable source and the DOCX through the existing artifact contract.",
    inputSchema: documentSpec,
    artifact: documentArtifact,
  },
  {
    name: "office_document_edit",
    requirement: "F217",
    skill: "luch-office-intelligence",
    title: "Replace a block in an editable document",
    description: "Replace one zero-based block in the supplied editable document source. Return the updated source and a DOCX export.",
    inputSchema: shape({spec: documentSpec, index: integer(0, 499), block: documentBlock}),
    artifact: documentArtifact,
  },
  {
    name: "docx_supplied_text_review",
    requirement: "F217",
    skill: "luch-office-intelligence",
    title: "Read supplied DOCX body text",
    description: "Read supported paragraph and table text from explicitly supplied DOCX bytes. Return the source byte fingerprint and any extraction limits.",
    inputSchema: shape({file: suppliedFile("docx")}),
  },
  {
    name: "workbook_summary",
    requirement: "F218",
    skill: "luch-office-intelligence",
    title: "Summarize a supplied typed workbook",
    description: "Summarize supplied sheets with the existing workbook analyzer. Return numeric statistics by supplied format with source, sheet and cell references.",
    inputSchema: shape({source_ref: text, workbook: workbookSpec}),
  },
  {
    name: xlsxReadName,
    requirement: "F218",
    skill: "luch-office-intelligence",
    title: "Read a sheet from supplied XLSX bytes",
    description: "Read an exact sheet and bounded range from supplied XLSX bytes. Return the file fingerprint, source and cell references, supplied values, number formats and unevaluated formulas.",
    inputSchema: shape({
      source_ref: text, file: suppliedFile("xlsx"), sheet_name: text,
      row_limit: integer(1, 1000), column_limit: integer(1, 64),
    }),
  },
];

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
    // The XLSX reader and PDF renderer use installed system packages.
    const siteFlag = name === xlsxReadName || name === pdfName ? "-s" : "-S";
    const child = execFile("python3", ["-B", "-E", siteFlag, adapter], {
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

function indexSourceLinks(links) {
  const index = new Map();
  for (const [position, {source_ref, url}] of links.entries()) {
    const canonical = suppliedHttps(url, "$.source_links[" + position + "].url");
    const urls = index.get(source_ref) ?? new Map();
    if (!urls.has(canonical)) urls.set(canonical, url);
    index.set(source_ref, urls);
  }
  return index;
}

function sourceLink(match, index) {
  const urls = new Map(index.get(match.source_ref));
  if (match.source_ref.startsWith("https://")) {
    try {
      urls.set(suppliedHttps(match.source_ref, "source_ref"), match.source_ref);
    } catch (error) {
      if (!(error instanceof SuppliedInputError)) throw error;
    }
  }
  if (urls.size > 1) return {source_link: null, source_link_status: "conflicting_supplied_links"};
  if (!urls.size) return {source_link: null, source_link_status: "source_reference_only"};
  return {source_link: urls.values().next().value, source_link_status: "supplied_https_link"};
}

// Traverse typed office structures with the common primitive validator.
// Word's existing format permits empty text and table cells.
function checkOfficeInput(schema, value, path = "$") {
  if (schema.anyOf) {
    for (const member of schema.anyOf) {
      try {
        return checkOfficeInput(member, value, path);
      } catch (error) {
        if (!(error instanceof SuppliedInputError)) throw error;
      }
    }
    throw new SuppliedInputError("invalid_argument", path);
  }
  if (schema.type === "object") {
    if (value === null || typeof value !== "object" || Array.isArray(value)) {
      throw new SuppliedInputError("invalid_argument", path);
    }
    for (const name of Object.keys(value)) {
      if (!owned(schema.properties, name)) throw new SuppliedInputError("unknown_argument", path);
    }
    for (const name of schema.required) {
      if (!owned(value, name)) throw new SuppliedInputError("missing_argument", path + "." + name);
    }
    for (const [name, field] of Object.entries(schema.properties)) {
      if (owned(value, name)) checkOfficeInput(field, value[name], path + "." + name);
    }
    return;
  }
  if (schema.type === "array") {
    if (!Array.isArray(value) || value.length < schema.minItems || value.length > schema.maxItems) {
      throw new SuppliedInputError("invalid_argument", path);
    }
    value.forEach((item, index) => checkOfficeInput(schema.items, item, path + "[" + index + "]"));
    return;
  }
  if (schema.type === "string" && schema.minLength === 0) {
    if (typeof value !== "string" || value.length > schema.maxLength) {
      throw new SuppliedInputError("invalid_argument", path);
    }
    return;
  }
  if (schema.type === "number") {
    if (!Number.isFinite(value) || value < schema.minimum || value > schema.maximum) {
      throw new SuppliedInputError("invalid_argument", path);
    }
    return;
  }
  checked(schema, value, path);
}

export async function executeOfficeArtifact(name, args) {
  const operation = operations.find(op => op.name === name);
  if (!operation) return {ok: false, error: "unknown_office_artifact_operation"};
  let linkIndex;
  try {
    checkOfficeInput(operation.inputSchema, args);
    if (Buffer.byteLength(JSON.stringify(args), "utf8") > FRAME) return {ok: false, error: "input_too_large"};
    if (name === manifestName) linkIndex = indexSourceLinks(args.source_links ?? []);
  } catch (error) {
    if (error instanceof SuppliedInputError) return {ok: false, error: error.code, field: error.field};
    throw error;
  }
  const {source_links, ...officeArguments} = args;
  const prepared = await runOffice(operation.name, officeArguments);
  if (prepared?.ok === false) return prepared;
  if (prepared?.ok !== true || !prepared.result || typeof prepared.result !== "object" || Array.isArray(prepared.result)) {
    return {ok: false, error: "invalid_office_engine_result"};
  }
  const result = name === bundleName ?
    {status: "editable_bundle_prepared", manifest: prepared.result} : {...prepared.result};
  if (linkIndex) {
    if (!Array.isArray(result.matches)) return {ok: false, error: "invalid_office_engine_result"};
    result.matches = result.matches.map(match => ({...match, ...sourceLink(match, linkIndex)}));
    result.status = result.matches.length ? "matched_in_supplied_manifest" : "not_found_in_supplied_manifest";
  }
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
  if (schema.type === "number") return z.number().min(schema.minimum).max(schema.maximum);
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
