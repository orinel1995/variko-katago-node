# HumanSL для вычисления ходов бота: handoff агенту разработки

Статус: спецификация будущей реализации, **не реализовано и не проверено** этим документом.
Дата: 2026-12-02. ID: `NODE-BOT-MODEL`. Основа аудита: публичный checkout `b89d153`, node 0.2.0,
compute protocol 1.0.0, KataGo 1.16.5. Документ самодостаточен для подготовки плана и
реализации требований BM-01–07. В текущей задаче создано только это ТЗ; package publication
и изменение работающих установок относятся к отдельному эксплуатационному этапу.

## Результат и граница ответственности

Добавить проверяемую поддержку HumanSL через существующий JSON Analysis Engine. Сохранить
обычную RL-модель главным источником анализа, оценки позиции и ownership. HumanSL является
дополнительной моделью для распределения человеческих ходов выбранного профиля.

Координатор выбирает доступный комплект моделей и профиль, авторизует запрос, ведёт очередь,
сэмплирует/выбирает ход и применяет политику паса и сдачи. Игровая система владеет правилами,
очередью игроков, часами, результатом и принятием хода. Node выполняет вычисление позиции и
возвращает результаты. Ни матч, ни аккаунт, ни цвет игрока не становятся владельцами процесса.

Два бота одного уровня могут послать два независимых запроса с одинаковым `humanSLProfile`.
Профиль не является execution ID, ключом единственного активного запроса или идентификатором
пользователя. Существующие request/attempt/session identities сохраняют изоляцию.

Не входят: GTP/genmove, игровой сервер, bot AI с собственной стратегией выбора, калибровка
рейтингов серверов, новый broker, процесс на каждый ранг, автоматическая загрузка из remote
assignment, общий model pool/update manager, обход локальных лимитов. Общий model pool уже
описан отдельно в [managed-runtime-requirements.md](managed-runtime-requirements.md).

## Что существует сейчас

| Владелец | Реальное поведение и пробел |
| --- | --- |
| `src/variko_katago_node/config.py` | `EngineConfig` содержит `human_model` и `human_model_sha256`; `command()` запускает `analysis -model …` и добавляет `-human-model …`. `from_dict()` требует парность path/hash, `verify_engine_files()` проверяет оба файла. Нет доказательства согласованности с resource capability. |
| `engine/__init__.py` | `Engine.start()` проверяет `query_version` на 1.16.5 и непустой `query_models`, сохраняет raw model records. Этого недостаточно для проверки ролей RL/HumanSL и безопасного публичного manifest. Все пути в этой таблице после первой строки относительны `src/variko_katago_node/`. |
| `resources/__init__.py` | `Policy.human_model` — ручной bool; `Resources.capabilities` публикует его. Admission проверяет overrides, required outputs и один `Policy.model`. Наличие файла, успешная загрузка и флаг policy пока не связаны. |
| `agent/__init__.py` | `Agent.attach()` посылает capabilities и engine identity; `Session.forward()` проверяет наличие required outputs. Сохраняются targeted cancel, lease и session fencing. Нужна проверка формы HumanSL output, а не только наличия ключа. |
| `onboarding/catalogue.json`, `baseline.py`, `quick.py` | Начальная установка закрепляет KataGo 1.16.5 и RL b18, сохраняет `resources.model` как RL SHA-256. HumanSL не устанавливается и не квалифицируется этим потоком. |
| `onboarding/artifacts.py`, `storage.py`, `wizard.py`, `doctor.py` | Уже есть явное HTTPS/hash-verified скачивание, atomic config save и диагностика. Advanced wizard спрашивает основной model; doctor не доказывает загруженную HumanSL readiness. Расширять этих владельцев. |
| `pairing/runtime.py`, `pairing/ownership.py` | Несколько bindings используют один runtime/resource owner; engine restart создаёт новый процесс. Повторная квалификация комплекта должна пройти и этот путь. |
| `tools/generate_protocol.py`, `protocol/v1/`, packaged `protocol/` | Уже описаны `humanSLProfile`, HumanSL search overrides, `humanPolicy`, `humanPrior`, human value fields. Generated copies и pins принадлежат generator; вручную их не править. |

