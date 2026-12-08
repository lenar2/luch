# P029 A19 · Сделка и связанный контакт amoCRM/Kommo

Срез читает выбранную сделку и метаданные одного связанного контакта через официальный CRM API v4. `GET /api/v4/account` подтверждает ID аккаунта и поддомен перед чтением сущностей. Для сделки используется `GET /api/v4/leads/{id}?with=contacts`. Для контакта используется `GET /api/v4/contacts/{id}?with=leads` после подтверждения связи в свежем ответе сделки. Контакт возвращается после проверки его ID, `account_id` и обратной связи с той же сделкой. [Аккаунт Kommo](https://developers.kommo.com/reference/account-parameters) · [Сделка Kommo](https://developers.kommo.com/reference/getting-a-lead-by-its-id) · [Контакт Kommo](https://developers.kommo.com/reference/get-contact) · [Аккаунт amoCRM](https://www.amocrm.ru/developers/content/crm_platform/account-info) · [Сделки amoCRM](https://www.amocrm.ru/developers/content/crm_platform/leads-api) · [Контакты amoCRM](https://www.amocrm.ru/developers/content/crm_platform/contacts-api)

| Операция | Аргументы | Результат |
| --- | --- | --- |
| `kommo_read_lead` | `lead_id` как десятичная строка | `lead_ref`, ID и название сделки, ID ответственного, дата обновления, ID воронки и статуса, до 50 ссылок на связанные контакты с признаком основного, `contacts_truncated` |
| `kommo_read_linked_contact` | `lead` со значением `lead_ref` из того же клиента и `contact_id` как десятичная строка | `lead_ref`, ID и имя контакта, ID ответственного, дата обновления |

`lead_ref` использует общую привязку Core к `subject`, `client`, соединению и поколению grant. В привязку входят точный хост и ID CRM-аккаунта. Изменение любого из этих параметров требует заново прочитать сделку. Идентификаторы передаются точными строками в диапазоне от 1 до `2^63-1`. Названия ограничены 512 символами, входящий ответ API — 1 МиБ на GET. В результат попадают только поля таблицы и идентификатор провайдера `kommo` для обоих доменов.

Действующий диспетчер вызывает `kommo_read.execute(subject, client, operation, args, resolve=resolve)` и берёт схемы операций из `DESCRIPTORS`. Проверенный `subject` и `client` берутся из текущего запроса Core. Существующий резолвер проверяет grant вызываемой операции и поставляет `Binding` с ID соединения, поколением grant, точным хостом `<tenant>.kommo.com` или `<tenant>.amocrm.ru`, подтверждённым ID CRM-аккаунта, действующим разрешением OAuth на доступ к данным аккаунта, временем истечения в секундах Unix и серверным токеном. Срез использует только фиксированные HTTPS GET без перенаправлений, повторов или обновления токена. Привязка и её срок проверяются до и после каждого GET. Провайдер продолжает применять свои права пользователя. [Разрешения Kommo OAuth](https://developers.kommo.com/docs/permissions) · [Kommo OAuth 2.0](https://developers.kommo.com/docs/oauth-20)

Home использует действующие `public_account_tools()` и `MCP.call()`. Telegram R1 распознаёт префикс `kommo_` в группе CRM. Резолвер и регистрация в действующем Core остаются у владельца PR35. Для живой приёмки нужны подключение с действующим OAuth-разрешением, проверенный CRM-аккаунт и одна разрешённая пара сделка–контакт. [Квитанция Telegram R1](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7433762175) · [R3](https://github.com/lenar2/luch/pull/35#issuecomment-7435887837)

```sh
python3 -B -m unittest -v home.tests.test_kommo_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```
