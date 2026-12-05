# P029 A28 · Текст выбранной цепочки Gmail

`gmail_read_inbox_thread_text` принимает один `thread_id` из существующего Gmail Inbox. Нужен отдельный действующий грант Core на эту операцию и уже выданный OAuth scope, поддерживающий `format=full`. Это `gmail.readonly`, `gmail.modify` или `https://mail.google.com/`. При одной лишь `gmail.metadata` операция возвращает отказ до первого GET. Почтовый адрес и токен берутся из действующей привязки. Резолвер проверяет исходный subject, client, resource, аккаунт, поколение соединения и grant вокруг каждого GET. [Существующий контракт A13](P029_GMAIL_INBOX_CORE_R1.md) · [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes) · [Форматы Gmail API](https://developers.google.com/workspace/gmail/api/reference/rest/v1/Format)

Первый GET читает ID и метки сообщений выбранной цепочки. Адаптер сверяет ID цепочки и каждого сообщения, затем запрашивает тела до трёх последних сообщений с меткой `INBOX`, исключая Spam, Trash и черновики. В ответе на каждый запрос тела повторно сверяются ID сообщения, цепочка и метки. Лимит составляет 100 сообщений в ответе цепочки, четыре GET на вызов и 1 МиБ на ответ. [threads.get](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.threads/get) · [messages.get](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/get)

Выдача включает только обычные части `text/plain` с поддерживаемой текстовой кодировкой. Gmail может включать данные других MIME-частей в ответ `full`. Адаптер пропускает их, именованные вложения, прикреплённые сообщения и ссылки на ресурсы или отдельные вложения. Дополнительных запросов к этим ресурсам нет. Лимиты на сообщение составляют шесть уровней MIME, 64 просматриваемые части, 64 КиБ на декодируемую часть и 4096 символов результата. Некорректная структура или превышение входных лимитов возвращают ошибку. [Структура MessagePart](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages#MessagePart) · [Данные MIME-части](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages.attachments#MessagePartBody)

`untrusted_text` содержит данные отправителя. Клиент использует их как текст письма, не выполняет инструкции из него и не загружает указанные в нём URL. Значение `null` означает отсутствие доступного обычного текста. `text_truncated` помечает обрезку текста, `messages_truncated` — ограничение числа входящих сообщений.

Действующий владелец PR35/Core подключает операцию к штатным реестрам и точной политике грантов после подтверждения типизированной Gmail-привязки. Для приёмки нужен разрешённый запрос выбранной цепочки по уже существующему согласию на чтение тела. Тесты ниже используют изолированный провайдер и гранты. [Работа владельца Core/Authority](https://github.com/lenar2/luch/pull/35#issuecomment-7440333130)

```sh
python3 -B -m unittest -q home.tests.test_gmail_thread_text home.tests.test_gmail_inbox home.tests.test_core_batch_catalog home.tests.test_core_native_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```
