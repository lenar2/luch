# P029 A18 · Outlook Inbox через общий Core

Срез читает входящие Outlook/Microsoft 365 через Microsoft Graph v1.0 и делегированное `Mail.Read`. Для каждого вызова `GET /me/mailFolders/inbox` сопоставляет полученный ID папки с проверенным `inbox_folder_id` действующего подключения. Список и выбранное письмо запрашиваются через дочерний путь этой папки. Каждая запись должна иметь ожидаемый `parentFolderId`. `Prefer: IdType="ImmutableId"` сохраняет идентификатор письма в пределах почтового ящика. [Папки почты](https://learn.microsoft.com/en-us/graph/api/resources/mailfolder?view=graph-rest-1.0) · [Microsoft Graph list](https://learn.microsoft.com/en-us/graph/api/user-list-messages?view=graph-rest-1.0) · [Microsoft Graph get](https://learn.microsoft.com/en-us/graph/api/message-get?view=graph-rest-1.0) · [Immutable ID](https://learn.microsoft.com/en-us/graph/outlook-immutable-id)

| Инструмент | Аргументы | Результат |
| --- | --- | --- |
| `outlook_list_inbox_messages` | Необязательные `limit` 1–50 и `cursor` | `provider`, `status`, `messages`, `next_cursor` |
| `outlook_read_inbox_message` | `message` со значением `message_ref` из списка и необязательный `max_chars` 1–12 000 | `provider` и `message` с метаданными, простым текстом и `truncated` |

Применяется общий формат Inbox для идентификатора соединения, курсора `connection`/`position` и полей сообщения `id`, `sender_id`, `type`, `direction`, `created_at`. Ссылка `message_ref` состоит из `provider`, `id` и `connection`. Папка Inbox задаёт местоположение письма, поэтому направление остаётся `null`. `@odata.nextLink` используется целиком после проверки HTTPS origin, точного маршрута, полей, сортировки, размера страницы и параметра продолжения. Размер ответа Graph ограничен 1 МиБ. Список содержит метаданные и до 255 символов предпросмотра, выбранное письмо содержит до 8 000 символов по умолчанию. Состояние прочитанности сохраняется, наличие вложений передаётся флагом. [Paging Microsoft Graph](https://learn.microsoft.com/en-us/graph/paging) · [Делегированные разрешения](https://learn.microsoft.com/en-us/graph/permissions-reference#mailread)

Действующий Core вызывает `outlook_inbox.execute(subject, client, operation, args, resolve=resolve)` с уже аутентифицированными `subject` и `client`. Резолвер проверяет разрешение исходной операции и возвращает свежий `Binding` с ID соединения, поколением grant, подтверждённым ID папки Inbox, делегированным `Mail.Read`, временем истечения в секундах Unix и серверным токеном. Привязка, scope и срок сверяются до и после каждого GET. При 429 адаптер поднимает `outlook_throttled` и передаёт `retry_after_seconds`, если Graph прислал числовой `Retry-After`. При истечении или отзыве возвращается ошибка авторизации. Ошибка провайдера сохраняется как ошибка операции. [Throttling Microsoft Graph](https://learn.microsoft.com/en-us/graph/throttling)

Home использует действующие `public_account_tools()` и `MCP.call()`. Telegram R1 распознаёт `outlook_`. После регистрации доступ определяет текущий account-scoped реестр Core. Разделяемый Inbox R3 продолжает использовать свою текущую композицию. [Квитанция Telegram R1](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7433762175) · [Исходники R3](https://github.com/lenar2/luch/pull/35#issuecomment-7435887837)

```sh
python3 -B -m unittest -v home.tests.test_outlook_inbox
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```

Проверки используют изолированный Graph и действующий JSON-RPC клиент Home с раздельными правами двух клиентов Core. Для живой приёмки действующий владелец PR35/Core подключает обе операции к уже разрешённому Outlook-соединению и сверяет одну страницу Inbox и одно выбранное письмо. Согласие и результаты живого чтения пока отсутствуют в доказательствах A18.
