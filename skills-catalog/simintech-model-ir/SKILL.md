---
name: simintech-model-ir
description: "Use when the whole SimInTech model must be understood without reading XML: load_model, model_ref snapshots, file .xprt and convert_project for .prt, live path='' via SaveProjectXML, manifest, exact graph queries, functional influence, semantic coverage, block contracts and build_and_verify(SystemSpec) verdicts. Covers coverage, unknown and partial semantics."
---

# Model IR: полная модель вне контекста

## Когда применять

- модель большая и читать `.xprt` в контекст нельзя;
- нужны точные ответы по всей системе: связи, пути, циклы, сравнение версий;
- нужно понять, что парсер не разобрал, а не принять `unknown` за пустое множество;
- нужно собрать систему по `SystemSpec` и получить вердикт по фактической модели.

Не разбирайте `.xprt` и `.prt` самодельно. Полная модель живёт в снимке
сервера, агенту выдаются паспорт и точные ответы.

## Порядок

```
doctor(connect=False) -> load_model -> get_model_manifest -> query_model
                      -> build_and_verify(spec=SystemSpec(...)) -> simulate
```

Краткое руководство сервера: `simintech://guides/model-ir`. Полные описания
инструментов: `simintech://tools/<name>`. Режим исполнения и честные статусы
маршрутов проверяйте пассивно через `doctor(connect=False)` и
`simintech://capabilities` (машинно: `simintech://capabilities/json`).

`build_and_verify` нужен, когда модель строится по спецификации. Для анализа
уже открытого проекта достаточно цепочки `load_model -> manifest -> query_model`.

## 1. load_model

```
load_model(path="", sources=None, strict=False)
```

- `path=""` читает текущий проект живым COM-путём: `.xprt` снимается
  `SaveProjectXML` без запуска расчёта. Проект должен быть открыт, режим
  должен разрешать COM; это не файловый путь.
- Для готового `.xprt` в каталоге результатов вызывайте
  `load_model(path=...)`: файловый маршрут работает без COM и разрешён в
  строгих режимах. Источник выбирается по расширению: `.xprt`/`.xml`,
  `.txt` (`savemodeltofile`), `.topology`/`.tsv`.
- `.prt` напрямую не разбирается. Сначала выполните `convert_project` в
  явный разрешённый выходной путь: `output_path` у `convert_project` - путь к
  файлу (не каталог), результат должен лежать вне исходного дерева (запись в
  каталог исходника запрещена, а если `output_path` не указан, файл создаётся
  в каталоге результатов `SIMINTECH_OUTPUT_DIR` с расширением, противоположным
  исходному). Для пары `convert_project` -> `load_model(path=...)` выбранный
  `output_path` обязан быть файлом внутри каталога результатов
  (`SIMINTECH_OUTPUT_DIR`): `load_model(path=...)` разрешает чтение только
  там. Перед запуском `convert_project`
  проверяет свойства копии проекта (`audit_project_outputs`) и отклоняет
  абсолютный или сетевой путь в свойствах проекта вне разрешённых корней
  задания (например, абсолютный путь в каталоге результатов) с
  `PathPolicyError`: внутренние выходы проекта офлайн-копии должны быть
  относительными путями внутри копии (или внутри каталога задания). Это же
  требование действует для
  `run_project_file`. Затем передайте полученный `.xprt` в
  `load_model(path=...)`. `convert_project` идёт через CLI на копии проекта;
  его результат независимо проверяется парсером, а CLI-маршрут до живой
  Windows-пробы остаётся `unverified`.
- `sources` для текущего проекта: `xprt` (по умолчанию), `model_text`,
  `topology`. `.xprt` первичен; текст и топология идут контуром, сдвигают
  модельное время и служат сверкой. Для файла источник выводится из
  расширения; несовпадающий `sources` даёт отказ.
- `strict=True` превращает расхождение источников в отказ, а не в запись
  `discrepancies`.

Ответ содержит `model_ref`, `model_hash`, `content_hash`, `ir_schema`,
`sources`, `source_name`, счётчики, покрытие, первые расхождения, подсказки
и компактную секцию `semantics`: объекты с поведением, утверждённые строки,
зависимости, причины неизвестности и `pilot_scope`. XML, скрипты и полные
значения свойств не возвращаются.

### model_ref

`model_ref` - непрозрачный снимок в памяти, вид `mir1.<hash>.<generation>.<seq>`.
Сервер держит не больше двух снимков.

- после правки проекта или смены проекта старый `model_ref` устаревает;
- вытесненный снимок становится неизвестной ссылкой;
- в обоих случаях нужен новый `load_model`, а не догадка о содержимом.

Не сохраняйте `model_ref` в заметках между правками: он не переживёт изменение
проекта.

### model_hash и content_hash

