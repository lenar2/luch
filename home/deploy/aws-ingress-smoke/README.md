# Anonymous Home and Browser ingress cutover smoke

Run with Playwright Python and a Chromium binary:

    python3 probe.py --chromium /path/to/chromium --require-canonical

For a baseline on a deliberately redirected deployment, omit `--require-canonical`.
When running behind a workspace HTTPS proxy, use the workspace's documented trust
store in a disposable browser profile. Do not ignore certificate errors.

The four cold browser contexts open both canonical public paths in RU and EN.
The probe checks the document redirect chain, visible first UI, language, JS errors,
and script/CSS failures. It does not click or authenticate. It blocks mutations
(including the guest page's automatic browser-start POST) and WebSocket connections.
The elapsed time is one cloud sample to a visible shell (four parallel contexts),
not a claim about physical Safari, network SLA, OAuth, or first video frame.

Before AWS activation, `before.json` shows 4/4 visible shells and a 4/4 canonical
failure (302 to the old host then 200), on 2026-12-05 UTC. The expected strict
exit status is 1. In addition to this smoke, witness three independent outcomes:
first visible page on the affected iPhone, Google return to the same existing
account and history, and first H.264 frame in a separate guest browser session.
A successful probe does not establish backend placement or private pilot consent.
