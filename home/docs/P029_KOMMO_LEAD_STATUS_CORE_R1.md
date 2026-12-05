# P029 A24 · Названия воронки и статуса сделки amoCRM/Kommo

`kommo_read_lead_status` принимает `lead` со значением `lead_ref` из A19 или A22. Сначала `GET /api/v4/account` подтверждает ID и поддомен CRM-аккаунта. Затем `GET /api/v4/leads/{id}` подтверждает ID и аккаунт выбранной сделки. Адаптер берёт `pipeline_id` и `status_id` из этого ответа и читает точную воронку через `GET /api/v4/leads/pipelines/{id}`. Оба API возвращают этапы в `_embedded.statuses`. [Kommo Lead API](https://developers.kommo.com/reference/getting-a-lead-by-its-id) · [Kommo Pipeline API](https://developers.kommo.com/reference/get-pipeline-by-id) · [amoCRM Pipeline API](https://www.amocrm.ru/developers/content/crm_platform/leads_pipelines)

Штатный резолвер проверяет grant этой операции и ту же привязку subject, client, tenant, account, generation и срок действия до и после каждого GET. Запись воронки должна подтвердить её ID и аккаунт. Все этапы должны иметь уникальные ID и принадлежать той же воронке и аккаунту. Метки берутся только у выбранной воронки и этапа, совпавшего со свежим `status_id` сделки. [Контракт A19](P029_KOMMO_READ_CORE_R1.md) · [Список сделок A22](P029_KOMMO_LEAD_LIST_CORE_R1.md)

Ответ содержит `provider`, `lead_ref`, `pipeline` и `status`. Последние два поля содержат точные строковые ID и названия до 512 символов. Исходный ответ ограничен 1 МиБ на GET. Допускается до 100 этапов одной воронки, включая системные. Отсутствие нужного этапа или несовпадение ID и аккаунта возвращается как ошибка операции. [Лимиты Kommo](https://developers.kommo.com/docs/limitations) · [Лимиты amoCRM](https://www.amocrm.ru/developers/content/crm_platform/leads_pipelines)

Нативный bridge Core подхватывает операцию из `kommo.OPERATIONS`. Владелец PR35/Core подключает `DESCRIPTORS[READ_LEAD_STATUS]` к имеющемуся реестру и привязке Kommo в общей Authority. После этого одна разрешённая сделка с действующим OAuth-подключением подтвердит путь до названия этапа. [Принятая композиция Core R1/R5](https://github.com/lenar2/luch/pull/35#issuecomment-7438598536)

```sh
python3 -B -m unittest -q home.tests.test_kommo_lead_status home.tests.test_kommo_contact_list home.tests.test_kommo_lead_list home.tests.test_kommo_lead_tasks home.tests.test_kommo_read home.tests.test_core_native_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```