Настоящая task не должна сводиться к включению `human_model=true`: это позволяет объявить
неподтверждённую возможность, а обычный успех RL-запроса не проверяет HumanSL.

## Upstream baseline и выбранный способ

Использовать **RL `-model` плюс дополнительную `-human-model`**, существующий analysis process.
Замена основного RL-файла HumanSL не удовлетворяет задаче. Отдельный GTP/process adapter здесь
не нужен. Engine version не обновлять попутно.
Rules input сохраняет поддержку baseline 1.16.5: новые версии внешних rules-документов
не являются автоматическим расширением этого контракта. Игровую систему не привязывать
к примеру rules/default из node config; она передаёт выбранные rules явно.

Проверено по [Analysis Engine 1.16.5](https://github.com/lightvector/KataGo/blob/v1.16.5/docs/Analysis_Engine.md):
профиль передаётся как `overrideSettings.humanSLProfile`, `includePolicy=true` добавляет
`humanPolicy`; без смешивающих search overrides остальные оценки остаются основной модели.
`query_models` сообщает `usesHumanSLProfile` и `internalName`. Начальная поддерживаемая группа —
`rank_20k` … `rank_1k`, затем `rank_1d` … `rank_9d`; это профили имитации, не доказанные рейтинги бота. Больше search visits
или иная selection policy меняют силу. HumanSL value predictions имеют известные ограничения.
Документированные способы выбора хода/паса выполняет consumer, не node.

Источник весов — официальный [релиз HumanSL](https://github.com/lightvector/KataGo/releases/tag/v1.15.0),
файл `b18c384nbt-humanv0.bin.gz`. Этот старый релиз служит источником модели, не рекомендацией
откатить engine. Проверить источник, точный SHA-256, совместимость и условия распространения
перед добавлением pin; не выдумывать checksum и не объявлять вес проверенным по одному имени.
Веса не помещать в Git/пакет/образ без отдельного решения о распространении.

Наличие `rank_20k` не подтверждает 30k, профессиональные ранги, эквивалентность любому серверу
или точное соответствие силы выбранной метке. `preaz_*`, asymmetric profiles и `proyear_*`
не входят в начальный advertised support; их можно добавить отдельной квалификацией.

## Требования к реализации

### BM-01 — локальный комплект и включение

Сохранить текущий RL-only setup рабочим без HumanSL и без дополнительных скачиваний. Добавить
явное локальное включение дополнительной модели через существующие config/onboarding owners.
Переиспользовать HTTPS, size limit, SHA-256, temporary-file cleanup и atomic save. Загрузка и
активация — разные действия; assignment не принимает путь, URL, config args или команды установки.
Файл с неверным hash, незавершённое скачивание и неудачный check не заменяют рабочую конфигурацию.

Минимальная реализация поддерживает один активный набор: один основной RL и не более одного
дополнительного HumanSL. Не реализовывать общий pool ради этой задачи. Ранг меняется параметром
запроса, без повторного запуска процесса и без изменения глобального engine config.

### BM-02 — загруженные модели, readiness и identity

Ввести focused value-only owner квалифицированного комплекта; `cli.py` только связывает его
с существующими `Engine`, `Resources`, setup/check и runtime restart. До admission:

Для RL-only сохраняются штатная проверка RL и manifest без HumanSL capability; следующие
HumanSL-проверки применяются только к явно включённому дополнительному комплекту.

1. Проверить configured paths/hashes штатным config owner.
2. Сверить version и `query_models`: основной normal model и дополнительный HumanSL имеют
   ожидаемые роли/identity; непустой список или `usesHumanSLProfile=true` сам по себе недостаточен.
3. Выполнить короткую bounded synthetic probe с явным профилем и required `humanPolicy`, плюс
   RL output; проверить успешный terminal и форму данных. Startup probe использует тот же
   execution/resource механизм либо явно резервируемый startup permit, без второго scheduler.
4. Публиковать только квалифицированный immutable manifest: engine version, роли, проверенные
   artifact digests, безопасный internal model ID, список допустимых профилей и локальную
   версию manifest. Предлагаемый `bundle_id` — SHA-256 канонического role→artifact manifest;
   схема канонизации должна быть описана и проверена тестом.

Не передавать raw `query_models.name` как безопасную identity без нормализации: там возможен
локальный путь. В wire/doctor/log исключить paths, полный command/config, credentials и payload.
Artifact SHA из проверенного локального файла и внутренний model ID — разные факты, оба полезны.
После рестарта квалифицировать повторно до новой готовности. Hot swap модели при active work
не вводить. Ошибка явно настроенного HumanSL комплекта оставляет его неготовым; тихий запуск
RL-only вместо него запрещён. Возврат к RL-only возможен явной локальной reconfiguration.

### BM-03 — effective capabilities и admission

`human_model=true` означает реально загруженную, проверенную и разрешённую HumanSL возможность.
Старый config bool не может создавать её; effective capabilities — пересечение qualification
и локальной policy. Исправить противоречивые состояния config/policy явно, без мнимой readiness.

Проверять профиль по квалифицированному allowlist, required outputs и operator overrides до
приобретения permit. Неизвестный/отсутствующий необходимый профиль, несовместимая роль модели,
запрещённый override или unavailable HumanSL дают стабильный технический отказ. Не заменять
профиль ближайшим рангом, HumanSL policy обычной policy, веса другими файлами или поисковую
семантику reduced-budget эвристикой. Обычный RL request без HumanSL-параметров остаётся обычным.

Для HumanSL запроса coordinator использует существующие `includePolicy=true`,
`overrideSettings.humanSLProfile` и `required_outputs`, включая `humanPolicy`. Данные позиции,
rules, komi, history и side-to-move неизменны. Все влияющие на вычисление параметры входят
в consumer request identity; node не дедуплицирует разные requests по профилю или позиции.

### BM-04 — wire compatibility и выбор комплекта

Сохранить compute operation `analysis`. В 1.0.0 уже есть нужные query/output поля;
`hello.capabilities` и `hello.engine` — object-поля, но это не доказывает совместимость нового
содержимого с любым coordinator. Описать manifest и поддерживаемые профили в публичном контракте,
добавить synthetic fixtures и legacy-consumer compatibility tests. Не использовать `extensions`
для обязательного semantic model selector и не менять смысл старого `model` молча.

Предлагаемая минимальная граница: сохранить текущий `model` как identity основного RL slot,
а qualified bundle/профили объявить в hello. Обновлённый coordinator выбирает node по manifest
и закрепляет bundle за конкретной engine/session lifetime; профиль выбирает в query. Единственный
локально загруженный набор исключает request-time model switching. В 1.0.0 **нет отдельного
поля требуемого HumanSL hash**; consumer не должен считать RL `model` полной bundle identity.
Если нужен обязательный end-to-end exact bundle selector, несколько selectable bundles или
новое semantic assign field, сначала спроектировать версионированное расширение и consumer
migration: точная версия 1.0.0 сейчас проверяется строго. Не обещать такую гарантию через metadata.

Bundle неизменен внутри допущенной engine/session generation. При restart процесса или
смене набора (включая прежний RL hash с новым HumanSL) до readmission требуется новый
session/handshake: прежние выдачи завершаются/fenced, queued и повторно доставленные assignments
старой generation отклоняются. Coordinator должен выбрать новый manifest заново. Это условие
проверяется через reference consumer и реальный интегрирующий consumer; один новый hello
без прекращения старых выдач его не выполняет. Если текущая session boundary не обеспечивает
такое разделение, versioned exact bundle selector и consumer migration становятся обязательным
gate перед удалённым использованием HumanSL, а не необязательным улучшением metadata.

Generator остаётся единственным владельцем schema/catalogue/packaged copies/pins. Если shape
не меняется, не повышать wire version только ради запуска уже существующих опций; если меняется
обязательная семантика, не выдавать её за неизменный 1.0.0. Решение и evidence записать явно.

### BM-05 — результаты и сохранение RL

Для запроса без смешивающих search overrides сохранять семантику обычных RL `rootInfo`/
`moveInfos`, score/winrate и ownership. Начальный HumanSL сценарий использует профиль и
humanPolicy без weightful/blended search settings. `humanPolicy` — отдельный output,
не заменять им `policy` и не подменять им RL оценки. Если общий analysis contract допускает
blended overrides по operator policy, такой запрос сохраняет их в request/provenance и
не объявляется чистой RL-оценкой: смешивание может менять search predictions. Не вводить
тихую правку overrides ради сохранения вывода. Зафиксировать perspective через существующий
engine config; consumer не должен угадывать цвет по роли пользователя.

Проверять `humanPolicy`: конечные числа (boolean не число), ожидаемая длина
`boardXSize*boardYSize+1`, каждый элемент ровно `-1` либо в `[0, 1]`, pass slot последний.
Не перенормировать массив на node. В pinned 1.16.5 `-1` означает illegal entry; сумма
неотрицательных исходных вероятностей близка к 1, но обязательную проверку точного равенства
не вводить. При квалификации допустима диагностическая проверка суммы с обоснованным
допуском на float/JSON rounding. Основание: [NN normalization](https://github.com/lightvector/KataGo/blob/v1.16.5/cpp/neuralnet/nneval.cpp#L845-L888)
и [HumanSL serializer](https://github.com/lightvector/KataGo/blob/v1.16.5/cpp/search/searchresults.cpp#L2022-L2033).
`allowMoves`/`avoidMoves` ограничивают search, но не маскируют этот raw output; consumer обязан
сам применить ограничения запроса и проверить законность хода перед sampling/принятием.
После consumer-side фильтрации оставшаяся масса может быть меньше 1. Обновить fake-engine
fixtures. Required output проверяется на каждом требуемом final position;
missing/malformed output, `noResults`, предупреждение о неполной поддержке или engine failure
не становятся успешным human result. Стабильная ошибка не содержит raw engine text.

Протокол/decoder должны сохранять известные вложенные outputs без усечения. Node не выбирает
argmax, не сэмплирует, не удаляет pass, не решает resign и не возвращает выдуманный `chosenMove`.
GTP-only selection/resignation параметры не добавлять в analysis override allowlist.

### BM-06 — lifecycle и ресурсы CPU/GPU

Сохранить один warm process и один общий resource owner для bindings и типов задач. Две модели
занимают память даже при одном запросе: текущие CPU/GPU profiles не считаются квалифицированными
для нового набора без измерения. Не обещать тот же RSS/VRAM, latency или concurrency. CPU/CUDA
используют одну реализацию; меняются локальные пределы/артефакты, не протокол исполнения.

Reduction меняет только budget; requested/accepted/observed различаются. Targeted cancel,
lease expiry, disconnect, replacement session, reader/process failure и shutdown сохраняют
существующий cleanup. ACK не освобождает permit до terminal evidence. Late HumanSL output
не публикуется как результат successor request. Cancellation одного бота не отменяет другого,
даже если профиль и query совпали; process loss явно завершает затронутые attempts без retry
на другой модели. Restart не восстанавливает старую authority.

## Acceptance matrix и порядок проверки

Все критерии ниже **pending**. Названия новых тестов выбирает implementer, сохраняя владельца.
Synthetic default suite работает без сети, реального KataGo, GPU, весов и реальных credentials.

| ID | Owner / ближайший existing test | Обязательное evidence |
| --- | --- | --- |
| BM-01 | `config.py`, onboarding; `test_config_cli.py`, `test_baseline_setup.py`, `test_artifact_downloads.py`, `test_setup_regressions.py` | RL-only round trip; dual argv/hash; missing/hash/download/check failures; atomic preservation, explicit enable/disable, no remote activation |
| BM-02 | qualification + engine; `test_engine_startup.py`, `test_setup.py`, `test_connection_diagnostics.py` | Fake introspection с correct/wrong/missing/extra role, mismatched identity и fake flag; probe failures; no path leakage; deterministic bundle ID; restart requalification |
| BM-03 | resources; `test_resources.py` | Effective capability matrix; supported/unknown profiles, no-human/disabled cases, forbidden overrides, model mismatch; отказ не расходует permit; legacy RL admission |
| BM-04 | protocol/generator; `test_protocol.py`, `test_external_reference.py`, `test_packaging.py` | Query/outputs round trip, packaged/public drift, pins, legacy compatibility; restart/new HumanSL with same RL hash, stale queued assignments fenced; exact selector gate при недостаточной session boundary |
| BM-05 | engine/agent; `test_engine.py`, `test_agent.py` | RL+human outputs сохраняются; illegal/pass indexes, finite/shape validation, missing output/noResults/warning; чистая RL-семантика без blending и отдельный provenance при разрешённом blending |
| BM-06 | shared runtime; `test_resources.py`, `test_lifecycle_regressions.py`, `test_multi_binding_runtime.py` | Interleaved same-profile requests и разные profiles; no cross-result/cache contamination; targeted cancel/lease/reconnect/revoke/late final; shared cap и zero leaked permits |
| BM-07 | explicit real checker/reference device; `test_device_scenario.py`, `test_engine_memory.py`, `test_calibration.py` | Отдельный opt-in CPU run и отдельный GPU run с реально загруженными обеими моделями; profile alternation, pass/ordinary positions, cancel neighbour, restart; digests/backend/observed work/RSS/VRAM/latency; unavailable hardware остаётся pending |

Рекомендуемый порядок реализации: focused failing qualification/config tests → минимальный
loaded-bundle owner → effective capabilities/admission → result validation → onboarding и restart
seams → related tests → полный default gate один раз → opt-in hardware evidence. Существующий
fake engine расширить синтетическими mode/outputs, не делать его реальной нейросетью.

Обычные команды проверки после будущей реализации:

```bash
python -m pytest -q tests/test_config_cli.py tests/test_engine_startup.py tests/test_resources.py tests/test_protocol.py
python tools/generate_protocol.py --check
python tools/generate_pairing.py --check
python -m variko_katago_node check --smoke
python -m pytest -q tests
python -m ruff check .
python -m ruff format --check .
git diff --check
```

`check --smoke` остаётся synthetic. Existing `check --real-engine --config local/node.toml`
сам по себе не доказывает новую HumanSL поддержку: расширить его явным bundle scenario либо
добавить отдельный opt-in режим через того же владельца. Он не скачивает веса и не переходит
на fake engine. Оператор предоставляет уже проверенные local artifacts/config; synthetic
positions не содержат записей пользователей. Hardware status не выводить из одного config flag.

## Handoff и критерий готовности

До реализации сверить [design](design.md), [plan](implementation-plan.md),
[acceptance](acceptance.md), затем составить вертикальный implementation plan по IDs выше.
При реализации синхронизировать затронутый публичный contract, operator instructions и acceptance
ledger; этот документ не заменяет их и не объявляет их текущие pending gates закрытыми.

В отчёте указать code/tests/evidence на каждый BM-ID, wire compatibility decision, новые
model/source/license pins, оставшиеся device/consumer gates и влияние на ресурсы. Отдельно
проверить adversarial cases: ручной bool при отсутствующей модели; stale manifest после restart;
HumanSL output от другого attempt; незаметная замена RL; ошибочная rank calibration; утечка
локальных путей; освобождение permit по cancel ACK. Если consumer ещё не использует manifest,
это отдельная незакрытая integration acceptance, а не доказанная игра бота.
