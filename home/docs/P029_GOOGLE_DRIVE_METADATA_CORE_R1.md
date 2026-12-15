# P029 A15 · Метаданные собственных файлов Google Drive

Срез использует `about.get`, `files.list` и `files.get` из Drive API v3. `about.get` с полем `user.permissionId` подтверждает Drive-аккаунт текущего токена. Запрос списка ограничен My Drive и условием `'me' in owners and trashed = false`. Обе операции возвращают только записи, у которых подтверждены `ownedByMe`, единственный владелец с ожидаемым `permissionId`, `shared=false`, `trashed=false` и отсутствие `driveId`. При выборе файла эти признаки проверяются заново в текущем ответе `files.get`. [About get](https://developers.google.com/workspace/drive/api/reference/rest/v3/about/get) · [Files list](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/list) · [Files get](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/get) · [Поля Drive File](https://developers.google.com/workspace/drive/api/reference/rest/v3/files)

| Инструмент | Аргументы | Результат |
| --- | --- | --- |
| `google_drive_list_owned_file_metadata` | Необязательные `limit` 1–100 и `page_token` | `files`, `next_page_token`, `incomplete_search` |
| `google_drive_get_owned_file_metadata` | `file_id` из списка | `file` с текущими метаданными |

Метаданные включают `file_id`, `name`, `mime_type`, `modified_time` и `size_bytes` в виде строки при наличии. Папки и ярлыки представлены собственными записями Drive. Список выполняет ровно один `files.list` на вызов и сохраняет следующий курсор даже при пустой отфильтрованной странице. Список и поиск возвращают метаданные без ссылок. При чтении выбранного собственного файла в `file.web_view_url` может вернуться ссылка для открытия, если Drive прислал `webViewLink` на точный ID и поддерживаемый HTTPS-маршрут для его типа. Параметры URL и фрагмент отбрасываются. Совместимое поле `file.file_url` содержит тот же проверенный адрес. Клиент показывает одну ссылку. Для ярлыка или при отсутствии проверенной ссылки возвращаются только метаданные. Содержимое, прямые ссылки на скачивание, идентификаторы владельцев и права доступа отсутствуют в выдаче. [Схема Drive API v3](https://github.com/googleapis/google-api-python-client/blob/2cd27d10706b79dbed6e0d280bea0934822b5328/googleapiclient/discovery_cache/documents/drive.v3.json)

Действующий Core вызывает `google_drive_metadata.execute(subject, client, operation, args, resolve=resolve)` с уже аутентифицированными `subject` и `client`. Резолвер проверяет разрешение именно этого клиента на операцию и возвращает свежий `Binding` с ID соединения, поколением grant, подтверждённым Drive `permissionId`, актуальными scope и серверным токеном. При отзыве он возвращает `None`. `permissionId` относится к Google Drive и берётся из надёжной привязки соединения. Адаптер требует существующий `drive.metadata.readonly`, сверяет привязку и scope до и после каждого GET и берёт маршруты только из фиксированного контракта. Google относит этот scope к restricted. [Разрешения Google Drive](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

Home использует действующие `public_account_tools()` и `MCP.call()`. Telegram R1 распознаёт префикс `google_drive_`. После интеграции доступ к именам и вызовам определяет существующий account-scoped реестр Core. [Квитанция Telegram R1](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7433762175) · [Канонический публичный Core](https://github.com/lenar2/luch/pull/35#issuecomment-7434807845)

```sh
python3 -B -m unittest -v home.tests.test_google_drive_metadata
python3 -B -m unittest -v home.tests.test_google_workspace_meeting_materials
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```

Тесты используют изолированный провайдер и действующий JSON-RPC клиент Home с раздельными правами двух клиентов Core. Для живой приёмки действующий владелец PR35/Core регистрирует операции и подключает резолвер существующего Google OAuth-соединения того же subject/client. По уже действующему согласию он подтверждает `permissionId`, одну страницу списка и чтение выбранной собственной записи. Согласие и результаты живого чтения пока отсутствуют в доказательствах A15.

Совместимый сценарий проверяет два существующих чтения с отдельно выданными правами Calendar и Drive для одного LUCH subject, отдельно для Home и Telegram. Тест использует ответы изолированного провайдера и проверяет явный выбор файла по ID и чтение файла, прикреплённого к выбранному событию Calendar. Подтверждённый в Calendar ID не даёт прав Drive. [Контракт вложений Calendar](P029_GOOGLE_CALENDAR_EVENT_RANGE_CORE_R1.md)
