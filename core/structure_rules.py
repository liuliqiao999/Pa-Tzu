from pathlib import Path
from functools import lru_cache
from itertools import combinations
import constant
import rules
import rule_loader
import rule_matcher

########## /////----------格局規則資料讀取----------///// ##########
structure_data_path = Path(__file__).resolve().parent / "data" / "structure"
monthly_special_path = structure_data_path / "monthly_special"
structure_selection_path = structure_data_path / "selection"
monthly_special_sections = ("jian_lu", "yang_ren", "yue_jie")

# 只緩存固定干對的十神名稱，不緩存命局或可變分析結果
_ten_god = lru_cache(maxsize = 100)(rules.ten_god)


# 返回指定文獻的月令基本取格規則
def get_monthly_basis_rules(structure_system = None):
    sections = get_structure_selection_rules(structure_system)
    records = sections.get("monthly_basis", ())
    results = {}
    for line_number, values in records:
        key = values[0]
        if key in results:
            raise ValueError(f"Conflicting monthly basis rule: {key}")
        results[key] = {
            "規則行號": line_number,
            "規則結果": tuple(None if value == "?" else value for value in values[1:])
        }
    return results

########## /////----------格局基礎規則----------///// ##########
# 判斷指定十神是否屬於普通八格; 比肩及劫財另由建祿, 月劫, 陽刃等規則處理
def is_ordinary_structure(ten_god):
    return (ten_god in constant.ten_gods and ten_god not in ("比肩", "劫財"))


# 根據日干及目標天干返回普通格局候選; 此處只識別候選格局, 不判斷是否成格
def ordinary_structure_candidate(day_stem, target_stem):
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if target_stem not in constant.ten_stems:
        raise ValueError("Invalid target stem")
    god = _ten_god(day_stem, target_stem)
    return god if is_ordinary_structure(god) else None

# 根據日干及目標五行返回十神組別; 不區分陰陽及正偏
def element_ten_god_group(day_stem, target_element):
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if target_element not in constant.five_elements:
        raise ValueError("Invalid target element")
    day_element = constant.stems_elements(day_stem)
    relation = rules.element_relation(day_element, target_element)
    return constant.ten_god_groups[relation % 5]

########## /////----------月令取格規則----------///// ##########
# 返回月支本氣天干
def monthly_main_qi(month_branch):
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    return constant.hidden_stems(month_branch)[0]

# 返回月令全部藏干的十神; 保留原有藏干排列及對應關係
def monthly_hidden_ten_gods(day_stem, month_branch):
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    hidden_stems = constant.hidden_stems(month_branch)
    return [_ten_god(day_stem, stem) for stem in hidden_stems]

# 返回月令本氣對應的十神; 不限制普通八格
def monthly_main_qi_ten_god(day_stem, month_branch):
    return monthly_hidden_ten_gods(day_stem, month_branch)[0]


# 根據月令本氣返回普通格局候選
def monthly_main_qi_structure(day_stem, month_branch):
    main_qi = monthly_main_qi(month_branch)
    return ordinary_structure_candidate(day_stem, main_qi)

# 根據月支全部藏干返回普通格局候選; 保留原有藏干排列及對應關係
def monthly_hidden_structure_candidates(day_stem, month_branch):
    ten_gods = monthly_hidden_ten_gods(day_stem, month_branch)
    return [god if is_ordinary_structure(god) else None for god in ten_gods]

########## /////----------月令透干規則----------///// ##########
# 分析月支各藏干在原局天干中的出現位置; 透干判定不包括日干, 但天干柱位保留日干
def monthly_hidden_stem_visibility(four_pillars):
    month_branch = four_pillars["month"][1]
    hidden_stems = constant.hidden_stems(month_branch)
    if hidden_stems is None:
        raise ValueError("Invalid month branch")
    positions = [[pillar for pillar in constant.natal_pillars if four_pillars[pillar][0] == stem] for stem in hidden_stems]
    visible = [any(p != "day" for p in matched) for matched in positions]
    month_visible = ["month" in matched for matched in positions]
    return {
        "月令藏干": hidden_stems,
        "藏干天干柱位": positions,
        "藏干透干": visible,
        "藏干透月干": month_visible,
        "本氣透干": visible[0],
        "本氣透月干": month_visible[0]
    }

