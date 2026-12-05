# P029 A25 · Ближайшие и просроченные задачи по сделкам amoCRM/Kommo

`kommo_list_open_sales_tasks` читает одну страницу открытых задач по сделкам в разрешённом CRM-аккаунте. `due_from` и `due_to` задают окно в секундах Unix продолжительностью до 31 дня. Начало включается, конец исключается. `page` задаёт страницу CRM от 1 до 1000, `limit` — от 1 до 5 строк. По умолчанию используется первая страница с пятью строками. [Kommo Tasks API](https://developers.kommo.com/reference/tasks-list) · [amoCRM Tasks API](https://www.amocrm.ru/developers/content/crm_platform/tasks-api)

CRM получает `filter[is_completed]=0`, `filter[entity_type]=leads` и `order[complete_till]=asc`. Адаптер применяет окно по `complete_till` к одной странице. `scanned` показывает число проверенных строк этой страницы, `has_more` — наличие продолжения в CRM. При пустом `tasks` клиент может использовать `next_page` с тем же окном и лимитом. На странице 1000 `has_more: true` вместе с `next_page: null` означает достижение лимита. [Kommo Tasks API](https://developers.kommo.com/reference/tasks-list) · [amoCRM Tasks API](https://www.amocrm.ru/developers/content/crm_platform/tasks-api)

Адаптер сначала подтверждает точный OAuth-хост и аккаунт через `GET /api/v4/account`. Каждая строка должна подтвердить аккаунт, состояние открытой задачи и тип сущности `leads`. Затем отдельный `GET /api/v4/leads/{id}` подтверждает ID и аккаунт каждой уникальной связанной сделки, попавшей в окно. Отсутствие подтверждения возвращается как ошибка операции. Максимум семь GET на вызов при пяти разных сделках, размер каждого ответа до 1 МиБ. Core передаёт исходный principal с доверенным `resource`. Текущие subject, client, tenant, account, generation, grant и срок проверяются через этот резолвер до и после каждого GET. [Kommo Lead API](https://developers.kommo.com/reference/getting-a-lead-by-its-id) · [amoCRM Lead API](https://www.amocrm.ru/developers/content/crm_platform/leads-api) · [Текущий bridge R1/R5](https://github.com/lenar2/luch/pull/35#issuecomment-7438598536)

Каждая строка результата содержит `task_ref` с `entity: "task"`, `lead_ref`, `complete_till`, `due_state`, `text` до 512 символов и `text_truncated`. `as_of` фиксирует время классификации страницы. Срок раньше `as_of` получает `overdue`, остальные выбранные задачи получают `upcoming`. `lead_ref` можно использовать в A19, A20 и A24 в том же соединении. [Задачи выбранной сделки A20](P029_KOMMO_LEAD_TASKS_CORE_R1.md) · [Статус сделки A24](P029_KOMMO_LEAD_STATUS_CORE_R1.md)

Действующий владелец PR35/Core подключает `DESCRIPTORS[LIST_OPEN_SALES_TASKS]` к штатному реестру и существующей проверенной привязке Kommo для отдельного grant. После этого одна разрешённая страница с ближайшей или просроченной задачей и подтверждённой связанной сделкой проверит полный путь.

```sh
python3 -B -m unittest -q home.tests.test_kommo_open_sales_tasks home.tests.test_kommo_lead_status home.tests.test_kommo_contact_list home.tests.test_kommo_lead_list home.tests.test_kommo_lead_tasks home.tests.test_kommo_read home.tests.test_core_native_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```
