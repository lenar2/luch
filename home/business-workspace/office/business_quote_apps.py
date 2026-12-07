"""Generate ordinary, editable quote-calculator website and iOS application sources.

Both artifacts are fixed business application templates driven by typed line
items. They calculate quantities and totals locally. No arbitrary source/code
input, command execution, networking, credentials, CI, signing or deployment.
"""
from __future__ import annotations

import base64
from html import escape
from io import BytesIO
import json
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from business_sale_review import _currency, _minor, _state
from document_media import _artifact, _safe_text
from office_evidence import _object, _array


def _quantity(value):
    if type(value) is not int or not 0 <= value <= 2**53 - 1:
        raise ValueError("Quantity must be a nonnegative representable integer")
    return value


def _spec(request):
    data = _object(request, ("locale", "title", "currency", "minor_unit_digits", "items"))
    locale = _state(data["locale"], {"en", "ru"})
    digits = data["minor_unit_digits"]
    if type(digits) is not int or not 0 <= digits <= 6:
        raise ValueError("Supply the currencies' decimal minor-unit digits")
    items, seen = [], set()
    for raw in _array(data["items"]):
        row = _object(raw, ("item_ref", "label", "unit_price_minor", "quantity", "maximum_quantity"))
        ref = _safe_text(row["item_ref"])
        quantity, maximum = _quantity(row["quantity"]), _quantity(row["maximum_quantity"])
        if ref in seen or quantity > maximum:
            raise ValueError("Item references must be unique and initial quantities within their supplied bounds")
        seen.add(ref)
        items.append({"item_ref": ref, "label": _safe_text(row["label"]), "unit_price_minor": _minor(row["unit_price_minor"]),
                      "quantity": quantity, "maximum_quantity": maximum})
    if not items or sum(row["unit_price_minor"] * row["maximum_quantity"] for row in items) > 2**63 - 1:
        raise ValueError("Supply items whose possible totals fit signed 64-bit minor units")
    return {"locale": locale, "title": _safe_text(data["title"]), "currency": _currency(data["currency"]),
            "minor_unit_digits": digits, "items": items}


_TEXT = {
    "en": {"item": "Item", "unit_price": "Unit price", "quantity": "Quantity", "subtotal": "Subtotal",
           "total": "Estimate total", "reset": "Reset quantities", "print": "Print estimate", "invalid": "Enter quantities within the supplied ranges.",
           "intro": "Adjust quantities to calculate an estimate. Values are calculated on this device only."},
    "ru": {"item": "Позиция", "unit_price": "Цена за единицу", "quantity": "Количество", "subtotal": "Стоимость",
           "total": "Итого по смете", "reset": "Сбросить количество", "print": "Распечатать смету", "invalid": "Введите количество в указанных пределах.",
           "intro": "Изменяйте количество для расчёта сметы. Расчёт выполняется только на этом устройстве."},
}


def _money(minor, spec):
    digits = spec["minor_unit_digits"]
    scale = 10 ** digits
    major, rest = divmod(minor, scale)
    return str(major) + ("." + str(rest).zfill(digits) if digits else "") + " " + spec["currency"]


_WEB_SCRIPT = r"""
const root = document.querySelector('#quote');
const digits = Number(root.dataset.digits);
const currency = root.dataset.currency;
const scale = 10n ** BigInt(digits);
function amount(minor) {
  return String(minor / scale) + (digits ? '.' + String(minor % scale).padStart(digits, '0') : '') + ' ' + currency;
}
function render() {
  let valid = true, total = 0n;
  for (const row of root.querySelectorAll('.quote-line')) {
    const input = row.querySelector('input');
    const raw = input.value;
    const maximum = BigInt(row.dataset.maximum);
    let quantity = null;
    if (/^[0-9]+$/.test(raw) && raw.length <= input.maxLength) {
      const parsed = BigInt(raw);
      if (parsed <= maximum) quantity = parsed;
    }
    input.setAttribute('aria-invalid', quantity === null ? 'true' : 'false');
    if (quantity === null) {
      valid = false;
      row.querySelector('.subtotal').textContent = '—';
    } else {
      const subtotal = quantity * BigInt(row.dataset.unitPrice);
      total += subtotal;
      row.querySelector('.subtotal').textContent = amount(subtotal);
    }
  }
  root.querySelector('#total').textContent = valid ? amount(total) : '—';
  root.querySelector('#invalid').hidden = valid;
}
root.addEventListener('input', render);
root.querySelector('#reset').addEventListener('click', () => {
  for (const input of root.querySelectorAll('.quote-line input')) input.value = input.defaultValue;
  render();
});
root.querySelector('#print').addEventListener('click', () => window.print());
render();
"""


