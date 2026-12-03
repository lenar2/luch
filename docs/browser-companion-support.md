# LUCH Browser Companion — Help & Support

[English setup: four steps](CHATGPT_CONNECT.md) · [Русская инструкция: четыре шага](CHATGPT_CONNECT.ru.md)

**Current public Chrome release: 0.8.16**, checked December 4, 2026. The cloud-connected extension does not require the old localhost broker. A supported, authorized AI account is still required for the existing-AI connection.

## Getting started

Use the current bilingual instructions above: install the extension, connect a supported AI, pair the browser with an eight-digit one-time code, then try a public page. The guides include actual screenshots of the current published package.

## Browser access and controls

After installing and pairing the current Chrome extension, the paired AI can work with ordinary HTTP(S) tabs in that browser profile, including newly opened tabs. The extension requests website, tabs, downloads and debugger permissions at installation. There is no repeated per-tab LUCH approval. The browser and AI host retain their permission controls; protected internal pages and other profiles are not included.

Use **Pause browser control / Приостановить управление** to stop automation temporarily, **Resume browser control / Возобновить управление браузером** to continue, and **Disconnect browser / Отключить браузер** to remove pairing. Browser settings and the connected AI can also revoke access.

## Troubleshooting

- **Cannot connect:** check the AI-host connection and account eligibility, then request a new one-time code. The code is valid for ten minutes. Enter it in the extension, not in a public chat.
- **Tab unavailable:** use an ordinary HTTP(S) website in the same paired profile; check online and pause status. Browser-internal pages and other profiles are not accessible through this pairing.
- **Offline:** the paired browser can reconnect when the cloud is available. If you disconnected while offline, revoke the device in the connected AI as well when possible.
- **AI tool missing:** select the connected plugin and, if required, ask a workspace admin to refresh the permitted tool list. Installing the extension does not unlock tools unavailable in the AI host.
- **Mobile:** this Chrome Web Store installation is for desktop Chrome. Do not expect it to install on iOS/Android.

## Data & privacy

[Browser Companion Privacy Policy](browser-companion-privacy.md) describes the browser profile access and cloud data flow. The current release's scope differs from historical per-tab releases.

## Support and bug reports

Use [GitHub Issues](https://github.com/lenar2/luch/issues) and include `Browser Companion` in the title. Give browser and extension versions, operating system, pairing/online status and a description of the failure. Do not include codes, tokens, cookies, passwords or private webpage content.

[Chrome Web Store](https://chromewebstore.google.com/detail/lbijjcmjnlcbooadjgjignfmhaiealpd) · [LUCH connection options](https://luchone.com/en/connect/)
