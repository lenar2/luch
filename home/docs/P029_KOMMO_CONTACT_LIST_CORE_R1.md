# P029 A23 · Список и поиск контактов amoCRM/Kommo

`kommo_list_contacts` читает одну страницу контактов через официальный `GET /api/v4/contacts`. Параметры `page` (1–1000) и `limit` (1–50) необязательны, по умолчанию первая страница с максимум 20 строками. Необязательный `query` принимает печатную строку до 128 символов. Пробелы по краям удаляются. CRM получает строку одним параметром `query` и сортирует выдачу по ID по возрастанию. [Kommo Contacts API](https://developers.kommo.com/reference/contacts-list) · [amoCRM Contacts API](https://www.amocrm.ru/developers/content/crm_platform/contacts-api)

Адаптер сначала подтверждает `id` и `subdomain` через `GET /api/v4/account` на точном OAuth-хосте. Перед обоими GET и после них резолвер проверяет grant текущей операции, `subject`, `client`, соединение, поколение и срок действия. Все строки должны иметь уникальный допустимый ID и `account_id` подтверждённого аккаунта. Одна строка из другого аккаунта отклоняет выдачу всей страницы. [Контракт аккаунта A19](P029_KOMMO_READ_CORE_R1.md)

Ответ содержит `provider`, `contacts`, `page`, `limit`, `has_more`, `next_page`. Каждая строка содержит точный строковый ID, отображаемое имя до 512 символов, `updated_at` в секундах Unix и `contact_ref` с `entity: "contact"`. Размер исходного ответа ограничен 1 МиБ на GET. Следующий вызов использует только рассчитанный `next_page` с теми же `query` и `limit`. На странице 1000 `has_more: true` вместе с `next_page: null` означает достижение лимита. HTTP 204 на запрос списка даёт пустую страницу. Ошибки доступа и 404 возвращаются как ошибки операции.

`kommo_read_linked_contact` принимает `lead` со значением `lead_ref` из A19/A22 и `contact` со значением `contact_ref` из этого списка. Существующая форма с `contact_id` по-прежнему поддерживается. Чтение требует отдельного grant, того же текущего соединения у обеих ссылок и повторной проверки связи в обе стороны по данным CRM. [Чтение связанного контакта A19](P029_KOMMO_READ_CORE_R1.md) · [Список сделок A22](P029_KOMMO_LEAD_LIST_CORE_R1.md)

Для приёмки действующий владелец PR35/Core подключает `DESCRIPTORS[LIST_CONTACTS]` и обновляет дескриптор `READ_CONTACT` в штатном реестре. Нативный кандидат Core R1 получает операции из `kommo.OPERATIONS`. Один разрешённый поисковый запрос и чтение связанного контакта через уже допущенное OAuth-подключение подтвердят рабочий путь. Тесты ниже используют изолированный провайдер. [Патч Core R1](https://github.com/lenar2/luch/pull/35#issuecomment-7437816719) · [Состояние Authority R5](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7437951014)

```sh
python3 -B -m unittest -q home.tests.test_kommo_contact_list home.tests.test_kommo_lead_list home.tests.test_kommo_lead_tasks home.tests.test_kommo_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```
