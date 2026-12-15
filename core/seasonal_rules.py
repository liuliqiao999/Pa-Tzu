import constant
from pathlib import Path
from configparser import ConfigParser
from functools import lru_cache

########## /////----------規則資料讀取----------///// ##########
# 各類文獻型規則由外部 TXT 文件提供, 共用總索引讀取及校驗機制
seasonal_data_path = Path(__file__).resolve().parent / "data"
monthly_command_path = seasonal_data_path / "monthly_command"
climate_regulation_path = seasonal_data_path / "climate_regulation"

# 讀取及校驗指定規則類別的總索引
@lru_cache(maxsize = None)
def _load_rule_registry(rule_path):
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
def _get_default_rule_system(rule_path):
    return _load_rule_registry(rule_path)["default"]["system"]

# 返回指定規則類別的所有已註冊體系
def _get_rule_systems(rule_path):
    return [system for system in _load_rule_registry(rule_path).sections() if system != "default"]

# 校驗並返回指定規則體系
def _resolve_rule_system(rule_path, rule_system):
    if rule_system is None:
        rule_system = _get_default_rule_system(rule_path)
    if rule_system not in _get_rule_systems(rule_path):
        raise ValueError(f"Invalid rule system: {rule_system}")
    return rule_system

# 返回指定規則體系的文獻資訊
def _get_rule_metadata(rule_path, rule_system = None):
    rule_system = _resolve_rule_system(rule_path, rule_system)
    registry = _load_rule_registry(rule_path)
    return dict(registry[rule_system])

# 返回指定規則體系的文件路徑
def _get_rule_file(rule_path, rule_system = None):
    metadata = _get_rule_metadata(rule_path, rule_system)
    file_path = (rule_path / metadata["file"]).resolve()
    if not file_path.is_relative_to(rule_path.resolve()):
        raise ValueError(f"Invalid rule file path: {file_path}")
    if file_path.suffix.lower() != ".txt":
        raise ValueError(f"Invalid rule file format: {file_path}")
    if not file_path.is_file():
        raise FileNotFoundError(f"Rule file not found: {file_path}")
    return file_path

# 逐行讀取規則文件, 忽略空行及註釋
def _read_rule_lines(file_path):
    with file_path.open("r", encoding = "utf-8") as file:
        for line_number, line in enumerate(file, start = 1):
            line = line.split("#", 1)[0].strip()
            if line:
                yield line_number, line

########## /////----------人元司令----------///// ##########
# 人元司令規則由 data/monthly_command 提供, 默認體系由 registry.txt 指定
# 每個月令以傳統30日為基準; 每個階段：(司令符號, 持續日數)
# 排列順序為交節後的時間先後, 而非藏干力量順序
# 多個天干共同司令時, 不額外拆分其持續日數
# 艮、坤並非十天干, 因此不指定具體天干及陰陽
command_special_elements = {"艮": "土", "坤": "土"}

# 返回默認人元司令規則體系
def get_default_command_system():
    return _get_default_rule_system(monthly_command_path)

# 返回所有已註冊的人元司令規則體系
def get_command_systems():
    return _get_rule_systems(monthly_command_path)

# 校驗並返回指定人元司令規則體系
def _resolve_command_system(command_system):
    return _resolve_rule_system(monthly_command_path, command_system)

# 返回指定人元司令規則體系的文獻資訊
def get_command_metadata(command_system = None):
    metadata = _get_rule_metadata(monthly_command_path, command_system)
    return {"name": metadata["name"], "source": metadata["source"]}

# 根據司令符號返回對應五行列表
def get_command_elements(command):
    if not isinstance(command, str) or not command:
        raise ValueError("Invalid command")
    elements = []
    for symbol in command:
        if symbol in constant.ten_stems:
            elements.append(constant.stems_elements(symbol))
        elif symbol in command_special_elements:
            elements.append(command_special_elements[symbol])
        else:
            raise ValueError(f"Invalid command symbol: {symbol}")
    return elements

# 校驗司令階段符號
def _validate_command_symbols(command):
    get_command_elements(command)
    if len(command) != len(set(command)):
        raise ValueError(f"Duplicate command symbols: {command}")
    if len(command) > 1 and any(symbol in command_special_elements for symbol in command):
        raise ValueError(f"Invalid joint command: {command}")

# 解析及校驗單個月令的人元司令分日表
def _parse_command_periods(values):
    if not values or len(values) % 2 != 0:
        raise ValueError("Invalid command period format")
    periods = []
    seen_commands = set()
    for i in range(0, len(values), 2):
        command = values[i]
        _validate_command_symbols(command)
        if command in seen_commands:
            raise ValueError(f"Duplicate command period: {command}")
        try:
            days = int(values[i + 1])
        except ValueError:
            raise ValueError(f"Invalid command duration: {values[i + 1]}")
        if days <= 0:
            raise ValueError(f"Invalid command duration: {days}")
        periods.append((command, days))
        seen_commands.add(command)
    if sum(days for _, days in periods) != 30:
        raise ValueError("Monthly command duration must equal 30 days")
    return tuple(periods)