def business_quote_calculator_web_export(request):
    """F245 — create an interactive standalone ordinary business web application."""
    spec = _spec(request)
    words = _TEXT[spec["locale"]]
    lines = []
    for index, row in enumerate(spec["items"], 1):
        price, quantity, maximum = row["unit_price_minor"], row["quantity"], row["maximum_quantity"]
        lines.append(f'''<tr class="quote-line" data-unit-price="{price}" data-maximum="{maximum}">
          <th scope="row" id="item-{index}">{escape(row['label'])}</th>
          <td>{escape(_money(price, spec))}</td>
          <td><input aria-labelledby="quantity-heading item-{index}" type="text" inputmode="numeric"
            pattern="[0-9]+" maxlength="{len(str(maximum))}" value="{quantity}"></td>
          <td class="subtotal">{escape(_money(price * quantity, spec))}</td></tr>''')
    initial = sum(row["unit_price_minor"] * row["quantity"] for row in spec["items"])
    title = escape(spec["title"])
    html = f'''<!doctype html>
<html lang="{spec['locale']}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{title}</title><style>
*{{box-sizing:border-box}} body{{margin:0;background:#f6f7f8;color:#182b32;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:900px;margin:auto;padding:clamp(20px,5vw,56px)}} h1{{font-size:clamp(1.7rem,5vw,2.4rem);line-height:1.15}}
.card{{padding:clamp(14px,3vw,26px);background:white;border:1px solid #dae1e2;border-radius:20px}} .scroll{{overflow:auto}}
table{{border-collapse:collapse;width:100%;text-align:left}} th,td{{padding:14px 10px;border-bottom:1px solid #e6eaeb}} thead{{color:#465a60}}
input{{width:8ch;padding:8px;color:inherit;background:white;border:1px solid #b6c3c6;border-radius:8px;font:inherit}}
input[aria-invalid=true]{{border-color:#a92d34}} .total{{padding-top:22px;font-size:1.3rem;font-weight:650;display:flex;justify-content:space-between;gap:12px}}
.actions{{display:flex;flex-wrap:wrap;gap:12px;margin-top:22px}} button{{border:1px solid #547174;border-radius:12px;background:white;color:#1b4549;padding:12px 18px;font:inherit;cursor:pointer}}
#print{{background:#224f52;color:white}} #invalid{{color:#a92d34}} @media print{{body{{background:white}} .actions{{display:none}} main{{padding:0}} .card{{border:0}}}}
</style></head><body><main id="quote" data-currency="{spec['currency']}" data-digits="{spec['minor_unit_digits']}">
<h1>{title}</h1><p>{words['intro']}</p><section class="card"><div class="scroll"><table><thead><tr>
<th scope="col">{words['item']}</th><th scope="col">{words['unit_price']}</th>
<th scope="col" id="quantity-heading">{words['quantity']}</th><th scope="col">{words['subtotal']}</th></tr></thead>
<tbody>{''.join(lines)}</tbody></table></div>
<div class="total"><span>{words['total']}</span><output id="total" aria-live="polite">{escape(_money(initial, spec))}</output></div>
<p id="invalid" role="alert" hidden>{words['invalid']}</p>
<div class="actions"><button type="button" id="reset">{words['reset']}</button><button type="button" id="print">{words['print']}</button></div>
</section></main><script>{_WEB_SCRIPT}</script></body></html>'''
    result = {"spec": spec, "initial_total_minor": initial, "artifact_kind": "standalone_interactive_html_application",
              "runtime_status": "source_generated_not_opened_built_or_deployed", "network_required": False}
    return _artifact(result, html.encode("utf-8"), "html")


