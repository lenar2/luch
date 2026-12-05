# P029 A14 · Собственные календари Google через общий Core

Операции используют официальный Calendar API v3. Для основного календаря принадлежность подтверждается через `calendarList.get(primary)` и ID, сохранённый в проверенном Google-соединении. Для вторичного `dataOwner` должен совпасть с проверенным Google-адресом. Роль `owner` сама по себе даёт права управления чужим календарём, поэтому её недостаточно. [Модель владения Google](https://developers.google.com/workspace/calendar/api/concepts/events-calendars) · [Поля CalendarList](https://developers.google.com/workspace/calendar/api/v3/reference/calendarList)

| Инструмент | Аргументы | Результат |
| --- | --- | --- |
| `google_calendar_list_owned_calendars` | Необязательные `limit` 1–250 и `page_token` | `calendars` с `calendar_id`, `summary`, `time_zone`, `primary` и `next_page_token` |
| `google_calendar_list_upcoming_events` | `calendar_id` из списка и необязательный `limit` 1–100 | `calendar_id`, `time_min`, `events` с названием, статусом, началом и концом, а также `has_more` |

Список сохраняет пагинацию Google, учитывает скрытые записи и пропускает удалённые. События возвращаются одной ограниченной страницей по времени начала, с развёрнутыми повторениями и отдельными датами для событий на весь день. `timeMin` задаётся часами Core. По семантике Google это нижняя граница времени окончания, поэтому события, которые ещё идут, тоже видны. `has_more` показывает наличие следующей страницы. Владение вторичным календарём проверяется до загрузки событий и после неё, включая передачу владения с сохранением роли `owner`. [CalendarList list](https://developers.google.com/workspace/calendar/api/v3/reference/calendarList/list) · [CalendarList get](https://developers.google.com/workspace/calendar/api/v3/reference/calendarList/get) · [Events list](https://developers.google.com/workspace/calendar/api/v3/reference/events/list)

Вызвать `google_calendar_read.execute(subject, client, operation, args, resolve=resolve)` из текущего авторизованного вызова Core. Резолвер проверяет разрешение клиента на операцию и возвращает свежий `Binding` с ID соединения, поколением grant, подтверждённым Google-адресом, подтверждённым `primary_calendar_id`, действующими scope и серверным токеном. При отзыве он возвращает `None`. Аргументы инструмента ограничены таблицей выше. Адаптер сверяет ту же привязку и scope до и после каждого GET. Достаточен уже действующий `calendar.readonly`. Для раздельных scope нужны `calendar.calendarlist.readonly` для списка и также `calendar.events.owned.readonly` для событий. [Разрешения Google Calendar](https://developers.google.com/workspace/calendar/api/auth)

Home использует существующие `public_account_tools()` и `MCP.call()`. Telegram R1 распознаёт префикс `google_calendar_`. Видимость и вызов операций после интеграции определяет действующий account-scoped реестр. [Квитанция Telegram R1](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7433762175) · [Канонический публичный Core](https://github.com/lenar2/luch/pull/35#issuecomment-7434807845)

```sh
python3 -B -m unittest -v home.tests.test_google_calendar_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```

Тесты используют изолированный провайдер и действующий JSON-RPC клиент Home с раздельными правами двух клиентов Core. Для живой приёмки действующий владелец PR35/Core регистрирует операции и подключает резолвер существующего Google OAuth-соединения того же subject/client. По уже действующему согласию он проверяет один список и одну страницу событий. Согласие и результаты живого чтения пока отсутствуют в доказательствах A14.
