# P029 A29 · Поиск собственных файлов Google Drive по имени

`google_drive_search_owned_file_metadata` принимает `name_prefix` длиной 1–128 печатных символов. Пробелы имени сохраняются. Операция передаёт префикс как один экранированный литерал в условии Drive `name contains`, которое ищет начало имени файла. Провайдер получает фиксированный запрос к My Drive с условиями `'me' in owners` и `trashed = false`. Адаптер дополнительно сверяет префикс в полученном имени без учёта регистра. [Семантика запросов Drive](https://developers.google.com/workspace/drive/api/guides/ref-search-terms) · [Экранирование литералов](https://developers.google.com/workspace/drive/api/guides/search-files)

Как и в A15, `about.get` сверяет `user.permissionId` текущего токена с подтверждённой привязкой. В выдачу попадают только записи с `ownedByMe=true`, одним владельцем с тем же `permissionId`, `shared=false`, `trashed=false` и без `driveId`. Действующая привязка subject, client, resource, аккаунта, поколения и точного гранта на поиск сверяется вокруг каждого GET. Операция использует имеющийся `drive.metadata.readonly`. [Контракт A15](P029_GOOGLE_DRIVE_METADATA_CORE_R1.md) · [Свойства Drive File](https://developers.google.com/workspace/drive/api/reference/rest/v3/files)

Параметр `limit` принимает 1–100, по умолчанию 20. На вызов приходится один GET аккаунта и один GET страницы, каждый с пределом 1 МиБ. Результат включает только `file_id`, `name`, `mime_type`, `modified_time` и `size_bytes`, а также поля страницы `next_page_token` и `incomplete_search`. Для продолжения передайте `next_page_token` как `page_token` с тем же префиксом и лимитом. Пустая отфильтрованная страница может иметь продолжение. По найденному `file_id` существующая операция A15 заново проверяет собственность и видимость. [Drive files.list](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/list)

Владелец PR35/Core подключает операцию к штатным реестрам и точной политике грантов после подтверждения типизированной привязки Drive. Для приёмки нужен разрешённый поиск известного приватного файла по префиксу и чтение его метаданных по найденному ID. Тесты используют изолированный провайдер и гранты. [Работа владельца Core R6](https://github.com/lenar2/luch/pull/35#issuecomment-7440333130)

```sh
python3 -B -m unittest -q home.tests.test_google_drive_filename_search home.tests.test_google_drive_metadata home.tests.test_core_batch_catalog home.tests.test_core_native_read
PYTHONPATH="$PWD/home/app:$PWD" python3 -B home/tests/test_account_core.py
```
