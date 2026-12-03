# LUCH Browser Companion — Privacy Policy

**Publisher:** LUCH (Lenar Salimov)  
**Last updated:** 4 December 2026


## Current Chrome Web Store release: Browser Companion 0.8.16 (4 December 2026)

This section describes the currently published Chrome build, verified from the package served by Chrome Web Store. It takes precedence over the historical version-specific disclosures below. Other browser builds can differ.

The extension connects a browser profile to LUCH Cloud and the user's authorized AI through OAuth and an eight-digit one-time pairing code. The current Chrome manifest declares website access for ordinary HTTP(S) pages, `tabs`, `downloads` and `debugger` as installation permissions (not optional per-tab requests), together with `activeTab`, `scripting`, `storage`, `alarms` and `sidePanel`. Pairing enables browser-wide mode: the connected AI can request supported operations in eligible tabs in that profile, including tabs opened later. There is no repeated LUCH tab/action approval. Chrome permissions and the AI host's authorization rules still apply. Browser-internal pages and other profiles are outside this access. The extension has a 500 eligible-tab capacity limit. Advanced pointer and keyboard capabilities depend on browser permissions; the debugger permission in this Chrome build is part of installation.

The browser connection can process webpage content, titles, addresses, form interactions, screenshots, tab overview, downloads metadata, requested actions and results. Such information may travel through LUCH Cloud to the authorized AI host as needed for the user's task. The extension also offers a separate LUCH Agent entry, with text, voice and file inputs; those features require their own account access, and material deliberately sent to the agent is distinct from browser automation. Installing the extension does not itself authorize a user's account or provide arbitrary access to local files. The current manifest does not declare browser history or cookies permissions. Webpage content itself may contain sensitive information.

The user's controls are **Pause browser control**, **Resume browser control**, and **Disconnect browser**, plus browser permission settings and revocation in the connected AI. If the device is offline, cloud revocation may need to synchronize later; the user can revoke the device through their authorized AI as an additional measure.

The prior cloud data categories, retention description and privacy contact remain below as historical context; this update clarifies the published client permissions and user-facing control model, not an independently verified change to backend retention. LUCH's existing commitment not to sell user data or use page content for ads is unchanged. AI providers have their own data policies.

[Current connection guide (EN)](CHATGPT_CONNECT.md) · [Актуальная инструкция (RU)](CHATGPT_CONNECT.ru.md) · [Support](browser-companion-support.md)

---

## Historical: Browser Companion 0.8.6 candidate (27 November 2026)

**Version-specific disclosure:** The features in this section describe the 0.8.6 candidate uploaded for Chrome Web Store review. At the time, the 0.7.0 release used a narrower access model. This section records that candidate; the current 0.8.16 Chrome disclosure above takes precedence.

After a one-time eight-digit pairing code, the owner can explicitly enable **full browser control** in the extension. Chrome then requests optional access to HTTP(S) sites, open tabs (`tabs`) and downloads (`downloads`). If the owner accepts, the paired AI can read and interact with **all ordinary HTTP(S) tabs in that browser profile**, including tabs opened later. This access resumes across browser restarts and lasts until the owner pauses or disconnects. The extension cannot access protected browser-internal pages or other browser profiles. The current implementation has a 500 eligible-tab capacity limit, with an explicit error above that limit.

The powerful optional `debugger` permission is **not part of the initial full-control request**. It is requested separately when the owner enables precise pointer for the active tab; per-tab pointer approval is revoked when the tab changes origin. Advanced keyboard actions also depend on debugger permission. Password, file, hidden and other sensitive form controls have protective checks, but visible webpage content can itself be sensitive. The connected AI host may impose additional authorization rules.

Browser actions can process webpage text, ordinary form fields, page titles and URLs, screenshots, tab overview metadata, actions and results. With explicit authorization, that information may pass from the computer through HTTPS to the LUCH cloud relay and the AI provider connected by the owner. The downloads permission can reveal recent download metadata and initiate requested HTTP(S) downloads; the extension does not read arbitrary local files or upload downloaded file contents. The system also processes account/device identifiers, token hashes, network IPs and limited audit information for service operation. LUCH does not sell personal data or use page content for ads. See the retention and deletion windows below; separate AI-provider data policies apply.

