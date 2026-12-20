# Каталог скиллов SimInTech

Доменные знания для ИИ-агента, работающего с SimInTech через MCP-сервер
(`simintech-mcp`) или библиотеку `simintech-api`.

Скиллы дополняют MCP-инструменты: инструменты дают **возможности** (создать
блок, соединить, запустить расчёт), скиллы — **знания** (какие имена свойств
реальны, где молчаливый отказ, как обходить ограничения COM API).

## Состав

| Скилл | Когда применять |
|---|---|
| `simintech-model-building/` | Создание и правка модели: блоки, связи, параметры |
| `simintech-model-ir/` | Анализ всей модели и проверка: паспорт IR, запросы к графу, функциональное влияние, семантическое покрытие, контракты, `build_and_verify` |
| `simintech-universal-workflow/` | Порядок работы с MCP: карта источников, копия модели, выбор источника, один эксперимент, доказательство |
| `simintech-simulation/` | Запуск расчёта, шаги, чтение сигналов |
| `simintech-language-core/` | Встроенный язык SimInTech: построение модели скриптом, декларативный текст, правила среды, классы вне COM |
| `simintech-langblock/` | Блок «Язык программирования»: шаблон и формат скрипта блока (порядок секций, порты, кодогенерация, чек-лист) |
| `simintech-library-curation/` | Регенерация каталога свойств блоков |

## Режимы исполнения и CLI без COM

MCP-сервер `simintech-mcp` P0 принимает режим исполнения
`SIMINTECH_MCP_BACKEND=auto|cli|file|com` (без переменной действует
переходный `com`) и `SIMINTECH_MCP_NO_COM=1`. Явный `auto` строгий: только
`verified` файловые, CLI и пассивные маршруты, COM запрещён. Режимы `cli` и
`file`, а также `NO_COM=1` запрещают COM до вызова; `file` дополнительно
запрещает запуск SimInTech. Диагностика `doctor(connect=False)` и `status`
пассивны и не поднимают `mmain.exe`, а `simintech://capabilities` и
`simintech://capabilities/json` (схема `simintech-capabilities/1`) показывают
фактические маршруты и статусы `verified`/`unverified`/`unsupported`.

Инструменты `convert_project`, `run_macro_file` и `run_project_file` работают
через `simintech_api.headless` без COM, на изолированной копии проекта.
Живые Windows-пробы P01-P05/P09/P12 не выполнялись: P0-пути подтверждены
unit-тестами и имитацией headless-процесса, а CLI-маршруты и live
COM-маршруты в отчёте возможностей остаются `unverified`. Каталог свойств
блоков разбирается из готовой выгрузки
`simintech-generate-catalog --xprt <файл> --out <выход>` без COM, Windows и
comtypes; снятие новой выгрузки является отдельной задачей с
`simintech-api[com]` и Windows.

## Что не вошло

`simintech-code-generation` (полный цикл генерации C/ST-кода) в исходном плане
предусматривался, но материала по нему в репозитории нет — писать скилл
пришлось бы целиком из общих соображений. Не добавлен сознательно; ограничения
трансляции **на уровне блока** — в `simintech-langblock/`, они опираются на
канон (`language/syntax.md`, `language/pitfalls.md`), а не на общие
соображения.

## Формат

Каждый скилл — каталог с `SKILL.md` (frontmatter `name`/`description` +
инструкции) и `manifest.yaml` (метаданные). Такой формат понимают Claude Code
и родственные агентские платформы.

## Достоверность знаний

Поведение COM API в этих скиллах описано по проверенным источникам из
[`simintech-code`](https://github.com/producedbysavant/simintech-code):
рабочему коду [`examples/`](https://github.com/producedbysavant/simintech-code/tree/main/examples),
карте методов
[`docs/reference/com_api_inventory.md`](https://github.com/producedbysavant/simintech-code/blob/main/docs/reference/com_api_inventory.md)
и [`REPORT.md`](https://github.com/producedbysavant/simintech-code/blob/main/REPORT.md).
Имена свойств из примеров при этом недостоверны (там ставили `xn`
«Сумматору», хотя такого параметра нет): источник истины по именам —
[`simintech_api/data/block_catalog.json`](https://github.com/producedbysavant/simintech-code/blob/main/simintech_api/data/block_catalog.json).

Знания о встроенном языке опираются не только на `simintech-code`: часть — из
справки вендора ([help.simintech.ru](https://help.simintech.ru/)), часть — из
живых замеров, часть — из ответов технической поддержки вендора. В
`verified_note` манифеста скилла сказано, что именно проверено, чем и когда, —
поэтому «проверено» там всегда можно перепроверить, а не поверить.

Знания Model IR опираются на спецификацию и код C1-C5 в
[`simintech-code`](https://github.com/producedbysavant/simintech-code) и на
M1-M3 в [`simintech-mcp`](https://github.com/producedbysavant/simintech-mcp):
`load_model`, паспорт, запросы к графу, контракты и `build_and_verify`.
Живой приёмки на Windows не было; статус и границы названы в
`simintech-model-ir/manifest.yaml`. Обновление P0 (режимы исполнения,
пассивная диагностика и CLI-инструменты без COM) подтверждено unit-тестами
и имитацией headless-процесса; живые Windows-пробы P01-P05/P09/P12 не
выполнялись, а CLI- и live COM-маршруты остаются `unverified`.

**Чего в скиллах нет намеренно:** имён свойств из
[`blocks/`](https://github.com/producedbysavant/simintech-code/tree/main/blocks).
Там используются читаемые имена
(`value`, `signs`, `numInputs`), которые с реальными (`a`, `y0`, `k`)
**не совпадают**. Опираться на них нельзя — см. `simintech-library-curation/`.

## Проверка

```bash
pip install -e ".[test]"
python3.11 -m pytest tests/unit -q -rs  # все тесты, с причинами пропусков
python3.11 -m flake8 tests --max-line-length=88 --extend-ignore=E203,W503
```

Тесты проверяют структуру каталога, frontmatter и манифесты, а также что
ссылки ведут на `simintech-code`, а не на пути старой раскладки. `pyyaml`
объявлен в extras `test` и импортируется на уровне модуля: без него набор
падает, а не проходит вхолостую.

Проверка, что пути внутри `simintech-code` реально существуют, требует его
checkout рядом (или `SIMINTECH_CODE_DIR`); без него она пропускается с причиной —
поэтому `-rs` в команде: пропущенная проверка это не пройденная, и её причину
надо видеть. В CI сверка обязана исполниться, а не пропуститься: без checkout'а
набор там падает.
Совместимая тройка зафиксирована в [`compat.yaml`](compat.yaml): SHA
`simintech-code` и `simintech-mcp`, обязательные URI ресурсов и сценарии с
режимом, аргументами, ожидаемым отказом, артефактом и разделением обязательных
и дополнительных инструментов. Тесты сверяют с checkout'ами MCP
(`SIMINTECH_MCP_DIR`) сигнатуры инструментов, варианты маршрутов, статусы и
ресурсы; CI выгружает оба репозитория по этим SHA.
Оттуда же берётся и сверка пересказанного с источником: набор несоздаваемых
классов — из
[`simintech_api/constants.py`](https://github.com/producedbysavant/simintech-code/blob/main/simintech_api/constants.py),
число классов каталога и имена свойств в таблицах — из
[`block_catalog.json`](https://github.com/producedbysavant/simintech-code/blob/main/simintech_api/data/block_catalog.json).
Оба файла читаются как текст и JSON: `simintech_api` этот репозиторий
намеренно не импортирует.