- `model_hash` совпадает со `structure_hash`: хеш канонической структуры
  (контейнеры, объекты, классы, порты, провода, границы субмоделей и связи
  памяти). Он отвечает на вопрос «та же ли структура», но не различает
  смену значения или геометрии.
- `content_hash` включает структуру и содержимое: свойства, скрипты и их
  хеши, геометрию точек, портов и проводов, скрипты страниц. Правка
  параметра или скрипта меняет `content_hash`, даже когда `model_hash`
  остался прежним.
- Записи `record_experiment` привязаны к обоим хешам: после изменения
  `content_hash` прежняя запись к новому снимку не применяется. В
  свидетельстве называйте оба хеша.
- Устаревание: проектный снимок (`path=""`) живёт в поколении сессии и
  устаревает после любой правки или смены проекта, а вытесненный снимок
  становится неизвестной ссылкой. Файловый снимок (`path=...`) не привязан
  к проекту, но не заменяет живое состояние проекта в памяти.

### Рабочая ревизия и кэш файла

Для файла, подтверждённого как рабочая ревизия (например, после
`convert_project`), сервер хранит `origin_path`, `revision` и
`content_hash`; `revision` объединяет хеш содержимого и манифест
зависимостей. Если такой подтверждённый кэшированный снимок выбран,
`load_model(path=...)` возвращает в `hints` согласование с рабочей
ревизией (`revision`, `content_hash`) и явную пометку `live=unverified`.
Для обычного чтения файла с диска такого согласования нет: не считайте
предупреждение о ревизии/хеше признаком любого файлового снимка.

При изменении или исчезновении исходного файла (`origin`) либо его
зависимостей (sidecar-файлы, субмодели, конфигурация) кэш инвалидируется,
и файл читается заново. Дисковое состояние (`WorkingRevision`, `status`,
`doctor`) не равно живому проекту: оно показывает последнюю рабочую
ревизию с `live=unverified`, пока COM не опрошен.

### Покрытие

Смотрите `coverage` раньше списков:

- `source_status`: `ok` или `partial`;
- `unresolved_ends`, `unresolved_branches`: концы и ветви, которые не удалось
  разрешить;
- `unconnected_ends`: нормальные висячие концы, не потеря;
- `unknown_object_types`, `external_submodels`: что не входит в известную
  модель;
- `skipped`: что пропущено и почему.

`partial`, `unknown` и `not_evaluated` не означают пустое множество. Если
покрытие частичное, вердикт `passed` по структуре не доказывает полноту.

## 2. Паспорт

```
get_model_manifest(model_ref, budget_tokens=3000, focus="")
```

Markdown-паспорт в бюджете 2000..5000 токенов. Разделы: `Header`, `Coverage`,
`Structure`, `Classes`, `Signals`, `Hot nodes`, `Contracts`, `Discrepancies`,
`Semantics` (если помещается в бюджет), `Omitted`. `focus` оставляет
выбранный раздел плюс заголовок и покрытие. `Omitted` называет, что не
поместилось: это не пустой раздел.

Паспорт строится кодом. Не просите агента писать паспорт по прочитанному XML.

## 3. Запросы к графу

```
query_model(model_ref, query, arguments={...})
```

| Запрос | Аргументы | Когда нужен |
|---|---|---|
| `inspect_node` | `node` | контракт одного объекта или порта |
| `find_objects` | `query`, `class_name`, `kind`, `limit` | поиск объектов |
| `trace_signal` | `signal`, `direction`: `forward`/`backward`/`both`, `max_depth` | распространение сигнала |
| `ancestors` | `node`, `max_depth` | источники влияния |
| `descendants` | `node`, `max_depth` | потребители влияния |
| `find_path` | `src`, `dst`, `max_length` | цепочка между объектами |
| `find_cycles` | `max_cycles` | обратные связи |
| `check_connections` | нет | висячие входы, несколько драйверов, неразрешённые концы |
| `compare_models` | `other_ref`, `include_geometry` | сравнение двух снимков |
| `validate_invariants` | `invariants` | инженерные инварианты |
| `list_discrepancies` | `severity`, `code`, `limit` | расхождения источников |
| `coverage` | нет | покрытие снимка |
| `influence` | `target`, `max_depth`, `include`, `max_items` | какие входы действительно влияют на выход |
| `semantic_coverage` | нет | семантическое покрытие с `by_class` и причинами |

Ответ несёт `scope`, `model_hash`, `evidence`, `unknown` и `truncated`.
`unknown` означает, что ссылка не разрешена, а не что связей нет.
`truncated` означает, что ответ обрезан: увеличьте лимит или сузьте запрос.

`find_cycles` не является ошибкой. В динамической системе обратная связь
ожидаема; вердикт даёт контракт конкретной модели, а не наличие цикла.