The available inventory is 100 named browser operations (47 read, 48 interaction, 5 pointer). Functions remain subject to the actual Chrome permission model and the connected AI host. Chrome user permission prompts cannot be bypassed. The owner can Pause, Disconnect, revoke browser permissions in Chrome and revoke connected AI access.

---

## Historical: Browser Companion 0.7.0 cloud-connected update

**This section describes data practices of the cloud-connected 0.7.0 update and replaces any conflicting local-broker statements for 0.7.0. The historical section farther down this page applies only to earlier versions (including the then-published 0.4.0), not to 0.7.0.**

Version 0.7.0 is an MV3 extension that connects approved tabs to the LUCH cloud relay at `https://api.lenarsalimov.ru/luch/browser` and to the user's existing, separately connected AI via OAuth-protected remote MCP. It **does not require a local desktop broker or a personal OpenAI/Anthropic API key**. Installing the extension alone does not provide access to every ChatGPT plan or workspace.

After the user explicitly grants an individual tab permission, LUCH can send that tab's URL, origin, title, permitted page text, page elements or requested screenshots **from the user's computer through the LUCH cloud to the authorized AI host**. This may include sensitive material present on an approved webpage. No other tab's content is available merely because a tab overview is enabled. The optional overview exposes open-tab titles and redacted addresses only after a separate Chrome `tabs` permission and user sharing switch. Other AI providers' privacy and retention terms apply separately.

The updated 0.7.0 candidate requests Chrome `activeTab`, `scripting`, `storage`, `alarms`, and scoped LUCH cloud host access at installation. **Both `tabs` and the powerful `debugger` permission are optional.** Chrome asks for `debugger` only if the user expressly enables advanced precise-pointer control. A previously installed pilot build may have requested debugger during installation; updating to the new candidate does not automatically revoke an already granted permission. The extension does **not** request browsing-history, cookies, downloads, native-messaging, OS files or all-sites host permissions.

The account signs in through Supabase OAuth. A one-time eight-digit code pairs the user's extension to their account with a separate 256-bit random device token; LUCH stores the token's hash, not the raw token. Grants are scoped by user/device/tab/origin and independently separated into read, interaction and precise-pointer permissions. Users may revoke a tab or disconnect their browser at any time.

**Cloud data retention:** A scheduled database cleanup runs every five minutes. Job payloads, which can include requested content or typed field data, are removed approximately 15 minutes after creation. Expired or used pairing-code records are removed after approximately 24 hours, stale overview metadata and idle-device grants after 24 hours, and limited audit metadata after 30 days. Revoked devices are purged after 30 days. Other platform logs, backups and AI-host records can have separate retention schedules. A device's authorization token persists until the user disconnects or it is revoked.

### Data categories, sharing and controls for 0.7.0

The user authenticates via LUCH OAuth. The identity service may process an account identifier and, depending on the identity provider, an email address. The relay sees the device identifier, a **hash** of the separate device token, approved tab origin/title and redacted address, permission scopes, tool/action type, and limited operational result/status metadata. HTTPS requests may contain an IP address, used for fraud prevention and pairing rate limiting. The extension may process activity such as clicks, typing and scrolling **only as explicitly requested within an approved tab**. It does not log every keyboard event, track unrelated browsing in the background or sell browsing data.

The content **you approve and request** may include messages, identifying details or sensitive content (for example health or financial information visible on the approved page). Page content, form values and screenshots can leave your device **through the LUCH relay to your authorized AI host**. Avoid approving sensitive pages unless you understand that transfer. The AI provider is a separate data recipient with its own privacy/retention terms. No general advertising, targeted marketing, credit evaluation or unrelated data sale is performed using page contents.

