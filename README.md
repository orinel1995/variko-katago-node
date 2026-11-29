# Variko KataGo Node

A standalone compute agent for KataGo analysis. The agent connects to a coordinator, executes
analysis requests, streams results, and applies resource limits configured by the machine owner.

**Status: local CPU and owner-reported target CUDA checks passed; extended acceptance pending.** The Python
agent, shared subprocess bridge, resource policy, reference coordinator, CLI, host bootstrap,
setup wizard and read-only doctor are implemented. Real CPU setup, local reference pairing and
analysis now have runtime evidence. Dev-site browser pairing, WSS and real CPU work also passed;
production integration, SSH and extended device checks remain pending.

Node **0.2.0** adds a pinned first-install KataGo/model download, short mandatory real check,
optional comparative calibration and independent browser-confirmed site bindings. Pairing protocol
**1.0.0** lives in [protocol/pairing/v1](protocol/pairing/v1/README.md); compute protocol stays 1.0.0.
Several bindings share one engine/model and one resource ceiling. Production Variko integration is pending.

The first delivery is independent of the Variko application. A local reference coordinator
exercises the public protocol; application integration remains a separate future gate (NODE-18).
CPU and GPU deployments use the same agent implementation.

## Локальная разработка без NVIDIA и Docker

Нативный CPU-путь, первоначальная настройка, однокомандная проверка регистрации и настоящих
расчётов, а также сертификат/HTTPS для dev-сайта при `DEBUG=True` описаны в
[инструкции локальной разработки](docs/local-development.md). На текущем dev-ПК уже подготовлен
`local/dev/node.toml`. Повторить проверку без сайта и production:

```powershell
.\.venv\Scripts\python.exe -m variko_katago_node check --real-engine --config local/dev/node.toml --scenario pairing
```

Тестовый сайт и подтверждение в этой проверке синтетические, движок — настоящий KataGo.
Проверяются карта владения, оценки нескольких позиций партии и промежуточные результаты с PV.
Реальная регистрация на сайте выполняется отдельно через HTTPS; `DEBUG=True` не отключает это
требование. `--dev-local` ограничивает всю установку числовыми loopback-адресами и сохраняет
проверку сертификата для HTTPS/WSS.

## Первый запуск на Windows 11 / RTX 3060 без сайта

Открой корень **полного репозитория** в PowerShell или Git Bash. Python на Windows для этого
маршрута не нужен. Первичная установка скачивает Docker-образ, зависимости, KataGo и модель;
после установки локальные проверки работают без сайта. Короткие GPU/container-прогоны уже имеют
evidence от владельца; расширенные проверки перечислены в acceptance ledger.