_SWIFT = '''import Foundation
import SwiftUI

private struct QuoteLine: Codable, Identifiable {
    let item_ref: String
    let label: String
    let unit_price_minor: Int64
    var quantity: Int64
    let maximum_quantity: Int64
    var id: String { item_ref }
}

private struct QuoteSpec: Codable {
    let locale: String
    let title: String
    let currency: String
    let minor_unit_digits: Int
    var items: [QuoteLine]
}

private struct QuoteView: View {
    @State private var quote: QuoteSpec
    private let original: QuoteSpec

    init(spec: QuoteSpec) {
        _quote = State(initialValue: spec)
        original = spec
    }

    private func tr(_ english: String, _ russian: String) -> String {
        quote.locale == "ru" ? russian : english
    }

    private func money(_ amount: Int64) -> String {
        let digits = quote.minor_unit_digits
        let scale = (0..<digits).reduce(Int64(1)) { result, _ in result * 10 }
        let rest = String(amount % scale)
        let fractional = digits == 0 ? "" : "." + String(repeating: "0", count: max(0, digits - rest.count)) + rest
        return String(amount / scale) + fractional + " " + quote.currency
    }

    private var total: Int64 {
        quote.items.reduce(Int64(0)) { $0 + $1.quantity * $1.unit_price_minor }
    }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Text(tr("Adjust quantities to calculate your estimate.", "Измените количество для расчёта сметы."))
                        .foregroundStyle(.secondary)
                }
                Section(tr("Items", "Позиции")) {
                    ForEach($quote.items) { $line in
                        VStack(alignment: .leading, spacing: 8) {
                            Text(verbatim: line.label).font(.headline)
                            Text(tr("Unit price", "Цена за единицу") + ": " + money(line.unit_price_minor))
                                .font(.subheadline).foregroundStyle(.secondary)
                            Stepper(value: $line.quantity, in: Int64(0)...line.maximum_quantity) {
                                Text(tr("Quantity", "Количество") + ": " + String(line.quantity))
                            }
                            Text(money(line.quantity * line.unit_price_minor)).monospacedDigit()
                        }.padding(.vertical, 4)
                    }
                }
                Section {
                    HStack {
                        Text(tr("Estimate total", "Итого по смете"))
                        Spacer()
                        Text(money(total)).bold().monospacedDigit()
                    }
                    Button(tr("Reset quantities", "Сбросить количество")) { quote = original }
                }
            }
            .navigationTitle(Text(verbatim: quote.title))
        }
    }
}

@main
struct LUCHQuoteApp: App {
    private let spec: QuoteSpec? = Data(base64Encoded: "__SPEC_BASE64__").flatMap {
        try? JSONDecoder().decode(QuoteSpec.self, from: $0)
    }
    var body: some Scene {
        WindowGroup {
            if let spec = spec {
                QuoteView(spec: spec)
            } else {
                Text("Quote data could not be loaded.")
            }
        }
    }
}
'''


