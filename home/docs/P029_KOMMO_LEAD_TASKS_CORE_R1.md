# P029 A20 · Задачи выбранной сделки amoCRM/Kommo

`kommo_list_lead_tasks` принимает `lead` со значением `lead_ref`, полученным через `kommo_read_lead` в том же клиенте Core. Необязательные `page` и `limit` задают одну страницу выборки. По умолчанию это первая страница с максимум 20 задачами. Допустимы страницы 1–1000 и до 50 задач на страницу. [Контракт A19](P029_KOMMO_READ_CORE_R1.md)

Срез подтверждает CRM-аккаунт по `GET /api/v4/account` на точном хосте OAuth-подключения, затем повторно читает выбранную сделку. `GET /api/v4/tasks` использует `filter[entity_type]=leads`, `filter[entity_id][]` с ID сделки, `order[id]=asc`, номер и размер страницы. Каждая задача должна иметь ожидаемые `account_id`, `entity_type` и `entity_id`. При несоответствии результат страницы отклоняется. Резолвер проверяет grant исходной операции и возвращает ту же действующую привязку A19 до и после каждого GET. [Kommo Tasks API](https://developers.kommo.com/reference/tasks-list) · [amoCRM Tasks API](https://www.amocrm.ru/developers/content/crm_platform/tasks-api)

Результат содержит `provider`, `lead_ref`, `page`, `limit`, `tasks`, `has_more` и `next_page`. Каждая строка содержит точные строковые ID задачи, типа и ответственного, флаг выполнения, срок `complete_till`, время `updated_at` и до 512 символов описания с флагом `text_truncated`. Даты передаются в секундах Unix. Размер исходного ответа ограничен 1 МиБ на GET. Ответ HTTP 204 на запрос списка даёт пустую страницу. Ошибки доступа и 404 возвращаются как ошибки операции. [Коды HTTP Kommo](https://developers.kommo.com/docs/http-codes)

При наличии следующей страницы в HAL адаптер возвращает локальный `next_page`. Следующий вызов использует этот номер с теми же `lead_ref` и `limit`. Провайдерский URL остаётся внутри исходного ответа. На странице 1000 `has_more: true` вместе с `next_page: null` означает достижение лимита. Все запросы используют текущий Core и фиксированные HTTPS GET без перенаправлений.

Владелец PR35/Core подключает `DESCRIPTORS[LIST_LEAD_TASKS]` к существующему реестру и разрешению операции в резолвере A19. После штатного подключения с действующим OAuth-разрешением достаточно выбрать доступную сделку, получить `lead_ref` и прочитать страницу её задач. Проверки ниже используют изолированный провайдер. [Принятый A19](https://github.com/lenar2/luch/pull/35#issuecomment-7437087200)

```sh
python3 -B -m unittest -v home.tests.test_kommo_lead_tasks home.tests.test_kommo_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```
