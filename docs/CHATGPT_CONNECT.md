# Connect LUCH Browser Companion to your AI

[Русский](CHATGPT_CONNECT.ru.md) · [Install for Chrome](https://chromewebstore.google.com/detail/lbijjcmjnlcbooadjgjignfmhaiealpd)

**Chrome Web Store: 0.8.16**, checked December 4, 2026. LUCH Browser Companion connects a desktop browser profile to your existing compatible AI through LUCH Cloud. The extension is free; no local broker or personal OpenAI API key is required for this connection. Your AI account must support and be authorized for LUCH. You can also open **LUCH Agent · Free beta** from the extension, subject to its own account access.

## Four steps

1. **Install the extension.** Open the [Chrome Web Store](https://chromewebstore.google.com/detail/lbijjcmjnlcbooadjgjignfmhaiealpd) in desktop Chrome, install LUCH Browser Companion and pin its icon if desired. The current Chrome build requests website access, tabs, downloads and debugger permissions at installation. After pairing, your AI can work with ordinary HTTP(S) tabs in this browser profile, including new tabs, until you pause or disconnect. No extra per-tab LUCH approval is required; browser and AI-host permissions still apply.

2. **Connect your AI.** If LUCH is already available in your AI, select it. Otherwise, in an eligible ChatGPT web workspace, open **Plugins → + → Add custom MCP server**, name the connection **LUCH Browser Companion**, use the endpoint below and complete OAuth authorization. Select the connected plugin in your chat. A workspace admin may need to enable or publish the connection.

   `https://api.lenarsalimov.ru/luch/browser/mcp`

3. **Pair your browser.** Ask your connected AI: **“Create a browser pairing code.”** Open the LUCH icon, enter the eight-digit one-time code in the extension and click **Connect browser**. The code is valid for 10 minutes. Look for **Browser paired**. Never share the code or device token in public.

   ![Actual LUCH Browser Companion 0.8.16 English pairing screen, fresh unpaired profile](media/browser-companion-0.8.16-pairing-en.png)

   *Actual published package rendered in an isolated Chromium profile before pairing; no test account or synthetic connected state.*

4. **Try a real public page.** Open [example.com](https://example.com/) in that browser profile and ask your AI: **“Read the example.com tab in my paired browser and tell me its heading.”** Check the result against the page. Supported hosts can subsequently navigate, interact with pages and handle downloads as authorized.

## Stay in control

- To temporarily stop browser automation, open LUCH and select **Pause browser control**. **Resume browser control** restores it. **Disconnect browser** ends the pairing. You can also revoke browser permissions in Chrome or revoke the connected AI's access.
- Browser-internal pages and other profiles are outside this scope. The current extension displays 101 named browser operations; actual tools and actions depend on the host, permissions and service availability. Installing the extension does not guarantee every operation works for every user.
- The extension is for desktop Chrome; do not use the Chrome desktop install link as an iPhone or Android installation instruction. Other browser releases have their own availability.

## Need help?

- **No custom MCP option:** the current OpenAI documentation describes full MCP for eligible Business and Enterprise/Edu web workspaces, and read/fetch access for Pro. The extension does not change plan or workspace permissions. See the [official connection guide](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt).
- **Code rejected:** request a fresh code in your connected AI and enter it before expiration.
- **No result:** check that the browser is paired, online and not paused, that the target is an ordinary website, and that your AI has the appropriate tool enabled. A connection can persist through a temporary outage; don't blindly repeat consequential actions.
- **Prefer the built-in agent?** Select **Open LUCH Agent** in the extension and follow its own sign-in flow if your account has access. That is a distinct entry path, not a way to bypass AI-host restrictions.

[Support](browser-companion-support.md) · [Privacy and browser permissions](browser-companion-privacy.md) · [LUCH website](https://luchone.com/en/connect/)