# 讀取、解析及緩存指定人元司令規則體系
@lru_cache(maxsize = None)
def _load_monthly_command(command_system):
    file_path = _get_rule_file(monthly_command_path, command_system)
    monthly_periods = {}
    for line_number, line in _read_rule_lines(file_path):
        values = line.split()
        month_branch = values[0]
        if month_branch not in constant.twelve_branches:
            raise ValueError(f"Invalid month branch at line {line_number}")
        if month_branch in monthly_periods:
            raise ValueError(f"Duplicate month branch: {month_branch}")
        try:
            monthly_periods[month_branch] = _parse_command_periods(values[1:])
        except ValueError as error:
            raise ValueError(f"{file_path.name}, line {line_number}: {error}") from error
    missing_branches = [branch for branch in constant.twelve_branches if branch not in monthly_periods]
    if missing_branches:
        raise ValueError(f"Missing month branches: {missing_branches}")
    return monthly_periods

# 根據月支及指定流派返回人元司令分日表
def get_monthly_command_periods(month_branch, command_system = None):
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    command_system = _resolve_command_system(command_system)
    periods = _load_monthly_command(command_system)[month_branch]
    return list(periods)

# 根據司令分日表計算時間邊界
def _calculate_command_boundaries(periods):
    boundaries = [0]
    for _, days in periods:
        boundaries.append(boundaries[-1] + days)
    return boundaries

# 根據指定月支及流派計算人元司令時間邊界; 採用左閉右開區間：[start, end); 以傳統30日模型為基準
def get_command_boundaries(month_branch, command_system = None):
    periods = get_monthly_command_periods(month_branch, command_system)
    return _calculate_command_boundaries(periods)

# 根據月支、月令進度及指定流派判定人元司令; 月令進度範圍：[0, 1); 司令時間區間採用左閉右開：[start, end)
def get_monthly_command(month_branch, month_progress, command_system = None):
    if not 0 <= month_progress < 1:
        raise ValueError("Invalid month progress")
    periods = get_monthly_command_periods(month_branch, command_system)
    boundaries = _calculate_command_boundaries(periods)
    total_days = boundaries[-1]
    for i, (command, _) in enumerate(periods):
        start = boundaries[i] / total_days
        end = boundaries[i + 1] / total_days
        if start <= month_progress < end:
            return command
    raise ValueError("Invalid monthly command interval")

# 計算各司令階段在整個月令中的時間比例
# Key 為完整司令階段符號, 共同司令共享同一時間區間
def get_command_distribution(month_branch, command_system = None):
    periods = get_monthly_command_periods(month_branch, command_system)
    total_days = sum(days for _, days in periods)
    return {command: days / total_days for command, days in periods}


########## /////----------寒暖燥濕----------///// ##########
thermal_states = ["寒", "涼", "中和", "溫", "熱"] # 寒暖狀態, 由寒至暖
moisture_states = ["燥", "偏燥", "中和", "偏濕", "濕"] # 燥濕狀態, 由燥至濕

# 根據月支返回寒暖狀態
def monthly_thermal_state(month_branch):
    index = (constant.twelve_branches.index(month_branch) - 2) % 12
    q, r = divmod(index, 6)
    thermal_base = (1, 2, 3, 3, 4, 4)
    thermal_index = thermal_base[r] if q == 0 else 4 - thermal_base[r]
    return thermal_states[thermal_index]

# 根據月支返回燥濕狀態
def monthly_moisture_state(month_branch):
    index = (constant.twelve_branches.index(month_branch) - 2) % 12
    q, r = divmod(index, 6)
    moisture_base = [3, 3, 4, 1, 0, 0]
    moisture_index = 2 + (-1)**q * (moisture_base[r] - 2)
    return moisture_states[moisture_index]

# 根據天干返回基礎寒暖傾向, [中和,中和,熱,溫,中和,中和,涼,涼,寒,寒]
def stem_thermal_state(stem):
    index = constant.ten_stems.index(stem)
    thermal_indices = [2, 2, 4, 3, 2, 2, 1, 1, 0, 0]
    return thermal_states[thermal_indices[index]]

# 根據天干返回基礎燥濕傾向
def stem_moisture_state(stem):
    index = constant.ten_stems.index(stem)
    moisture_indices = [2, 2, 0, 1, 1, 3, 2, 2, 4, 4]
    return moisture_states[moisture_indices[index]]

# 根據地支返回基礎寒暖傾向
def branch_thermal_state(branch):
    index = constant.twelve_branches.index(branch)
    branch_thermal_indices = (0, 0, 2, 2, 2, 4, 4, 3, 1, 1, 2, 0)
    return thermal_states[branch_thermal_indices[index]]