# 返回月令藏干及透干對應的完整十神; 不限制普通八格
def monthly_visible_ten_gods(four_pillars, *, _visibility=None, _ten_gods=None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    visibility = monthly_hidden_stem_visibility(four_pillars) if _visibility is None else _visibility
    ten_gods = monthly_hidden_ten_gods(day_stem, month_branch) if _ten_gods is None else _ten_gods
    visible_ten_gods = [god if visible else None for god, visible in zip(ten_gods, visibility["藏干透干"])]
    month_visible_ten_gods = [god if visible else None for god, visible in zip(ten_gods, visibility["藏干透月干"])]
    return {
        "藏干十神": ten_gods,
        "透干十神": visible_ten_gods,
        "透月干十神": month_visible_ten_gods
    }


# 根據月令藏干及透干情況識別普通格局候選; 不設定取格優先級, 不判斷最終格局
def monthly_visible_structure_candidates(four_pillars, *, _ten_gods=None):
    ten_gods = monthly_visible_ten_gods(four_pillars) if _ten_gods is None else _ten_gods
    return {
        "藏干格局候選": [god if is_ordinary_structure(god) else None for god in ten_gods["藏干十神"]],
        "透干格局候選": [god if is_ordinary_structure(god) else None for god in ten_gods["透干十神"]],
        "透月干格局候選": [god if is_ordinary_structure(god) else None for god in ten_gods["透月干十神"]]
    }

# 識別月令藏干的透干狀態
def monthly_visibility_state(four_pillars, *, _visibility=None):
    visibility = monthly_hidden_stem_visibility(four_pillars) if _visibility is None else _visibility
    main_qi_visible = visibility["本氣透干"]
    hidden_visibility = visibility["藏干透干"]
    other_visible_count = sum(visible is True for visible in hidden_visibility[1:])
    if not main_qi_visible and other_visible_count == 0:
        return ("all_hidden_absent",)
    main_qi_state = ("main_qi_visible" if main_qi_visible else "main_qi_absent")
    if other_visible_count == 0:
        other_state = "no_other_visible"
    elif other_visible_count == 1:
        other_state = "single_other_visible"
    else:
        other_state = "multiple_other_visible"
    return (main_qi_state, other_state)

# 根據月令透干狀態匹配指定文獻的取格規則
def monthly_visibility_selection(four_pillars, structure_system = None, *, _visibility=None):
    state = monthly_visibility_state(four_pillars, _visibility=_visibility)
    selection = get_structure_selection_rule("visibility", state, structure_system)
    return {"月令透干狀態": state, **selection}

########## /////----------月令地支關係規則----------///// ##########
# 分析月令參與的完整三合及三會; 不判斷是否成功合化
def monthly_branch_combinations(four_pillars):
    day_stem = four_pillars["day"][0]
    branches = {pillar: four_pillars[pillar][1] for pillar in constant.natal_pillars}
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if any (branch not in constant.twelve_branches for branch in branches.values()):
        raise ValueError("Invalid branch")
    three_combinations = []
    three_meetings = []
    for positions in combinations(constant.natal_pillars, 3):
        if "month" not in positions:
            continue
        group = [branches[p] for p in positions]
        combine_element = rules.branch_three_combine_element(*group)
        meeting_element = rules.branch_three_meeting_element(*group)
        if combine_element is not None:
            three_combinations.append({
                "柱位": list(positions),
                "地支": group,
                "五行": combine_element,
                "十神組別": element_ten_god_group(day_stem, combine_element)
            })
        if meeting_element is not None:
            three_meetings.append({
                "柱位": list(positions),
                "地支": group,
                "五行": meeting_element,
                "十神組別": element_ten_god_group(day_stem, meeting_element)
            })
    return {"月令三合": three_combinations, "月令三會": three_meetings}

# 返回與月支形成六沖的原局柱位; 不判斷沖的有效性
def monthly_branch_clashes(four_pillars):
    month_branch = four_pillars["month"][1]
    branches = {pillar: four_pillars[pillar][1] for pillar in constant.natal_pillars}
    if any (branch not in constant.twelve_branches for branch in branches.values()):
        raise ValueError("Invalid branch")
    return [pillar for pillar, branch in branches.items() if pillar != "month" and rules.branch_six_clash_relation(month_branch, branch)]

# 根據月令地支合會關係匹配指定文獻的取格規則
def monthly_branch_combination_selection(four_pillars, structure_system = None, *, _combinations=None):
    combinations = monthly_branch_combinations(four_pillars) if _combinations is None else _combinations
    combination_types = {"月令三合": "three_combine", "月令三會": "three_meeting"}
    results = {}
    for relation, rule_type in combination_types.items():
        results[relation] = []
        if not combinations[relation]:
            continue
        selection = get_structure_selection_rule("combination", rule_type, structure_system)
        for combination in combinations[relation]:
            results[relation].append({**combination, **selection,
                                      "柱位": combination["柱位"].copy(), "地支": combination["地支"].copy()})
    return results

########## /////----------月令天干五合規則----------///// ##########
# 分析月令藏干透出後參與的天干五合; 不判斷是否成功合化
def monthly_stem_combinations(four_pillars, *, _visibility=None):
    day_stem = four_pillars["day"][0]
    stems = {pillar: four_pillars[pillar][0] for pillar in constant.natal_pillars}
    if any(stem not in constant.ten_stems for stem in stems.values()):
        raise ValueError("Invalid stem")
    visibility = monthly_hidden_stem_visibility(four_pillars) if _visibility is None else _visibility
    visible_positions = {position for positions in visibility["藏干天干柱位"] for position in positions if position != "day"}
    stem_combinations = []
    for positions in combinations(constant.natal_pillars, 2):
        monthly_positions = [p for p in positions if p in visible_positions]
        if not monthly_positions:
            continue
        group = [stems[p] for p in positions]
        element = rules.stem_five_element(*group)
        if element is None:
            continue
        stem_combinations.append({
            "柱位": list(positions),
            "天干": group,
            "十神": [_ten_god(day_stem, stem) for stem in group],
            "月令藏干透出柱位": monthly_positions,
            "月令藏干透出": [stems[p] for p in monthly_positions],
            "日干參與": "day" in positions,
            "五行": element,
            "十神組別": element_ten_god_group(day_stem, element)
        })
    return stem_combinations

########## /////----------雜氣月令規則----------///// ##########
# 判斷月支是否屬於四墓庫; 不判斷雜氣格局是否成立
# 四墓庫: 土, 地支
def is_mixed_qi_month(month_branch):
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    return constant.branches_elements(month_branch) == "土"

# 返回四墓庫對應的五行; 非四墓庫返回 None
# 五行剛好就是對應三合局五行
def monthly_storage_element(month_branch):
    if not is_mixed_qi_month(month_branch):
        return None
    return rules.branch_three_combine_group_element(month_branch)

# 返回雜氣月令的基礎特徵; 不判斷取格及刑沖開庫
def monthly_mixed_qi_features(four_pillars, *, _clashes=None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if not is_mixed_qi_month(month_branch):
        return None
    storage_element = monthly_storage_element(month_branch)
    storage_group = element_ten_god_group(day_stem, storage_element)
    clashes = monthly_branch_clashes(four_pillars) if _clashes is None else _clashes
    return {
        "墓庫五行": storage_element,
        "墓庫十神組別": storage_group,
        "月令受沖": bool(clashes),
        "月令受沖柱位": clashes.copy()
    }

# 識別雜氣月令的透干及地支會合狀態
def monthly_mixed_qi_selection_state(four_pillars, structure_system = None, *, _visible=None, _combinations=None):
    month_branch = four_pillars["month"][1]
    month_rule = get_structure_selection_rule("mixed_qi", "month_branches", structure_system)
    month_branches = month_rule["規則結果"]
    if month_branches is None:
        return {"雜氣規則適用": None, "雜氣月令規則": month_rule, "雜氣取格狀態": None}
    if month_branches == "-" or month_branch not in month_branches:
        return None
    visible = monthly_visible_ten_gods(four_pillars) if _visible is None else _visible
    visible_gods = [god for god in visible["透干十神"] if god is not None]
    combinations = monthly_branch_combination_selection(four_pillars, structure_system) if _combinations is None else _combinations
    accepted_combinations = []
    unresolved_combinations = []
    for records in combinations.values():
        for record in records:
            action = record["規則結果"]
            if action in ("retain", "-"):
                continue
            target = accepted_combinations if action == "use_combined" else unresolved_combinations
            target.append({**record, "柱位": record["柱位"].copy(), "地支": record["地支"].copy()})
    visible_count = len(visible_gods)
    combination_groups = tuple(dict.fromkeys(combination["十神組別"] for combination in accepted_combinations))
    combination_count = len(combination_groups)
    visible_groups = {constant.ten_god_groups[constant.ten_gods.index(god) // 2] for god in visible_gods}
    same_group = (visible_count > 0 and combination_count == 1 and visible_groups == set(combination_groups))
    if unresolved_combinations:
        state = None
    elif same_group:
        state = "visible_and_combination_same_group"
    elif visible_count > 0 and combination_count > 0:
        state = "visible_and_combination"
    elif visible_count == 1:
        state = "single_visible"
    elif visible_count > 1:
        state = "multiple_visible"
    elif combination_count == 1:
        state = "single_combination"
    elif combination_count > 1:
        state = "multiple_combination"
    else:
        state = "no_visible_and_combination"
    return {
        "雜氣規則適用": True,
        "雜氣月令規則": month_rule,
        "雜氣取格狀態": state,
        "透干十神": visible_gods,
        "透干數量": visible_count,
        "合會十神組別": combination_groups,
        "合會組別數量": combination_count,
        "合會取格依據": accepted_combinations,
        "未確定合會": unresolved_combinations
    }

# 根據雜氣月令狀態匹配指定文獻的取格規則
def monthly_mixed_qi_selection(four_pillars, structure_system = None, *, _visible=None, _combinations=None):
    features = monthly_mixed_qi_selection_state(four_pillars, structure_system, _visible=_visible, _combinations=_combinations)
    if features is None:
        return None
    state = features["雜氣取格狀態"]
    if state is None:
        return {**features, "規則存在": None, "規則行號": None, "規則結果": None}
    selection = get_structure_selection_rule("mixed_qi", state, structure_system)
    return {**features, **selection}

########## /////----------全局透干及取格規則----------///// ##########
# 分析原局非日干天干及其與月令藏干的關係
def global_visible_ten_gods(four_pillars):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    monthly_hidden = constant.hidden_stems(month_branch)
    results = {}
    for pillar in constant.natal_pillars:
        if pillar == "day":
            continue
        stem = four_pillars[pillar][0]
        if stem not in constant.ten_stems:
            raise ValueError("Invalid stem")
        god = _ten_god(day_stem, stem)
        results[pillar] = {
            "天干": stem,
            "十神": god,
            "十神組別": constant.ten_god_groups[constant.ten_gods.index(god) // 2],
            "月令藏干匹配": stem in monthly_hidden,
            "普通格局候選": is_ordinary_structure(god)
        }
    return results

# 分析原局各地支藏干及其普通格局候選
def global_hidden_ten_gods(four_pillars):
    day_stem = four_pillars["day"][0]
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    results = {}
    for pillar in constant.natal_pillars:
        branch = four_pillars[pillar][1]
        if branch not in constant.twelve_branches:
            raise ValueError("Invalid branch")
        hidden_stems = constant.hidden_stems(branch)
        ten_gods = [_ten_god(day_stem, stem) for stem in hidden_stems]
        results[pillar] = {
            "地支": branch,
            "藏干": list(hidden_stems),
            "藏干十神": ten_gods,
            "藏干格局候選": [god if is_ordinary_structure(god) else None for god in ten_gods]
        }
    return results

# 返回全局及月令以外的普通格局候選; 不判斷是否需要另取用神
def external_structure_candidates(four_pillars):
    visible = global_visible_ten_gods(four_pillars)
    hidden = global_hidden_ten_gods(four_pillars)
    visible_candidates = {pillar: data["十神"] for pillar, data in visible.items() if data["普通格局候選"]}
    external_visible_candidates = {pillar: data["十神"] for pillar, data in visible.items() if data["普通格局候選"] and not data["月令藏干匹配"]}
    hidden_candidates = {pillar: data["藏干格局候選"].copy() for pillar, data in hidden.items()}
    external_hidden_candidates = {pillar: candidates.copy() for pillar, candidates in hidden_candidates.items() if pillar != "month"}
    return {
        "全局透干分析": visible,
        "全局藏干分析": hidden,
        "全局透干格局候選": visible_candidates,
        "全局藏干格局候選": hidden_candidates,
        "月令以外透干格局候選": external_visible_candidates,
        "月支以外藏干格局候選": external_hidden_candidates
    }


########## /////----------人元司令取格規則----------///// ##########
# 根據已有的人元司令分析結果識別普通格局候選; 不重新計算司令, 不設定取格優先級
# command_results 為 analysis_seasonal.analyse_command() 的返回結果
def command_structure_candidates(command_results):
    if command_results is None:
        return None
    fields = ("司令十神", "司令透干", "司令透月干")
    if not isinstance(command_results, dict) or any(
        not isinstance(command_results.get(key), (list, tuple)) for key in fields
    ):
        raise ValueError("Missing or invalid command fields")
    ten_gods = command_results["司令十神"]
    # 只校驗對應單一司令符號的列表，司令時間分布另有獨立長度
    aligned = ("司令符號", "司令五行", "司令十神組別", "司令天干柱位", "司令五行關係",
               "司令五行作用", "司令生扶", "司令藏干匹配", "司令藏干五行匹配", "司令本氣匹配", "司令月支生扶一致")
    for key in fields[1:] + aligned:
        if key in command_results:
            values = command_results[key]
            if not isinstance(values, (list, tuple)) or len(values) != len(ten_gods):
                raise ValueError(f"Invalid command length: {key}")
    if any(god is not None and god not in constant.ten_gods for god in ten_gods):
        raise ValueError("Invalid command ten god")
    for key in fields[1:]:
        if any(value is not None and type(value) is not bool for value in command_results[key]):
            raise ValueError(f"Invalid command visibility: {key}")
    # 只核對已提供的資料，不由缺失值反推司令或原局
    positions = command_results.get("司令天干柱位")
    groups = command_results.get("司令十神組別")
    for i, god in enumerate(ten_gods):
        visible = command_results["司令透干"][i]
        month = command_results["司令透月干"][i]
        if month is True and visible is not True:
            raise ValueError(f"司令透月干為 True 時司令透干必須為 True: {i}")
        if positions is not None and positions[i] is not None:
            pillars = positions[i]
            if not isinstance(pillars, (list, tuple)) or any(p not in constant.natal_pillars for p in pillars):
                raise ValueError(f"司令天干柱位無效: {i}")
            if visible is not None and visible != any(p != "day" for p in pillars):
                raise ValueError(f"司令透干與柱位不符: {i}")
            if month is not None and month != ("month" in pillars):
                raise ValueError(f"司令透月干與柱位不符: {i}")
        if god is not None and groups is not None and groups[i] is not None:
            if groups[i] != constant.ten_god_groups[constant.ten_gods.index(god) // 2]:
                raise ValueError(f"司令十神與組別不符: {i}")
    # 本氣匹配必然是藏干匹配，藏干匹配必然是五行匹配
    for first, second in (("司令本氣匹配", "司令藏干匹配"), ("司令藏干匹配", "司令藏干五行匹配"),
                          ("司令本氣匹配", "司令藏干五行匹配")):
        if first in command_results and second in command_results:
            if any(a is True and b is False for a, b in zip(command_results[first], command_results[second])):
                raise ValueError(f"{first}與{second}不符")
    candidates = [god if is_ordinary_structure(god) else None for god in ten_gods]
    visible_candidates = [candidate if visible is True else None for candidate, visible in zip(candidates, command_results["司令透干"])]
    month_visible_candidates = [candidate if visible is True else None for candidate, visible in zip(candidates, command_results["司令透月干"])]
    return {
        "司令格局候選": candidates,
        "司令透干格局候選": visible_candidates,
        "司令透月干格局候選": month_visible_candidates
    }

########## /////----------月令特殊格局規則----------///// ##########
# 返回默認規則體系
def get_default_monthly_special_system():
    return rule_loader.get_default_rule_system(monthly_special_path)

# 返回所有已註冊的規則體系
def get_monthly_special_systems():
    return rule_loader.get_rule_systems(monthly_special_path)

# 校驗並返回指定規則體系
@lru_cache(maxsize = None)
def _resolve_monthly_special_system(structure_system):
    return rule_loader.resolve_rule_system(monthly_special_path, structure_system)

# 返回指定規則體系的文獻資訊
def get_monthly_special_metadata(structure_system = None):
    return rule_loader.get_rule_metadata(monthly_special_path, structure_system)

# 返回指定規則體系的文件路徑
def _get_monthly_special_file(structure_system = None):
    return rule_loader.get_rule_file(monthly_special_path, structure_system)

# 解析月令特殊格局的月支序列
def _parse_monthly_special_branches(value):
    if value == "-":
        return ()
    if value == "?":
        return None
    if not value or any(branch not in constant.twelve_branches for branch in value):
        raise ValueError(f"Invalid monthly special branches: {value}")
    if len(value) != len(set(value)):
        raise ValueError(f"Duplicate monthly special branches: {value}")
    return tuple(value)

# 讀取及解析月令特殊格局規則
def _read_monthly_special_sections(file_path):
    sections = {}
    current_section = None
    for line_number, line in rule_loader.read_rule_lines(file_path):
        if line.startswith("[") and line.endswith("]"):
            current_section = line[1:-1].strip()
            if current_section not in monthly_special_sections:
                raise ValueError(f"Invalid monthly special section at line {line_number}")
            if current_section in sections:
                raise ValueError(f"Duplicate monthly special section at line {line_number}")
            sections[current_section] = {}
            continue
        if current_section is None:
            raise ValueError(f"Missing monthly special section at line {line_number}")
        values = line.split()
        if len(values) != 2:
            raise ValueError(f"Invalid monthly special format at line {line_number}")
        day_stem, branches = values
        if day_stem not in constant.ten_stems:
            raise ValueError(f"Invalid day stem at line {line_number}")
        if day_stem in sections[current_section]:
            raise ValueError(f"Duplicate day stem at line {line_number}")
        try:
            sections[current_section][day_stem] = _parse_monthly_special_branches(branches)
        except ValueError as error:
            raise ValueError(f"{file_path.name}, line {line_number}: {error}") from error
    for section in monthly_special_sections:
        if section not in sections:
            raise ValueError(f"Missing monthly special section: {section}")
        missing_stems = [stem for stem in constant.ten_stems if stem not in sections[section]]
        if missing_stems:
            raise ValueError(f"Missing day stems in {section}: {missing_stems}")
    return sections

# 根據月令特殊格局候選匹配文獻取用及分類規則
def monthly_special_structure_selection(four_pillars, structure_system = None, *, _candidates=None):
    special_system = _resolve_monthly_special_system(structure_system)
    structure_system = _resolve_structure_selection_system(structure_system)
    if special_system != structure_system:
        raise ValueError("Inconsistent structure systems")
    candidates = monthly_special_structure_candidates(four_pillars, structure_system) if _candidates is None else _candidates
    results = {}
    for structure, candidate in candidates.items():
        if structure == "規則版本" or candidate is False:
            continue
        selection = get_structure_selection_rule("monthly_special", structure, structure_system)
        classification = get_structure_selection_rule("structure_classification", structure, structure_system)
        results[structure] = {"格局候選": candidate, "格局取用規則": selection, "格局分類規則": classification}
    return results

########## /////----------格局變化規則----------///// ##########
# 匹配格局變化規則中的客觀條件
def _match_structure_transformation_condition(condition, target, visibility, combinations):
    hidden_stems = visibility["月令藏干"]
    hidden_visibility = visibility["藏干透干"]
    if condition in ("hidden_visible", "hidden_absent"):
        if target not in constant.ten_stems:
            raise ValueError(f"Invalid target stem: {target}")
        if target not in hidden_stems:
            return False
        index = hidden_stems.index(target)
        visible = hidden_visibility[index]
        if visible is None:
            return None
        if condition == "hidden_visible":
            return visible is True
        return visible is False
    if condition in ("three_combine", "three_meeting"):
        if target not in constant.five_elements:
            raise ValueError(f"Invalid target element: {target}")
        relation = ("月令三合" if condition == "three_combine" else "月令三會")
        return any(combination["五行"] == target for combination in combinations[relation])
    raise ValueError(f"Invalid transformation condition: {condition}")

# 匹配具有多組客觀條件的格局規則
def _match_conditional_structure_rules(four_pillars, section, structure_system = None, *, _visibility=None, _combinations=None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    visibility = monthly_hidden_stem_visibility(four_pillars) if _visibility is None else _visibility
    combinations = monthly_branch_combinations(four_pillars) if _combinations is None else _combinations
    sections = get_structure_selection_rules(structure_system)
    records = sections.get(section, ())
    results = []
    for line_number, values in records:
        if len(values) < 5 or len(values) % 2 == 0:
            raise ValueError(f"Invalid {section} rule at line {line_number}")
        target_day_stem = values[0]
        target_month_branch = values[1]
        conditions = values[2:-1]
        target_structure = values[-1]
        if target_day_stem != day_stem:
            continue
        if target_month_branch != month_branch:
            continue
        condition_results = [_match_structure_transformation_condition(conditions[index], conditions[index + 1], visibility, combinations) for index in range(0, len(conditions), 2)]
        matched = rule_matcher.logical_and(condition_results)
        if matched is False:
            continue
        results.append({
            "規則分類": section,
            "匹配條件": conditions,
            "條件匹配": matched,
            "格局候選": (None if target_structure == "?" else target_structure),
            "規則行號": line_number
        })
    return results

# 匹配格局變化規則
def structure_transformation_candidates(four_pillars, structure_system = None):
    return _match_conditional_structure_rules(four_pillars, "transformation", structure_system)

# 匹配條件式格局規則
def conditional_structure_candidates(four_pillars, structure_system = None):
    return _match_conditional_structure_rules(four_pillars, "conditional_structure", structure_system)

########## /////----------主格及兼格規則----------///// ##########
# 根據文獻規則識別主格及兼格候選
def structure_coexisting_candidates(four_pillars, structure_system = None, *, _visibility=None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    visibility = monthly_hidden_stem_visibility(four_pillars) if _visibility is None else _visibility
    hidden_stems = visibility["月令藏干"]
    hidden_visibility = visibility["藏干透干"]
    sections = get_structure_selection_rules(structure_system)
    records = sections.get("coexisting", ())
    results = []
    for line_number, values in records:
        target_day_stem, target_month_branch, required_stems, primary, secondary = values
        if target_day_stem != day_stem:
            continue
        if target_month_branch != month_branch:
            continue
        condition_results = []
        for stem in required_stems:
            if stem not in hidden_stems:
                condition_results.append(False)
                continue
            index = hidden_stems.index(stem)
            condition_results.append(hidden_visibility[index])
        matched = rule_matcher.logical_and(condition_results)
        if matched is False:
            continue
        results.append({
            "所需透干": tuple(required_stems),
            "條件匹配": matched,
            "主格候選": None if primary == "?" else primary,
            "兼格候選": None if secondary == "?" else secondary,
            "規則行號": line_number
        })
    return results

########## /////----------格局取用規則體系----------///// ##########
# 返回默認格局取用規則體系
def get_default_structure_selection_system():
    return rule_loader.get_default_rule_system(structure_selection_path)

# 返回所有已註冊的格局取用規則體系
def get_structure_selection_systems():
    return rule_loader.get_rule_systems(structure_selection_path)

# 校驗並返回指定格局取用規則體系
@lru_cache(maxsize = None)
def _resolve_structure_selection_system(structure_system):
    return rule_loader.resolve_rule_system(structure_selection_path, structure_system)

# 返回指定格局取用規則體系的文獻資訊
def get_structure_selection_metadata(structure_system = None):
    return rule_loader.get_rule_metadata(structure_selection_path, structure_system)

# 返回指定格局取用規則體系的文件路徑
def _get_structure_selection_file(structure_system = None):
    return rule_loader.get_rule_file(structure_selection_path, structure_system)

# 讀取格局取用規則及保留原始行號
def _read_structure_selection_sections(file_path):
    sections = {}
    current_section = None
    for line_number, line in rule_loader.read_rule_lines(file_path):
        if line.startswith("[") and line.endswith("]"):
            current_section = line[1:-1].strip()
            if not current_section or not current_section.isidentifier():
                raise ValueError(f"{file_path.name}, line {line_number}: ""Invalid structure selection section")
            if current_section in sections:
                raise ValueError(f"{file_path.name}, line {line_number}: " f"Duplicate section: {current_section}")
            sections[current_section] = []
            continue
        if current_section is None:
            raise ValueError(f"{file_path.name}, line {line_number}: " "Missing structure selection section")
        values = tuple(line.split())
        if len(values) < 2:
            raise ValueError(f"{file_path.name}, line {line_number}: " "Invalid structure selection format")
        sections[current_section].append((line_number, values))
    if not sections:
        raise ValueError(f"{file_path.name}: Empty structure selection rules")
    for section, records in sections.items():
        if not records:
            raise ValueError(f"{file_path.name}: Empty section: {section}")
    return {section: tuple(records) for section, records in sections.items()}

# 校驗已定義的格局取用規則字段
def _validate_structure_selection_sections(sections, file_path):
    field_counts = {
        "monthly_basis": {"primary_source": 2, "external_source": 3, "external_use": 2},
        "visibility": {"main_qi_absent": 3, "main_qi_visible": 3, "all_hidden_absent": 2},
        "combination": 2,
        "mixed_qi": 2,
        "monthly_special": 2,
        "structure_classification": 2,
        "coexisting": 5,
        "exceptions": 4
    }
    for section, records in sections.items():
        schema = field_counts.get(section)
        for line_number, values in records:
            if section in ("transformation", "conditional_structure"):
                if len(values) < 5 or len(values) % 2 == 0:
                    raise ValueError(f"{file_path.name}, line {line_number}: " f"Invalid field count in {section}")
                continue
            if isinstance(schema, dict):
                expected = schema.get(values[0])
                if expected is None:
                    raise ValueError(f"{file_path.name}, line {line_number}: " f"Invalid rule: {values[0]}")
            elif isinstance(schema, int):
                expected = schema
            else:
                continue
            if len(values) != expected:
                raise ValueError(f"{file_path.name}, line {line_number}: " f"Invalid field count in {section}, " f"expected {expected}, got {len(values)}")

# 校驗格局取用規則的字段內容及條件一致性
def _validate_structure_selection_values(sections, file_path):
    structure_names = (set(constant.ten_gods) | set(constant.ten_god_groups) | {"建祿", "月劫", "陽刃", "祿劫"})
    special_names = {"建祿", "月劫", "陽刃"}
    allowed_results = {
        "visibility": {"use_visible", "retain"},
        "combination": {"use_combined", "retain"},
        "mixed_qi": {"single_use", "joint_use", "retain"},
        "monthly_special": {"external_use", "retain"},
        "structure_classification": special_names | {"祿劫"}
    }
    allowed_conditions = {
        "combination": {
            "three_combine", "three_meeting",
            "half_combine", "arched_combine"
        },
        "mixed_qi": {
            "single_visible",
            "multiple_visible",
            "single_combination",
            "multiple_combination",
            "visible_and_combination",
            "visible_and_combination_same_group",
            "no_visible_and_combination"
        },
        "monthly_special": special_names,
        "structure_classification": special_names
}
    for section, records in sections.items():
        for line_number, values in records:
            try:
                if section == "mixed_qi" and values[0] == "month_branches":
                    _parse_monthly_special_branches(values[1])
                    continue
                if section in allowed_conditions:
                    if values[0] not in allowed_conditions[section]:
                        raise ValueError(f"Invalid rule condition: {values[0]}")
                if section in allowed_results:
                    if values[-1] not in allowed_results[section] | {"?", "-"}:
                        raise ValueError(f"Invalid rule result: {values[-1]}")
                if section == "visibility" and len(values) == 3:
                    if values[1] not in ("no_other_visible", "single_other_visible", "multiple_other_visible"):
                        raise ValueError(f"Invalid visibility state: {values[1]}")
                    if values[:2] == ("main_qi_absent", "no_other_visible"):
                        raise ValueError("Use all_hidden_absent instead")
                if section in ("transformation", "conditional_structure", "coexisting"):
                    day_stem, month_branch = values[:2]
                    if day_stem not in constant.ten_stems:
                        raise ValueError(f"Invalid day stem: {day_stem}")
                    if month_branch not in constant.twelve_branches:
                        raise ValueError(f"Invalid month branch: {month_branch}")
                    hidden_stems = constant.hidden_stems(month_branch)
                    if section == "coexisting":
                        required_stems = values[2]
                        if len(required_stems) != len(set(required_stems)):
                            raise ValueError("Duplicate required stems")
                        if any(stem not in hidden_stems for stem in required_stems):
                            raise ValueError("Required stem not in monthly hidden stems")
                        for structure in values[3:]:
                            if structure not in structure_names | {"?"}:
                                raise ValueError(f"Invalid structure: {structure}")
                        continue
                    condition_pairs = tuple(zip(values[2:-1:2], values[3:-1:2]))
                    if len(condition_pairs) != len(set(condition_pairs)):
                        raise ValueError("Duplicate transformation conditions")
                    visible_stems = set()
                    absent_stems = set()
                    for condition, target in condition_pairs:
                        if condition in ("hidden_visible", "hidden_absent"):
                            if target not in hidden_stems:
                                raise ValueError(f"Invalid monthly hidden stem: {target}")
                            if condition == "hidden_visible":
                                visible_stems.add(target)
                            else:
                                absent_stems.add(target)
                        elif condition in ("three_combine", "three_meeting"):
                            if target not in constant.five_elements:
                                raise ValueError(f"Invalid target element: {target}")
                        else:
                            raise ValueError(f"Invalid condition: {condition}")
                    if visible_stems & absent_stems:
                        raise ValueError("Conflicting hidden stem conditions")
                    if values[-1] not in structure_names | {"?"}:
                        raise ValueError(f"Invalid structure: {values[-1]}")
            except ValueError as error:
                raise ValueError(f"{file_path.name}, line {line_number}, " f"section {section}: {error}") from error

# 校驗同一規則分類內是否存在完全重複的記錄; 校驗重複記錄及相同條件下的規則衝突
def _validate_structure_selection_duplicates(sections, file_path):
    for section, records in sections.items():
        seen = set()
        conditions_seen = {}
        for line_number, values in records:
            if values in seen:
                raise ValueError(f"{file_path.name}, line {line_number}: " f"Duplicate rule in {section}: {values}")
            seen.add(values)
            if section == "monthly_basis":
                conditions = values[:1]
                result = values[1:]
            elif section == "coexisting":
                conditions = (values[0], values[1], tuple(sorted(values[2])))
                result = values[3:]
            elif section in ("transformation", "conditional_structure"):
                condition_pairs = tuple(sorted(zip(values[2:-1:2], values[3:-1:2])))
                conditions = (values[0], values[1], condition_pairs)
                result = values[-1:]
            elif section in ("visibility", "combination", "mixed_qi", "monthly_special", "structure_classification"):
                conditions = values[:-1]
                result = values[-1:]
            else:
                continue
            if conditions in conditions_seen:
                previous_line, previous_result = conditions_seen[conditions]
                error_type = ("Equivalent duplicate rule" if previous_result == result else "Conflicting rule")
                raise ValueError(f"{file_path.name}, line {line_number}: " f"{error_type} in {section}; " f"previous rule at line {previous_line}")
            conditions_seen[conditions] = (line_number, result)

# 讀取、校驗及緩存指定格局取用規則體系
@lru_cache(maxsize = None)
def _load_structure_selection(structure_system):
    file_path = _get_structure_selection_file(structure_system)
    sections = _read_structure_selection_sections(file_path)
    _validate_structure_selection_sections(sections, file_path)
    _validate_structure_selection_values(sections, file_path)
    _validate_structure_selection_duplicates(sections, file_path)
    return sections

# 返回指定格局取用規則體系的全部規則
def get_structure_selection_rules(structure_system = None):
    structure_system = _resolve_structure_selection_system(structure_system)
    return _load_structure_selection(structure_system).copy()

# 建立文獻規則查詢索引; 保留原始行號及重複匹配資訊
@lru_cache(maxsize = None)
def _structure_selection_index(structure_system):
    index = {}
    for section, records in _load_structure_selection(structure_system).items():
        for line_number, values in records:
            index.setdefault((section, values[:-1]), []).append((line_number, values[-1]))
    return index

# 根據規則分類及條件查詢文獻規則
def get_structure_selection_rule(section, conditions, structure_system = None):
    structure_system = _resolve_structure_selection_system(structure_system)
    conditions = (conditions,) if isinstance(conditions, str) else tuple(conditions)
    matches = _structure_selection_index(structure_system).get((section, conditions), ())
    if len(matches) > 1:
        raise ValueError(f"Conflicting structure selection rules: {section}, {conditions}")
    if not matches:
        return {"規則存在": False, "規則行號": None, "規則結果": None}
    line_number, result = matches[0]
    return {"規則存在": True, "規則行號": line_number, "規則結果": None if result == "?" else result}

# 讀取、解析及緩存指定月令特殊格局體系
@lru_cache(maxsize = None)
def _load_monthly_special(structure_system):
    file_path = _get_monthly_special_file(structure_system)
    return _read_monthly_special_sections(file_path)

# 根據日干及格局類型返回適用月支
def get_monthly_special_branches(day_stem, structure_type, structure_system = None):
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if structure_type not in monthly_special_sections:
        raise ValueError("Invalid monthly special structure type")
    structure_system = _resolve_monthly_special_system(structure_system)
    branches = _load_monthly_special(structure_system)[structure_type][day_stem]
    return list(branches) if branches is not None else None

# 判斷是否符合指定月令特殊格局的候選條件
def is_monthly_special_structure(day_stem, month_branch, structure_type, structure_system = None):
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    branches = get_monthly_special_branches(day_stem, structure_type, structure_system)
    if branches is None:
        return None
    return month_branch in branches

# 判斷建祿格候選
def is_jian_lu_structure(day_stem, month_branch, structure_system = None):
    return is_monthly_special_structure(day_stem, month_branch, "jian_lu", structure_system)

# 判斷陽刃格候選
def is_yang_ren_structure(day_stem, month_branch, structure_system = None):
    return is_monthly_special_structure(day_stem, month_branch, "yang_ren", structure_system)

# 判斷月劫格候選
def is_yue_jie_structure(day_stem, month_branch, structure_system = None):
    return is_monthly_special_structure(day_stem, month_branch, "yue_jie", structure_system)

# 返回所有月令特殊格局的候選狀態
def monthly_special_structure_candidates(four_pillars, structure_system = None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    structure_system = _resolve_monthly_special_system(structure_system)
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    sections = _load_monthly_special(structure_system)
    return {name: None if (branches := sections[key][day_stem]) is None else month_branch in branches
            for name, key in (("建祿", "jian_lu"), ("陽刃", "yang_ren"), ("月劫", "yue_jie"))}

########## /////----------格局綜合特徵----------///// ##########
# 整合原局格局基礎特徵; 不設定取格優先級及判斷最終格局
def collect_structure_features(four_pillars, command_results = None, structure_system = None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    # 月令本氣及藏干
    hidden_ten_gods = monthly_hidden_ten_gods(day_stem, month_branch)
    visibility = monthly_hidden_stem_visibility(four_pillars)
    main_qi = visibility["月令藏干"][0]
    main_qi_ten_god = hidden_ten_gods[0]
    main_qi_structure = main_qi_ten_god if is_ordinary_structure(main_qi_ten_god) else None
    # 月令透干
    visible_ten_gods = monthly_visible_ten_gods(four_pillars, _visibility=visibility, _ten_gods=hidden_ten_gods)
    visible_candidates = monthly_visible_structure_candidates(four_pillars, _ten_gods=visible_ten_gods)
    # 月令地支關係
    branch_combinations = monthly_branch_combinations(four_pillars)
    branch_clashes = monthly_branch_clashes(four_pillars)
    stem_combinations = monthly_stem_combinations(four_pillars, _visibility=visibility) # 月令天干五合
    mixed_qi = monthly_mixed_qi_features(four_pillars, _clashes=branch_clashes) # 雜氣月令
    external_candidates = external_structure_candidates(four_pillars)# 全局格局候選
    command_candidates = command_structure_candidates(command_results)# 人元司令格局候選
    # 月令特殊格局
    structure_system = _resolve_monthly_special_system(structure_system)
    special_candidates = monthly_special_structure_candidates(four_pillars, structure_system)
    return {
        "日干": day_stem,
        "月支": month_branch,
        "月令本氣": {"本氣天干": main_qi, "本氣十神": main_qi_ten_god, "本氣格局候選": main_qi_structure},
        "月令透干": {**visibility, **visible_ten_gods, **visible_candidates},
        "月令地支關係": {**branch_combinations, "月令受沖": bool(branch_clashes), "月令受沖柱位": branch_clashes},
        "月令天干五合": stem_combinations,
        "雜氣月令": {"是否雜氣月令": mixed_qi is not None, "雜氣特徵": mixed_qi},
        "全局格局候選": external_candidates,
        "人元司令格局候選": command_candidates,
        "月令特殊格局": {"規則版本": structure_system, **special_candidates}
    }

# 匯總指定文獻的所有格局取用規則匹配結果
def collect_structure_selection(four_pillars, structure_system = None, *, _features=None):
    special_system = _resolve_monthly_special_system(structure_system)
    structure_system = _resolve_structure_selection_system(structure_system)
    special = _features["月令特殊格局"] if _features is not None else None
    if structure_system != special_system or (special is not None and special["規則版本"] != special_system):
        raise ValueError("Inconsistent structure systems")
    sections = _load_structure_selection(structure_system)
    # 半合與拱合僅保存原文，不據此推斷取格
    unsupported = {key: rows for key, rows in sections.items() if key not in (
        "monthly_basis", "visibility", "combination", "mixed_qi", "monthly_special",
        "structure_classification", "transformation", "coexisting", "conditional_structure")}
    partial = tuple(row for row in sections.get("combination", ()) if row[1][0] in ("half_combine", "arched_combine"))
    if partial:
        unsupported["combination"] = partial
    # 同一次分析內復用客觀特徵; 不建立跨命局緩存
    visibility = monthly_hidden_stem_visibility(four_pillars) if _features is None else _features["月令透干"]
    visible = monthly_visible_ten_gods(four_pillars, _visibility=visibility) if _features is None else visibility
    combinations = monthly_branch_combinations(four_pillars) if _features is None else _features["月令地支關係"]
    combination_selection = monthly_branch_combination_selection(four_pillars, structure_system, _combinations=combinations)
    return {
        "規則版本": structure_system,
        "月令基本取格": get_monthly_basis_rules(structure_system),
        "月令透干取格": monthly_visibility_selection(four_pillars, structure_system, _visibility=visibility),
        "月令地支合會取格": combination_selection,
        "雜氣月令取格": monthly_mixed_qi_selection(four_pillars, structure_system, _visible=visible, _combinations=combination_selection),
        "月令特殊格局取用": monthly_special_structure_selection(four_pillars, structure_system, _candidates=special),
        "格局變化候選": _match_conditional_structure_rules(four_pillars, "transformation", structure_system, _visibility=visibility, _combinations=combinations),
        "主格兼格候選": structure_coexisting_candidates(four_pillars, structure_system, _visibility=visibility),
        "條件式格局候選": _match_conditional_structure_rules(four_pillars, "conditional_structure", structure_system, _visibility=visibility, _combinations=combinations),
        "尚未支援的規則": unsupported
    }

# 綜合分析時兩類規則須採用相同體系，禁止默認版本交叉套用
def collect_structure_analysis(four_pillars, command_results = None, structure_system = None):
    features = collect_structure_features(four_pillars, command_results, structure_system)
    selection = collect_structure_selection(four_pillars, structure_system, _features=features)
    return {"格局基礎特徵": features, "格局取用規則": selection}

########## /////----------規則緩存管理----------///// ##########
# 清除所有格局規則緩存
def clear_structure_rules_cache():
    _ten_god.cache_clear()
    _resolve_structure_selection_system.cache_clear()
    _resolve_monthly_special_system.cache_clear()
    rule_loader.load_rule_registry.cache_clear()
    _load_monthly_special.cache_clear()
    _load_structure_selection.cache_clear()
    _structure_selection_index.cache_clear()
