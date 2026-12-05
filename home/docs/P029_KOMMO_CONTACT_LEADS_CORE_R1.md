# P029 A27 · Сделки выбранного контакта amoCRM/Kommo

Найдите клиента по имени через `kommo_list_contacts` и передайте его `contact_ref` в аргументе `contact` операции `kommo_list_contact_leads`. Необязательный `limit` принимает целое от 1 до 5, по умолчанию 5. Результат содержит `contact_ref` и список `leads` с названиями, ID воронки, статуса и ответственного, временем обновления и `lead_ref`. По ссылке на сделку можно прочитать её статус, задачи или недавние заметки через существующие операции. [Поиск контактов](P029_KOMMO_CONTACT_LIST_CORE_R1.md) · [Заметки сделки](P029_KOMMO_LEAD_NOTES_CORE_R1.md)

После сверки аккаунта и поддомена через `GET /api/v4/account` адаптер читает выбранный контакт через `GET /api/v4/contacts/{id}?with=leads`. Запрос `GET /api/v4/leads/{id}?with=contacts` для каждой выбранной сделки подтверждает её ID, аккаунт и обратную связь с тем же контактом. Отсутствие обратной связи, несовпадение ID или аккаунта возвращают ошибку операции. Данные контактов и ссылки из ответа CRM в результат не включаются. [Kommo Contacts](https://developers.kommo.com/reference/get-contact) · [Kommo Leads](https://developers.kommo.com/reference/getting-a-lead-by-its-id) · [amoCRM Контакты](https://www.amocrm.ru/developers/content/crm_platform/contacts-api) · [amoCRM Сделки](https://www.amocrm.ru/developers/content/crm_platform/leads-api)

Сделки идут в порядке ссылок, полученных от CRM. `leads_truncated` сообщает, что у контакта есть ссылки за пределами выбранного лимита. На вызов приходится до семи GET, по 1 МиБ на ответ. Действующая привязка subject, client, resource, tenant, account, generation и grant проверяется до и после каждого GET через существующий резолвер. [Сборка Core R1/R5](https://github.com/lenar2/luch/commit/2753ded9199517669e1a00f105602ade2653eeef)

Владелец PR35/Core подключает дескриптор к штатному каталогу после подтверждения типизированной привязки Kommo R5. Для приёмки нужен разрешённый поиск контакта с известной связанной сделкой и чтение этой сделки через существующий Core. [Зависимость R5](https://github.com/lenar2/luch/pull/35#issuecomment-7439369262)

```sh
python3 -B -m unittest -q home.tests.test_kommo_contact_leads home.tests.test_kommo_contact_list home.tests.test_kommo_lead_notes home.tests.test_core_batch_catalog home.tests.test_core_native_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```
