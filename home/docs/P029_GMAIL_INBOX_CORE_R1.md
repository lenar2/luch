# P029 A13 · Gmail Inbox через общий Core

Публичный GetCourse Export API поддерживает пользователей, группы, заказы и платежи. Чтение цепочек поддержки описано в штатном интерфейсе «Входящие» или Helpdesk, в зависимости от даты регистрации аккаунта. Действующий владелец Inbox R1 уже ведёт GetCourse. Его последняя проверка получила `Unknown browser: getcourse_admin` и страницу входа по известному адресу. Договорённость о существующей авторизованной сессии по этому маршруту остаётся у Inbox R1. [GetCourse API](https://getcourse.ru/help/api) · [Входящие](https://getcourse.ru/blog/591982) · [Helpdesk](https://getcourse.ru/blog/1143127) · [Фактическая проверка Inbox R1](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7434423579)

A13 добавляет два инструмента Gmail с официальными GET. Telegram R1 уже распознаёт `gmail_`, а Home использует существующие `public_account_tools()` и `MCP.call()`. После регистрации оба клиента получают доступ из действующего реестра Core с разрешением на конкретного клиента. [Установленный Telegram R1](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7433762175)

| Инструмент | Аргументы | Результат |
| --- | --- | --- |
| `gmail_list_inbox_threads` | Необязательные `limit` 1–500 и `page_token` | `threads` с `thread_id` и доступным `snippet`, `next_page_token` |
| `gmail_read_inbox_thread` | `thread_id` выбранной цепочки | `thread_id`, метаданные сообщений с `message_id`, `from`, `subject`, `date` |

Список ограничен меткой `INBOX`. Чтение запрашивает `format=metadata` с `From`, `Subject` и `Date` и проверяет, что цепочка ещё видна во входящих. Сообщения из Spam и Trash, тела писем и вложения отсутствуют в результате. Короткий `snippet` списка возвращается только при наличии в штатном ответе Google. Чтение сохраняет состояние прочитанности. [Gmail `threads.list`](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.threads/list) · [Gmail `threads.get`](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.threads/get)

Вызвать `gmail_inbox.execute(subject, client, operation, args, resolve=resolve)` из текущего авторизованного вызова Core. Резолвер проверяет разрешение именно этого клиента на операцию и возвращает актуальный `Binding` с идентификатором соединения, поколением grant, подтверждённым почтовым адресом Gmail, действующими scope и серверным токеном. При отзыве он возвращает `None`. Почтовый адрес и токен берутся только из доверенной привязки. Право сверяется до и после каждого GET. Для операций достаточно действующего `gmail.metadata`. Также поддерживаются другие scope, которыми Google уже разрешил эти GET, при наличии разрешения Core на чтение. [Google OAuth scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)

```sh
python3 -B -m unittest -v home.tests.test_gmail_inbox
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```

Проверки используют изолированный провайдер и действующий JSON-RPC клиент Home с двумя независимо разрешёнными клиентами Core. Для живой приёмки действующий владелец PR35/Core регистрирует операции и подключает резолвер существующего Google OAuth-соединения того же subject/client. По уже действующему согласию он проверяет один список и одну выбранную цепочку. Согласие и результаты живого чтения пока отсутствуют в доказательствах A13.