LUCH does not use Google API-derived user data for advertising, unrelated profiling or onward transfer except as needed to provide the requested browser-to-AI functionality, as required by law, or to secure its services. **Use of information received from Google APIs adheres to the Chrome Web Store User Data Policy, including its Limited Use requirements.**

You may turn off all-tabs metadata sharing, decline debugger authorization, revoke a specific tab, or disconnect the browser. Revocation stops local access immediately. If the device is offline, cloud revocation may need to synchronize after reconnecting; use the authorized AI host to revoke the device as an additional safeguard if needed.

### Availability

At the time of this historical disclosure, LUCH Browser Companion 0.7.0 was a review candidate and the older 0.4.0 release used a local broker. Access to custom remote MCP and interaction tools depends on the AI provider's plan and workspace; installing the extension alone does not enable those features. Independent full cross-account/security acceptance is still pending.

### Privacy contact

For questions, corrections, deletion requests or incident reports, use [LUCH GitHub Issues](https://github.com/lenar2/luch/issues) without posting private content, tokens or credentials.

## Historical local-broker versions (earlier builds only)

**Effective date:** November 10, 2026  
**Publisher:** LUCH (Lenar Salimov)  
**Extension:** LUCH Browser Companion, Chrome extension (Manifest V3)

## What the extension does

LUCH Browser Companion connects an individually approved Chrome browser tab to a **locally installed, separately running** LUCH Companion broker. The extension is not a standalone cloud service. It cannot connect without the local broker and an eight-digit pairing code. Access must be granted per tab by clicking the extension; every grant expires after 15 minutes or sooner if revoked.

## Data it processes

For a tab you explicitly approve, LUCH Browser Companion may process the **tab URL, page title, tab identifier, access grant identifier and expiration timestamp**. While the grant is valid, a user-authorized LUCH tool may request the **visible text of the approved page**, up to 65,536 characters per request. This text may contain personal or sensitive material, including messages, depending on the website you choose. Approved tab metadata and text are communicated only to the locally paired LUCH Companion broker over the loopback interface at `http://127.0.0.1:9248`. The browser extension does not itself send data to an external LUCH server.

When the user uses LUCH through a connected AI host, **the text returned by a user-authorized tool may be transmitted to that AI host** as part of the user's requested task. The AI host's own privacy terms then apply. Do not approve a tab containing content you do not want to share with the connected AI.

## What the extension does NOT access

It does not request Chrome browsing-history, cookies, passwords, downloads, geolocation, clipboard or debugger permissions. It does not inject third-party or remotely supplied executable scripts, and it does not continuously capture or monitor unapproved tabs. It does not sell users' data and does not use it for advertising, financial profiling or unrelated purposes.

## Local storage and retention

The extension uses local Chrome storage to retain a broker pairing token and temporary session storage to retain approved-tab grants. Broker grants exist in local process memory and expire automatically after 15 minutes. The broker does not persist page text to a database; it returns requested page text transiently for a user-authorized task. Local machine diagnostics or AI hosts may have their own logs and retention settings; those are separate from the extension. Disconnecting the browser revokes the broker session and clears extension pairing and grant state. Removing the extension clears Chrome-managed extension storage.

## User controls

You choose every tab to share. You can revoke access at any time from the extension popup, disconnect the browser entirely, close the tab or simply wait for the 15-minute expiry. Cross-origin navigation ends the previous grant. The extension works only after the local LUCH Companion is installed and explicitly paired.

## Security

Communication between extension and broker uses a time-limited one-time pairing code and a session token. The broker is bound to `127.0.0.1` (not an internet-facing interface). Local access should only be given on a device you control.

## Questions and requests

For support or privacy questions, open a ticket at [LUCH GitHub Issues](https://github.com/lenar2/luch/issues) or review the [LUCH Browser Companion support guide](https://github.com/lenar2/luch/blob/main/docs/browser-companion-support.md). Do not include passwords, payment details or other sensitive data in public issue reports.

This policy may be updated as the extension and connection architecture evolve. Any material change to data processing will be reflected here and in the Chrome Web Store disclosure before release.
