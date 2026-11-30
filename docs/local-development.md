# Local CPU development

Goal: run this public node on the development PC, enroll with a local site and execute real
KataGo analysis without NVIDIA, Docker, production access or application CI/CD.

The native Python 3.12+ CPU path reuses the existing baseline installer, engine, resource owner
and binding supervisor. A separate `local/dev/node.toml` keeps development credentials and paths
apart from the home-PC installation. `setup --dev-local` explicitly persists
`connection.dev_local = true`. All site origins and direct compute endpoints must then be numeric
loopback (`127.0.0.1`, `[::1]`), including HTTPS/WSS. HTTP is an explicit local-only exception for
the reference harness or a cooperating dev API, not a way to override a site's HTTPS gate. Production remains
HTTPS/WSS with certificate verification; redirects remain forbidden. No protocol fields or
versions change. This is a native-host workflow: container loopback is a different host.

The existing reference site gains an explicit loopback HTTP mode for reproducible checks. Its
approval is synthetic and proves neither application login nor real Variko integration.

Implementation and acceptance matrix (execute sequentially, focused failing test first):

| Step | Acceptance | Verification |
| --- | --- | --- |
| 1 | HTTP requires explicit opt-in; names, LAN addresses, credentials, redirects and foreign confirmation URLs rejected | `tests/test_local_development.py` URL and real HTTP tests |
| 2 | Setup saves mode; doctor reports it without writes; resume/status/revoke/run reuse the same policy | Setup, persisted-client and binding-supervisor tests |
| 3 | Local reference enrollment, receipt, reconnect and work use the existing shared engine/resources | Real loopback integration tests with fake subprocess, then explicit real CPU run |
| 4 | Baseline CPU setup and real analysis run on this PC; local site absence is reported honestly | Ignored sanitized runtime evidence; application acceptance remains pending |
| 5 | Operator has exact native commands, cleanup and dev-site requirements | README, CLI help, this runbook and acceptance ledger |

No system software is installed, no private checkout is accessed, and no remote writes are made.

## Нативный запуск на Windows

Из корня этого репозитория, в PowerShell. На текущем dev-ПК `.venv` и конфигурация уже готовы.
На чистом ПК сначала установи Python 3.12+ самостоятельно, затем:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m pip install --no-build-isolation -e .
.\.venv\Scripts\python.exe -m variko_katago_node setup --backend cpu --dev-local --config local/dev/node.toml --yes
```

Setup скачивает и проверяет закреплённые KataGo Eigen/CPU и модель b18, выполняет один настоящий
анализ и сохраняет конфигурацию после успеха. CPU-проба просит одно посещение; это проверка
работоспособности, её оценки не предназначены для содержательного анализа игры. Полная
калибровка необязательна. Уже существующую конфигурацию setup не перезаписывает: для осознанной
повторной настройки нужен `--reconfigure`.

Проверить весь локальный путь одной командой, без запущенного сайта:

```powershell
.\.venv\Scripts\python.exe -m variko_katago_node check --real-engine --config local/dev/node.toml --scenario pairing
```

Команда поднимает временный reference API/координатор на свободных loopback-портах, моделирует
подтверждение браузером, проверяет receipt и выполняет настоящим KataGo три синтетические задачи:
карту владения 9x9, оценки ходов 0/2 и поток результатов с PV. Все задания используют один движок
и общий resource manager. После проверки движок останавливается, временные credentials удаляются,
обычные привязки и конфигурация не меняются. Требуются два доступных слота для двух позиций;
одновременно запущенный обычный `run` нужно остановить. `application_integration=pending`
напоминает, что это не проверка настоящего сайта. `check --smoke` по-прежнему полностью синтетический.

Для отдельного долгоживущего reference API:

```powershell
.\.venv\Scripts\python.exe tools/pairing_reference.py --dev-local --port 8001 --auto-approve
```

В другой консоли: `bindings add --config local/dev/node.toml --site http://127.0.0.1:8001`, затем
`run --config local/dev/node.toml` через тот же `.venv\Scripts\python.exe -m variko_katago_node`.
`--auto-approve` имитирует согласие пользователя и используется только для reference-стенда.

