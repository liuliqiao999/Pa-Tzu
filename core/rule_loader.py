from configparser import ConfigParser
from functools import lru_cache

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


# 逐行讀取規則文件，忽略空行及註釋
def read_rule_lines(file_path):
    with file_path.open("r", encoding = "utf-8") as file:
        for line_number, line in enumerate(file, start = 1):
            line = line.split("#", 1)[0].strip()
            if line:
                yield line_number, line
