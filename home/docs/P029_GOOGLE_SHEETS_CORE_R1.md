# P029 A16 · Чтение собственных таблиц Google через общий Core

Срез переиспользует принятый `google_drive_metadata.execute` до и после официального GET Google Sheets. Каждая проверка Drive сопоставляет `permissionId`, ID файла, владение и отсутствие общего доступа по действующей привязке Core. Для Sheets нужен файл с MIME `application/vnd.google-apps.spreadsheet`. Пять GET используют один и тот же подтверждённый Google-токен. При смене привязки, отзыве разрешения или передаче файла ответ не выдаётся клиенту. [Принятая реализация Drive](https://github.com/lenar2/luch/pull/35#issuecomment-7435492644) · [Модель Drive File](https://developers.google.com/workspace/drive/api/reference/rest/v3/files)

| Инструмент | Аргументы | Результат |
| --- | --- | --- |
| `google_sheets_get_spreadsheet_metadata` | `spreadsheet_id` выбранного собственного файла | Заголовок, локаль, часовой пояс, ID и названия листов, размеры сетки при наличии |
| `google_sheets_get_range_values` | `spreadsheet_id`, точное название `sheet`, `range` в A1 | Выбранный лист, канонический диапазон, строки отформатированных значений |

Метаданные используют маску полей без данных сетки. Для значений доступны одна ячейка или закрытый прямоугольник A1 до 400 ячеек. Название листа экранируется отдельно и точный диапазон проверяется в ответе. Граница ответа Sheets составляет 512 КиБ. Пустые хвостовые ячейки передаются в штатном формате Google, где лишние строки и столбцы опускаются. [Spreadsheets get](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets/get) · [Values get](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets.values/get) · [ValueRange](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets.values) · [A1](https://developers.google.com/workspace/sheets/api/guides/concepts)

Вызывать `google_sheets_read.execute(subject, client, operation, args, resolve=resolve)` из текущего авторизованного вызова Core. `resolve` проверяет разрешение исходной операции Sheets для этого subject/client и возвращает свежий принятый Drive `Binding` с ID соединения, поколением grant, подтверждённым Drive `permissionId`, актуальными scope и серверным токеном. Для обеих операций нужны уже разрешённые `spreadsheets.readonly` и `drive.metadata.readonly` у того же соединения. Локальная привязка и оба scope проверяются до и после каждого GET. [OAuth scopes Sheets](https://developers.google.com/workspace/sheets/api/scopes) · [OAuth scopes Drive](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

Home использует действующие `public_account_tools()` и `MCP.call()`. Telegram R1 распознаёт префикс `google_sheets_`. Доступ к инструментам после регистрации определяет текущий account-scoped реестр Core. [Квитанция Telegram R1](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7433762175)

```sh
python3 -B -m unittest -v home.tests.test_google_sheets_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```

Проверки используют изолированный провайдер и действующий JSON-RPC клиент Home с раздельными правами двух клиентов Core. Для живой приёмки действующий владелец PR35/Core подключает обе операции в существующем реестре к уже разрешённому соединению и сверяет одну собственную таблицу и один разрешённый диапазон. Согласие и результаты живого чтения пока отсутствуют в доказательствах A16.