`compare_models` сравнивает структуру; геометрия включается только
`include_geometry=True`. Для двух версий сначала сделайте два `load_model`.

### Функциональная семантика

`influence` отвечает, какие входы влияют на выход, а не какие объекты
структурно достижимы. Аргументы: `target` (порт или объект), `max_depth`,
`include`, `max_items`.

- `hops` хранят `kind`, `condition`, `state` и `evidence` каждого перехода;
  общий `kind` не подменяет типы.
- `kind`: `unconditional`, `conditional`, `control`, `stateful`, `script`,
  `unknown`. `control` идёт отдельным элементом и не смешивается с
  выбранным значением.
- `evidence.status`: `contract` только для измеренного отношения или
  утверждённой строки; `preliminary` даёт `not_established`. `observed` в
  `influence` не появляется.
- `known_absences` - отдельный список, не `items`; отсутствие с
  `claim`/`derived` выдаётся только из утверждённой строки, `measured` -
  всегда.
- объект с непустым скриптом остаётся `script/object_script`, даже если у
  класса нет зависимостей; структурный путь не доказывает влияние.
- внутренний `unknown` на границе субмодели понижает зависимость значения,
  но не отдельную `control`: известен факт управления, не ветвь.

`semantic_coverage` отдаёт полный словарь: `objects_with_behavior`,
`objects_with_approved_behavior`, `objects_unknown` по причинам,
`dependencies_known`, `known_absences_total`, `pilot_scope_counts` и
`by_class`. Причины: `class_unknown`, `object_script`, `script_defined`,
`external_submodel`, `behavior_unknown`, `unapproved`.

## 4. Контракты блоков

`query_model(check_connections)` добавляет в `evidence.contracts` оценку портов
по реестру 958 классов:

- `fixed` и `nport`: порты проверяются, статус `evaluated`;
- `portnames`: порты задаёт значение `PortNames` экземпляра, образец реестра
  не эталон, поэтому `not_evaluated` с причиной `portnames_instance_defined`;
- `submodel` и `unknown`: `not_evaluated` с причиной.

`query_model(validate_invariants)` с инвариантом `contract_ports_match`
заменяет общий `not_evaluated` результатом реестра. Для `portnames` результат
остаётся `not_evaluated`, а не `passed`: это честно.

Свойства и порты одного класса:

```
simintech://blocks/contracts/<класс>
```

Сводка покрытия реестра:

```
simintech://blocks/contracts
```

Полный дамп реестра в контекст не выводится.

## 5. build_and_verify

```
build_and_verify(spec=SystemSpec(...), project_hint="model", end_time=None,
                 new_project=True, layout=True, fit_sizes=True, max_items=50)
```

`SystemSpec` - декларативная спецификация системы:

- `schema: "system-spec/1"`;
- `blocks`: `name`, `class`, `props`, `ports`, `portnames`, `subsystem`;
- `wires`: `src` и `dst` в форме `блок:out:N` и `блок:in:N`;
- `invariants`, `requirements`, `assertions`;
- `verification_profile`: `readback`, `simulate`, `tolerance`,
  `check_geometry`, `build_strategy="auto"`;
- `provenance`.

`ports` - подсказки `inputs`/`outputs` для проверки, а не команда создать
порты. `portnames` - поле записи для порт-блоков и ячеек памяти; то же имя в
`props` переносится в поле только у portnames-классов. Схема строгая:
неизвестные поля верхнего уровня и блока, опечатки в `ports` и
неподдержанный профиль отвергаются до COM.

Порядок работы инструмента:

1. компиляция спецификации: классы, свойства, имена, концы проводов,
   самопетли, инварианты, требования и assertions; ошибки собираются все за
   один вызов;
2. сборка как `ModelSpec`: блоки и субмодели текстом, верхнеуровневые провода
   через `connect`, подгонка размеров и раскладка;
3. readback фактического `.xprt` без запуска расчёта;
4. сверка объектов, классов, портов, проводов, вложенных субмоделей и
   инвариантов;
5. отчёт с вердиктом.

### Вердикт

- `failed`: хотя бы одно расхождение;
- `partial`: есть `unknown` или `not_evaluated`, но нет `failed`;
- `passed`: все запрошенные проверки прошли.

`partial` не равен `passed`. Расчётные `assertions`, `simulate`,
`check_geometry` и readback не через `.xprt` остаются `not_evaluated`.
Сейчас readback всегда идёт по `.xprt`.

`portnames`-класс без подсказок `ports` даёт `port_unknown` и `partial`:
порты задаются значением экземпляра. Чтобы проверить порты, задайте `ports`;
если точные порты не нужны, примите `partial` осознанно.

`contract_ports_match` для `portnames` остаётся `not_evaluated` по той же
причине.