## HTTPS для dev-сайта при DEBUG=True

`8443` — выбранный порт TLS-входа, пока HTTP/ASGI backend занимает `127.0.0.1:8000`.
Он не зафиксирован протоколом и не входит в сертификат. Если backend сам обслуживает TLS,
используй его HTTPS-адрес напрямую и пропусти прокси. Дальнейший пример рассчитан на Windows,
браузер и нативный CPU-узел на одном ПК.

На текущем dev-ПК уже созданы `local/dev/tls/localhost.crt` и `localhost.key`, срок — 14 дней;
сертификат включает `127.0.0.1`, `::1`, `localhost`. Ключ защищён локальными ACL, оба файла
игнорируются Git. Сертификат не установлен автоматически в системное хранилище доверия.
На другом ПК при наличии OpenSSL создай собственные файлы (существующий ключ не перезаписывай):

```powershell
New-Item -ItemType Directory -Path local/dev/tls -Force
openssl req -x509 -newkey rsa:2048 -noenc -days 14 -keyout local/dev/tls/localhost.key -out local/dev/tls/localhost.crt -subj "/CN=127.0.0.1" -addext "subjectAltName=IP:127.0.0.1,IP:::1,DNS:localhost"
.\.venv\Scripts\python.exe -c "from pathlib import Path; from variko_katago_node.onboarding.storage import protect; protect(Path('local/dev/tls/localhost.key'))"
```

Для доверия браузера владелец может вручную импортировать **свой локально созданный** публичный
сертификат в хранилище текущего пользователя. Приватный ключ никуда импортировать не требуется:

```powershell
Import-Certificate -FilePath .\local\dev\tls\localhost.crt -CertStoreLocation Cert:\CurrentUser\Root
```

