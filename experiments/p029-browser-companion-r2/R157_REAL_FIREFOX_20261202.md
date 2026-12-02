# Firefox real-runtime verification (2026-12-02)
Source: c591751599dd6e3501794d4728f8c7a19c9fe30f. Exact reproducible 0.8.12 candidate SHA256 492cf29a310fdb239874d87325e647a49784dadb3b7147fe6a19374e015efd5a.
Server-hosted Mozilla Firefox 161.0 (official archive SHA512 verified against Mozilla release index), geckodriver 0.37.1; isolated temporary headless browser profile.
- Exact ZIP temporarily installed, extension ID browser-companion@luch.lenarsalimov.ru.
- Actual extension page rendered and worker returned 93 named operations. Native SidebarController opened the LUCH sidebar and reported isOpen=true.
- Separate fixture package differs only in the relay endpoint (local HTTP fixture, synthetic token/code, no production account). Actual Firefox paired, DOM read succeeded, click changed a visible marker and readback matched, disable-full invalidated the old grant. No actual customer pairing or Mozilla publication is claimed.
Reproduce with Mozilla Firefox binary and geckodriver in a private test directory:
python3 tests/firefox-real-smoke.py <dir-with-firefox-and-geckodriver> <exact-zip>
python3 tests/firefox-real-fixture.py <dir-with-firefox-and-geckodriver> <exact-zip>
