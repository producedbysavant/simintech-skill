"""Тесты каталога скиллов: структура, frontmatter, манифесты, ссылки.

`yaml` импортируется на уровне модуля намеренно: он объявлен в extras `test`,
а `pytest.importorskip("yaml")` превращал проверки манифестов в молчаливые
скипы — то есть в чистом окружении они проходили вхолостую.
"""

import json
import os
import pathlib
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import pytest  # noqa: E402
import yaml  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
CATALOG = ROOT / "skills-catalog"


def _skill_dirs():
    if not CATALOG.is_dir():
        return []
    return sorted(p for p in CATALOG.iterdir() if p.is_dir())


def _read_frontmatter(path: pathlib.Path) -> dict:
    """Разобрать YAML-frontmatter между первыми `---` файла."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    block = text[3:end]
    result = {}
    for line in block.splitlines():
        if ":" in line and not line.startswith((" ", "\t", "#")):
            key, _, value = line.partition(":")
            result[key.strip()] = value.strip()
    return result


def test_catalog_dir_exists():
    assert CATALOG.is_dir(), f"нет каталога скиллов: {CATALOG}"


def test_catalog_readme_exists():
    assert (CATALOG / "README.md").is_file()


def test_catalog_has_skills():
    """В каталоге есть хотя бы один скилл.

    Без этой проверки исчезновение всех каталогов-скиллов не роняло бы набор:
    параметризованные тесты просто не порождались бы, и прогон оставался зелёным.
    """
    skills = _skill_dirs()
    assert skills, f"в {CATALOG} нет ни одного каталога скилла"
    for skill in skills:
        assert (skill / "SKILL.md").is_file(), f"{skill.name}: нет SKILL.md"
        assert (skill / "manifest.yaml").is_file(), f"{skill.name}: нет manifest.yaml"


@pytest.mark.parametrize("skill", _skill_dirs(), ids=lambda p: p.name)
def test_skill_has_required_files(skill):
    """В каждом скилле есть SKILL.md и manifest.yaml."""
    assert (skill / "SKILL.md").is_file(), f"{skill.name}: нет SKILL.md"
    assert (skill / "manifest.yaml").is_file(), f"{skill.name}: нет manifest.yaml"


@pytest.mark.parametrize("skill", _skill_dirs(), ids=lambda p: p.name)
def test_skill_frontmatter_matches_dirname(skill):
    """`name` во frontmatter совпадает с именем каталога."""
    front = _read_frontmatter(skill / "SKILL.md")

    assert front.get("name") == skill.name
    assert front.get("description"), f"{skill.name}: пустое описание"


@pytest.mark.parametrize("skill", _skill_dirs(), ids=lambda p: p.name)
def test_manifest_name_matches_dirname(skill):
    """`name` в manifest.yaml совпадает с именем каталога."""
    data = yaml.safe_load((skill / "manifest.yaml").read_text(encoding="utf-8"))

    assert data.get("name") == skill.name
    assert data.get("source_of_truth"), f"{skill.name}: не указан источник"


@pytest.mark.parametrize("skill", _skill_dirs(), ids=lambda p: p.name)
def test_skill_declares_verification_status(skill):
    """У каждого скилла явно указано, проверен ли он."""
    data = yaml.safe_load((skill / "manifest.yaml").read_text(encoding="utf-8"))

    assert "verified" in data, f"{skill.name}: не указан статус проверки"


# ─── Ссылки на simintech-code ─────────────────────────────────────

# Пути, которые были верны в объединённом репозитории и стали ложными после
# разделения: контент и библиотека переехали в simintech-code.
STALE_PREFIXES = (
    "docs/simintech-language/",
    "scripts/generate_block_catalog.py",
)

CODE_URL = "https://github.com/producedbysavant/simintech-code"

# Ссылка вида `.../simintech-code/blob/main/<путь>`. Двоеточие и `#` в наборе
# не исключаются намеренно: якорь `файл.py:СИМВОЛ` надо поймать, а не срезать.
CODE_REF_RE = re.compile(
    r"simintech-code/(?:blob|tree)/main/([^\s`)\"'\]}]+)"
)

# Артефакты, которые после разделения живут только в simintech-code: рядом с
# их упоминанием обязан стоять URL, а не относительный путь.
CODE_ARTIFACTS = (
    "block_catalog.json",
    "com_api_inventory",
    "REPORT.md",
    "simintech_api/",
    "examples/",
)

# Ключи манифеста, значения которых обязаны быть URL.
URL_KEYS = ("source_of_truth", "data", "scripts")

README_PATHS = (ROOT / "README.md", CATALOG / "README.md")


def _all_skill_files():
    files = []
    for skill in _skill_dirs():
        files.extend(skill.glob("*.md"))
        files.extend(skill.glob("*.yaml"))
    return files


def _doc_id(path: pathlib.Path) -> str:
    """Идентификатор для параметризации: у двух README.md имена совпадают."""
    return f"{path.parent.name}/{path.name}"


def _all_docs():
    """Все документы, где операционные факты вообще встречаются."""
    return _all_skill_files() + list(README_PATHS)


def _artifact_is_linked(line: str, artifact: str) -> bool:
    """Артефакт упомянут внутри URL на simintech-code, а не отдельным путём."""
    for match in re.finditer(re.escape(artifact), line):
        head = line[:match.start()]
        if head.rstrip().endswith(("blob/main/", "tree/main/", "/")):
            return True
    return False


def _referenced_code_paths(text: str):
    """Пути внутри simintech-code, на которые ссылаются файлы скиллов."""
    paths = []
    for raw in CODE_REF_RE.findall(text):
        path = raw.split("#")[0].split(":")[0].rstrip(".,;").rstrip("/")
        if path:
            paths.append(path)
    return paths


def _find_code_dir():
    """Каталог checkout'а simintech-code, если он есть рядом с этим репозиторием.

    `SIMINTECH_CODE_DIR` — явная настройка: если она задана и указывает не на
    каталог, это ошибка конфигурации, а не повод молча пропустить проверку.
    Без переменной и без соседнего checkout проверка существования путей
    недоступна (репозитории разделены) — тогда тест скипается с причиной.
    """
    env = os.environ.get("SIMINTECH_CODE_DIR")
    if env:
        candidate = pathlib.Path(env)
        if not candidate.is_dir():
            pytest.fail(f"SIMINTECH_CODE_DIR={env!r} — не каталог")
        return candidate
    for parent in ROOT.parents:
        candidate = parent / "simintech-code"
        if candidate.is_dir():
            return candidate
    return None


CODE_DIR = _find_code_dir()


@pytest.mark.parametrize("path", _all_skill_files(), ids=_doc_id)
def test_no_stale_relative_paths(path):
    """Скиллы не ссылаются на пути старой раскладки репозитория.

    После разделения `docs/simintech-language/`, `simintech_api/` и
    `scripts/generate_block_catalog.py` живут в другом репозитории. Такие
    ссылки ломаются молча — поэтому проверяем явно.
    """
    text = path.read_text(encoding="utf-8")

    for prefix in STALE_PREFIXES:
        assert prefix not in text, f"{path.name}: устаревший путь {prefix!r}"


@pytest.mark.parametrize("path", _all_docs(), ids=_doc_id)
def test_references_point_to_simintech_code(path):
    """Артефакт simintech-code упоминается **ссылкой на него**, а не путём.

    Проверка построчная: требовалось лишь наличие любой ссылки на
    simintech-code где-то в файле, поэтому относительный путь рядом с валидной
    ссылкой на другой строке проходил незамеченным. Теперь у каждого упоминания
    артефакта URL должен стоять в той же строке.

    README каталога и корня проверяются наравне со скиллами: расхождение в них
    уже случалось.
    """
    text = path.read_text(encoding="utf-8")

    for artifact in CODE_ARTIFACTS:
        for number, line in enumerate(text.splitlines(), start=1):
            if artifact not in line:
                continue
            if CODE_URL in line or _artifact_is_linked(line, artifact):
                continue
            pytest.fail(
                f"{_doc_id(path)}:{number}: {artifact!r} упомянут без ссылки на "
                f"simintech-code в той же строке: {line.strip()!r}"
            )


@pytest.mark.parametrize("path", _all_skill_files(), ids=_doc_id)
def test_no_symbol_anchor_in_github_urls(path):
    """Ссылки не используют якорь `файл.py:СИМВОЛ` — GitHub его не понимает.

    Такой URL отдаёт 404 (проверено на `constants.py:UNSUPPORTED_COM_BLOCK_CLASSES`):
    GitHub поддерживает только `#L<строка>`. Ошибка молчаливая — ссылка
    выглядит правдоподобно, но не открывается.
    """
    text = path.read_text(encoding="utf-8")

    for raw in re.findall(r"simintech-code/(?:blob|tree)/main/([^\s`)\"'\]}]+)", text):
        assert ":" not in raw, (
            f"{path.name}: якорь на символ в ссылке {raw!r} не поддерживается GitHub"
        )


@pytest.mark.parametrize("path", _all_skill_files(), ids=_doc_id)
def test_code_urls_use_blob_or_tree(path):
    """Ссылка на simintech-code указывает файл через `blob/` или `tree/`.

    Ссылка вида `.../simintech-code/REPORT.md` (без `blob/main/`) тоже 404:
    GitHub не показывает файл по такому адресу.
    """
    text = path.read_text(encoding="utf-8")

    for raw in re.findall(r"simintech-code/([^\s`)\"'\]}]*)", text):
        ref = raw.rstrip(".,;")
        if not ref:
            continue
        assert ref.startswith(("blob/", "tree/")), (
            f"{path.name}: ссылка на simintech-code/{ref!r} без blob/ или tree/ — 404"
        )


@pytest.mark.parametrize("path", _all_skill_files(), ids=_doc_id)
def test_manifest_sources_are_urls(path):
    """`source_of_truth` и `requires.{data,scripts}` содержат URL, а не пути.

    Относительный путь (`REPORT.md`, `examples/model2_pid.py`) после разделения
    указывает в пустоту: этих файлов в репозитории скиллов нет.
    """
    if path.name != "manifest.yaml":
        return

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = list(data.get("source_of_truth") or [])
    requires = data.get("requires") or {}
    for key in URL_KEYS:
        if key == "source_of_truth":
            continue
        value = requires.get(key)
        if isinstance(value, list):
            entries.extend(value)

    assert entries, f"{path.parent.name}: не указаны источники"
    for value in entries:
        assert isinstance(value, str) and "://" in value, (
            f"{path.parent.name}/manifest.yaml: {value!r} — не URL; после "
            f"разделения относительный путь ведёт в пустоту"
        )


@pytest.mark.parametrize("readme", README_PATHS, ids=lambda p: p.name)
def test_readme_has_no_stale_paths(readme):
    """README не должен ссылаться на старую раскладку репозитория."""
    text = readme.read_text(encoding="utf-8")

    for prefix in STALE_PREFIXES:
        assert prefix not in text, f"{readme.name}: устаревший путь {prefix!r}"


def test_readmes_are_in_sync():
    """Корневой README и README каталога — один текст.

    Они уже расходились: в корневом остался `docs/simintech-language/blocks/`,
    в каталог же был подставлен URL. Проверка не даёт разойтись снова.
    """
    root, catalog = README_PATHS
    assert root.read_text(encoding="utf-8") == catalog.read_text(
        encoding="utf-8"
    ), "README.md и skills-catalog/README.md разошлись"


# ─── Реестр функций языка ──────────────────────────────────────────

LANGUAGE_FUNCTIONS = "simintech_api/data/language_functions.json"


def test_language_core_points_at_function_registry():
    """Скилл языка отсылает к реестру функций, а не к угадыванию имён.

    Перечень имён в `language/*.md` — малая часть реестра, а правдоподобные
    имена (`tan`, `asin`, `pow`) в языке отсутствуют вовсе. Без ссылки агенту
    нечем спросить, существует ли имя, и ошибка всплывает только на
    кодогенерации.
    """
    text = (CATALOG / "simintech-language-core" / "SKILL.md").read_text(
        encoding="utf-8"
    )

    assert LANGUAGE_FUNCTIONS in text, "нет ссылки на реестр функций языка"
    assert "find_function" in text, "не назван поиск по реестру"


# ─── Контракт инструментов, которому учат скиллы ──────────────────

# `CLAUDE.md` — инструкции агента: файл рабочей копии, в публикации его может
# не быть (он в `.gitignore`). Поэтому в набор попадают только существующие
# документы: отсутствие рабочей заметки — не повод падать гейту, а вот её
# содержимое, если она есть, проверяется наравне со скиллами.
CATALOG_CONTRACT_DOCS = tuple(
    path for path in (
        ROOT / "CLAUDE.md",
        CATALOG / "simintech-model-building" / "SKILL.md",
        CATALOG / "simintech-library-curation" / "SKILL.md",
    ) if path.exists()
)

# Фразы, описывающие снятый контракт `set_block_param`: он не «предупреждает»
# после записи, а отвергает запись ДО вызова COM (`isError`), а примечание о
# непроверенном имени осталось только для класса вне каталога. Агент, поверив
# такому тексту, идёт включать `allow_unknown=True` и возвращает себе
# молчаливую запись в никуда — ровно тот дефект, от которого защищает сверка.
STALE_CONTRACT_PHRASES = (
    "вернёт предупреждение",
    "set_block_param предупреждает",
    "предупреждение `set_block_param`",
    "значение применено, но имя не проверено",
    # Снято работой 13: чтение решает ветку по каталогу, а не по пустоте
    # ответа COM, поэтому «параметры неизвестны» больше не приходит —
    # ни для класса вне каталога, ни для отказавшего чтения.
    "параметры неизвестны",
)


@pytest.mark.parametrize("path", CATALOG_CONTRACT_DOCS, ids=_doc_id)
def test_docs_name_the_allow_unknown_escape_hatch(path):
    """Обход `allow_unknown` назван там, где описан отказ по имени."""
    assert "allow_unknown" in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", CATALOG_CONTRACT_DOCS, ids=_doc_id)
def test_docs_do_not_teach_the_removed_warning_contract(path):
    """Скиллы не обещают предупреждение там, где инструмент теперь отказывает."""
    text = " ".join(path.read_text(encoding="utf-8").split())

    for phrase in STALE_CONTRACT_PHRASES:
        assert phrase not in text, f"{_doc_id(path)}: снятый контракт — {phrase!r}"


@pytest.mark.skipif(
    CODE_DIR is None,
    reason="рядом нет checkout simintech-code (задайте SIMINTECH_CODE_DIR)",
)
@pytest.mark.parametrize("path", _all_skill_files(), ids=_doc_id)
def test_referenced_paths_exist_in_simintech_code(path):
    """Ссылки ведут на реально существующие пути simintech-code."""
    text = path.read_text(encoding="utf-8")

    for ref in _referenced_code_paths(text):
        assert (CODE_DIR / ref).exists(), (
            f"{path.name}: в simintech-code нет пути {ref!r} "
            f"(искали в {CODE_DIR})"
        )


# ─── Сверка с simintech-code: константы, каталог, таблицы свойств ────
#
# Скиллы пересказывают числа и списки из simintech-code: «2 класса через COM не
# создаются», «958 классов в каталоге», имена свойств. Копия и источник уже
# расходились — здесь стояло «12 классов» против 958, а «(5)» — против двух
# записей, — потому что связи между ними не было никакой. Дальше она машинная.
#
# `simintech_api` при этом НЕ импортируется: в `pyproject.toml` у репозитория
# `dependencies = []`, и библиотеки рядом может не быть вовсе. `constants.py`
# читается как текст, `block_catalog.json` — как JSON.

CONSTANTS_PATH = "simintech_api/constants.py"
BLOCK_CATALOG_PATH = "simintech_api/data/block_catalog.json"

requires_code = pytest.mark.skipif(
    CODE_DIR is None,
    reason="рядом нет checkout simintech-code (задайте SIMINTECH_CODE_DIR)",
)


def _code_text(relative: str) -> str:
    """Файл simintech-code как текст — без импорта библиотеки."""
    assert CODE_DIR is not None
    return (CODE_DIR / relative).read_text(encoding="utf-8")


def _code_json(relative: str) -> dict:
    """Файл simintech-code как JSON — без импорта библиотеки."""
    return json.loads(_code_text(relative))


def _constants_names(text: str, name: str) -> set:
    """Имена из множества `name = { … }` в constants.py."""
    match = re.search(rf"^{name}\s*=\s*\{{(.*?)^\}}", text, re.S | re.M)
    assert match, f"в constants.py нет множества {name}"
    return set(re.findall(r'"([^"]+)"', match.group(1)))


def _quoted(text: str) -> set:
    """Имена в кавычках-ёлочках, с нормализованными переводами строк."""
    return {" ".join(q.split()) for q in re.findall(r"«([^»]+)»", text)}


def _skill(name: str) -> str:
    return (CATALOG / name / "SKILL.md").read_text(encoding="utf-8")


def _flat(text: str) -> str:
    """Текст без переносов строк: перенос в markdown не смысловой."""
    return " ".join(text.split())


def _class_paragraphs(skill_text: str):
    """Абзацы об отвергаемых библиотекой и создаваемых классах — без FSM-раздела.

    Заголовок правится вместе с прозой (см. проверку смысла ниже), поэтому
    здесь он один и тот же источник, что и в `simintech-model-building`.
    """
    section = _flat(skill_text).split("## Классы, которые отвергает библиотека", 1)[1]
    section = section.split("## Библиотека", 1)[0]
    return section.split("Проверенно создаваемые", 1)


@requires_code
def test_unsupported_classes_in_skill_match_constants():
    """Список несоздаваемых классов — тот же, что в constants.py.

    «(5)» из прошлой редакции против двух записей в коде — тот самый дрейф,
    который ловится здесь: и число, и имена берутся из источника, а не из
    памяти агента, правившего текст.
    """
    unsupported = _constants_names(
        _code_text(CONSTANTS_PATH), "UNSUPPORTED_COM_BLOCK_CLASSES"
    )
    paragraph, _ = _class_paragraphs(_skill("simintech-model-building"))

    match = re.search(r"UNSUPPORTED_COM_BLOCK_CLASSES`\s*\((\d+)\)", paragraph)
    assert match, "скилл не называет число записей UNSUPPORTED_COM_BLOCK_CLASSES"
    assert int(match.group(1)) == len(unsupported), (
        f"скилл называет {match.group(1)} записей, в constants.py — {len(unsupported)}"
    )

    # Цитата-пояснение из комментария constants.py («создаётся (id != 0), …») —
    # не имя класса: у имён нет ни скобок, ни запятых.
    listed = {
        name for name in _quoted(paragraph) if "(" not in name and "," not in name
    }
    assert listed == unsupported, (
        f"скилл: {sorted(listed)}, constants.py: {sorted(unsupported)}"
    )


@requires_code
def test_supported_classes_in_skill_match_constants():
    """Список создаваемых классов — тот же, что в constants.py."""
    supported = _constants_names(
        _code_text(CONSTANTS_PATH), "SUPPORTED_COM_BLOCK_CLASSES"
    )
    _, paragraph = _class_paragraphs(_skill("simintech-model-building"))

    match = re.search(r"SUPPORTED_COM_BLOCK_CLASSES`,\s*(\d+)\)", paragraph)
    assert match, "скилл не называет число записей SUPPORTED_COM_BLOCK_CLASSES"
    assert int(match.group(1)) == len(supported), (
        f"скилл называет {match.group(1)} классов, в constants.py — {len(supported)}"
    )
    assert _quoted(paragraph) == supported, (
        f"скилл: {sorted(_quoted(paragraph))}, constants.py: {sorted(supported)}"
    )


@requires_code
def test_language_core_unsupported_classes_match_constants():
    """Перечень классов «вне COM» в скилле языка — тот же, что в constants.py.

    Именно эта пара строк и разрослась когда-то до пяти классов, включая
    «Флаг входа в состояние», который создаётся.
    """
    unsupported = _constants_names(
        _code_text(CONSTANTS_PATH), "UNSUPPORTED_COM_BLOCK_CLASSES"
    )
    flat = _flat(_skill("simintech-language-core"))
    section = flat.split("которые отвергает библиотека:", 1)[1]
    listed = _quoted(section.split("См. набор", 1)[0])

    assert listed == unsupported, (
        f"скилл языка: {sorted(listed)}, constants.py: {sorted(unsupported)}"
    )


# Имена и число сверялись и раньше — а проза нет: «CreateBlock для них не
# работает» пережило и гейты выше, и замер 2026-09-18, по которому `CreateBlock`
# создаёт **обе** записи и возвращает ненулевой id. Отказ идёт от библиотеки
# (`Page.create_block` → `UnsupportedBlockError`) как политика allowlist, а не
# по негодности: импортом текста «Порт выхода» создаётся и в расчёте **годен**
# (замеры 03.10 и 08.10.2026). Списки совпадали — расходился смысл.
#
# Разница для агента принципиальна: «создать нельзя» отправляет в другой
# инструмент без нужды, «отказ — политика allowlist библиотеки» называет
# настоящий путь (импорт текста / встроенный язык) и настоящую причину.
# Поэтому проверка держит смысл, а не только перечень.

#: Скиллы, которые называют классы, отвергаемые библиотекой.
REFUSED_CLASSES_SKILLS = (
    "simintech-model-building",
    "simintech-language-core",
    "simintech-library-curation",
)

#: Формулировки, опровергнутые замерами: «создать нельзя» неверно (замер
#: 2026-09-18 — CreateBlock возвращает ненулевой id), «работать нельзя» —
#: тоже (замеры 08.10.2026: «Порт выхода» с подключённым входом считает).
#: Регулярки, а не строки: список строк ловил ровно те словоформы, что в нём
#: записаны, и перефраз («CreateBlock их не поддерживает», «записи не создать»)
#: проходил зелёным, оставаясь тем же ложным утверждением.
REFUTED_CLAIM_PATTERNS = (
    re.compile(r"не созда(ются|ётся|ется)"),
    re.compile(r"не создать"),
    re.compile(r"не поддерживает"),
    re.compile(r"для (них|него) не работает"),
    # Синонимы, которыми перефразировали то же утверждение: «Создать их нельзя»
    # проходило набор зелёным (проверено мутацией при ревью 2026-09-29).
    re.compile(r"создать (их )?нельзя"),
    re.compile(r"нельзя создать"),
    re.compile(r"невозможно создать"),
    re.compile(r"не получится создать"),
)

#: Основание годности, которое скилл обязан назвать рядом с перечнем.
#: Прежняя редакция требовала здесь «не проверена» (годность блоков в расчёте
#: не проверена) — после замеров 08.10.2026 (2.26.9.29: «Порт выхода» с
#: подключённым входом модель считает) это требование само удерживало
#: устаревший факт (находка аудита 16.10.2026). Теперь проза обязана назвать
#: годность подтверждённой — как у снятого с запрета `Из памяти`.
PROVEN_FITNESS_STEMS = ("годен", "годность подтверждена", "считает")

#: Положительное утверждение рядом с перечнем: замер 2026-09-18 дал ненулевой
#: id, и проза обязана это сказать. Одного запрета мало — формулировку можно
#: «починить» так, что от замера в тексте не останется ничего.
PROVEN_CREATION_STEMS = ("создаёт", "создаются", "создает")

#: Кто отказывает. Запрет без актора оставляет агента с прежним выводом: он
#: видит перечень и причину, но не знает, что идти надо в библиотеку, а не в COM.
REFUSER_STEMS = ("библиотек",)


def _refused_classes_window(skill_text: str, width: int = 400) -> str:
    """Отрезок скилла вокруг отвергаемого библиотекой класса.

    Якорь — «Порт выхода», единственная запись
    `UNSUPPORTED_COM_BLOCK_CLASSES` после 05.10.2026 (раньше их было две,
    и якорем служила «Из памяти»; её снятие унесло бы окно вместе с собой —
    якорь обязан стоять на классе из списка). Окно, а не заголовок: заголовок
    правится вместе с прозой, и гейт, привязанный к нему дословно, ломался бы
    на каждой правке формулировки, ничего не проверяя по существу.
    """
    flat = _flat(skill_text)
    at = flat.index("«Порт выхода»")
    return flat[max(0, at - width):at + width]


def _memory_block_window(skill_text: str, width: int = 400) -> str:
    """Отрезок скилла вокруг снятого с запрета блока `Из памяти`.

    Снятие запрета (05.10.2026, code#49) — утверждение не менее важное, чем
    сам запрет: без него текст «Из памяти» вернулся бы к «через COM не
    создаётся», а агент — в обходной путь встроенным языком.
    """
    flat = _flat(skill_text)
    at = flat.index("Из памяти")
    return flat[max(0, at - width):at + width]


def test_skills_do_not_claim_refused_classes_cannot_be_created():
    """Проза о классах вне COM совпадает с замером, а не только их список.

    Проверка держит четыре вещи сразу: опровергнутого утверждения нет, создание
    названо состоявшимся, рядом стоит тот, кто отказывает, и годность в
    расчёте названа подтверждённой замером. Любая из них по отдельности
    пропускает правдоподобную на вид неправду: запрет — перефраз в другой
    словоформе, причина без актора — потерю «кто отказывает», актор без
    положительного утверждения — текст, из которого убрали сам замер.

    Checkout simintech-code этой проверке не нужен: она читает только скиллы
    репозитория. Поэтому маркера `requires_code` здесь нет — иначе локальный
    прогон из CONTRIBUTING не исполнял бы её вовсе.
    """
    for skill in REFUSED_CLASSES_SKILLS:
        window = _refused_classes_window(_skill(skill)).lower()
        for pattern in REFUTED_CLAIM_PATTERNS:
            found = pattern.search(window)
            assert found is None, (
                f"{skill}: формулировка «{found.group(0)}» опровергнута замером "
                "2026-09-18 — CreateBlock создаёт обе записи"
            )
        assert any(stem in window for stem in PROVEN_CREATION_STEMS), (
            f"{skill}: рядом с перечнем не сказано, что создание состоялось, — "
            "агент остаётся с выводом «создать нельзя»"
        )
        assert any(stem in window for stem in REFUSER_STEMS), (
            f"{skill}: рядом с перечнем не назван тот, кто отказывает "
            "(библиотека), — агент снова пойдёт в COM"
        )
        assert any(stem in window for stem in PROVEN_FITNESS_STEMS), (
            f"{skill}: рядом с перечнем не сказано, что годность в расчёте "
            "подтверждена замером, — агент остаётся с выводом «работать "
            "нельзя»"
        )


def test_skills_state_memory_block_ban_was_lifted():
    """Снятие запрета с «Из памяти» названо вместе с основанием (code#49).

    Обратная сторона запрета: пока текст молчит о снятии, агент держит
    вывод «через COM не создаётся» и идёт в обход. Гейт держит обе части —
    «запрет снят» и «годность подтверждена» (замером, не обещанием).
    """
    for skill in REFUSED_CLASSES_SKILLS:
        window = _memory_block_window(_skill(skill)).lower()
        for pattern in REFUTED_CLAIM_PATTERNS:
            found = pattern.search(window)
            assert found is None, (
                f"{skill}: «{found.group(0)}» — запрет снят, создание "
                "подтверждено замером"
            )
        assert any(stem in window for stem in ("снят с запрета", "запрет снят")), (
            f"{skill}: рядом с блоком памяти не сказано, что запрет снят, — "
            "агент остаётся с выводом «создать нельзя»"
        )
        assert any(stem in window for stem in ("подтверждена", "считает")), (
            f"{skill}: не названо основание снятия — подтверждённая замером "
            "годность в расчёте"
        )


#: Описание скилла — то, по чему агент выбирает скилл, ещё до чтения тела.
#: Ложное «создать нельзя» маршрутизирует не туда ровно так же, поэтому
#: держится отдельной проверкой: она не требует checkout'а simintech-code и
#: работает на любом PR.
#: Формы перечислены вариантами, а не одной строкой: «cannot create» не ловит
#: «can't create», и перефраз описания проходил зелёным (проверено мутацией).
REFUTED_DESCRIPTION_CLAIMS = (
    "cannot be created",
    "cannot create",
    "can't create",
    "cant create",
    "not creatable",
    "unable to create",
    # Синонимы того же ложного утверждения: `fails to create` проходило
    # зелёным (проверено мутацией при ревью 2026-09-29).
    "fail to create",
    "fails to create",
    "cannot be built",
    "can't be built",
    "cant be built",
    "impossible to create",
    "unable to be created",
    "not possible to create",
)

#: Признаки того, что описание вообще говорит об отказе. Подстрока `refus`
#: ловила только саму себя: описание с «fails to create» и без слова `refusals`
#: проходило проверку, оставаясь без актора (проверено мутацией).
REFUSAL_STEMS = (
    "refus", "fail", "unable", "impossible", "cannot", "can't", "cant",
    "отказ", "нельзя", "невозможн",
)


def test_skill_descriptions_do_not_claim_blocks_cannot_be_created():
    """Описания скиллов не утверждают, что блок нельзя создать через COM.

    Замер 2026-09-18: `CreateBlock` создаёт отвергаемые библиотекой классы.
    Описание, обещающее обратное, уводит агента в встроенный язык там, где
    достаточно COM, — и это стоит ему попытки, а не только неточности.
    """
    for skill in _skill_dirs():
        description = _read_frontmatter(skill / "SKILL.md").get("description", "")
        for claim in REFUTED_DESCRIPTION_CLAIMS:
            assert claim not in description.lower(), (
                f"{skill.name}: описание утверждает «{claim}» — опровергнуто "
                "замером 2026-09-18"
            )


def test_skill_descriptions_name_who_refuses():
    """Сказано, **кто** отказывает, — запрета на формулировку для этого мало.

    Парная половина проверки выше: описание можно «починить» так, что про
    отказ не останется ни слова, и агент снова не поймёт, куда идти — в COM
    или в библиотеку. Требование включается только там, где описание вообще
    говорит об отказе: описание, не касающееся темы, ничего не должно
    называть.
    """
    for skill in _skill_dirs():
        description = _read_frontmatter(skill / "SKILL.md").get("description", "")
        if not any(stem in description.lower() for stem in REFUSAL_STEMS):
            continue
        assert "library" in description.lower(), (
            f"{skill.name}: описание говорит об отказе, не называя, кто "
            "отказывает — отказ идёт от библиотеки, а не от COM"
        )


@requires_code
def test_fsm_example_matches_constants():
    """Пример создания блока FSM идёт по полному имени записи из constants.py.

    Короткий заголовок с палитры `CreateBlock` не принимает, поэтому имя в
    примере обязано быть записью библиотеки — иначе пример молча не работает.
    """
    text = _code_text(CONSTANTS_PATH)
    prefix_match = re.search(r'^FSM_RECORD_PREFIX\s*=\s*"([^"]+)"', text, re.M)
    assert prefix_match, "в constants.py нет FSM_RECORD_PREFIX"
    prefix = prefix_match.group(1)
    records = {
        prefix + suffix
        for suffix in re.findall(r'FSM_RECORD_PREFIX\s*\+\s*"([^"]+)"', text)
    }
    assert records, "в constants.py нет записей FSM_BLOCK_RECORDS"

    skill = _flat(_skill("simintech-model-building"))
    assert prefix in skill, "скилл не называет префикс полного имени записи"

    examples = re.findall(r'add_block\(class_name="([^"]+)"\)', skill)
    assert examples, "в скилле нет примера создания блока по полному имени записи"
    for name in examples:
        assert name in records, f"{name!r} — не запись библиотеки конечных автоматов"


@requires_code
def test_catalog_class_count_in_skill_matches_source():
    """Число классов каталога в скилле — то же, что в block_catalog.json.

    Здесь стояло «12 классов» при 958 в каталоге: число, за которым ничего не
    проверяло, устарело молча.
    """
    total = len(_code_json(BLOCK_CATALOG_PATH)["classes"])
    text = _skill("simintech-library-curation")

    match = re.search(r"\*\*(\d+) классов\*\*", text)
    assert match, "скилл не называет число классов каталога"
    assert int(match.group(1)) == total, (
        f"скилл называет {match.group(1)} классов, в block_catalog.json — {total}"
    )


# Работа 18 плана аудита, действие 4, решена этим тестом: таблицы свойств
# ОСТАВЛЕНЫ, и наличие таблицы закреплено здесь сознательно. Действие 4
# предлагало снять пересказ таблиц источника, оставив ссылку; но строки таблицы
# несут не только имена из `block_catalog.json` (у «Сумматора» число входов
# задаёт `in_ports` у `add_block`, а не длина массива `a`; `value`/`signs`/
# `numInputs` — вообще не свойства), а сам каталог в контекст целиком не
# влезает (958 классов, ≈40k токенов). От дрейфа копию стережёт именно этот
# тест — потому он и требует, чтобы таблица была на месте.
# Снять таблицу можно только вместе с тестом и только как решение, а не как
# уборку «невыполненного пункта»: без теста копия теряет связь с источником.
@requires_code
def test_property_tables_use_real_property_names():
    """Имена свойств в таблицах скиллов есть в block_catalog.json.

    Ограничитель того же класса, что `test_default_catalog_uses_real_property_names`
    в simintech-code: выдуманное имя (`y0` у «Константы», `xn` у «Сумматора»)
    роняет таблицу, а не уезжает к агенту как правдоподобный факт.
    """
    catalog = _code_json(BLOCK_CATALOG_PATH)
    classes = catalog["classes"]
    common = set(catalog["common"])

    text = _skill("simintech-model-building")
    section = text.split("## Имена свойств", 1)[1].split("## Формат значений", 1)[0]

    checked = 0
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 2 or cells[0] in ("Класс", "---"):
            continue
        class_name, params = cells
        allowed = common if class_name == "любой" else set(classes.get(class_name, {}))
        assert allowed, f"{class_name}: класса нет в block_catalog.json"
        # Имена перечислены до первой скобки-пояснения; дальше идут аргументы
        # инструментов (`in_ports`, `add_block`) — это не свойства блока.
        for param in re.findall(r"`([^`]+)`", params.split("(")[0]):
            assert param in allowed, (
                f"{class_name}: параметра {param!r} нет в block_catalog.json"
            )
        checked += 1

    assert checked >= 5, "таблица свойств не разобралась"


@requires_code
def test_simulation_file_block_props_match_catalog():
    """Свойства блока «В файл» в скилле расчёта — из block_catalog.json."""
    allowed = set(_code_json(BLOCK_CATALOG_PATH)["classes"]["В файл"])
    text = _skill("simintech-simulation")
    sentence = text.split("Свойства блока «В файл»:", 1)[1].split("Блок пишет", 1)[0]

    named = {
        prop
        for prop in re.findall(r"`([^`]+)`", sentence)
        if re.fullmatch(r"[A-Za-z_]\w*", prop)
    }
    assert named, "свойства блока «В файл» не названы"
    assert named <= allowed, f"выдуманные свойства: {sorted(named - allowed)}"


# ─── Знание о встроенном языке — против машинных источников ───────

# Скилл языка пересказывает функции, константы и правила среды, а сверялся он
# до этого раздела только с `constants.py` (списки классов) и формами ссылок.
# Поэтому утверждения «`savemodeltotext` есть в поставке», «`otBlock` = 1»,
# «отказ приходит исключением» проходили набор зелёным — проверено мутациями
# при ревью 2026-09-29. Источники для сверки уже лежат в CI вторым checkout'ом.

LANGUAGE_FUNCTIONS_PATH = "simintech_api/data/language_functions.json"
CLAIMS_PATH = "docs/evidence/claims.yaml"

#: Запись реестра утверждений с константами типов объектов. Появляется в
#: `simintech-code` вместе с уточнением второго ответа вендора — до этого
#: проверка пропускается с причиной, а не зеленеет молча.
CLAIMS_OBJECT_TYPES_ID = "object-type-constants-are-named"

#: Запись реестра утверждений о default второго аргумента `traceallports`
#: (провенанс — исходник вендора, не замер). Появляется в `simintech-code`
#: вместе с PR #20 — до этого проверка пропускается с причиной, как у констант.
CLAIMS_TRACEALLPORTS_DEFAULT_ID = "traceallports-second-arg-defaults-true"

#: Общие фрагменты знания о default: их обязаны нести обе стороны — запись
#: реестра (провенанс) и пункт скилла (обучение агента). Пока они на месте,
#: «обновили одну сторону» и перечислимые перевороты молча не проходят.
#: Граница честная: свободно дописанное в сохранённой подстроке противоречие
#: («…порты (на самом деле — нет)») фрагментами не ловится — гейт держит
#: согласие двух источников, а не смысл произвольного текста.
TRACEALLPORTS_DEFAULT_FRAGMENTS = (
    "по умолчанию",       # тема: чему равен default
    "сопряжённые порты",  # что обходит вызов по умолчанию
    "явный `0`",          # чем обход выключается
    "только внешн",       # что остаётся с явным `0`
    "awithcoports",       # механика: инициализация True в исходнике
    "не звали",           # честность: одноаргументную форму не мерили
    "исходник",           # провенанс: чтение исходника вендора, не замер
)

#: Перечислимые инверсии знания: «по умолчанию выключен» и родственные.
TRACEALLPORTS_DEFAULT_INVERSIONS = (
    "по умолчанию выключен",
    "по умолчанию отключен",
)

#: Функции, которым скилл учит как документированным справкой: обязаны быть и в
#: реестре имён, и в тексте скилла. Опечатка в имени стоит агенту вызова, а
#: уточнение, не доехавшее до текста, теряется молча. Разделы про субмодель
#: (reinitsubmodel, initsubmodelports, removeprimitiv) и про обход контейнеров
#: (getobj, getownercontainer, submodelbypageid, findstartport, getportblockid,
#: getfullname) добавлены замером 2026-09-29 и разбором демонстрационных
#: проектов вендора.
SKILLED_FUNCTIONS = (
    "createblock",
    "createprimitiv",
    "createwire",
    "findstartport",
    "getfullname",
    "getobj",
    "getobjtypeid",
    "getownercontainer",
    "getparentwireid",
    "getparentwirenodeindex",
    "getportblockid",
    "getsubmodelid",
    "initobject",
    "initsubmodelports",
    "reinitsubmodel",
    "removeprimitiv",
    "setprop",
    "submodelbypageid",
    "traceallports",
)

#: Семейство функций текста модели: вендор называет их в ответе поддержки, в
#: срезе справки их нет. Проверяются обе половины — имена должны остаться в
#: тексте и не должны появиться в реестре.
TEXT_MODEL_FUNCTIONS = (
    "createmodel",
    "createmodelfromfile",
    "savemodeltofile",
    "savemodeltotext",
)

#: Исходы контура — имена, под которыми их отдаёт MCP-инструмент
#: (`simintech-mcp`, `tools/page_script.py`). Скилл обязан назвать их
#: **дословно**: агент сверяет ответ инструмента со знанием, и «примерно так»
#: здесь стоит неверного решения о следующем шаге.
CONTOUR_OUTCOMES = (
    "ok",
    "model-not-running",
    "aborted",
    "not-compiled",
    "section-not-run",
)

#: Указатель на пример-сценарий: файл живёт в репозитории MCP-сервера.
CONTOUR_EXAMPLE_URL = (
    "https://github.com/producedbysavant/simintech-mcp/blob/main/"
    "docs/examples/language-contour.md"
)


def _language_skill() -> str:
    return (CATALOG / "simintech-language-core" / "SKILL.md").read_text(
        encoding="utf-8"
    )


def _language_registry():
    """Имена и doc-пути реестра справки (`language_functions.json`).

    Реестр — вложенная структура, поэтому обход рекурсивный: собираем всё, у
    чего есть поле `name`, и рядом — путь страницы справки для этого имени.
    """
    data = json.loads(_code_text(LANGUAGE_FUNCTIONS_PATH))
    names, docs = set(), {}
    stack = [data]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            name = node.get("name")
            if isinstance(name, str):
                names.add(name)
                doc = node.get("doc") or node.get("url")
                if isinstance(doc, str):
                    docs[name] = doc
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return names, docs


@requires_code
def test_skilled_functions_exist_in_vendor_registry():
    """Функции, которым учит скилл, есть в реестре имён справки — и в тексте.

    Реестр — тот самый источник, на который скилл ссылается
    (`test_language_core_points_at_function_registry` требует ссылку). Имя,
    которого в реестре нет, выдумано или устарело; имя, пропавшее из текста,
    означает, что знание потерялось при правке формулировок.
    """
    names, _ = _language_registry()
    text = _language_skill()

    unknown = [name for name in SKILLED_FUNCTIONS if name not in names]
    assert not unknown, f"нет в реестре справки: {unknown}"

    unmentioned = [name for name in SKILLED_FUNCTIONS if name not in text]
    assert not unmentioned, f"функции исчезли из текста скилла: {unmentioned}"


@requires_code
def test_text_model_family_is_vendor_only_and_still_named():
    """Семейство текста модели: имена названы, но за справку не выдаются.

    `createmodel`, `createmodelfromfile`, `savemodeltofile` и `savemodeltotext`
    пришли из ответа поддержки; в срезе справки их нет. Проверка двусторонняя:
    имена обязаны остаться в тексте, а их отсутствие в реестре — быть названным.
    """
    names, _ = _language_registry()
    text = _language_skill()

    documented = [name for name in TEXT_MODEL_FUNCTIONS if name in names]
    assert not documented, (
        f"имена появились в срезе справки — скилл устарел: {documented}"
    )
    for name in TEXT_MODEL_FUNCTIONS:
        assert name in text, f"{name} пропало из скилла"
    assert "в срезе справки" in text, (
        "скилл не говорит, что семейства нет в справке: «вендор называет» без "
        "этого читается как «задокументировано»"
    )
    assert "не опира" in text, (
        "скилл не предупреждает, что на savemodeltotext опираться нельзя: в "
        "поставке 2.26.6.23 его не нашли, и «существует» здесь — догадка"
    )


@requires_code
def test_object_type_constants_match_claims_registry():
    """Числа типов в скилле совпадают с реестром утверждений замера.

    Реестр утверждений — единственное место, где те же имена и числа записаны с
    провенансом (`official-doc`, второй ответ поддержки). Расхождение означает,
    что скилл и замер говорят о разных числах.

    Запись появляется в `simintech-code` вместе с уточнением второго ответа
    вендора: пока её в checkout'е нет, проверка пропускается **с названной
    причиной** (видна под `-rs`) и оживает сама, когда запись приедет.
    """
    claims = _code_text(CLAIMS_PATH)
    if CLAIMS_OBJECT_TYPES_ID not in claims:
        pytest.skip(
            f"в checkout'е simintech-code нет записи {CLAIMS_OBJECT_TYPES_ID} — "
            "она приходит с уточнением второго ответа вендора"
        )
    entry = re.split(r"\n- id:", claims.split(CLAIMS_OBJECT_TYPES_ID, 1)[1])[0]

    source = dict(re.findall(r"`(ot\w+)` = (\d+)", entry))
    skill = dict(re.findall(r"`(ot\w+)` = (\d+)", _language_skill()))

    assert source, "в реестре утверждений не разобрались константы"
    assert skill == source, f"скилл {skill} против реестра утверждений {source}"


@requires_code
def test_traceallports_default_matches_claims_registry():
    """Default второго аргумента `traceallports`: скилл и реестр — одно знание.

    Согласованность с реестром до этого не проверялась: знание держалось
    подстрочным якорем (`ENVIRONMENT_RULE_ANCHORS`), и противоречие, дописанное
    в сохранённой подстроке, проходило набор зелёным (ре-ревью skill#13). Здесь
    обе стороны сверяются по общим фрагментам, а перечислимые инверсии
    запрещены: дрейф «обновили одну сторону» и прямые перевороты не проходят.

    Запись приходит с simintech-code PR #20; до неё в checkout'е — скип с
    названной причиной (виден под `-rs`), как у констант типов.
    """
    claims = _code_text(CLAIMS_PATH)
    if CLAIMS_TRACEALLPORTS_DEFAULT_ID not in claims:
        pytest.skip(
            f"в checkout'е simintech-code нет записи "
            f"{CLAIMS_TRACEALLPORTS_DEFAULT_ID} — она приходит с PR #20"
        )
    entry = re.split(
        r"\n- id:", claims.split(CLAIMS_TRACEALLPORTS_DEFAULT_ID, 1)[1]
    )[0]

    skill = _language_skill()
    anchor = "по умолчанию обходит сопряжённые порты"
    assert anchor in skill, (
        f"пункт про default пропал из скилла — сверять нечего (якорь {anchor!r})"
    )
    start = skill.index(anchor)
    stop = skill.find("\n- **", start)
    bullet = skill[start:] if stop == -1 else skill[start:stop]

    for fragment in TRACEALLPORTS_DEFAULT_FRAGMENTS:
        assert fragment in entry.lower(), (
            f"запись реестра потеряла «{fragment}»: знание изменилось — скилл "
            "и реестр разошлись"
        )
        assert fragment in bullet.lower(), (
            f"пункт скилла потерял «{fragment}»: знание реестра до скилла не "
            "доехало"
        )

    for inversion in TRACEALLPORTS_DEFAULT_INVERSIONS:
        assert inversion not in entry.lower(), (
            f"инверсия в записи реестра: {inversion!r}"
        )
        assert inversion not in bullet.lower(), (
            f"инверсия в пункте скилла: {inversion!r}"
        )


@requires_code
def test_help_links_point_to_registry_doc_paths():
    """URL справки в скилле — те же страницы, что и в реестре имён.

    Ссылка на справку — тоже знание: страница `getobjtypeid` названа в скилле
    именно затем, чтобы числа было с чем сверить, и опечатка в пути увела бы
    агента на 404.
    """
    _, docs = _language_registry()
    text = _language_skill()

    for name in ("createblock", "getobjtypeid"):
        doc = docs.get(name)
        assert doc, f"{name}: в реестре нет doc-пути"
        assert f"help.simintech.ru/{doc}" in text, (
            f"{name}: ссылка в скилле не совпадает с путём реестра ({doc})"
        )


def test_model_building_pointer_does_not_invent_names():
    """Скилл-указатель называет ровно те же имена семейства, что и скилл языка.

    Знание о функциях текста модели живёт в двух файлах, и правка одного без
    другого уже случалась: уточнение второго ответа вендора вносилось руками в
    три места.
    """
    in_canon = [n for n in TEXT_MODEL_FUNCTIONS if n in _language_skill()]
    in_pointer = [
        n for n in TEXT_MODEL_FUNCTIONS
        if n in (CATALOG / "simintech-model-building" / "SKILL.md").read_text(
            encoding="utf-8"
        )
    ]
    assert in_pointer == in_canon, (
        f"model-building называет {in_pointer}, language-core — {in_canon}"
    )


def test_reference_checks_are_not_skipped_in_ci():
    """В CI сверка с simintech-code обязана исполниться, а не скипнуться.

    `pytest` считает skip успехом, поэтому пропавший второй checkout оставил бы
    сборку зелёной при разошедшемся содержимом — ровно та дыра, ради которой
    сверка и заводилась. Локально (без `CI`) отсутствие checkout'а ожидаемо.
    """
    if not os.environ.get("CI"):
        pytest.skip("локальный прогон: отсутствие checkout'а ожидаемо")
    assert CODE_DIR is not None, (
        "CI без checkout'а simintech-code: сверки с источником скипнулись бы, "
        "а набор остался бы зелёным"
    )


def _vendor_help_urls() -> set[str]:
    """Все URL справки скиллов каталога — из каждого SKILL.md **и** манифеста.

    Сначала сканер был зашит на скилл языка, потом — на его манифест: ссылка,
    добавленная в манифест (так вошла `traceallports.html`, PR #13), была для
    сетевой проверки невидима (ре-ревью #13), а со вторым скиллом со ссылками
    (`simintech-langblock`) та же дыра закрывалась бы «по совпадению»
    продублированного URL. Сканируется весь каталог.
    """
    texts = []
    for skill in _skill_dirs():
        for pattern in ("*.md", "*.yaml"):
            texts.extend(p.read_text(encoding="utf-8")
                         for p in skill.glob(pattern))
    return {
        url
        for text in texts
        for url in re.findall(r"https://help\.simintech\.ru/[^\s`)\"'>]+", text)
    }


def test_manifest_help_urls_are_fed_to_the_network_check():
    """Ссылки справки из манифестов доходят до сетевой проверки, а не минуют её.

    Бессетевая половина: сетевой тест исполняется редко
    (`SIMINTECH_CHECK_LINKS=1`), и сужение сканера — «ссылка потеряна» — иначе
    прошло бы молча. Мутация «манифесты убраны из сканера» роняет этот тест.
    """
    in_manifest: set[str] = set()
    for skill in _skill_dirs():
        for mf in skill.glob("*.yaml"):
            in_manifest.update(
                re.findall(r"https://help\.simintech\.ru/[^\s`)\"'>]+",
                           mf.read_text(encoding="utf-8"))
            )
    assert in_manifest, "в манифестах нет ссылок справки — проверять нечего"
    missing = in_manifest - _vendor_help_urls()
    assert not missing, f"выпали из сетевой проверки: {sorted(missing)}"


@pytest.mark.skipif(
    os.environ.get("SIMINTECH_CHECK_LINKS") != "1",
    reason="сетевые проверки включаются SIMINTECH_CHECK_LINKS=1",
)
def test_vendor_help_links_are_reachable():
    """Страницы справки скилла (SKILL.md и манифест) отвечают 200.

    В PR-CI не исполняется: сборка не должна зависеть от чужого сайта. Но
    ссылка, которую никто не проверяет, гниёт молча — запускать вручную или по
    расписанию (`SIMINTECH_CHECK_LINKS=1 pytest tests/unit -q`).
    """
    import urllib.request

    urls = sorted(_vendor_help_urls())
    assert urls, "в скилле и манифесте нет ссылок на справку"
    for url in urls:
        with urllib.request.urlopen(url, timeout=20) as response:
            assert response.status == 200, url


#: Формулировки о **форме** отказа встроенного языка: опровергнуты замером
#: 2026-09-28 (во время расчёта `createblock` вернул `0` и не бросил ничего).
#: Агент, ждущий исключения, примет отказ за успешное создание объекта.
REFUTED_REFUSAL_SHAPE_PATTERNS = (
    re.compile(r"приходит исключением"),
    re.compile(r"возвращает исключение"),
    re.compile(r"бросает исключение"),
)

#: Правила среды, которые нельзя вывести из текста скрипта и которые теряются
#: молча при правке формулировок. Якорные строки, а не весь текст.
ENVIRONMENT_RULE_ANCHORS = (
    "предопределённая константа",          # TAB
    "только в секции `initialization`",    # где вообще можно создавать объекты
    "только в графическом контейнере",     # доступность createprimitiv
    # traceallports: default аргумента — не «0», а включённый обход;
    # сверка с реестром — test_traceallports_default_matches_claims_registry
    "по умолчанию обходит сопряжённые порты",
    # mstarter: макрос — не скрипт страницы (живой прогон 2026-10-01)
    "Контекст макроса — не скрипт страницы",
)


#: Правила блока «Язык программирования» (скилл `simintech-langblock`),
#: которые не выводятся из синтаксиса и теряются при правке формулировок:
#: загрузка входов по флагу в теле (не в initialization — там порты субмоделей
#: ещё не установлены), lengthofm про объявленную размерность, диагностика
#: выходным сигналом. Каждая фраза — в одном месте текста (дубль ослабил бы
#: якорь: удаление одного вхождения не роняло бы тест).
LANGBLOCK_ANCHORS = (
    "порты субмоделей могут быть ещё не установлены",
    "про объявленную размерность",
    "выходным сигналом и `exit`",
)


def test_universal_workflow_skill_covers_formula():
    """Скилл повторяет формулу MCP, а не пересказывает один инструмент."""
    text = (CATALOG / "simintech-universal-workflow" / "SKILL.md").read_text(
        encoding="utf-8")

    for needle in (
        "doctor",
        "load_model",
        "get_model_manifest",
        "export_model_text",
        "topology",
        "build_and_verify",
        "influence",
        "semantic_coverage",
        "structure_hash",
        "content_hash",
        "SaveProjectXML",
        "unknown",
    ):
        assert needle in text


def test_langblock_skill_keeps_its_rules():
    """Правила ЯП-блока остаются названными, а не только подразумеваемыми."""
    text = (CATALOG / "simintech-langblock" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    for anchor in LANGBLOCK_ANCHORS:
        assert anchor in text, f"правило ЯП-блока потеряно: {anchor!r}"


def test_environment_rules_stay_in_the_skill():
    """Правила среды остаются названными, а не только подразумеваемыми.

    Каждое из них стоило отдельной пробы и не выводится из текста скрипта:
    среда либо молчит, либо пишет в окно сообщений. Правка формулировки уносит
    предупреждение незаметно — набор при этом остаётся зелёным.
    """
    text = _language_skill()
    for anchor in ENVIRONMENT_RULE_ANCHORS:
        assert anchor in text, f"правило среды потеряно: {anchor!r}"


#: Утверждения, которые контур опроверг: пока они в тексте, агент обходит
#: инструменты стороной и собирает модель вручную по блокам. Список — по факту
#: формулировок, а не по смыслу абзаца: правится текст — правится и список.
REFUTED_CONTOUR_PHRASES = (
    "Готовой доставки у агента нет",
    "Инструмента для скриптов у MCP-сервера нет",
)

#: Опровергнутый отрицательный результат 2026-09-28: причина была в кавычках
#: (`chr(34)`), а не в среде. Строки держатся как якоря, чтобы абзац не вернулся
#: ни в скилл языка, ни в скилл сборки модели.
REFUTED_LOAD_PHRASES = (
    "Загрузка текста нашей стороной пока не подтверждена",
    "причина не локализована, а `createmodel` живым вызовом не проверялся",
)


def test_contour_outcomes_and_example_are_in_the_skill():
    """Скилл называет пять исходов контура и указывает на пример-сценарий.

    Исходы — контракт инструмента `run_page_script`: по ним агент решает, что
    делать дальше (повторить, остановиться, сказать человеку про неподключённый
    вход). Указатель на пример — не украшение: полный порядок шагов с численной
    приёмкой живёт там, и без ссылки агент его не найдёт.
    """
    text = _language_skill()

    missing = [name for name in CONTOUR_OUTCOMES if name not in text]
    assert not missing, f"в скилле нет исходов контура: {missing}"

    assert CONTOUR_EXAMPLE_URL in text, (
        "в скилле нет указателя на пример docs/examples/language-contour.md")


def test_skill_does_not_deny_the_contour_tools():
    """Скилл не утверждает, что доставки скрипта у агента нет.

    Так было до `simintech-mcp` PR-2 — и утверждение честно описывало тогдашнее
    состояние. Теперь оно опровергнуто: `set_page_script`, `run_page_script` и
    `inject_submodel_script` ставят тело в `initialization` и возвращают прежний
    скрипт страницы.
    """
    text = _language_skill()

    found = [phrase for phrase in REFUTED_CONTOUR_PHRASES if phrase in text]
    assert not found, (
        f"в скилле остались опровергнутые утверждения: {found} — доставка есть")


def test_model_building_points_to_the_contour():
    """Скилл сборки модели указывает на пример контура.

    Проверяется **указатель**, а не пересказ: пересказ разошёлся бы с
    `simintech-language-core` при первой же правке.
    """
    text = (CATALOG / "simintech-model-building" / "SKILL.md").read_text(
        encoding="utf-8")

    assert CONTOUR_EXAMPLE_URL in text, (
        "в скилле сборки модели нет указателя на пример контура")


def test_skills_do_not_repeat_the_refuted_load_result():
    """Отрицательный результат загрузки снят в обоих скиллах.

    `simintech-language-core` объясняет: `createmodelfromfile` объектов не
    создал из-за удвоенных кавычек, а не из-за среды; пять демонстрационных
    проектов вендора проходят (замер 2026-09-29). Пока старая формулировка
    живёт в скилле сборки модели, агент верит тому тексту, который прочитал
    первым.
    """
    for name in ("simintech-model-building", "simintech-language-core"):
        text = (CATALOG / name / "SKILL.md").read_text(encoding="utf-8")
        found = [phrase for phrase in REFUTED_LOAD_PHRASES if phrase in text]
        assert not found, f"{name}: остался опровергнутый результат: {found}"


def test_skills_do_not_misdescribe_the_shape_of_refusal():
    """Отказ языка — нулевой id, а не исключение.

    Проверяются оба скилла, которые об этом говорят: формулировка «приходит
    исключением» переворачивает смысл, а агент по ней обрабатывает отказ как
    успех.
    """
    for skill in ("simintech-language-core", "simintech-model-building"):
        text = (CATALOG / skill / "SKILL.md").read_text(encoding="utf-8")
        for pattern in REFUTED_REFUSAL_SHAPE_PATTERNS:
            found = pattern.search(text)
            assert found is None, (
                f"{skill}: «{found.group(0)}» — отказ приходит нулевым id "
                "(замер 2026-09-28), а не исключением"
            )
        assert "нулев" in text, (
            f"{skill}: не сказано, что отказ приходит нулевым id, — агент "
            "будет ждать ошибки"
        )


def test_model_building_has_variable_input_section():
    """Раздел про nport: правило, оба пути смены входов, нормализация и наложения."""
    text = (CATALOG / "simintech-model-building" / "SKILL.md").read_text(
        encoding="utf-8")
    marker = "## Блоки с переменным числом входов"
    assert marker in text, "в скилле сборки модели нет раздела про nport"
    body = text.split(marker, 1)[1].split("\n## ", 1)[0]

    for token in (
        "nport", "set_block_param", "layout_place", "normalize_only",
        "format_model", "save_screenshot", "налож", "16 px", "8 px",
        "32 px", "simintech://guides/block-sizing", "Оператор ИЛИ",
    ):
        assert token in body, f"в разделе про nport нет {token!r}"


def test_language_core_links_nport_size_rule():
    """Скилл языка связывает nport с размером и даёт указатель на канон."""
    text = (CATALOG / "simintech-language-core" / "SKILL.md").read_text(
        encoding="utf-8")
    anchor = "**`nport` и размер блока.**"
    assert anchor in text, "в скилле языка нет абзаца про nport и размер"
    window = text[text.index(anchor):text.index(anchor) + 900]

    assert "set_block_param" in window
    assert "simintech://guides/block-sizing" in window
    assert "16 px" in window


def test_manifest_lists_tools_of_variable_input_section():
    """Манифест сборки модели называет инструменты раздела про nport."""
    data = yaml.safe_load(
        (CATALOG / "simintech-model-building" / "manifest.yaml").read_text(
            encoding="utf-8"))
    tools = set(data["requires"]["mcp_tools"])

    assert {
        "set_block_param", "layout_place", "format_model", "build_model",
        "fit_port_blocks", "check_model_layout",
    } <= tools


def test_skill_guide_uris_are_known():
    """Все simintech://guides/... в скиллах принадлежат известному набору."""
    known = {
        "simintech://guides/model-text",
        "simintech://guides/wire-geometry",
        "simintech://guides/block-sizing",
        "simintech://guides/model-ir",
        "simintech://guides/workflow",
    }
    pattern = re.compile(r"simintech://guides/[a-z-]+")
    for skill in _skill_dirs():
        text = (skill / "SKILL.md").read_text(encoding="utf-8")
        found = set(pattern.findall(text))
        assert found <= known, f"{skill.name}: неизвестные guide-URI {found - known}"


def test_model_ir_skill_names_core_tools_and_verdicts():
    """Скилл Model IR называет инструменты, руководство и три вердикта.

    Без этих имён агент не найдёт точку входа в полную модель, а слово
    «partial» без вердиктов читается как синоним успеха.
    """
    skill = CATALOG / "simintech-model-ir"
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    manifest = yaml.safe_load(
        (skill / "manifest.yaml").read_text(encoding="utf-8"))

    core = {"load_model", "get_model_manifest", "query_model",
            "build_and_verify"}
    assert core <= set(manifest["requires"]["mcp_tools"])
    for name in core:
        assert name in text, f"в скилле нет {name!r}"
    for verdict in ("`passed`", "`partial`", "`failed`"):
        assert verdict in text, f"в скилле нет вердикта {verdict}"
    assert "simintech://guides/model-ir" in text
    assert "model_ref" in text


# ─── P0 CLI-first: режимы, границы достоверности и манифесты ───────

SKILL_MAX_BYTES = 64 * 1024

#: Длинное тире (em dash) в добавляемых разделах не используется.
EM_DASH = "\u2014"


def _section(text: str, heading: str) -> str:
    """Тело раздела от заголовка до следующего заголовка того же или
    старшего уровня."""
    marker = heading if heading.startswith("#") else f"## {heading}"
    assert marker in text, f"нет раздела {marker!r}"
    body = text.split(marker, 1)[1]
    if marker.startswith("## "):
        stop = body.find("\n## ")
    else:
        stop = body.find("\n### ")
        other = body.find("\n## ")
        if other != -1 and (stop == -1 or other < stop):
            stop = other
    return body if stop == -1 else body[:stop]


@pytest.mark.parametrize("skill", _skill_dirs(), ids=lambda p: p.name)
def test_skill_md_within_size_limit(skill):
    """Текст скилла отдаётся в контекст: предел 64 КиБ из skills.py."""
    size = (skill / "SKILL.md").stat().st_size
    assert size <= SKILL_MAX_BYTES, (
        f"{skill.name}: SKILL.md {size} байт больше {SKILL_MAX_BYTES}"
    )


def test_p0_added_sections_have_no_em_dash():
    """Добавленные P0-разделы и хвосты verified_note без U+2014."""
    readme = README_PATHS[0].read_text(encoding="utf-8")
    lib = _skill("simintech-library-curation")
    lang_core = _skill("simintech-language-core")
    langblock = _skill("simintech-langblock")
    sections = [
        ("README", _section(readme, "## Режимы исполнения и CLI без COM")),
        ("universal", _section(
            _skill("simintech-universal-workflow"),
            "## Режим исполнения",
        )),
        ("model-ir-hashes", _section(
            _skill("simintech-model-ir"), "### model_hash и content_hash")),
        ("model-ir-cache", _section(
            _skill("simintech-model-ir"),
            "### Рабочая ревизия и кэш файла",
        )),
        ("model-ir-example", _section(
            _skill("simintech-model-ir"), "### Анализ файла без COM")),
        ("simulation-cli", _section(
            _skill("simintech-simulation"),
            "## Офлайн-расчёт через CLI без COM",
        )),
        ("model-building-modes", _section(
            _skill("simintech-model-building"),
            "### Режимы исполнения и достоверность P0",
        )),
        ("library-new-path", lib.split(
            "**Штатный путь", 1)[1].split(
                "**Голый `simintech-generate-catalog`", 1)[0]),
        ("language-core-contexts", _section(
            lang_core, "## Контексты: макрос, страница, блок")),
        ("language-core-macro", lang_core.split(
            "- **Формы запуска макроса", 1)[1].split(
                "**Контекст макроса", 1)[0]),
        ("langblock-post-save", langblock.split(
            "После записи `Script` проверяйте последовательно:", 1)[1].split(
                "\n## ", 1)[0]),
    ]
    for name, body in sections:
        assert EM_DASH not in body, f"{name}: U+2014 в добавленном разделе"

    for skill in _skill_dirs():
        data = yaml.safe_load(
            (skill / "manifest.yaml").read_text(encoding="utf-8"))
        note = " ".join((data.get("verified_note") or "").split())
        marker = (
            "P0 (docs/cli-first-p0)"
            if "P0 (docs/cli-first-p0)" in note
            else "Обновление P0 (docs/cli-first-p0)"
        )
        assert marker in note, f"{skill.name}: нет P0-части verified_note"
        tail = note.split(marker, 1)[1]
        assert EM_DASH not in tail, (
            f"{skill.name}: U+2014 в добавленной части verified_note"
        )


def test_universal_workflow_skill_describes_modes_and_passive_doctor():
    """Скилл порядка работы называет режимы, пассивный doctor и границы P0."""
    flat = _flat(_skill("simintech-universal-workflow"))
    for needle in (
        "doctor(connect=False)",
        "не создаёт COM-клиент",
        "не подключается и не поднимает `mmain.exe`",
        "doctor(connect=True)",
        "simintech://capabilities",
        "simintech://capabilities/json",
        "SIMINTECH_MCP_BACKEND=auto|cli|file|com",
        "SIMINTECH_MCP_NO_COM=1",
        "переходный `com`",
        "только `verified` файловые, CLI и пассивные маршруты",
        "запрещают COM до вызова",
        "запрещает запуск SimInTech",
        "не повторяйте вызов через COM",
        "P01-P05/P09/P12 не выполнялись",
        "остаются `unverified`",
        "[BLOCKED]",
        "route_unverified_by_mode",
        "SIMINTECH_ARTIFACTS_DIR",
        "Файлы артефактов",
        "SIMINTECH_OUTPUT_DIR",
        "keep_copy=True",
        "read_output_file",
        "внутренняя деталь библиотеки",
        # существующие правила копии, хешей и ссылочных субмоделей сохранены
        "SaveProjectXML",
        "filename=",
        "subsystem:",
        "model_ref",
        "structure_hash",
    ):
        assert needle in flat, f"universal-workflow: нет {needle!r}"


def test_model_ir_skill_separates_file_convert_live_and_hashes():
    """Model IR различает файл, convert_project, живой путь и оба хеша."""
    flat = _flat(_skill("simintech-model-ir"))
    for needle in (
        "load_model(path=...)",
        "convert_project",
        "вне исходного дерева",
        "audit_project_outputs",
        "PathPolicyError",
        "абсолютный или сетевой путь в свойствах проекта",
        "относительными путями внутри копии",
        "каталоге результатов",
        'path=""',
        "SaveProjectXML",
        "живым COM-путём",
        "model_ref",
        "model_hash",
        "content_hash",
        "structure_hash",
        "подтверждённый кэшированный снимок",
        "origin_path",
        "зависимостей",
        "инвалидируется",
        "live=unverified",
        "P01-P05/P09/P12 не выполнялись",
        "output_path` у `convert_project` - путь к",
        "файлом внутри каталога результатов",
    ):
        assert needle in flat, f"model-ir: нет {needle!r}"


def test_simulation_skill_documents_offline_cli_without_false_verified():
    """Расчёт описывает офлайн CLI и не выдаёт rc=0 за подтверждение."""
    text = _skill("simintech-simulation")
    assert text.count("**Код возврата не доказывает расчёт.**") == 1
    flat = _flat(text)
    for needle in (
        "живой COM",
        "convert_project",
        "run_project_file",
        "без COM",
        "изолированную копию",
        "/setparameter endtime",
        "/start /run /exitonstop",
        "output_paths",
        "expected_lines",
        "expected_text",
        "audit_project_outputs",
        "PathPolicyError",
        "абсолютный или сетевой путь в свойствах проекта",
        "относительный путь внутри изолированной копии",
        "filename=out.txt",
        "абсолютный путь в каталоге результатов",
        "verify_result_file",
        "`.xprt`, `.xml` и `.pak`",
        "`.json`",
        "только на синтаксис",
        "достигнутое время",
        "итоговый маркер",
        "возвращает ошибку",
        "Артефакт читается",
        "расчёт достиг цели",
        "внутренняя деталь библиотеки",
        "свежести файла после старта операции",
        "рост модельного времени",
        "`simulate`",
        "rc=0",
        "unverified",
        "verified",
        "P09 не выполнялись",
        ".pak",
        "P10",
        "не подтверждён",
    ):
        assert needle in flat, f"simulation: нет {needle!r}"
    assert "подтверждённый валидатор" not in flat
    assert "И для `simulate`" not in text
    assert "явным разрешённым каталогом публикации" not in flat
    assert "обязан быть файлом внутри каталога результатов" in flat


def test_skills_p0_surface_and_validator_wording():
    """P0-поверхность 81 инструмент; агентский «валидатор» не обещается."""
    building = _flat(_skill("simintech-model-building"))
    assert "Полный каталог 81 инструмент" in building
    for name in ("simintech-simulation", "simintech-universal-workflow"):
        flat = _flat(_skill(name))
        assert "подтверждённый валидатор" not in flat
        assert "объявленного валидатора" not in flat
    ir_manifest = yaml.safe_load(
        (CATALOG / "simintech-model-ir" / "manifest.yaml").read_text(
            encoding="utf-8"))
    assert "run_project_file" in (
        (ir_manifest.get("requires") or {}).get("mcp_tools") or [])


def test_model_building_skill_states_p0_modes_and_contours():
    """Скилл сборки называет режимы, COM-контур правок и CLI-инструменты."""
    flat = _flat(_skill("simintech-model-building"))
    for needle in (
        "doctor(connect=False)",
        "SIMINTECH_MCP_BACKEND=auto|cli|file|com",
        "SIMINTECH_MCP_NO_COM=1",
        "apply_edits",
        "rename_blocks",
        "живым COM-контуром",
        "не переведены",
        "convert_project",
        "run_project_file",
        "без COM",
        "P01-P05/P09/P12 не выполнялись",
        "unverified",
    ):
        assert needle in flat, f"model-building: нет {needle!r}"


def test_library_curation_prefers_xprt_without_com():
    """Штатный разбор выгрузки не требует COM, Windows и comtypes."""
    flat = _flat(_skill("simintech-library-curation"))
    for needle in (
        "simintech-generate-catalog --xprt <файл> --out <выход>",
        "без COM, без Windows и без группы `com` (comtypes не нужен)",
        "simintech-api[com]",
        "отдельная задача",
        "Профиль",
        "лицензия",
        "--coverage --bin-dir",
        "затирает поставку",
    ):
        assert needle in flat, f"library-curation: нет {needle!r}"
    data = yaml.safe_load(
        (CATALOG / "simintech-library-curation" / "manifest.yaml")
        .read_text(encoding="utf-8"))
    platform = data["requires"]["platform"]
    assert "Linux" in platform
    assert "simintech-api[com]" in platform


def test_language_core_states_macro_statuses_and_contexts():
    """Контексты макроса, страницы и блока; /projmacros и /packmacros честны."""
    text = _skill("simintech-language-core")
    flat = _flat(text)
    for needle in (
        "## Контексты: макрос, страница, блок",
        "/projmacros",
        "не подтверждён",
        "/packmacros",
        "candidate_unverified",
        "get_block_script",
        "set_block_script",
        "reinitlangblock",
        "getcurrentprojectid",
        "getcurrentcontainer",
        "Контекст макроса",
    ):
        assert needle in flat, f"language-core: нет {needle!r}"
    assert "макрос исполняется" not in text


def test_langblock_manifest_lists_block_script_tools():
    """get_block_script/set_block_script в зависимостях; проверка после записи."""
    skill = CATALOG / "simintech-langblock"
    data = yaml.safe_load(
        (skill / "manifest.yaml").read_text(encoding="utf-8"))
    tools = set(data["requires"]["mcp_tools"])
    assert {"get_block_script", "set_block_script"} <= tools
    flat = _flat((skill / "SKILL.md").read_text(encoding="utf-8"))
    for needle in (
        "get_block_script",
        "set_block_script",
        "reinitlangblock",
        "После записи `Script` проверяйте последовательно",
        "после сохранения",
        "фактические пины",
    ):
        assert needle in flat, f"langblock: нет {needle!r}"


@pytest.mark.parametrize("skill", _skill_dirs(), ids=lambda p: p.name)
def test_manifest_mcp_tools_are_mentioned_in_skill(skill):
    """requires.mcp_tools не содержит инструментов, не названных в SKILL.md."""
    data = yaml.safe_load(
        (skill / "manifest.yaml").read_text(encoding="utf-8")) or {}
    tools = (data.get("requires") or {}).get("mcp_tools") or []
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    missing = [
        name for name in tools
        if not re.search(
            r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])",
            text,
        )
    ]
    assert not missing, (
        f"{skill.name}: в manifest есть не названные в SKILL инструменты: "
        f"{missing}"
    )


def test_p0_manifests_declare_new_tools():
    """Изменённые пары объявляют инструменты новых P0-путей."""
    expected = {
        "simintech-universal-workflow": {
            "doctor", "status", "convert_project", "run_macro_file",
            "run_project_file",
        },
        "simintech-model-ir": {
            "load_model", "convert_project", "status", "run_project_file",
        },
        "simintech-simulation": {
            "simulate", "convert_project", "run_project_file",
        },
        "simintech-model-building": {
            "apply_edits", "rename_blocks", "convert_project",
            "run_project_file",
        },
        "simintech-library-curation": {
            "add_block", "get_block_params", "set_block_param",
        },
        "simintech-language-core": {"get_block_script", "set_block_script"},
        "simintech-langblock": {"get_block_script", "set_block_script"},
    }
    for skill, wanted in expected.items():
        data = yaml.safe_load(
            (CATALOG / skill / "manifest.yaml").read_text(encoding="utf-8"))
        tools = set((data.get("requires") or {}).get("mcp_tools") or [])
        assert wanted <= tools, f"{skill}: нет {sorted(wanted - tools)}"


@pytest.mark.parametrize("skill", _skill_dirs(), ids=lambda p: p.name)
def test_manifest_verification_levels_are_separate(skill):
    """Манифест хранит отдельные статусы unit, имитации и живой сборки."""
    data = yaml.safe_load(
        (skill / "manifest.yaml").read_text(encoding="utf-8"))
    verification = data.get("verification") or {}
    assert verification.get("unit") == "verified", skill.name
    assert verification.get("simulation") == "verified", skill.name
    assert verification.get("live_windows") == "unverified", skill.name


@pytest.mark.parametrize("skill", _skill_dirs(), ids=lambda p: p.name)
def test_manifest_verified_note_separates_unit_and_live_probes(skill):
    """verified_note честно отделяет unit/имитацию от живых Windows-проб."""
    data = yaml.safe_load(
        (skill / "manifest.yaml").read_text(encoding="utf-8"))
    note = _flat(data.get("verified_note") or "")
    assert "unverified" in note, f"{skill.name}: нет unverified в verified_note"
    assert "не выполнялись" in note, (
        f"{skill.name}: не сказано, что живые Windows-пробы не выполнялись"
    )
    marker = (
        "P09" if skill.name == "simintech-simulation"
        else "P01-P05/P09/P12"
    )
    assert marker in note, f"{skill.name}: нет пробы {marker}"
    assert "unit" in note.lower() or "имитац" in note.lower(), (
        f"{skill.name}: verified_note не называет unit или имитацию"
    )


@pytest.mark.parametrize("readme", README_PATHS, ids=_doc_id)
def test_readme_describes_p0_modes_and_unverified(readme):
    """README называет режимы P0, CLI без COM и границу unverified."""
    flat = _flat(readme.read_text(encoding="utf-8"))
    for needle in (
        "SIMINTECH_MCP_BACKEND=auto|cli|file|com",
        "SIMINTECH_MCP_NO_COM=1",
        "doctor(connect=False)",
        "simintech://capabilities/json",
        "convert_project",
        "run_macro_file",
        "run_project_file",
        "P01-P05/P09/P12 не выполнялись",
        "unverified",
        "simintech-generate-catalog --xprt <файл> --out <выход>",
        "simintech-api[com]",
        "comtypes",
    ):
        assert needle in flat, f"{readme.name}: нет {needle!r}"