1. **Проверь окружение.** Doctor только читает состояние и показывает команды для обеих консолей:

   | Действие | PowerShell | Git Bash |
   | --- | --- | --- |
   | Понятные рекомендации | `.\setup.cmd -Doctor` | `./setup.sh -Doctor` |
   | Машиночитаемый отчёт | `.\setup.cmd -Doctor -Json` | `./setup.sh -Doctor -Json` |

   При отсутствии Docker и наличии WinGet предложена команда
   `winget.exe install --exact --id Docker.DockerDesktop --source winget --interactive`.
   Если WinGet отсутствует, doctor предлагает открыть официальный установщик. Установленный,
   но остановленный Docker предлагается запустить, Windows containers — переключить на Linux.

   Для отсутствующего WSL предлагается `wsl.exe --install --no-distribution`; установка WSL
   требует консоль **от имени администратора**. После нужной перезагрузки выполни
   `wsl.exe --update` и `wsl.exe --set-default-version 2`, включи в Docker Desktop
   **Settings → General → Use the WSL 2 based engine** и Linux containers. Команды подходят обеим
   консолям. Драйвер NVIDIA выбирается на официальном сайте по подсказке doctor; его наличие
   проверяется через `nvidia-smi.exe`. Команды установки doctor самостоятельно не выполняет.
   После установки открой консоль заново, запусти Docker Desktop и повтори doctor. Код возврата
   `2` означает, что окружение требует действий; `0` — необходимые признаки окружения обнаружены.
   При успехе doctor явно пишет `Host prerequisite check passed` и показывает две следующие
   команды: сборку образа и запуск мастера, отдельно для PowerShell и Git Bash.

   Источники: [Docker для Windows](https://docs.docker.com/desktop/setup/install/windows-install/),
   [GPU через WSL 2](https://docs.docker.com/desktop/features/gpu/),
   [команды WSL](https://learn.microsoft.com/en-us/windows/wsl/basic-commands).

2. **Запусти мастер установки.** PowerShell: `.\setup.cmd`; Git Bash: `./setup.sh`.
   Если образ ещё не собран командой из doctor, подтверди его сборку ответом `yes`.
   Мастер скачает закреплённые KataGo **1.16.5** и
   **b18-модель**, проверит SHA-256, выполнит короткий настоящий анализ и сохранит
   `local/node.toml`. На вопрос `Connect to a site now?` оставь поле пустым.
   Ожидаемый успешный статус: `locally_ready_disconnected`. Полная калибровка для этого не нужна.
   Если конфигурация уже существует, её замена требует явного `-Reconfigure`.
   При загрузке мастер отдельно показывает `artifact: engine` и `artifact: model`.
   Если скачивание прервалось, ошибка содержит `details.reason` и при наличии `http_status`;
   следуй рекомендации и повтори мастер. Проверенные файлы используются снова, незавершённые
   загрузки не заменяют рабочие файлы. TLS и проверка SHA-256 остаются обязательными.
   Linux AppImage запускается автоматически в режиме `--appimage-extract-and-run`:
   устанавливать FUSE или выдавать контейнеру дополнительные привилегии не требуется.
   При ошибке старта `details` показывает этап (`startup_action`), причину и код завершения,
   если он доступен; необработанный stderr и содержимое запросов не выводятся.

3. **Проверь обмен без движка, затем настоящий KataGo.** После успешной сборки образа
   синтетическая проверка одинакова в обеих консолях:

   ```text
   docker.exe run --rm variko-katago-node:gpu check --smoke
   ```

   Она использует искусственный процесс и не подтверждает работу KataGo/GPU.
   Расширенная проверка с настоящим движком, только локальным координатором и тестовыми позициями:

   PowerShell:

   ```powershell
   docker.exe run --rm --gpus all --mount "type=bind,source=$PWD,target=/workspace" variko-katago-node:gpu check --real-engine --config /workspace/local/node.toml --scenario device
   ```

   Git Bash — Windows-путь для bind mount и отключение преобразования Linux-путей в аргументах:

   ```bash
   MSYS_NO_PATHCONV=1 docker.exe run --rm --gpus all --mount "type=bind,source=$(pwd -W),target=/workspace" variko-katago-node:gpu check --real-engine --config /workspace/local/node.toml --scenario device
   ```

   Сценарий проверяет выполнение заданий, параллельную работу через один процесс, адресную отмену,
   ограничения, разрыв соединения и восстановление. Сохрани итоговый JSON. Одновременно наблюдай
   `nvidia-smi.exe` в другой консоли: успешный анализ сам по себе не подтверждает использование
   GPU, а `real_gpu_verified` намеренно остаётся `false` до сопоставления с аппаратными данными.
   Если задания завершились раньше отмены/истечения lease, эти критерии остаются непроверенными.

4. **Позже запусти полную настройку производительности.** PowerShell:
   `.\setup.cmd -Calibrate`; Git Bash: `./setup.sh -Calibrate`.
   Для повторного измерения с сохранением рекомендации добавь `-Apply`.
   Каждый вариант получает прогрев и три измеряемые серии 19x19 в одном процессе;
   скорость считается по суммарной работе этих серий. Прогрев учитывается отдельно.
   Базовый профиль работает без этой процедуры. Во время проверки оцени также отзывчивость ПК.

5. **Подключи сайт, когда его интеграция будет готова.** PowerShell:
   `.\setup.cmd -Bindings add -Site https://site.example.test`; Git Bash:
   `./setup.sh -Bindings add -Site https://site.example.test`. Замени пример адресом своего сайта.
   После подтверждения привязки и проверочного задания постоянный запуск:
   `.\setup.cmd -Run` / `./setup.sh -Run`. Без сайта используй локальный `check`.

Для CPU-пути добавь `-Cpu`; он использует отдельный CPU-образ и настоящий CPU KataGo.
Подробности и альтернативный запуск через Python: [operator guide](docs/operator-guide.md).

## Обновление контейнера после изменений репозитория

Launcher собирает образ автоматически только при отсутствии его тега. После `git pull` существующий
образ нужно **пересобрать явно**. Команды ниже выполняются из корня репозитория и одинаковы
для PowerShell и Git Bash:

```text
git pull --ff-only
docker.exe build -f deploy/Dockerfile.gpu -t variko-katago-node:gpu .
docker.exe run --rm variko-katago-node:gpu check --smoke
```

Продолжай к следующей команде только после успешного завершения предыдущей.
**Точка в конце команды `build` обязательна**: она задаёт текущую папку как контекст сборки.
Docker использует кэш неизменённых слоёв; изменённый код устанавливается в новый образ.
См. [правила кэша Docker](https://docs.docker.com/build/cache/invalidation/).
Для CPU замени Dockerfile на `deploy/Dockerfile`, тег — на `variko-katago-node:cpu`.

Если постоянный узел уже запущен, **перед обновлением** останови его в другой консоли:
`docker.exe stop --time 15 variko-katago-node` (либо Ctrl+C в консоли запуска), дождись остановки.
После пересборки повтори настоящий локальный `check --real-engine` из инструкции выше.
Затем, при наличии привязки к сайту, запусти новый контейнер: Git Bash — `./setup.sh -Run`,
PowerShell — `.\setup.cmd -Run`. Обычный `docker restart` оставляет контейнер на прежнем образе.
Для локальных проверок без сайта постоянный `-Run` не требуется.

Конфигурация, привязки и скачанные engine/model находятся в смонтированном каталоге `local/`
на ПК и сохраняются при пересборке. Повторно проходить мастер настройки не нужно.
Пересборка обновляет код узла; управление версиями KataGo и пулом моделей остаётся отдельной задачей.

Normal setup downloads the pinned baseline (KataGo 1.16.5 + b18 model) from upstream as an explicit
part of installation. It does not require full calibration. At completion it always prints how to
start normal run and full tuning later. `setup --manual` retains the advanced existing-file path.
No general model pool/engine-update manager is implemented; those remain separate requirements.

```text
variko-katago-node setup --site https://site.example.test
variko-katago-node bindings list
variko-katago-node bindings add --site https://site.example.test
variko-katago-node bindings revoke 1 --offline
variko-katago-node run
variko-katago-node calibrate
```

Replace the synthetic site address with your operator-selected site. The browser owns login and
approval; the node never receives site passwords/cookies/account identity. The URL/code is shown
for manual opening. Approved enrollment is not reported as execution verification until a matching
site-issued compute result and receipt succeed; missing APIs have an explicit pending stage.
See [integration handoff](docs/pairing-handoff.md) for commands, schemas and remaining site work.

For local Python development:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.lock
.\.venv\Scripts\python -m pip install --no-build-isolation -e .
.\.venv\Scripts\python -m pytest -q tests
.\.venv\Scripts\python -m variko_katago_node check --smoke
```

Smoke uses an explicitly synthetic subprocess and loopback WebSocket. For real KataGo use
`check --real-engine --config local/node.toml`; `--scenario device` adds fault/restart measurements.
Real checks require operator-selected engine/model files and their SHA-256, with no fake fallback.

## Documentation

- [Development launch and context handoff](docs/development-handoff.md)
- [Design and ownership](docs/design.md)
- [Implementation plan](docs/implementation-plan.md)
- [Acceptance criteria and evidence](docs/acceptance.md)
- [Decisions and environment requirements](docs/decisions.md)
- [Windows 11 GPU preparation and acceptance](docs/windows-gpu.md)
- [Self-service setup requirements](docs/setup-wizard-requirements.md)
- [Install, configure, doctor, start/stop/pause](docs/operator-guide.md)
- [Executable target-machine acceptance](docs/device-acceptance.md)
- [Packaging, licenses and consumer pins](docs/distribution.md)
- [Protocol 1.0.0 and corpus](protocol/README.md)

## Implemented local capabilities

- A persistent KataGo analysis process shared by concurrent requests.
- Progressive results, final results, targeted cancellation, and truthful execution metadata.
- Local resource profiles, admission control, pause, and an execution watchdog.
- An outbound connection with reconnection and session fencing.
- Optional SSH transport initiated by the compute machine; no static home IP is required.
- A synthetic coordinator and conformance tests that require neither a production service nor a GPU.

Account permissions, provider selection, and application queues belong to the coordinator.
The agent does not require application source code or database credentials.

## License and distribution

The source is licensed under [MIT](LICENSE). KataGo binaries and model weights are not included.
Their distribution and attribution requirements will be recorded before release artifacts are
published.

The first real GPU target is Windows 11 with an NVIDIA GeForce RTX 3060 and 12 GB GDDR6.
Docker is not installed on that target yet. The intended container deployment uses Docker Desktop
with its WSL 2 backend; setup and device acceptance remain separate from protocol development.