Это отдельное изменение доверия Windows, его мастер и приведённые проверки не выполняют.
При завершении dev-работ сертификат можно удалить из этого хранилища по его точному thumbprint
через `certmgr.msc`. Не используй публичные `tests/tls/*` как сертификаты своего сайта.
См. [Import-Certificate](https://learn.microsoft.com/en-us/powershell/module/pki/import-certificate).

В первой консоли запусти TLS-вход (новых Python-зависимостей не нужно):

```powershell
.\.venv\Scripts\python.exe tools/dev_https.py --cert local/dev/tls/localhost.crt --key local/dev/tls/localhost.key --port 8443 --upstream-port 8000
```

Он слушает только `127.0.0.1`, пересылает HTTP и WebSocket на локальный backend, удаляет входящие
forwarding-заголовки и выставляет собственный `X-Forwarded-Proto: https`. Обычный HTTP использует
один запрос на соединение, чтобы каждый запрос проходил эту обработку; WSS сохраняет Upgrade.
Ctrl+C останавливает прокси.

В настройках **сайта**, только для локального профиля, владелец должен включить доверие этому
прокси. В Django `DEBUG=True` сам по себе HTTPS не включает. Например, если env-флаг читается
через стандартный `os.environ`:

```dotenv
DEBUG=True
DEV_HTTPS=1
```

```python
import os

if DEBUG and os.environ.get("DEV_HTTPS") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"]
    CSRF_TRUSTED_ORIGINS = ["https://127.0.0.1:8443"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
```

`DEV_HTTPS` здесь — пример явного локального флага, а не встроенная переменная Django. Сам файл
`.env` Django автоматически не читает: используй существующий загрузчик окружения своего проекта.
Backend должен быть доступен только на loopback; доверять заголовку можно, когда прокси под твоим
контролем удаляет присланное клиентом значение. Production-настройки этим блоком не меняются.
Публичный узел не редактирует настройки приватного сайта.
См. [настройку Django](https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header).

Перезапусти backend, открой сайт как `https://127.0.0.1:8443` и авторизуйся именно на этом origin.
В новой PowerShell-консоли узла задай доверие сертификату и пройди регистрацию:

```powershell
$env:SSL_CERT_FILE = (Resolve-Path .\local\dev\tls\localhost.crt).Path
.\.venv\Scripts\python.exe -m variko_katago_node bindings add --config local/dev/node.toml --site https://127.0.0.1:8443
.\.venv\Scripts\python.exe -m variko_katago_node run --config local/dev/node.toml
```

Для Git Bash доверие задаётся как `export SSL_CERT_FILE="$(pwd -W)/local/dev/tls/localhost.crt"`;
интерпретатор — `./.venv/Scripts/python.exe`, остальные аргументы те же. Повторяй настройку
`SSL_CERT_FILE` в новой консоли. HTTPS и WSS используют проверку цепочки и имени хоста; отключения
TLS-проверки нет. [Доверие Python](https://docs.python.org/3.12/library/ssl.html#ssl.get_default_verify_paths).

Pairing/provisioning сайта должен выдавать прямой `wss://127.0.0.1:<порт>/<путь>`, доступный этому
ПК и обслуживаемый ASGI/WebSocket-сервером. Если он находится за этим же TLS-входом, используй
порт `8443`; для отдельного координатора нужен его собственный HTTPS/WSS-вход. HTTPS-регистрация
не делает автоматически безопасным отдельный WS-порт. В dev-local режиме удалённые адреса и SSH
отклоняются до открытия соединения. Для медленного CPU проверочное задание должно быть коротким:
например, 9x9, `maxVisits=1`, `maxTime=5`; общие локальные лимиты сохраняются.

## Необязательная настройка и состояние

Для потокового dev-анализа на медленном CPU на текущем ПК выбраны `max_visits = 10` и
`max_time = 30` в существующем разделе `[resources]` файла `local/dev/node.toml`.
Меняй только эти строки, сохраняя остальные настройки, модель и привязки. Перед изменением
останови процесс, после изменения запусти его с прежним конфигом и `SSL_CERT_FILE`.
Исходный профиль 100 посещений / 5 секунд иногда завершал эти позиции по времени до финального
ответа. Профиль 10 / 30 завершил настоящий потоковый запрос сайта: запрошено 500 / 30,
принято 10 / 30, наблюдено 10 посещений, `completed`, все слоты освобождены. Это выбранный
ограниченный dev-профиль, а не обещание производительности или глубины анализа для любого ПК.

Read-only: `.\.venv\Scripts\python.exe -m variko_katago_node doctor --config local/dev/node.toml --json`.
Полная настройка производительности после первого запуска:
`.\.venv\Scripts\python.exe -m variko_katago_node calibrate --config local/dev/node.toml --apply`.
Она не требуется для регистрации и выполнения заданий.

На текущем ПК CPU setup и автономный pairing/task-check выполнены. После настройки dev-сайта
HTTPS-регистрация и подтверждение браузером прошли, credentials сохранены, WSS-протокол согласован.
Первое задание сайта на 20 посещений / 2 секунды завершилось `timeout` с 2 посещениями. После
перезапуска координатора с пробой 1 посещение / 5 секунд настоящий KataGo вернул результат,
`completed`, одно наблюдённое посещение и освободил слоты. API сайта подтвердил
`verification=verified`; владелец подтвердил, что устройство в сети и доступно для выбора задания.
Обычный `run` поддерживает соединение после завершения мастера.

Повторная регистрация после отвязки может вернуть тот же непрозрачный `binding_id`. Узел создаёт
новую локальную запись после проверки актуальности нового binding token; оба credentials должны
быть свежими. Предыдущая авторизация атомарно закрывается, даже если локальный статус ещё не
успел заметить отзыв на сайте. История, installation ID и другие привязки сохраняются. Старые
результаты и операции отзыва не могут восстановить прежнюю авторизацию или отозвать новую.

Неудачная проверка не отключает дальнейший polling: сайт может выдать новое задание той же
привязке и подтвердить новый результат. После нового WSS-соединения локальный статус может быть
`verification_pending`, даже если сайт хранит прошлую успешную проверку: для подтверждения
текущей сессии нужен новый probe/receipt с её session/request/attempt. Повторная авторизация в
браузере и замена credentials для обычного переподключения не требуются.