### Отчёт

Отчёт содержит вердикт, имя спецификации, счётчики сборки, хеш модели,
покрытие, счётчики проверок, ограниченный список пунктов (сначала `failed`),
предупреждения сборки и подсказки. `max_items` ограничивает список, но не
счётчики и не вердикт.

`model_ref` не возвращается: сборка помечает проект изменённым, ссылка
устарела бы сразу. Для запросов к собранной модели вызовите `load_model`.

`new_project=True` по умолчанию строит чистую модель; при несохранённых
правках вызов отказывает, пока их не сохранить. `new_project=False` дополняет
текущий проект, и лишние объекты дадут расхождения.

Поля `contracts` и `signals` из расширенного плана в M3 не входят: схема их
отвергает, чтобы не терять молча.

## 6. Ограничения

- Живой приёмки на Windows в M3 не было: unit-набор и CI не заменяют прогон
  на SimInTech.
- Живые Windows-пробы P01-P05/P09/P12 не выполнялись: P0-пути файлового
  чтения `load_model(path=...)`, `convert_project` и кэша рабочей ревизии
  подтверждены unit-тестами и имитацией headless-процесса. Живой COM-путь
  `load_model(path="")`/`SaveProjectXML` и CLI-маршрут конвертации остаются
  `unverified`.
- Расчётные испытания assertions не реализованы; произвольный код не
  исполняется.
- `topology` не содержит геометрии, ветвей, свойств и скриптов; это сверка, а
  не замена `.xprt`.
- `.prt` не разбирается вручную; для интроспекции сначала `convert_project`,
  затем `load_model(path=...)`; интроспекция только инструментами сервера.

## Примеры

### Анализ текущего проекта (живой COM)

```
doctor(connect=False)
load_model()                         # model_ref, покрытие, расхождения
get_model_manifest(model_ref)        # паспорт в бюджете
query_model(model_ref, "find_objects", {"query": "ТПр"})
query_model(model_ref, "trace_signal", {"signal": "01Tp1_On",
                                        "direction": "both"})
query_model(model_ref, "check_connections")
```

После правки проекта или смены проекта повторите `load_model`: старый
`model_ref` устарел.

### Анализ файла без COM

```
doctor(connect=False)
convert_project(project_path="<каталог работ>/model.prt",
                output_path="<каталог результатов>/model.xprt")
load_model(path="<каталог результатов>/model.xprt")
get_model_manifest(model_ref)
query_model(model_ref, "find_objects", {"query": "ТПр"})
```

Готовый `.xprt` в каталоге результатов загружается сразу через
`load_model(path=...)`; для `.prt` сначала выполняется конвертация в
разрешённый выходной путь вне исходного дерева.

### Сборка и проверка

```
build_and_verify(spec={
  "schema": "system-spec/1",
  "name": "chain",
  "blocks": [
    {"name": "Step", "class": "Ступенька", "ports": {"outputs": ["y"]}},
    {"name": "Gain", "class": "Усилитель",
     "ports": {"inputs": ["u"], "outputs": ["y"]}},
    {"name": "Graph", "class": "Временной график",
     "ports": {"inputs": ["u"]}}
  ],
  "wires": [
    {"src": "Step:out:0", "dst": "Gain:in:0"},
    {"src": "Gain:out:0", "dst": "Graph:in:0"}
  ]
})
```

Если вердикт `failed`, читайте пункты `wire_missing`, `object_missing`,
`port_mismatch` и предупреждения сборки. Если `partial` из-за `port_unknown`,
добавьте `ports` или примите частичную проверку.

### Сравнение версий

```
one = json.loads(load_model(path="before.xprt"))
two = json.loads(load_model(path="after.xprt"))
query_model(one["model_ref"], "compare_models",
            {"other_ref": two["model_ref"]})
```

## Что не делать

- не читать `.xprt` целиком и не пересказывать XML вручную;
- не считать `unknown`, `partial` и `not_evaluated` пустым множеством или
  успехом;
- не выдавать структурную достижимость за функциональное влияние;
- не смешивать `control` с зависимостью передаваемого значения;
- не считать `preliminary`-строку утверждённой;
- не помещать `known_absences` в `items` и не выдавать `observed` из
  `influence`;
- не переиспользовать `model_ref` после правки проекта;
- не путать `load_model(path=...)` (файл) с `load_model(path="")` (живой COM
  и `SaveProjectXML`), а дисковую рабочую ревизию с живым проектом;
- не считать согласование ревизии с кэшем признаком обычного файлового
  чтения;
- не ждать `model_ref` от `build_and_verify`;
- не передавать в `SystemSpec` поля `contracts` и `signals`;
- не заменять реестр контрактов энциклопедией классов в скилле.