# 根據地支返回基礎燥濕傾向
def branch_moisture_state(branch):
    index = constant.twelve_branches.index(branch)
    branch_moisture_indices = (4, 4, 2, 2, 4, 0, 0, 0, 2, 2, 0, 4)
    return moisture_states[branch_moisture_indices[index]]

# 根據司令符號返回寒暖傾向列表
def command_thermal_state(command):
    get_command_elements(command)
    return [stem_thermal_state(symbol) if symbol in constant.ten_stems else None for symbol in command]

# 根據司令符號返回燥濕傾向列表
def command_moisture_state(command):
    get_command_elements(command)
    return [stem_moisture_state(symbol) if symbol in constant.ten_stems else None for symbol in command]

########## /////----------調候----------///// ##########
# 調候規則由 data/climate_regulation 提供, 默認體系由 registry.txt 指定
# primary / secondary: 日干與月支對應的主要及輔助取用
# preference: 調候天干的透干及藏干偏好
# conditional: 特定條件下的取用調整規則
# "-" 表示無取用, 返回 []; "?" 表示未確定, 返回 None
# 多個天干表示候選取用, 不代表必須同時存在
# 目前取用資料尚待原文校勘, 條件規則僅解析而不執行
climate_sections = ("primary", "secondary", "preference", "conditional")
climate_preference_types = ("visible", "hidden")
climate_condition_types = ("element_excess", "stem_excess", "stem_present", "stem_absent", "before_solar_term", "on_or_after_solar_term")
climate_action_types = ("replace_primary", "replace_secondary", "add_primary", "add_secondary", "remove_stem", "set_priority")

# 返回默認調候規則體系
def get_default_climate_regulation_system():
    return _get_default_rule_system(climate_regulation_path)

# 返回所有已註冊的調候規則體系
def get_climate_regulation_systems():
    return _get_rule_systems(climate_regulation_path)

# 校驗並返回指定調候規則體系
def _resolve_climate_regulation_system(regulation_system):
    return _resolve_rule_system(climate_regulation_path, regulation_system)

# 返回指定調候規則體系的文獻資訊
def get_climate_regulation_metadata(regulation_system = None):
    return _get_rule_metadata(climate_regulation_path, regulation_system)

# 返回指定調候規則文件路徑
def _get_climate_regulation_file(regulation_system):
    return _get_rule_file(climate_regulation_path, regulation_system)

# 讀取調候規則文件並劃分各 Section
def _read_climate_sections(file_path):
    sections = {}
    current_section = None
    for line_number, line in _read_rule_lines(file_path):
        if line.startswith("[") and line.endswith("]"):
            current_section = line[1:-1].strip()
            if current_section not in climate_sections:
                raise ValueError(f"Invalid climate section at line {line_number}")
            if current_section in sections:
                raise ValueError(f"Duplicate climate section at line {line_number}")
            sections[current_section] = []
            continue
        if current_section is None:
            raise ValueError(f"Missing climate section at line {line_number}")
        sections[current_section].append(line.split())
    for section in climate_sections:
        if section not in sections:
            raise ValueError(f"Missing climate section: {section}")
    return sections

# 校驗日干及月支並返回矩陣索引
def _climate_indices(day_stem, month_branch):
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    return (constant.ten_stems.index(day_stem), constant.twelve_branches.index(month_branch))

# 校驗調候天干序列
def _validate_climate_stems(stems):
    if not stems or any(stem not in constant.ten_stems for stem in stems):
        raise ValueError(f"Invalid climate stems: {stems}")
    if len(stems) != len(set(stems)):
        raise ValueError(f"Duplicate climate stems: {stems}")

# 解析調候矩陣單元; - 表示無取用, ? 表示未確定
def _parse_climate_cell(value):
    if value == "-":
        return ()
    if value == "?":
        return None
    _validate_climate_stems(value)
    return tuple(value)

# 解析及校驗主要或輔助調候矩陣
def _parse_climate_matrix(rows):
    if len(rows) != len(constant.ten_stems) + 1:
        raise ValueError("Invalid climate matrix row count")
    if rows[0] != list(constant.twelve_branches):
        raise ValueError("Invalid climate matrix month order")
    matrix = []
    for i, row in enumerate(rows[1:]):
        if len(row) != len(constant.twelve_branches) + 1:
            raise ValueError("Invalid climate matrix column count")
        if row[0] != constant.ten_stems[i]:
            raise ValueError("Invalid climate matrix stem order")
        matrix.append(tuple(_parse_climate_cell(value) for value in row[1:]))
    return tuple(matrix)


