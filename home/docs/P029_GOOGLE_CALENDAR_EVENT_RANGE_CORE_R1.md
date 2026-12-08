# P029 A30 · События Google Calendar за выбранный период

`google_calendar_list_events_in_range` принимает `calendar_id` из списка собственных календарей, `time_min` и `time_max`. Обе границы задаются явно в RFC3339 с `Z` или числовым смещением, например `2026-12-06T00:00:00+07:00`. Интервал должен быть положительным и занимать не более 31 суток по UTC. Поддерживаются секунды 00–59 и до шести цифр дробной части. `limit` принимает 1–100, по умолчанию 20. [Выбор собственного календаря](P029_GOOGLE_CALENDAR_CORE_R1.md) · [Фильтры Google Calendar](https://developers.google.com/workspace/calendar/api/v3/reference/events/list)

Событие попадает в выдачу, если его конец строго позже нижней границы, а начало строго раньше верхней. Поскольку Google игнорирует дробные секунды в параметрах запроса, адаптер округляет начало запроса вниз, конец вверх и сверяет возвращённые события с точными границами. Из Google запрашиваются экземпляры повторяющихся событий, упорядоченные по началу. Перенесённый экземпляр сравнивается по фактическому времени. Отменённые экземпляры исключаются. [Events list](https://developers.google.com/workspace/calendar/api/v3/reference/events/list) · [Recurring events](https://developers.google.com/workspace/calendar/api/guides/recurringevents)

Даты событий на весь день сопоставляются с полуночью в часовом поясе календаря, конечная дата исключается. В выдаче сохраняются календарные даты. Для времени с указанным смещением используется соответствующий момент UTC. Локальное время события допустимо с IANA-поясом, если в этот момент смещение однозначно. [Календари и часовые пояса](https://developers.google.com/workspace/calendar/api/concepts/events-calendars) · [Поля события](https://developers.google.com/workspace/calendar/api/v3/reference/events)

Выдача содержит точные границы UTC, пояс календаря, метаданные событий A14 и `next_page_token`. Для продолжения используется тот же календарь, интервал и лимит, а токен передаётся как `page_token`. Одна операция читает одну страницу и сохраняет курсор даже при пустой после фильтрации выдаче. На вызов приходится до четырёх GET по 1 МиБ. [Пагинация Google Calendar](https://developers.google.com/workspace/calendar/api/guides/pagination)

Нужны действующие scope A14 для календарей и событий и отдельный грант Core на эту операцию. Резолвер проверяет исходную привязку subject, client, resource, аккаунта, поколения и гранта вокруг каждого GET. `calendarList.get(primary)` подтверждает аккаунт, а `dataOwner` вторичного календаря проверяется до чтения страницы и после. Владелец PR35/Core подключает операцию к штатным реестрам и проверяет один разрешённый период через действующую типизированную привязку. [Контракт A14](P029_GOOGLE_CALENDAR_CORE_R1.md) · [Работа владельца Core R7](https://github.com/lenar2/luch/pull/35#issuecomment-7441104544)

```sh
python3 -B -m unittest -q home.tests.test_google_calendar_event_range home.tests.test_google_calendar_read home.tests.test_core_batch_catalog home.tests.test_core_native_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```