_XCODE_PROJECT = '''// !$*UTF8*$!
{
 archiveVersion = 1;
 classes = {};
 objectVersion = 56;
 objects = {
  100000000000000000000001 = {isa = PBXBuildFile; fileRef = 100000000000000000000002; };
  100000000000000000000002 = {isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = LUCHQuoteApp.swift; sourceTree = "<group>"; };
  100000000000000000000003 = {isa = PBXFileReference; explicitFileType = wrapper.application; includeInIndex = 0; path = LUCHQuote.app; sourceTree = BUILT_PRODUCTS_DIR; };
  100000000000000000000004 = {isa = PBXGroup; children = (100000000000000000000002, 100000000000000000000005,); sourceTree = "<group>"; };
  100000000000000000000005 = {isa = PBXGroup; children = (100000000000000000000003,); name = Products; sourceTree = "<group>"; };
  100000000000000000000006 = {isa = PBXSourcesBuildPhase; buildActionMask = 2147483647; files = (100000000000000000000001,); runOnlyForDeploymentPostprocessing = 0; };
  100000000000000000000007 = {isa = PBXFrameworksBuildPhase; buildActionMask = 2147483647; files = (); runOnlyForDeploymentPostprocessing = 0; };
  100000000000000000000008 = {isa = PBXResourcesBuildPhase; buildActionMask = 2147483647; files = (); runOnlyForDeploymentPostprocessing = 0; };
  100000000000000000000009 = {
   isa = PBXNativeTarget; buildConfigurationList = 100000000000000000000011;
   buildPhases = (100000000000000000000006, 100000000000000000000007, 100000000000000000000008,);
   buildRules = (); dependencies = (); name = LUCHQuote; productName = LUCHQuote;
   productReference = 100000000000000000000003; productType = "com.apple.product-type.application";
  };
  100000000000000000000010 = {
   isa = PBXProject; attributes = {LastSwiftUpdateCheck = 1600; LastUpgradeCheck = 1600;};
   buildConfigurationList = 100000000000000000000012; compatibilityVersion = "Xcode 14.0";
   developmentRegion = en; hasScannedForEncodings = 0; knownRegions = (en, Base,);
   mainGroup = 100000000000000000000004; productRefGroup = 100000000000000000000005;
   projectDirPath = ""; projectRoot = ""; targets = (100000000000000000000009,);
  };
  100000000000000000000011 = {isa = XCConfigurationList; buildConfigurations = (100000000000000000000013, 100000000000000000000014,); defaultConfigurationIsVisible = 0; defaultConfigurationName = Release; };
  100000000000000000000012 = {isa = XCConfigurationList; buildConfigurations = (100000000000000000000015, 100000000000000000000016,); defaultConfigurationIsVisible = 0; defaultConfigurationName = Release; };
  100000000000000000000013 = {isa = XCBuildConfiguration; name = Debug; buildSettings = {
   CODE_SIGN_STYLE = Automatic; GENERATE_INFOPLIST_FILE = YES; INFOPLIST_KEY_CFBundleDisplayName = "LUCH Quote";
   INFOPLIST_KEY_UILaunchScreen_Generation = YES; IPHONEOS_DEPLOYMENT_TARGET = 16.0; PRODUCT_NAME = "$(TARGET_NAME)";
   PRODUCT_BUNDLE_IDENTIFIER = local.luch.quote; TARGETED_DEVICE_FAMILY = "1,2"; SWIFT_VERSION = 5.0;
   SWIFT_OPTIMIZATION_LEVEL = "-Onone"; SWIFT_ACTIVE_COMPILATION_CONDITIONS = DEBUG; MARKETING_VERSION = 1.0; CURRENT_PROJECT_VERSION = 1;
  }; };
  100000000000000000000014 = {isa = XCBuildConfiguration; name = Release; buildSettings = {
   CODE_SIGN_STYLE = Automatic; GENERATE_INFOPLIST_FILE = YES; INFOPLIST_KEY_CFBundleDisplayName = "LUCH Quote";
   INFOPLIST_KEY_UILaunchScreen_Generation = YES; IPHONEOS_DEPLOYMENT_TARGET = 16.0; PRODUCT_NAME = "$(TARGET_NAME)";
   PRODUCT_BUNDLE_IDENTIFIER = local.luch.quote; TARGETED_DEVICE_FAMILY = "1,2"; SWIFT_VERSION = 5.0;
   SWIFT_COMPILATION_MODE = wholemodule; MARKETING_VERSION = 1.0; CURRENT_PROJECT_VERSION = 1;
  }; };
  100000000000000000000015 = {isa = XCBuildConfiguration; name = Debug; buildSettings = {SDKROOT = iphoneos; IPHONEOS_DEPLOYMENT_TARGET = 16.0; CLANG_ENABLE_MODULES = YES; SWIFT_VERSION = 5.0;}; };
  100000000000000000000016 = {isa = XCBuildConfiguration; name = Release; buildSettings = {SDKROOT = iphoneos; IPHONEOS_DEPLOYMENT_TARGET = 16.0; CLANG_ENABLE_MODULES = YES; SWIFT_VERSION = 5.0;}; };
 };
 rootObject = 100000000000000000000010;
}
'''


def business_quote_calculator_ios_source_export(request):
    """F246 — create editable native SwiftUI application and Xcode project source."""
    spec = _spec(request)
    serialized = (json.dumps(spec, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    source = _SWIFT.replace("__SPEC_BASE64__", base64.b64encode(serialized).decode("ascii"))
    readme = '''# LUCH Quote — fixed native business estimate application

The archive contains editable SwiftUI source, the Xcode project and the supplied quote data.
Open `LUCHQuote.xcodeproj` in Xcode and choose the LUCHQuote target and an iOS simulator.
The target's intended minimum is iOS 16. It has no package dependency, network service or account credential.
The project has no team ID or distribution configuration; change the local bundle identifier and configure normal signing yourself before any device or distribution build.
The quote specification is embedded in the Swift source as encoded JSON; regenerate the artifact from revised input to change its initial line items, or edit the source in Xcode.
Source generation only. No simulator, compiler, signing, distribution build or publication was run or verified.
'''
    files = {"LUCHQuoteApp.swift": source.encode("utf-8"), "LUCHQuote.xcodeproj/project.pbxproj": _XCODE_PROJECT.encode("utf-8"),
             "quote-spec.json": serialized, "README.md": readme.encode("utf-8")}
    archive = BytesIO()
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
        for path, content in sorted(files.items()):
            info = ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            bundle.writestr(info, content)
    result = {"spec": spec, "artifact_kind": "native_ios_source_project", "project_files": sorted(files),
              "initial_total_minor": sum(row["unit_price_minor"] * row["quantity"] for row in spec["items"]),
              "runtime_status": "source_generated_not_compiled_installed_or_published"}
    return _artifact(result, archive.getvalue(), "zip")
