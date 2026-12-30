from configparser import ConfigParser
from functools import lru_cache
from rule_matcher import numeric_operators

########## /////----------規則資料讀取----------///// ##########
# 讀取及校驗指定規則類別的總索引
@lru_cache(maxsize = None)
def load_rule_registry(rule_path):
    registry_path = rule_path / "registry.txt"
    registry = ConfigParser(interpolation = None)
    with registry_path.open("r", encoding = "utf-8") as file:
        registry.read_file(file)
    if registry.defaults():
        raise ValueError(f"Unexpected DEFAULT values: {registry_path}")
    if not registry.has_option("default", "system"):
        raise ValueError(f"Missing default rule system: {registry_path}")
    default_system = registry["default"]["system"]
    if default_system == "default" or not registry.has_section(default_system):
        raise ValueError(f"Invalid default rule system: {default_system}")
    for system in registry.sections():
        if system == "default":
            continue
        for field in ("name", "source", "file"):
            if not registry.has_option(system, field):
                raise ValueError(f"Missing {field} in rule system: {system}")
            if not registry[system][field].strip():
                raise ValueError(f"Empty {field} in rule system: {system}")
    return registry


# 返回指定規則類別的默認體系
def get_default_rule_system(rule_path):
    return load_rule_registry(rule_path)["default"]["system"]


# 返回指定規則類別的所有已註冊體系
def get_rule_systems(rule_path):
    return [system for system in load_rule_registry(rule_path).sections() if system != "default"]


# 校驗並返回指定規則體系
def resolve_rule_system(rule_path, rule_system):
    if rule_system is None:
        rule_system = get_default_rule_system(rule_path)
    if rule_system not in get_rule_systems(rule_path):
        raise ValueError(f"Invalid rule system: {rule_system}")
    return rule_system


# 返回指定規則體系的文獻資訊
def get_rule_metadata(rule_path, rule_system = None):
    rule_system = resolve_rule_system(rule_path, rule_system)
    registry = load_rule_registry(rule_path)
    return dict(registry[rule_system])


# 返回指定規則體系的文件路徑
def get_rule_file(rule_path, rule_system = None):
    metadata = get_rule_metadata(rule_path, rule_system)
    file_path = (rule_path / metadata["file"]).resolve()
    if not file_path.is_relative_to(rule_path.resolve()):
        raise ValueError(f"Invalid rule file path: {file_path}")
    if file_path.suffix.lower() != ".txt":
        raise ValueError(f"Invalid rule file format: {file_path}")
    if not file_path.is_file():
        raise FileNotFoundError(f"Rule file not found: {file_path}")
    return file_path


# 逐行讀取規則文件, 忽略空行及註釋
def read_rule_lines(file_path):
    with file_path.open("r", encoding = "utf-8") as file:
        for line_number, line in enumerate(file, start = 1):
            line = line.split("#", 1)[0].strip()
            if line:
                yield line_number, line


# 章節頭以欄位為 None 表示, 保留空節, 原文與行號, 讓各讀取器按原順序校驗
# 指定固定章名時共用章節檢查, 其餘格式保留各自的錯誤診斷
def iter_section_rows(file_path, names = None, label = None):
    section = None
    seen = set()
    for number, line in read_rule_lines(file_path):
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            if names is not None:
                if section not in names:
                    raise ValueError(f"Invalid {label} section at line {number}")
                if section in seen:
                    raise ValueError(f"Duplicate {label} section at line {number}")
                seen.add(section)
            yield number, section, line, None
        else:
            if names is not None and section is None:
                raise ValueError(f"Missing {label} section at line {number}")
            yield number, section, line, line.split()


# 工程檔共用欄位驗證, 每節須完整且每個鍵只出現一次, 保存原始行號
def _read_decision_sections(file_path, section_fields, limits, allow_unknown = False, pair_section = None, text_fields = (), set_fields = (), interval_fields = ()):
    states = {"True": True, "False": False}
    if allow_unknown:
        states["?"] = None
    sections = {}
    for number, section, line, fields in iter_section_rows(file_path):
        location = f"{file_path}, line {number}"
        if fields is None:
            if section not in section_fields or section in sections:
                raise ValueError(f"{location}: Invalid or duplicate section: {section}")
            sections[section] = {}
            continue
        if section is None:
            raise ValueError(f"{location}: Missing decision section")
        key = fields[0]
        numeric = key in limits
        # 只有領域指定的章節及欄位可接受文字或多值, 保留原序供領域校驗重複項
        if section_fields[section] == ("?",):
            if fields != ["?"]: # 僅明列整節未定義的章節接受獨立標記, 不當作空條件
                raise ValueError(f"{location}: Expected ? in {section}: {line}")
            expected = None
        elif (section, key) in set_fields:
            if len(fields) < 2:
                raise ValueError(f"{location}: Invalid fields in {section}: {line}")
            expected = tuple(fields[1:])
        elif len(fields) != (3 if numeric or section == pair_section else 2):
            raise ValueError(f"{location}: Invalid fields in {section}: {line}")
        elif (section, key) in text_fields:
            expected = fields[1]
        elif numeric:
            comparison, value = fields[1:]
            if comparison not in numeric_operators:
                raise ValueError(f"{location}: Invalid comparison: {comparison}")
            try:
                threshold = float(value)
            except ValueError as error:
                raise ValueError(f"{location}: Invalid threshold: {value}") from error
            maximum = limits[key]
            if not 0 <= threshold <= maximum:
                raise ValueError(f"{location}: Threshold outside [0, {maximum}]: {value}")
            expected = (comparison, threshold)
            # 區間的上下界可同名, 仍須逐項檢查重複及缺漏
            if (section, key) in interval_fields:
                if comparison not in ("<", "<=", ">", ">="):
                    raise ValueError(f"{location}: Invalid interval comparison: {comparison}")
                key = (key, "lower" if comparison.startswith(">") else "upper")
        else:
            try:
                if section == pair_section:
                    key = (states[fields[0]], states[fields[1]])
                expected = states[fields[-1]]
            except KeyError as error:
                raise ValueError(f"{location}: Invalid boolean in {section}: {line}") from error
        if key not in section_fields[section] or key in sections[section]:
            raise ValueError(f"{location}: Invalid or duplicate parameter in {section}: {key}")
        sections[section][key] = (number, expected)
    for name, keys in section_fields.items():
        missing = set(keys).difference(sections.get(name, ()))
        if missing:
            raise ValueError(f"{file_path}: Missing parameters in {name}: {missing}")
    return sections