# 解析調候天干的透干及藏干偏好
def _parse_climate_preferences(rows):
    preferences = {}
    for row in rows:
        if len(row) != 4:
            raise ValueError("Invalid climate preference format")
        day_stem, month_branch, preference_type, stems = row
        _climate_indices(day_stem, month_branch)
        if preference_type not in climate_preference_types:
            raise ValueError(f"Invalid climate preference type: {preference_type}")
        _validate_climate_stems(stems)
        key = (day_stem, month_branch)
        preference = (preference_type, tuple(stems))
        if key not in preferences:
            preferences[key] = []
        if preference in preferences[key]:
            raise ValueError(f"Duplicate climate preference: {key}")
        preferences[key].append(preference)
    return {key: tuple(values) for key, values in preferences.items()}

# 校驗調候條件及其參數
def _validate_climate_condition(condition_type, condition_value):
    if condition_type not in climate_condition_types:
        raise ValueError(f"Invalid climate condition type: {condition_type}")
    if condition_type == "element_excess":
        if condition_value not in constant.five_elements:
            raise ValueError(f"Invalid climate condition element: {condition_value}")
    elif condition_type in ("stem_excess", "stem_present", "stem_absent"):
        if condition_value not in constant.ten_stems:
            raise ValueError(f"Invalid climate condition stem: {condition_value}")
    elif condition_type in ("before_solar_term", "on_or_after_solar_term"):
        if condition_value not in constant.solar_terms:
            raise ValueError(f"Invalid climate condition solar term: {condition_value}")


# 校驗調候操作及其參數
def _validate_climate_action(action_type, action_value):
    if action_type not in climate_action_types:
        raise ValueError(f"Invalid climate action type: {action_type}")
    _validate_climate_stems(action_value)

# 解析特殊調候條件及對應操作
def _parse_climate_conditional_rules(rows):
    conditional_rules = {}
    for row in rows:
        if len(row) != 6:
            raise ValueError("Invalid climate conditional rule format")
        day_stem, month_branch, condition_type, condition_value, action_type, action_value = row
        _climate_indices(day_stem, month_branch)
        _validate_climate_condition(condition_type, condition_value)
        _validate_climate_action(action_type, action_value)
        key = (day_stem, month_branch)
        rule = ((condition_type, condition_value), (action_type, tuple(action_value)))
        if key not in conditional_rules:
            conditional_rules[key] = []
        if rule in conditional_rules[key]:
            raise ValueError(f"Duplicate climate conditional rule: {key}")
        conditional_rules[key].append(rule)
    return {key: tuple(values) for key, values in conditional_rules.items()}


# 讀取、解析及緩存指定調候規則體系
@lru_cache(maxsize = None)
def _load_climate_regulation(regulation_system):
    file_path = _get_climate_regulation_file(regulation_system)
    sections = _read_climate_sections(file_path)
    return {
        "primary": _parse_climate_matrix(sections["primary"]),
        "secondary": _parse_climate_matrix(sections["secondary"]),
        "preference": _parse_climate_preferences(sections["preference"]),
        "conditional": _parse_climate_conditional_rules(sections["conditional"])
    }


# 根據日干及月支返回主要調候天干
def climate_primary_stems(day_stem, month_branch, regulation_system = None):
    i, j = _climate_indices(day_stem, month_branch)
    regulation_system = _resolve_climate_regulation_system(regulation_system)
    stems = _load_climate_regulation(regulation_system)["primary"][i][j]
    return list(stems) if stems is not None else None


# 根據日干及月支返回輔助調候天干
def climate_secondary_stems(day_stem, month_branch, regulation_system = None):
    i, j = _climate_indices(day_stem, month_branch)
    regulation_system = _resolve_climate_regulation_system(regulation_system)
    stems = _load_climate_regulation(regulation_system)["secondary"][i][j]
    return list(stems) if stems is not None else None


# 根據日干及月支返回調候位置偏好
def get_climate_preferences(day_stem, month_branch, regulation_system = None):
    _climate_indices(day_stem, month_branch)
    regulation_system = _resolve_climate_regulation_system(regulation_system)
    preferences = _load_climate_regulation(regulation_system)["preference"]
    values = preferences.get((day_stem, month_branch), ())
    return [(preference_type, list(stems)) for preference_type, stems in values]


# 根據日干及月支返回特殊調候條件
def get_climate_conditional_rules(day_stem, month_branch, regulation_system = None):
    _climate_indices(day_stem, month_branch)
    regulation_system = _resolve_climate_regulation_system(regulation_system)
    conditional_rules = _load_climate_regulation(regulation_system)["conditional"]
    values = conditional_rules.get((day_stem, month_branch), ())
    return [{"condition": condition, "action": (action[0], list(action[1]))} for condition, action in values]


# 清除所有季節性規則緩存
def clear_seasonal_rules_cache():
    _load_rule_registry.cache_clear()
    _load_monthly_command.cache_clear()
    _load_climate_regulation.cache_clear()

