# P029 Avito Inbox через общий Core

Сценарий A11 открывает список чатов Avito и читает выбранный диалог. Имена `avito_list_chats` и `avito_read_chat` подходят к существующему каталогу Telegram R1. Home уже читает доступные инструменты через `public_account_tools()` и вызывает их через `core_mcp.MCP.call()`. Оба клиента получают право вызова из общего Core. Сам адаптер не регистрирует инструменты в runtime. [Установленный Telegram R1](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7433762175)

## Контракт вызова

| Инструмент | Аргументы | Результат |
| --- | --- | --- |
| `avito_list_chats` | Необязательные `limit` 1–100 и `offset` 0–1000 | `chats`, `next_offset` |
| `avito_read_chat` | `chat_id` из выбранного чата, необязательные `limit` и `offset` | `chat`, `messages`, `next_offset` |

По умолчанию запрашивается 20 записей с нулевого смещения и используется стандартный фильтр чатов Avito. Чат содержит идентификатор, название объявления при наличии, имена участников и время обновления. У сообщения возвращается исходный текст, если он есть, а также тип, направление и время. Вложения не скачиваются.

Передать `subject` и `client` из уже аутентифицированного вызова Core, затем вызвать `avito_inbox.execute(subject, client, operation, args, resolve=resolve)`. `resolve` использует текущие права и существующее соединение Avito для **этого** аккаунта и клиента. Он возвращает `Binding` с идентификатором соединения, поколением grant, подтверждённым числовым Avito `user_id` в виде строки, действующим `messenger:read` и серверным токеном. При недоступном или отозванном соединении возвращается `None`. Идентификатор аккаунта, токен и права отсутствуют в аргументах инструмента. Адаптер сверяет ту же привязку до и после каждого GET и проверяет ID чата перед чтением сообщений.

## API и минимальное условие для живой приёмки

Транспорт использует `GET /messenger/v2/accounts/{user_id}/chats`, `GET /messenger/v2/accounts/{user_id}/chats/{chat_id}` и `GET /messenger/v3/accounts/{user_id}/chats/{chat_id}/messages/`. Последний возвращает массив сообщений и сохраняет их статус прочитанности. Авторизация стороннего приложения предусмотрена с `messenger:read`. Код требует только этот scope. [Каталог Avito](https://www.avito.ru/developers/api-catalog) · [Закреплённая OpenAPI-выгрузка](https://github.com/MissiaL/avito-api/blob/9dac805f6887c2a21fba7a7c71e4ca6ece8d0bbc/references/avito-api-openapi.json)

Прямой доступ к порталу и выгрузке с рабочих инструментов недоступен. Контракт сверён по зафиксированной выгрузке каталога от 3 октября 2026 года, SHA‑256 `64a0cc31fa0bdb627dfc2d2d93ce774b66d929d1ca33ab5c6ba29d5e151370ed`. Для живой приёмки владелец PR35 должен связать уже допущенный Avito Business аккаунт с действующим, изначально подтверждённым согласием `messenger:read` через существующее Core-соединение. Для корпоративной переписки официальный справочник указывает основной аккаунт компании и допуск Messenger API по его категории и тарифу. После связывания владелец снимает один штатный список чатов и чтение выбранного диалога из того же аккаунта. Подтверждённое соединение для такого прогона на момент A11 не получено. [Происхождение выгрузки](https://github.com/MissiaL/avito-api/blob/9dac805f6887c2a21fba7a7c71e4ca6ece8d0bbc/references/sources.md) · [Руководство Messenger](https://github.com/MissiaL/avito-api/blob/9dac805f6887c2a21fba7a7c71e4ca6ece8d0bbc/references/sections/messenger.md)

```sh
python3 -B -m unittest -v home.tests.test_avito_inbox
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```

Проверки используют изолированный provider и действующий клиентский код Home. Пригодность конкретного аккаунта Avito, его данные и установленный Core ими не проверяются.
