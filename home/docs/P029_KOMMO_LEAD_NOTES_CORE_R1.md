# P029 A26 · Недавние заметки по сделке amoCRM/Kommo

`kommo_list_lead_notes` принимает `lead_ref` из текущего CRM-соединения и необязательные `page` и `limit` от 1 до 10. По умолчанию открывается первая страница с лимитом 10. Адаптер читает только `GET /api/v4/leads/{id}/notes` с `filter[note_type][]=common` и `order[updated_at]=desc`. В выборку попадают обычные текстовые заметки с положительным ID пользователя CRM в `created_by`. Это поле может указывать пользователя, от имени которого заметку записала интеграция. [Kommo Notes API](https://developers.kommo.com/reference/notes-by-entity-id) · [amoCRM Notes API](https://www.amocrm.ru/developers/content/crm_platform/events-and-notes)

Сначала адаптер подтверждает аккаунт и поддомен через `GET /api/v4/account`, затем проверяет ID и аккаунт выбранной сделки через `GET /api/v4/leads/{id}`. До и после каждого из трёх GET существующий резолвер проверяет grant, срок и привязку к subject, client, resource, tenant, account и поколению соединения. Несовпадение аккаунта, сделки или типа заметки в любой строке отклоняет всю страницу, в том числе если у этой строки отсутствует автор. Размер каждого ответа CRM ограничен 1 МиБ. [Core R1/R5](https://github.com/lenar2/luch/commit/2753ded9199517669e1a00f105602ade2653eeef)

В результате возвращаются `lead_ref`, `notes` и поля страницы. Каждая заметка содержит `id`, `created_at`, `updated_at`, `text` до 512 символов и `text_truncated`. `scanned` учитывает пропущенные пустые заметки и строки без автора. Клиент может взять `next_page`, даже если текущая страница не содержит заметок для показа. На странице 10 `next_page` равен `null`, даже если CRM сообщила о продолжении. Все запросы строятся из проверенной привязки и выбранного ID сделки. [Типы заметок amoCRM](https://www.amocrm.ru/developers/content/crm_platform/events-and-notes)

Владелец PR35/Core подключает дескриптор к штатному каталогу и авторизованной привязке Kommo через существующий контур Authority. Для приёмки нужен один разрешённый GET заметок известной сделки через этот контур. Локальные тесты используют изолированный provider и проверяют оба CRM-хоста.

```sh
python3 -B -m unittest -q home.tests.test_kommo_lead_notes home.tests.test_core_batch_catalog home.tests.test_core_native_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```
