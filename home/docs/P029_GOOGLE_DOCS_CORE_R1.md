# P029 A17 · Чтение собственного документа Google через общий Core

Инструмент `google_docs_read_owned_document` принимает `document_id` выбранного собственного файла и необязательный `max_chars` от 1 до 12 000. По умолчанию текст ограничен 8 000 кодовых точек Unicode. Ответ содержит `document_id`, `title`, `tabs` и `truncated`. У каждой вкладки есть `tab_id`, `parent_tab_id`, `title`, `text` и собственный `truncated`.

Официальный `documents.get` запрашивает `includeTabsContent=true` и `PREVIEW_WITHOUT_SUGGESTIONS`. Вкладки и вложенные вкладки обходятся в порядке документа. Основной текст извлекается из параграфов, ячеек таблиц и оглавлений. Лимит текста общий для всех вкладок, а размер ответа Docs ограничен 1 МиБ. Выдача включает до 100 вкладок. Документный `truncated` показывает, что текст или список вкладок сокращён. [Docs get](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/get) · [Вкладки](https://developers.google.com/workspace/docs/api/how-tos/tabs)

Срез вызывает принятый `google_drive_metadata.execute` до и после GET Docs. Drive сопоставляет `permissionId`, ID файла, владение и отсутствие общего доступа. В обеих проверках файл должен иметь MIME `application/vnd.google-apps.document`. Все пять GET выполняются с одним подтверждённым токеном. При отзыве разрешения, смене привязки, передаче файла или смене MIME результат закрывается до выдачи. [Принятая проверка Drive](https://github.com/lenar2/luch/pull/35#issuecomment-7435492644) · [Модель Drive File](https://developers.google.com/workspace/drive/api/reference/rest/v3/files)

Вызвать `google_docs_read.execute(subject, client, operation, args, resolve=resolve)` из авторизованного вызова Core. `resolve` проверяет разрешение исходной операции Docs для этого subject/client и возвращает свежий принятый Drive `Binding` с ID соединения, поколением grant, подтверждённым Drive `permissionId`, актуальными scope и серверным токеном. Нужны уже разрешённые `documents.readonly` и `drive.metadata.readonly` у того же соединения. Привязка и оба scope проверяются до и после каждого GET. [OAuth scopes Docs](https://developers.google.com/workspace/docs/api/auth) · [OAuth scopes Drive](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

Home использует действующие `public_account_tools()` и `MCP.call()`. Telegram R1 распознаёт `google_docs_`. Доступ к инструменту после регистрации определяет действующий account-scoped реестр Core. [Квитанция Telegram R1](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7433762175)

```sh
python3 -B -m unittest -v home.tests.test_google_docs_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```

Проверки используют изолированный провайдер и действующий JSON-RPC клиент Home с раздельными правами двух клиентов Core. Для живой приёмки действующий владелец PR35/Core подключает операцию в существующем реестре к уже разрешённому соединению и сверяет заголовок и текст одного собственного документа. Согласие и результаты живого чтения пока отсутствуют в доказательствах A17.
