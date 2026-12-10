# Telegram merchant-native checkout: first production slice
2026-12-11. Arnouts merchant catalog and official UCP profile verified on AWS. This release adds merchant-native Buy buttons for verified available variants and an explicit Buy/Купить command with an exact supported product variant URL. The merchant opens a new cart; it handles pricing, fulfillment, bank authorization, payment, and its own order receipt. The permalink does not submit payment. This is not a universal merchant integration or an automatic receipt retrieval implementation.

Evidence:
- Candidate six isolated tests passed, including unavailable variant, quantity, invalid merchant/profile, exact URL and button generation.
- Anonymous live navigation through the official merchant permalink: HTTP 200 on merchant checkout, exact variant 58452853784959 and Gabor product evidence; no payment submission.
- Production container luch-telegram-agent-r1 restarted 2026-12-10T20:41:53.344034699Z, running, restart count 0. Mounted guest_pilot.direct_purchase generated exact verified Buy button using real merchant catalog and profile.
- Existing bot --self-test exit 0: onboarding, balance, language, cloud and linked payloads, trial, deduplication, owner isolation, usage, history and delivery with mock transport.
- The separate actual Bot.process fixture check was not completed: SSH bridge connection timeout (28). No real Telegram account message or paid order was tested.
- First release attempt was rolled back because py_compile attempted to write to the container's read-only filesystem. Replaced only verification method with in-memory compile, then successful release. Mount/security configuration unchanged.

Exact SHA256:
merchant_checkout_link.py 54952532b6333679468bc0e9ae8ad795c981c3fc9461aeaf50cb450b9e2549c6
guest_pilot.py before ad37d521d98ccbb260bfbf146d07d9a76f9047ab78d12382dd13b3ec8881d4cf after dc6a9099cfa087dd38b517c7f5d9f444fe27cbeb06e9fb7c4d6efef35675ab19
bot.py before ced2758c2bcf9784e927e12ae9f4852f4d8a0d3a0162d423960badae71363a70 after 0c005764deddd7db94120dbf08dae6bca68fab46cf0c717df53028630ea7823f
test_merchant_checkout_link.py d09559f8e4ca7309ce6a71f87969db25ebee077a06a6ebaef8544cf8cdffb802

Release backup preserved in staged-v2/rollback/native-buy-20261211-oenszczf. Integration patch is against the production Telegram source preimages, not against repository main. Outstanding: real Telegram client delivery check, signed provider/order or authorized receipt retrieval, other merchant adapters and remaining clients. No real money moved, no admin role or quota changes.
