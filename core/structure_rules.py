from copy import deepcopy
from pathlib import Path
from functools import lru_cache, partial
from itertools import combinations
from math import log
import analysis_five_elements
import analysis_relations
import analysis_ten_gods
import constant
import rules
import rule_loader
import rule_matcher
import analysis_seasonal
from analysis_five_elements import _strength_ratio
from effective_relations import EffectiveRelationModel, _action_directions, _load_effective_relations, effective_relation_file
from rule_loader import _read_decision_sections
from rules import _following_month_matches, _god_groups, element_ten_god_group

########## /////----------格局規則資料讀取----------///// ##########
structure_data_path = Path(__file__).resolve().parent / "data" / "structure"
monthly_special_path = structure_data_path / "monthly_special"
structure_selection_path = structure_data_path / "selection"
following_structure_path = structure_data_path / "following_structure"
dominant_structure_path = structure_data_path / "dominant_structure"
_dominant_decision_source = "decision_rules/dominant_structure.txt"
dominant_decision_file = structure_data_path.parent / _dominant_decision_source
dominant_structures = {
    "follow_strength": ("從強", ("印星", "比劫")), "follow_prosperity": ("從旺", "比劫"),
    "qu_zhi": ("曲直", "木"), "yan_shang": ("炎上", "火"), "jia_se": ("稼穡", "土"),
    "cong_ge": ("從革", "金"), "run_xia": ("潤下", "水")
}
dominant_structure_sections = tuple(section + suffix for section in dominant_structures for suffix in ("", "_conditions", "_exceptions"))
transformation_structure_path = structure_data_path / "transformation_structure"
_transformation_decision_source = "decision_rules/transformation_structure.txt"
transformation_decision_file = structure_data_path.parent / _transformation_decision_source
transformation_structures = {
    "transform_earth": "甲己", "transform_metal": "乙庚", "transform_water": "丙辛",
    "transform_wood": "丁壬", "transform_fire": "戊癸"
}
transformation_structure_sections = tuple(section + suffix for section in transformation_structures for suffix in ("", "_conditions"))
_following_decision_source = "decision_rules/following_structure.txt"
following_decision_file = structure_data_path.parent / _following_decision_source
monthly_special_sections = ("jian_lu", "yang_ren", "yue_jie")
following_structure_sections = (
    "follow_wealth", "follow_wealth_true", "follow_wealth_false", "follow_wealth_exceptions",
    "follow_officer", "follow_officer_true", "follow_officer_false", "follow_officer_exceptions",
    "follow_output", "follow_output_exceptions", "follow_tendency", "follow_tendency_support",
    "true_following", "false_following"
)
_lu_jie_sections = ("lu_jie_use", "lu_jie_transformation", "lu_jie_exceptions")
_yang_ren_sections = ("yang_ren_use", "yang_ren_quality", "yang_ren_transformation", "yang_ren_exceptions")
_use_sections = ("lu_jie_use", "yang_ren_use")

# 只緩存固定干對的十神名稱, 不緩存命局或可變分析結果
_ten_god = lru_cache(maxsize = 100)(rules.ten_god)


# 格局依據中的元組只含規則原文, 柱位, 數值及三態等不可變資料
# 逐層隔離字典和列表, 避免反覆深拷貝原文及純量
def _copy_evidence(value):
    if isinstance(value, list):
        return [_copy_evidence(item) for item in value]
    if isinstance(value, dict):
        result = value.copy()
        for key, item in value.items():
            if type(item) is dict or type(item) is list:
                result[key] = _copy_evidence(item)
        return result
    return value


# 返回指定文獻的月令基本取格規則
def get_monthly_basis_rules(structure_system = None):
    sections = _load_structure_selection(_resolve_structure_selection_system(structure_system))
    records = sections.get("monthly_basis", ())
    results = {}
    for line_number, values in records:
        key = values[0]
        if key in results:
            raise ValueError(f"Conflicting monthly basis rule: {key}")
        results[key] = {"規則行號": line_number, "規則結果": tuple(None if value == "?" else value for value in values[1:])}
    return results


########## /////----------格局基礎規則----------///// ##########
# 普通八格不含比肩及劫財
def is_ordinary_structure(ten_god):
    return (ten_god in constant.ten_gods and ten_god not in ("比肩", "劫財"))


# 根據日干及目標天干識別普通格局候選
def ordinary_structure_candidate(day_stem, target_stem):
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if target_stem not in constant.ten_stems:
        raise ValueError("Invalid target stem")
    god = _ten_god(day_stem, target_stem)
    return god if is_ordinary_structure(god) else None


########## /////----------月令取格規則----------///// ##########
# 返回月支本氣天干
def monthly_main_qi(month_branch):
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    return constant.hidden_stems(month_branch)[0]


# 按月令藏干順序返回各自的十神
def monthly_hidden_ten_gods(day_stem, month_branch):
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    hidden_stems = constant.hidden_stems(month_branch)
    return [_ten_god(day_stem, stem) for stem in hidden_stems]


# 返回月令本氣對應的十神
def monthly_main_qi_ten_god(day_stem, month_branch):
    return monthly_hidden_ten_gods(day_stem, month_branch)[0]


# 根據月令本氣返回普通格局候選
def monthly_main_qi_structure(day_stem, month_branch):
    main_qi = monthly_main_qi(month_branch)
    return ordinary_structure_candidate(day_stem, main_qi)


# 按月支藏干順序返回普通格局候選
def monthly_hidden_structure_candidates(day_stem, month_branch):
    ten_gods = monthly_hidden_ten_gods(day_stem, month_branch)
    return [god if is_ordinary_structure(god) else None for god in ten_gods]


########## /////----------月令透干規則----------///// ##########
# 天干柱位保留日干, 判斷透干時排除日干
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


# 返回月令藏干及透干對應的完整十神
def monthly_visible_ten_gods(four_pillars, _visibility = None, _ten_gods = None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    visibility = monthly_hidden_stem_visibility(four_pillars) if _visibility is None else _visibility
    ten_gods = monthly_hidden_ten_gods(day_stem, month_branch) if _ten_gods is None else _ten_gods
    visible_ten_gods = [god if visible else None for god, visible in zip(ten_gods, visibility["藏干透干"])]
    month_visible_ten_gods = [god if visible else None for god, visible in zip(ten_gods, visibility["藏干透月干"])]
    return {"藏干十神": ten_gods, "透干十神": visible_ten_gods, "透月干十神": month_visible_ten_gods}


# 根據月令藏干及透干情況識別普通格局候選
def monthly_visible_structure_candidates(four_pillars, _ten_gods = None):
    ten_gods = monthly_visible_ten_gods(four_pillars) if _ten_gods is None else _ten_gods
    return {
        "藏干格局候選": [god if is_ordinary_structure(god) else None for god in ten_gods["藏干十神"]],
        "透干格局候選": [god if is_ordinary_structure(god) else None for god in ten_gods["透干十神"]],
        "透月干格局候選": [god if is_ordinary_structure(god) else None for god in ten_gods["透月干十神"]]
    }


# 識別月令藏干的透干狀態
def monthly_visibility_state(four_pillars, _visibility = None):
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
def monthly_visibility_selection(four_pillars, structure_system = None, _visibility = None):
    state = monthly_visibility_state(four_pillars, _visibility = _visibility)
    selection = get_structure_selection_rule("visibility", state, structure_system)
    return {"月令透干狀態": state, **selection}


########## /////----------月令地支關係規則----------///// ##########
# 分析月令參與的完整三合及三會, 不判斷合化
def monthly_branch_combinations(four_pillars):
    three_combinations, three_meetings = _structure_branch_combinations(four_pillars, monthly_only = True)
    return {"月令三合": three_combinations, "月令三會": three_meetings}


# 月令取格只看月支參與的組合, 從格客觀依據則保留全局組合
def _structure_branch_combinations(four_pillars, monthly_only):
    day_stem = four_pillars["day"][0]
    branches = {pillar: four_pillars[pillar][1] for pillar in constant.natal_pillars}
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if any(branch not in constant.twelve_branches for branch in branches.values()):
        raise ValueError("Invalid branch")
    three_combinations = []
    three_meetings = []
    for positions in combinations(constant.natal_pillars, 3):
        if monthly_only and "month" not in positions:
            continue
        group = [branches[p] for p in positions]
        for records, element in ((three_combinations, rules.branch_three_combine_element(*group)), (three_meetings, rules.branch_three_meeting_element(*group))):
            if element is not None:
                records.append({
                    "柱位": list(positions),
                    "地支": group,
                    "五行": element,
                    "十神組別": element_ten_god_group(day_stem, element)
                })
    return three_combinations, three_meetings


# 返回與月支形成六沖的原局柱位
def monthly_branch_clashes(four_pillars):
    month_branch = four_pillars["month"][1]
    branches = {pillar: four_pillars[pillar][1] for pillar in constant.natal_pillars}
    if any(branch not in constant.twelve_branches for branch in branches.values()):
        raise ValueError("Invalid branch")
    return [pillar for pillar, branch in branches.items() if pillar != "month" and rules.branch_six_clash_relation(month_branch, branch)]


# 根據月令地支合會關係匹配指定文獻的取格規則
def monthly_branch_combination_selection(four_pillars, structure_system = None, _combinations = None):
    combinations = monthly_branch_combinations(four_pillars) if _combinations is None else _combinations
    combination_types = {"月令三合": "three_combine", "月令三會": "three_meeting"}
    results = {}
    for relation, rule_type in combination_types.items():
        results[relation] = []
        if not combinations[relation]:
            continue
        selection = get_structure_selection_rule("combination", rule_type, structure_system)
        for combination in combinations[relation]:
            results[relation].append({**_copy_evidence(combination), **selection})
    return results


########## /////----------月令天干五合規則----------///// ##########
# 分析月令藏干透出後參與的天干五合
def monthly_stem_combinations(four_pillars, _visibility = None):
    return _structure_stem_combinations(four_pillars, _visibility, monthly_only = True)


# 收集天干五合, 保留月令藏干透出的位置
def _structure_stem_combinations(four_pillars, visibility, monthly_only):
    day_stem = four_pillars["day"][0]
    stems = {pillar: four_pillars[pillar][0] for pillar in constant.natal_pillars}
    if any(stem not in constant.ten_stems for stem in stems.values()):
        raise ValueError("Invalid stem")
    if visibility is None:
        visibility = monthly_hidden_stem_visibility(four_pillars)
    visible_positions = {position for positions in visibility["藏干天干柱位"] for position in positions if position != "day"}
    stem_combinations = []
    for positions in combinations(constant.natal_pillars, 2):
        monthly_positions = [p for p in positions if p in visible_positions]
        if monthly_only and not monthly_positions:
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
# 判斷月支是否屬於四墓庫
def is_mixed_qi_month(month_branch):
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    return constant.branches_elements(month_branch) == "土"


# 返回四墓庫對應的五行, 非四墓庫返回 None
# 五行剛好就是對應三合局五行
def monthly_storage_element(month_branch):
    if not is_mixed_qi_month(month_branch):
        return None
    return rules.branch_three_combine_group_element(month_branch)


# 返回雜氣月令的基礎特徵, 不判斷刑沖開庫
def monthly_mixed_qi_features(four_pillars, _clashes = None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    storage_element = monthly_storage_element(month_branch)
    if storage_element is None:
        return None
    storage_group = element_ten_god_group(day_stem, storage_element)
    clashes = monthly_branch_clashes(four_pillars) if _clashes is None else _clashes
    return {
        "墓庫五行": storage_element,
        "墓庫十神組別": storage_group,
        "月令受沖": bool(clashes),
        "月令受沖柱位": clashes.copy()
    }


# 識別雜氣月令的透干及地支會合狀態
def monthly_mixed_qi_selection_state(four_pillars, structure_system = None, _visible = None, _combinations = None):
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
            target.append(_copy_evidence(record))
    visible_count = len(visible_gods)
    combination_groups = tuple(dict.fromkeys(combination["十神組別"] for combination in accepted_combinations))
    combination_count = len(combination_groups)
    visible_groups = {_god_groups[god] for god in visible_gods}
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
def monthly_mixed_qi_selection(four_pillars, structure_system = None, _visible = None, _combinations = None):
    features = monthly_mixed_qi_selection_state(four_pillars, structure_system, _visible = _visible, _combinations = _combinations)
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
            "十神組別": _god_groups[god],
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


# 返回全局及月令以外的普通格局候選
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


########## /////----------祿劫取用規則----------///// ##########
# 只有候選名單是單一結果; 取用, 變化及例外均可同一主體多行, 逐行保留文獻依據
def get_lu_jie_rules(structure_system = None):
    structure_system = _resolve_structure_selection_system(structure_system)
    sections = _load_structure_selection(structure_system)
    result = {
        "規則版本": structure_system,
        "候選規則": get_structure_selection_rule("lu_jie_use", "candidates", structure_system),
        "取用規則": [],
        "變化規則": [],
        "例外規則": []
    }
    for section, key in (("lu_jie_use", "取用規則"), ("lu_jie_exceptions", "例外規則")):
        for line_number, values in sections.get(section, ()):
            if values[0] == "candidates":
                continue
            result[key].append({
                "規則行號": line_number,
                "主體": values[0],
                "條件": [{"動作": action, "目標": targets} for action, targets in _lu_jie_actions(section, values)]
            })
    for line_number, (source, target) in sections.get("lu_jie_transformation", ()):
        result["變化規則"].append({"規則行號": line_number, "來源": source, "目標": target})
    return result


# 透干不含日干, 藏干保留全部四支; 合會只提供組別依據, 不反推正偏或合化成功
def _structure_ten_god_sources(four_pillars, _external = None, _combinations = None, _root_cache = None):
    external = external_structure_candidates(four_pillars) if _external is None else _external
    combinations = monthly_branch_combinations(four_pillars) if _combinations is None else _combinations
    sources = {name: {"透干來源": [], "藏干來源": [], "合會來源": [], "通根透干數量": 0} for name in (*constant.ten_gods, *constant.ten_god_groups)}
    # 只在原局四支查同五行藏干; 按透出柱位計數, 不推斷根氣有效性或文獻 rooted
    natal = {pillar: four_pillars[pillar] for pillar in constant.natal_pillars}
    # 同一原局重複透出的天干共用通根結果, 仍逐柱計數
    roots = {} if _root_cache is None else _root_cache
    for pillar, record in external["全局透干分析"].items():
        stem = record["天干"]
        if stem not in roots:
            roots[stem] = analysis_five_elements.stem_has_root(stem, natal)
        for name in (record["十神"], record["十神組別"]):
            if roots[stem]:
                sources[name]["通根透干數量"] += 1
            sources[name]["透干來源"].append({
                "柱位": pillar,
                "天干": record["天干"],
                "十神": record["十神"],
                "月令藏干匹配": record["月令藏干匹配"]
            })
    for pillar, record in external["全局藏干分析"].items():
        for stem, god in zip(record["藏干"], record["藏干十神"]):
            group = _god_groups[god]
            for name in (god, group):
                sources[name]["藏干來源"].append({"柱位": pillar, "地支": record["地支"], "藏干": stem, "十神": god})
    for relation in ("月令三合", "月令三會", "地支三合", "地支三會"):
        for record in combinations.get(relation, ()):
            # 從格的完整記錄集中於干支關係, 以關係及柱位索引, 避免重複保存
            if relation in ("地支三合", "地支三會"):
                sources[record["十神組別"]]["合會來源"].append({"來源": relation, "柱位": tuple(record["柱位"])})
                continue
            sources[record["十神組別"]]["合會來源"].append({"來源": relation, **_copy_evidence(record)})
    for evidence in sources.values():
        count = len(evidence["透干來源"])
        rooted_count = evidence["通根透干數量"]
        evidence["透干數量"] = count
        evidence["存在透干通根"] = rooted_count > 0 if count else None
        evidence["全部透干通根"] = rooted_count == count if count else None
    return sources


# 保留原內部入口, 兩類取用共用同一份計算邏輯
_lu_jie_sources = _structure_ten_god_sources


# 對照文獻名單及實際透藏來源
def _attach_use_candidates(result, sources):
    names = result["候選規則"]["規則結果"]
    subjects = {row["主體"] for row in result["取用規則"]}
    for name, evidence in sources.items():
        evidence["客觀存在"] = bool(evidence["透干來源"] or evidence["藏干來源"])
        # 名單只說明文獻列出的方向, 未列出不等於文獻明文排除
        evidence["文獻列為候選"] = name in names if names is not None else None
        evidence["取用規則存在"] = name in subjects
    result["十神依據"] = sources
    result["取用候選"] = {name: {"客觀存在": sources[name]["客觀存在"], "取用規則存在": name in subjects, "有效作用": None} for name in (names or ())}


# 獨立查核祿劫取用方向, 不判斷命局是否已取建祿, 月劫, 亦不將取用方向轉為普通格局
def lu_jie_use_candidates(four_pillars, structure_system = None, _external = None, _combinations = None):
    result = get_lu_jie_rules(structure_system)
    sources = _structure_ten_god_sources(four_pillars, _external = _external, _combinations = _combinations)
    _attach_use_candidates(result, sources)
    # 只核對非日干的透出次數; 原文未指定 absent 的範圍, 不能從藏透推斷有效作用
    for row in result["取用規則"] + result["例外規則"]:
        visible_count = sources[row["主體"]]["透干數量"]
        for condition in row["條件"]:
            action = condition["動作"]
            match = None
            if action == "visible":
                match = visible_count > 0
            elif action == "visible_single":
                match = visible_count == 1
            condition["條件匹配"] = match
    for row in result["變化規則"]:
        row["條件匹配"] = None
    return result


# 月令與條件式候選可各自提供依據, 但分類和外取用必須屬於同一格局, 同一文獻
def _lu_jie_applicability(special_selection, conditional, structure_system):
    evidence = {}
    for name in ("建祿", "月劫"):
        # 月令特殊格局取用只略過明確為 False 的候選, None 仍有記錄
        monthly = special_selection.get(name)
        direct = monthly["格局候選"] if monthly is not None else False
        rows = [row.copy() for row in conditional if row["格局候選"] == name]
        candidate = rule_matcher.logical_or([direct] + [row["條件匹配"] for row in rows])
        classification = selection = None
        applicable = False
        if candidate is not False:
            if monthly is None:
                # 僅由條件式成立或待定時,原月令結果沒有該格局的文獻規則
                classification = get_structure_selection_rule("structure_classification", name, structure_system)
                selection = get_structure_selection_rule("monthly_special", name, structure_system)
            else:
                classification = monthly["格局分類規則"].copy()
                selection = monthly["格局取用規則"].copy()
            applicable = rule_matcher.logical_and((candidate, rule_matcher.match_condition(classification["規則結果"], "==", "祿劫"), rule_matcher.match_condition(selection["規則結果"], "==", "external_use")))
        evidence[name] = {
            "月令候選": direct,
            "條件式格局候選": rows,
            "格局候選": candidate,
            "格局分類規則": classification,
            "格局取用規則": selection,
            "適用": applicable
        }
    return rule_matcher.logical_or(row["適用"] for row in evidence.values()), evidence


########## /////----------陽刃取用規則----------///// ##########
# retain 只表示文獻保留陽刃分類, 不判斷成格或制刃是否有效
def _yang_ren_applicability(special_selection):
    monthly = special_selection.get("陽刃")
    # 月令特殊格局取用只略過明確為 False 的候選 未查詢與已查詢但規則缺失分開記錄
    if monthly is None:
        return False, {"月令候選": False, "格局分類規則": None, "格局取用規則": None}
    candidate = monthly["格局候選"]
    classification = monthly["格局分類規則"]
    selection = monthly["格局取用規則"]
    applicable = rule_matcher.logical_and((candidate, rule_matcher.match_condition(classification["規則結果"], "==", "陽刃"), rule_matcher.match_condition(selection["規則結果"], "==", "retain")))
    return applicable, {"月令候選": candidate, "格局分類規則": classification.copy(), "格局取用規則": selection.copy()}


# 按原文順序返回陽刃各類取用規則
def get_yang_ren_rules(structure_system = None):
    structure_system = _resolve_structure_selection_system(structure_system)
    sections = _load_structure_selection(structure_system)
    result = {"規則版本": structure_system, "候選規則": get_structure_selection_rule("yang_ren_use", "candidates", structure_system)}
    for section, key in (
        ("yang_ren_use", "取用規則"),
        ("yang_ren_quality", "格局高低規則"),
        ("yang_ren_transformation", "變化規則"),
        ("yang_ren_exceptions", "例外規則")
    ):
        result[key] = []
        for line, values in sections.get(section, ()):
            if values[0] == "candidates":
                continue
            row = {"規則行號": line, "原文": values}
            if values[0] in constant.ten_stems:
                row["日干"], row["月支"] = values[:2]
            else:
                row["主體"] = values[0]
            if section in ("yang_ren_quality", "yang_ren_transformation"):
                row["規則結果"] = values[-1]
            row["條件"] = [{"動作": action, "目標": targets} for action, targets in _yang_ren_conditions(section, values)]
            result[key].append(row)
    return result


# 根氣函數按字典順序返回四支數值; 每個天干只彙整一次, 保留所有透藏位置
def _yang_ren_roots(four_pillars, sources):
    natal = {p: four_pillars[p] for p in constant.natal_pillars}
    roots = {"柱位順序": tuple(natal)}
    for group in ("官殺", "財星"):
        stems = {}
        for kind, field in (("透干", "天干"), ("藏干", "藏干")):
            for source in sources[group][kind + "來源"]:
                stem = source[field]
                if stem not in stems:
                    raw = analysis_five_elements.root_strength(stem, natal)
                    stems[stem] = {
                        "天干": stem,
                        "十神": source["十神"],
                        "透干柱位": [],
                        "藏干柱位": [],
                        "根氣": raw,
                        "加權根氣": analysis_five_elements._weight_roots(raw)
                    }
                stems[stem][kind + "柱位"].append(source["柱位"])
        roots[group] = list(stems.values())
    return roots


# 彙整刃干, 官殺及五合依據
def _yang_ren_evidence(four_pillars, sources):
    # 只有月令藏干中的劫財可提供刃干依據 此處不判定陽刃格是否成立
    blades = [r["藏干"] for r in sources["劫財"]["藏干來源"] if r["柱位"] == "month"]
    visible = [r.copy() for r in sources["劫財"]["透干來源"] if r["天干"] in blades]
    killings = [r.copy() for r in sources["七殺"]["透干來源"]]
    pairs = []
    for blade in visible:
        for killing in killings:
            # stem_five_element 先以 stem_five_relation 核對五合,無合時返回 None
            element = rules.stem_five_element(blade["天干"], killing["天干"])
            if element is not None:
                pairs.append({
                    "天干": [blade["天干"], killing["天干"]],
                    "柱位": [blade["柱位"], killing["柱位"]],
                    "五行": element,
                    "有效合絆": None,
                    "合化成立": None
                })
    return {
        "月令劫財天干": blades,
        "刃干透干來源": visible,
        "正官透干來源": [r.copy() for r in sources["正官"]["透干來源"]],
        "七殺透干來源": killings,
        "刃殺五合": pairs,
        "有效制刃": None,
        "根氣": _yang_ren_roots(four_pillars, sources)
    }


# 原文 visible ? 未指定天干, 分列丙丁及兩種火局, 不以任一項推斷變化成立
def _yang_ren_fire_evidence(external, combinations):
    visible = external["全局透干分析"]
    evidence = {}
    for stem in ("丙", "丁"):
        evidence[stem + "透干來源"] = [{"柱位": p, "天干": stem, "十神": row["十神"]} for p, row in visible.items() if row["天干"] == stem]
    for relation in ("月令三合", "月令三會"):
        evidence[relation + "火局"] = [_copy_evidence(r) for r in combinations[relation] if r["五行"] == "火"]
    return evidence


# 核對陽刃取用規則中的客觀條件
def yang_ren_use_candidates(four_pillars, structure_system = None, _external = None, _combinations = None, _sources = None):
    result = get_yang_ren_rules(structure_system)
    external = external_structure_candidates(four_pillars) if _external is None else _external
    combinations = monthly_branch_combinations(four_pillars) if _combinations is None else _combinations
    # 同一命局若兩類取用均適用, 只複製已有依據, 候選標記依陽刃文獻重新填入
    sources = (_structure_ten_god_sources(four_pillars, _external = external, _combinations = combinations) if _sources is None else _copy_evidence(_sources))
    _attach_use_candidates(result, sources)
    evidence = _yang_ren_evidence(four_pillars, sources)
    result["陽刃客觀依據"] = evidence
    result["變化候選"] = []
    for key in ("取用規則", "格局高低規則", "例外規則", "變化規則"):
        for row in result[key]:
            # 即使局部事實已知, 仍不推斷文獻的去留, 制化, 格局高低或跨行條件
            row["條件匹配"] = None
            for condition in row["條件"]:
                condition["條件匹配"] = None
                if condition["動作"] == "blade_visible":
                    condition["條件匹配"] = bool(evidence["刃干透干來源"])
                elif key == "格局高低規則":
                    subject = sources[row["主體"]]
                    if condition["動作"] == "visible":
                        condition["條件匹配"] = subject["透干數量"] > 0
                    elif condition["動作"] == "hidden_only":
                        condition["條件匹配"] = not subject["透干數量"] and bool(subject["藏干來源"])
            if "日干" in row:
                row["日干匹配"] = row["日干"] == four_pillars["day"][0]
                row["月支匹配"] = row["月支"] == four_pillars["month"][1]
                if not row["日干匹配"] or not row["月支匹配"]:
                    row["條件匹配"] = False
                elif key == "變化規則":
                    result["變化候選"].append({
                        "規則行號": row["規則行號"],
                        "格局候選": row["規則結果"],
                        "條件匹配": None,
                        "客觀依據": _yang_ren_fire_evidence(external, combinations)
                    })
    return result


########## /////----------人元司令取格規則----------///// ##########
# 從 analysis_seasonal.analyse_command() 的結果識別普通格局候選
def command_structure_candidates(command_results):
    if command_results is None:
        return None
    fields = ("司令十神", "司令透干", "司令透月干")
    if not isinstance(command_results, dict) or any (not isinstance(command_results.get(key), (list, tuple)) for key in fields):
        raise ValueError("Missing or invalid command fields")
    ten_gods = command_results["司令十神"]
    # 只校驗對應單一司令符號的列表, 司令時間分布另有獨立長度
    aligned = ("司令符號", "司令五行", "司令十神組別", "司令天干柱位", "司令五行關係", "司令五行作用", "司令生扶", "司令藏干匹配", "司令藏干五行匹配", "司令本氣匹配", "司令月支生扶一致")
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
    # 只核對已提供的資料, 不由缺失值反推司令或原局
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
            if groups[i] != _god_groups[god]:
                raise ValueError(f"司令十神與組別不符: {i}")
    # 本氣匹配必然是藏干匹配, 藏干匹配必然是五行匹配
    for first, second in (("司令本氣匹配", "司令藏干匹配"), ("司令藏干匹配", "司令藏干五行匹配"), ("司令本氣匹配", "司令藏干五行匹配")):
        if first in command_results and second in command_results:
            if any(a is True and b is False for a, b in zip(command_results[first], command_results[second])):
                raise ValueError(f"{first}與{second}不符")
    candidates = [god if is_ordinary_structure(god) else None for god in ten_gods]
    visible_candidates = [candidate if visible is True else None for candidate, visible in zip(candidates, command_results["司令透干"])]
    month_visible_candidates = [candidate if visible is True else None for candidate, visible in zip(candidates, command_results["司令透月干"])]
    return {"司令格局候選": candidates, "司令透干格局候選": visible_candidates, "司令透月干格局候選": month_visible_candidates}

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
def _read_monthly_special_sections(file_path, _records = None):
    sections = {}
    for line_number, section, _, values in rule_loader.iter_section_rows(file_path, monthly_special_sections, "monthly special"):
        if values is None:
            sections[section] = {}
            continue
        if len(values) != 2:
            raise ValueError(f"Invalid monthly special format at line {line_number}")
        day_stem, branches = values
        if day_stem not in constant.ten_stems:
            raise ValueError(f"Invalid day stem at line {line_number}")
        if day_stem in sections[section]:
            raise ValueError(f"Duplicate day stem at line {line_number}")
        try:
            sections[section][day_stem] = _parse_monthly_special_branches(branches)
            if _records is not None:
                _records.setdefault(day_stem, {})[section] = (line_number, tuple(values))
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
def monthly_special_structure_selection(four_pillars, structure_system = None, _candidates = None):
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
        visible = hidden_visibility[hidden_stems.index(target)]
        return rule_matcher.match_condition(visible, "==", condition == "hidden_visible")
    if condition in ("three_combine", "three_meeting"):
        if target not in constant.five_elements:
            raise ValueError(f"Invalid target element: {target}")
        relation = ("月令三合" if condition == "three_combine" else "月令三會")
        return any(combination["五行"] == target for combination in combinations[relation])
    raise ValueError(f"Invalid transformation condition: {condition}")


# 匹配具有多組客觀條件的格局規則
def _match_conditional_structure_rules(four_pillars, section, structure_system = None, _visibility = None, _combinations = None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    visibility = monthly_hidden_stem_visibility(four_pillars) if _visibility is None else _visibility
    combinations = monthly_branch_combinations(four_pillars) if _combinations is None else _combinations
    sections = _load_structure_selection(_resolve_structure_selection_system(structure_system))
    records = sections.get(section, ())
    results = []
    for line_number, values in records:
        if values[:2] != (day_stem, month_branch):
            continue
        conditions = values[2:-1]
        target_structure = values[-1]
        matched = rule_matcher.logical_and(_match_structure_transformation_condition(condition, target, visibility, combinations) for condition, target in zip(conditions[::2], conditions[1::2]))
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
def structure_coexisting_candidates(four_pillars, structure_system = None, _visibility = None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    visibility = monthly_hidden_stem_visibility(four_pillars) if _visibility is None else _visibility
    sections = _load_structure_selection(_resolve_structure_selection_system(structure_system))
    records = sections.get("coexisting", ())
    results = []
    for line_number, values in records:
        if values[:2] != (day_stem, month_branch):
            continue
        required_stems, primary, secondary = values[2:]
        matched = rule_matcher.logical_and(_match_structure_transformation_condition("hidden_visible", stem, visibility, None) for stem in required_stems)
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


# 取用與從格共用分節和行號處理, 分別保留開放章名及從格整節標記的校驗
def _read_structure_sections(file_path, following = False, dominant = False, transformation = False):
    kind = "structure selection"
    sections = {}
    validate = None
    if transformation:
        kind, names, validate = "transformation structure", transformation_structure_sections, _validate_transformation_structure_rule
    elif following:
        kind, names, validate = "following structure", following_structure_sections, _validate_following_structure_rule
    elif dominant:
        kind, names, validate = "dominant structure", dominant_structure_sections, _validate_dominant_structure_rule
    if validate:
        god_names = set(constant.ten_gods) | set(constant.ten_god_groups)
    for line_number, section, _, fields in rule_loader.iter_section_rows(file_path):
        location = f"{file_path.name}, line {line_number}"
        if fields is None:
            if validate and section not in names:
                raise ValueError(f"{location}: Invalid {kind} section: {section}")
            if not section.isidentifier():
                raise ValueError(f"{location}: Invalid structure selection section")
            if section in sections:
                raise ValueError(f"{location}: Duplicate section: {section}")
            sections[section] = []
            seen = set()
            continue
        if section is None:
            raise ValueError(f"{location}: Missing {kind} section")
        values = tuple(fields)
        if validate:
            if values in seen:
                raise ValueError(f"{location}: Duplicate rule in {section}: {values}")
            marker = values in (("?",), ("-",))
            if seen and (marker or ("?",) in seen or ("-",) in seen):
                raise ValueError(f"{location}: Mixed section marker in {section}")
            if not marker:
                try:
                    validate(section, values, god_names)
                except ValueError as error:
                    raise ValueError(f"{location}, section {section}: {error}") from error
            seen.add(values)
        elif len(values) < 2:
            raise ValueError(f"{location}: Invalid structure selection format")
        sections[section].append((line_number, values))
    if not sections:
        raise ValueError(f"{file_path.name}: Empty {kind} rules")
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
        "lu_jie_transformation": 2,
        "yang_ren_transformation": 6,
        "coexisting": 5,
        "exceptions": 4
    }
    for section, records in sections.items():
        schema = field_counts.get(section)
        if schema is None and section not in ("transformation", "conditional_structure"):
            continue
        for line_number, values in records:
            if schema is None:
                if len(values) < 5 or len(values) % 2 == 0:
                    raise ValueError(f"{file_path.name}, line {line_number}: " f"Invalid field count in {section}")
                continue
            expected = schema.get(values[0]) if isinstance(schema, dict) else schema
            if expected is None:
                raise ValueError(f"{file_path.name}, line {line_number}: Invalid rule: {values[0]}")
            if len(values) != expected:
                raise ValueError(f"{file_path.name}, line {line_number}: " f"Invalid field count in {section}, " f"expected {expected}, got {len(values)}")


# 祿劫原文有無目標條件, 多目標條件及成對動作; 保留同一行的順序, 不推斷且或關係
def _lu_jie_actions(section, values):
    action = values[1]
    if section == "lu_jie_use":
        if action in ("visible", "controlled") and len(values) == 2:
            return ((action, ()),)
        if action in ("support", "absent") and len(values) >= 3:
            return ((action, values[2:]),)
    elif values[1:] == ("visible_single", "rooted"):
        return (("visible_single", ()), ("rooted", ()))
    elif len(values) % 2 == 1:
        pairs = tuple(zip(values[1::2], values[2::2]))
        if all(name in ("remove", "retain") for name, _ in pairs):
            return tuple((name, (target,)) for name, target in pairs)
    raise ValueError(f"Invalid lu_jie action or targets: {values[1:]}")


# 陽刃只拆分原文已有的句式; 保留同一行的動作及目標順序, 不推定多目標間的邏輯
def _yang_ren_conditions(section, values):
    if section == "yang_ren_use":
        if values[1] == "support" and len(values) >= 3:
            return (("support", values[2:]),)
        if values[1:] == ("avoid", "controlled"):
            return (("avoid", ("controlled",)),)
        if values[1:3] == ("rooted_deep", "support") and len(values) >= 4:
            return (("rooted_deep", ()), ("support", values[3:]))
    elif section == "yang_ren_quality":
        if values[-1] in ("high", "low") and values[1:-1] in (("visible", "rooted_deep"), ("visible", "rooted_shallow"), ("hidden_only",)):
            return tuple((action, ()) for action in values[1:-1])
    elif section == "yang_ren_transformation":
        if values[2] == "visible" and values[3] in (*constant.ten_stems, "?") and values[4] == "fire_combination":
            return (("visible", values[3:4]), ("fire_combination", ()))
    elif section == "yang_ren_exceptions":
        if values[0] in constant.ten_stems:
            if len(values) >= 4 and values[2] == "support":
                return (("support", values[3:]),)
            if values[2:3] == ("transformed",) and values[4:5] == ("visible",):
                if len(values) == 8 and values[6] == "retain":
                    return (("transformed", values[3:4]), ("visible", values[5:6]), ("retain", values[7:]))
                if len(values) == 11 and values[7::2] == ("remove", "retain"):
                    return (("transformed", values[3:4]), ("visible", values[5:7]), ("remove", values[8:9]), ("retain", values[10:]))
        elif values[1:] in (("blade_combined",), ("excessive",)):
            return ((values[1], ()),)
        elif len(values) == 3 and values[1] in ("protect", "control"):
            return ((values[1], values[2:]),)
        elif len(values) == 4 and values[1:3] == ("blade_visible", "retain"):
            return (("blade_visible", ()), ("retain", values[3:]))
        elif len(values) == 5 and values[1::2] == ("remove", "retain"):
            return (("remove", values[2:3]), ("retain", values[4:]))
    raise ValueError(f"Invalid {section} rule: {values}")


# 校驗陽刃規則的干支及動作目標, 返回待核對的十神名稱
def _yang_ren_rule_names(section, values):
    if section == "yang_ren_transformation" or values[0] in constant.ten_stems:
        if values[0] not in constant.ten_stems or values[1] not in constant.twelve_branches:
            raise ValueError(f"Invalid day stem or month branch: {values[:2]}")
        names = values[-1:] if section == "yang_ren_transformation" else ()
    else:
        names = values[:1]
    actions = _yang_ren_conditions(section, values)
    decisions = set()
    for action, targets in actions:
        if section == "yang_ren_transformation" or action == "avoid":
            continue
        if len(set(targets)) != len(targets):
            raise ValueError("Duplicate yang_ren targets")
        if action in ("remove", "retain"):
            if decisions.intersection(targets):
                raise ValueError("Conflicting yang_ren targets")
            decisions.update(targets)
        names += targets
    return names


# 校驗格局取用規則的字段內容及條件一致性
def _validate_structure_selection_values(sections, file_path):
    god_names = set(constant.ten_gods) | set(constant.ten_god_groups)
    special_names = {"建祿", "月劫", "陽刃"}
    structure_names = god_names | special_names | {"祿劫", "?"}
    allowed_results = {
        "visibility": {"use_visible", "retain"},
        "combination": {"use_combined", "retain"},
        "mixed_qi": {"single_use", "joint_use", "retain"},
        "monthly_special": {"external_use", "retain"},
        "structure_classification": special_names | {"祿劫"}
    }
    allowed_conditions = {
        "combination": {"three_combine", "three_meeting", "half_combine", "arched_combine"},
        "mixed_qi": {"single_visible", "multiple_visible", "single_combination", "multiple_combination", "visible_and_combination", "visible_and_combination_same_group", "no_visible_and_combination"},
        "monthly_special": special_names,
        "structure_classification": special_names
    }
    for section, records in sections.items():
        for line_number, values in records:
            try:
                if section in _lu_jie_sections or section in _yang_ren_sections:
                    if section in _use_sections and values[0] == "candidates":
                        names = values[1:]
                        if names in (("?",), ("-",)):
                            continue
                        if len(set(names)) != len(names):
                            raise ValueError(f"Duplicate candidates in {section}")
                    elif section in _yang_ren_sections:
                        names = _yang_ren_rule_names(section, values)
                    elif section == "lu_jie_transformation":
                        names = values
                    else:
                        actions = _lu_jie_actions(section, values)
                        targets = tuple(target for _, group in actions for target in group)
                        if len(set(targets)) != len(targets):
                            raise ValueError("Duplicate or conflicting lu_jie targets")
                        names = (values[0], *targets)
                    for name in names:
                        if name not in god_names:
                            raise ValueError(f"Invalid ten god or group: {name}")
                    continue
                if section == "mixed_qi" and values[0] == "month_branches":
                    _parse_monthly_special_branches(values[1])
                    continue
                if section in allowed_conditions and values[0] not in allowed_conditions[section]:
                    raise ValueError(f"Invalid rule condition: {values[0]}")
                if section in allowed_results and values[-1] not in allowed_results[section] | {"?", "-"}:
                    raise ValueError(f"Invalid rule result: {values[-1]}")
                if section == "visibility" and len(values) == 3:
                    if values[1] not in ("no_other_visible", "single_other_visible", "multiple_other_visible"):
                        raise ValueError(f"Invalid visibility state: {values[1]}")
                    if values[:2] == ("main_qi_absent", "no_other_visible"):
                        raise ValueError("Use all_hidden_absent instead")
                if section not in ("transformation", "conditional_structure", "coexisting"):
                    continue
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
                    results = values[3:]
                else:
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
                    results = values[-1:]
                for structure in results:
                    if structure not in structure_names:
                        raise ValueError(f"Invalid structure: {structure}")
            except ValueError as error:
                raise ValueError(f"{file_path.name}, line {line_number}, " f"section {section}: {error}") from error


# 校驗同一分類內的重複記錄及條件衝突
def _validate_structure_selection_duplicates(sections, file_path):
    for section, records in sections.items():
        seen = set()
        conditions_seen = {}
        for line_number, values in records:
            if values in seen:
                raise ValueError(f"{file_path.name}, line {line_number}: " f"Duplicate rule in {section}: {values}")
            seen.add(values)
            if section == "monthly_basis" or (section in _use_sections and values[0] == "candidates"):
                conditions = values[:1]
                result = values[1:]
            elif section == "coexisting":
                conditions = (values[0], values[1], tuple(sorted(values[2])))
                result = values[3:]
            elif section in ("transformation", "conditional_structure"):
                condition_pairs = tuple(sorted(zip(values[2:-1:2], values[3:-1:2])))
                conditions = (values[0], values[1], condition_pairs)
                result = values[-1:]
            elif section in ("visibility", "combination", "mixed_qi", "monthly_special", "structure_classification", "yang_ren_quality", "yang_ren_transformation"):
                conditions = values[:-1]
                result = values[-1:]
            else:
                continue
            if conditions in conditions_seen:
                previous_line, previous_result = conditions_seen[conditions]
                error_type = ("Equivalent duplicate rule" if previous_result == result else "Conflicting rule")
                raise ValueError(f"{file_path.name}, line {line_number}: " f"{error_type} in {section}; " f"previous rule at line {previous_line}")
            conditions_seen[conditions] = (line_number, result)


# 讀取, 校驗及緩存指定格局取用規則體系
@lru_cache(maxsize = None)
def _load_structure_selection(structure_system):
    file_path = rule_loader.get_rule_file(structure_selection_path, structure_system)
    sections = _read_structure_sections(file_path)
    _validate_structure_selection_sections(sections, file_path)
    _validate_structure_selection_values(sections, file_path)
    _validate_structure_selection_duplicates(sections, file_path)
    return sections


# 返回指定格局取用規則體系的全部規則
def get_structure_selection_rules(structure_system = None):
    structure_system = _resolve_structure_selection_system(structure_system)
    return _load_structure_selection(structure_system).copy()


# 建立文獻索引, 保留原始行號及重複匹配資訊
@lru_cache(maxsize = None)
def _structure_selection_index(structure_system):
    index = {}
    for section, records in _load_structure_selection(structure_system).items():
        for line_number, values in records:
            if section in _yang_ren_sections and values[0] in constant.ten_stems:
                conditions, result = values[:2], values[2:]
            elif section in _lu_jie_sections or section in _yang_ren_sections:
                conditions, result = values[:1], values[1:]
            else:
                conditions, result = values[:-1], values[-1]
            index.setdefault((section, conditions), []).append((line_number, result))
    return index


# 根據規則分類及條件查詢文獻規則
def get_structure_selection_rule(section, conditions, structure_system = None):
    structure_system = _resolve_structure_selection_system(structure_system)
    conditions = (conditions,) if isinstance(conditions, str) else tuple(conditions)
    matches = _structure_selection_index(structure_system).get((section, conditions), ())
    # 祿劫, 陽刃按主體或日干月支查詢, 逐行返回, 避免遺失同主體的其他規則
    if matches and (section in _lu_jie_sections or section in _yang_ren_sections) and conditions != ("candidates",):
        lines, rows = zip(*matches)
        return {"規則存在": True, "規則行號": lines, "規則結果": rows}
    if len(matches) > 1:
        raise ValueError(f"Conflicting structure selection rules: {section}, {conditions}")
    if not matches:
        return {"規則存在": False, "規則行號": None, "規則結果": None}
    line_number, result = matches[0]
    if section in _use_sections and conditions == ("candidates",):
        if result == ("?",):
            result = None
        elif result == ("-",):
            result = ()
    return {"規則存在": True, "規則行號": line_number, "規則結果": None if result == "?" else result}


# 讀取, 解析及緩存指定月令特殊格局體系
@lru_cache(maxsize = None)
def _load_monthly_special(structure_system):
    file_path = rule_loader.get_rule_file(monthly_special_path, structure_system)
    records = {}
    return _read_monthly_special_sections(file_path, records), records


# 根據日干及格局類型返回適用月支
def get_monthly_special_branches(day_stem, structure_type, structure_system = None):
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if structure_type not in monthly_special_sections:
        raise ValueError("Invalid monthly special structure type")
    structure_system = _resolve_monthly_special_system(structure_system)
    sections, _ = _load_monthly_special(structure_system)
    branches = sections[structure_type][day_stem]
    return list(branches) if branches is not None else None


# 判斷是否符合指定月令特殊格局的候選條件
def is_monthly_special_structure(day_stem, month_branch, structure_type, structure_system = None):
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    branches = get_monthly_special_branches(day_stem, structure_type, structure_system)
    return rule_matcher.match_condition(month_branch, "in", branches)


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
    sections, _ = _load_monthly_special(structure_system)
    return {name: rule_matcher.match_condition(month_branch, "in", sections[key][day_stem]) for name, key in (("建祿", "jian_lu"), ("陽刃", "yang_ren"), ("月劫", "yue_jie"))}

########## /////----------從格文獻規則----------///// ##########
# 返回默認從格文獻體系
def get_default_following_structure_system():
    return rule_loader.get_default_rule_system(following_structure_path)


# 列出已註冊的從格文獻體系
def get_following_structure_systems():
    return rule_loader.get_rule_systems(following_structure_path)


# 校驗並返回指定從格體系
@lru_cache(maxsize = None)
def _resolve_following_structure_system(structure_system):
    return rule_loader.resolve_rule_system(following_structure_path, structure_system)


# 返回從格文獻資訊
def get_following_structure_metadata(structure_system = None):
    return rule_loader.get_rule_metadata(following_structure_path, structure_system)


# 只校驗文獻句式, 保留多主體的排列及未明條件, 不推定且或關係或必要條件
def _validate_following_structure_rule(section, values, god_names):
    subject = values[0]
    if subject not in god_names and subject not in constant.ten_stems and subject not in ("日主", "印比"):
        raise ValueError(f"Invalid following structure subject: {subject}")
    if len(values) == 2:
        condition = values[1]
        if subject in ("日主", "印比") and condition in ("present", "absent", "visible", "rooted", "rootless"):
            return
        if subject == "日主":
            if condition in ("weak", "unable_to_stand", "isolated", "no_effective_support"):
                return
        elif subject == "印比":
            if condition == "no_effective_support":
                return
        elif subject in constant.ten_stems:
            if section == "follow_officer_exceptions" and condition == "excluded":
                return
        elif condition in ("dominant", "monthly_command", "present", "absent", "pure", "combined", "uncontrolled", "visible", "rootless", "rooted"):
            return
    elif len(values) == 3 and subject in god_names:
        action, target = values[1:]
        if action == "dominant" and subject in constant.ten_gods and target in _dominant_modes:
            return
        if action in ("support", "control", "weaken"):
            if target in god_names or (action == "control" and target == "日主"):
                return
            raise ValueError(f"Invalid {action} target: {target}")
        if section == "follow_wealth_exceptions" and values[1:] in (("rootless", "allow"), ("rooted", "?")):
            return
    elif section == "follow_tendency" and len(values) in (4, 5):
        subjects = set(values[:3])
        if len(subjects) == 3 and subjects <= god_names and values[3:] in (("present",), ("dominant", "?")):
            return
    elif section == "follow_wealth_exceptions" and len(values) == 6:
        first, condition, second, state, action, target = values
        if (first in god_names and second in god_names and condition == "dominant" and state == "present" and action == "transform" and target == "從官殺"):
            return
    raise ValueError(f"Invalid following structure rule: {values}")


# 按體系及分類建立索引; 同一主體可有多行, 只有整行相同才算重複
@lru_cache(maxsize = None)
def _load_following_structure(structure_system):
    file_path = rule_loader.get_rule_file(following_structure_path, structure_system)
    return _read_structure_sections(file_path, following = True)


# 保留原始行號及全部字段, 包括獨立標記; 索引內的記錄及字段均為不可變元組
def get_following_structure_rules(structure_system = None):
    structure_system = _resolve_following_structure_system(structure_system)
    return _load_following_structure(structure_system).copy()


# 規則存在只表示文獻有此節, 假從各節亦按原文返回, 不判斷格局是否成立
def get_following_structure_section(section, structure_system = None):
    if section not in following_structure_sections:
        raise ValueError(f"Invalid following structure section: {section}")
    structure_system = _resolve_following_structure_system(structure_system)
    return _structure_section(structure_system, section, _load_following_structure(structure_system).get(section))


def _structure_section(structure_system, section, records):
    lines = result = None
    if records is not None:
        if records[0][1] in (("?",), ("-",)):
            lines, marker = records[0]
            result = None if marker == ("?",) else ()
        else:
            lines, result = zip(*records)
    return {"規則版本": structure_system, "規則分類": section, "規則存在": records is not None, "規則行號": lines, "規則結果": result}


########## /////----------從格工程判定規則讀取----------///// ##########
# 工程模型獨立於文獻體系, 固定欄位只校驗本檔的十二節
# weak 欄位順序: strength result
# monthly_command 欄位順序: monthly_main_qi human_command result
# dominant 數值條件欄位順序: feature operator threshold; 布林條件欄位順序: feature expected_value
# 其他條件欄位順序: feature expected_value
# strength 為日主強弱等級, result 為查表結果, ? 表示未明, 不作萬用匹配
_dominant_modes = ("group", "specific")
_non_support_groups = ("官殺", "食傷", "財星")
_dominant_metrics = ("global_proportion", "internal_proportion", "dominance_margin")
_specific_dominant_metrics = (*_dominant_metrics, "within_group_proportion")
_following_decision_fields = {
    "weak": tuple(constant.strength),
    "monthly_command": tuple((main, command) for main in (True, False) for command in (True, False, None)),
    "dominant": ("mode", "internal_scope", *_specific_dominant_metrics, "monthly_main_qi", "human_command", "visible", "rooted", "combined"),
    "pure": ("competing_presence", "effective_interference"),
    "combined": ("combination_present", "target_element_match", "effective_transformation"),
    "support": ("source_present", "generating_relation", "effective_action"),
    "control": ("source_present", "controlling_relation", "effective_action"),
    "weaken": ("source_present", "weakening_relation", "effective_action"),
    "uncontrolled": ("effective_control",),
    "isolated": ("rooted", "effective_support"),
    "no_effective_support": ("effective_resource", "effective_companion"),
    "unable_to_stand": ("weak", "rooted", "effective_support")
}


@lru_cache(maxsize = 1)
def _load_following_decisions():
    limits = dict.fromkeys(_specific_dominant_metrics, 1)
    decisions = _read_decision_sections(
        following_decision_file, _following_decision_fields, limits, allow_unknown = True,
        pair_section = "monthly_command", text_fields = (("dominant", "mode"),),
        set_fields = (("dominant", "internal_scope"),)
    )
    line, mode = decisions["dominant"]["mode"]
    if mode not in _dominant_modes:
        raise ValueError(f"{following_decision_file}, line {line}: Invalid dominant mode: {mode}")
    line, scope = decisions["dominant"]["internal_scope"]
    if len(set(scope)) != len(scope) or not set(scope).issubset(_non_support_groups):
        raise ValueError(f"{following_decision_file}, line {line}: Invalid dominant internal_scope: {scope}")
    return decisions


########## /////----------從強, 從旺及專旺文獻規則----------///// ##########
def get_default_dominant_structure_system():
    return rule_loader.get_default_rule_system(dominant_structure_path)


def get_dominant_structure_systems():
    return rule_loader.get_rule_systems(dominant_structure_path)


@lru_cache(maxsize = None)
def _resolve_dominant_structure_system(structure_system):
    return rule_loader.resolve_rule_system(dominant_structure_path, structure_system)


def get_dominant_structure_metadata(structure_system = None):
    return rule_loader.get_rule_metadata(dominant_structure_path, structure_system)


def _branch_subject(subject):
    return bool(subject) and all(branch in constant.twelve_branches for branch in subject)


# 明列多主體和例外句式, 單項尚未支援的謂詞留待逐行標示
def _validate_dominant_structure_rule(section, values, god_names):
    subject = values[0]
    if values in (("印星", "比劫", "dominant"), ("財星", "官殺", "absent"), ("印星", "support", "日主"), ("官殺", "control", "日主", "False")):
        return
    if section.endswith("_exceptions") and subject in constant.five_elements and values[1:] == ("dominant", subject, "pure", "allow"):
        return
    if len(values) == 2:
        condition = values[1]
        if _branch_subject(subject):
            if len(set(subject)) == len(subject) and condition in ("month_branch", "present", "complete_combination", "?"):
                return
        elif subject == "日主" or subject in god_names or subject in constant.five_elements:
            if condition not in ("allow", "support", "control", "month_branch", "-"):
                return
    raise ValueError(f"Invalid dominant structure rule: {values}")


@lru_cache(maxsize = None)
def _load_dominant_structure(structure_system):
    file_path = rule_loader.get_rule_file(dominant_structure_path, structure_system)
    return _read_structure_sections(file_path, dominant = True)


def get_dominant_structure_rules(structure_system = None):
    return _load_dominant_structure(_resolve_dominant_structure_system(structure_system)).copy()


def get_dominant_structure_section(section, structure_system = None):
    if section not in dominant_structure_sections:
        raise ValueError(f"Invalid dominant structure section: {section}")
    system = _resolve_dominant_structure_system(structure_system)
    return _structure_section(system, section, _load_dominant_structure(system).get(section))


_element_dominant_fields = ("internal_scope", "global_proportion", "dominance_margin", "monthly_main_qi", "human_command", "visible", "rooted", "combined")


# 專旺在五行內比較, 不套用十神組內比例; 三合和三會分別核對後取 OR
@lru_cache(maxsize = 1)
def _load_dominant_decisions():
    fields = {
        "strong": tuple(constant.strength),
        "dominant": _following_decision_fields["dominant"],
        "element_dominant": _element_dominant_fields,
        "pure": _following_decision_fields["pure"],
        "complete_combination": ("three_combine", "three_meeting")
    }
    decisions = _read_decision_sections(
        dominant_decision_file, fields, dict.fromkeys(_specific_dominant_metrics, 1), allow_unknown = True,
        text_fields = (("dominant", "mode"),),
        set_fields = (("dominant", "internal_scope"), ("element_dominant", "internal_scope"))
    )
    line, mode = decisions["dominant"]["mode"]
    if mode != "group":
        raise ValueError(f"{dominant_decision_file}, line {line}: Invalid dominant mode: {mode}")
    for name, members in (("dominant", ("印星", "比劫")), ("element_dominant", constant.five_elements)):
        line, scope = decisions[name]["internal_scope"]
        if len(scope) != len(members) or set(scope) != set(members):
            raise ValueError(f"{dominant_decision_file}, line {line}: Invalid {name} internal_scope: {scope}")
    return decisions


########## /////----------化氣格文獻及工程規則----------///// ##########
def get_default_transformation_structure_system():
    return rule_loader.get_default_rule_system(transformation_structure_path)


def get_transformation_structure_systems():
    return rule_loader.get_rule_systems(transformation_structure_path)


@lru_cache(maxsize = None)
def _resolve_transformation_structure_system(structure_system):
    return rule_loader.resolve_rule_system(transformation_structure_path, structure_system)


def get_transformation_structure_metadata(structure_system = None):
    return rule_loader.get_rule_metadata(transformation_structure_path, structure_system)


# 章名限定五合及化神, 不從附加條件推定成格規則
def _validate_transformation_structure_rule(section, values, god_names):
    pair = transformation_structures[section.removesuffix("_conditions")]
    element = rules.stem_five_element(*pair)
    if not section.endswith("_conditions"):
        if values in (("日主", pair), (pair, "combined", element)):
            return
    elif len(values) == 2:
        subject, condition = values
        if subject == element and condition in ("dominant", "monthly_command", "hour_command"):
            return
        if condition in ("month_branch", "present") and _branch_subject(subject) and len(set(subject)) == len(subject):
            return
        if condition == "hour_pillar" and len(subject) == 2 and subject[0] in constant.ten_stems and subject[1] in constant.twelve_branches:
            return
    elif values[0] in constant.ten_stems and values[1:] in (("visible", "False"), ("intervening", pair, "False")):
        return
    raise ValueError(f"Invalid transformation structure rule: {values}")


@lru_cache(maxsize = None)
def _load_transformation_structure(structure_system):
    file_path = rule_loader.get_rule_file(transformation_structure_path, structure_system)
    return _read_structure_sections(file_path, transformation = True)


def get_transformation_structure_rules(structure_system = None):
    return _load_transformation_structure(_resolve_transformation_structure_system(structure_system)).copy()


def get_transformation_structure_section(section, structure_system = None):
    if section not in transformation_structure_sections:
        raise ValueError(f"Invalid transformation structure section: {section}")
    system = _resolve_transformation_structure_system(structure_system)
    return _structure_section(system, section, _load_transformation_structure(system).get(section))


@lru_cache(maxsize = 1)
def _load_transformation_decisions():
    fields = {
        "combined": ("combination_present", "day_master_involved", "target_element_match", "effective_transformation"),
        "intervening": ("intervening_stem_present",), "dominant": _element_dominant_fields,
        "hour_command": ("?",), "true_transformation": ("?",), "false_transformation": ("?",)
    }
    decisions = _read_decision_sections(
        transformation_decision_file, fields, dict.fromkeys(("global_proportion", "dominance_margin"), 1),
        set_fields = (("dominant", "internal_scope"),)
    )
    line, scope = decisions["dominant"]["internal_scope"]
    if len(scope) != len(constant.five_elements) or set(scope) != set(constant.five_elements):
        raise ValueError(f"{transformation_decision_file}, line {line}: Invalid dominant internal_scope: {scope}")
    return decisions


########## /////----------從格共用客觀依據----------///// ##########
# 強弱, 得令及分數沿用既有模型 無根只看原局四支是否完全沒有同五行藏干
def _following_day_master(natal, overall_support):
    stem = natal["day"][0]
    raw = analysis_five_elements.root_strength(stem, natal)
    weighted = analysis_five_elements._weight_roots(raw)
    rooted = any(raw)
    season = analysis_five_elements.season_score(natal)
    root = analysis_five_elements._root_score(sum(weighted))
    support = analysis_five_elements.support_score(natal)
    return {
        "日主": stem,
        "日主強弱": analysis_five_elements._strength_from_scores(season, root, support),
        "旺相休囚死": analysis_five_elements.seasonal_state(natal),
        "得令": analysis_five_elements.has_seasonal_support(natal),
        "得令分數": season,
        "得地": rooted,
        "無根": not rooted,
        "柱位順序": tuple(natal),
        "根氣": raw,
        "加權根氣": weighted,
        "得地分數": root,
        "得勢分數": support,
        "得勢": overall_support
    }


# 以集合內部比例計算原始 HHI 及標準化 Entropy; 單一成員沒有標準化熵
# 零比例仍計入標準化分母, 熵項為零; 兩項只供觀察, 不參與主勢門檻
def _following_concentration(proportions):
    if any(p is None for p in proportions):
        return None, None
    hhi = sum(p * p for p in proportions)
    if len(proportions) == 1:
        return hhi, None
    entropy = -sum(p * log(p) for p in proportions if p) / log(len(proportions))
    return hhi, min(1.0, max(0.0, entropy))


# 關係數量計三干四支, 力量計三干及四支藏干; 兩者均按剋我, 生我, 同我, 我生, 我剋排列
def _following_strength_distribution(natal):
    groups = ("官殺", "印星", "比劫", "食傷", "財星")
    counts = dict(zip(groups, analysis_five_elements.relation_counts(natal)))
    values = analysis_five_elements.relation_strength(natal)
    strengths = dict(zip(groups, values))
    total = sum(values)
    support, non_support, overall_support = analysis_five_elements._support_balance(values)
    others = _non_support_groups

    # 同分並列, 零總量沒有最高組別; 排名不表示文獻所指的主勢
    def ranking(names):
        levels = sorted({strengths[name] for name in names}, reverse = True)
        if not levels[0]:
            return ()
        return tuple(tuple(name for name in names if strengths[name] == level) for level in levels)

    overall = ranking(groups)
    internal = ranking(others)
    proportions = {name: _strength_ratio(strengths[name], non_support) for name in others}
    hhi, entropy = _following_concentration(proportions.values())
    return {
        "關係數量": counts,
        "十神組別力量": strengths,
        "具體十神力量": dict(zip(constant.ten_gods, analysis_ten_gods.ten_god_strength(natal))),
        "總力量": total,
        "全局比例": {name: value / total if total else None for name, value in strengths.items()},
        "生扶力量": support,
        "非生扶力量": non_support,
        "生扶比例": support / total if total else None,
        "非生扶比例": non_support / total if total else None,
        "非生扶內部比例": proportions,
        "HHI": hhi,
        "標準化Entropy": entropy,
        "力量排名": overall,
        "力量最高組別": overall[0] if overall else (),
        "非生扶力量排名": internal,
        "非生扶力量最高組別": internal[0] if internal else ()
    }, overall_support


# 合局五行只表示可能的化神, 不判斷合化, 合絆或根氣消失
def _following_relations(natal, visibility):
    triples, meetings = _structure_branch_combinations(natal, monthly_only = False)
    stems = _structure_stem_combinations(natal, visibility, monthly_only = False)
    for records in (stems, triples, meetings):
        for row in records:
            row["候選五行"] = row.pop("五行")
    pairs = []
    for a, b, element in analysis_relations.analyse_branch_combinations(natal):
        pairs.append({
            "柱位": [a, b],
            "地支": [natal[a][1], natal[b][1]],
            "候選五行": element,
            "十神組別": element_ten_god_group(natal["day"][0], element)
        })
    clashes = [{"柱位": [a, b], "地支": [natal[a][1], natal[b][1]]} for a, b in analysis_relations.analyse_branch_clashes(natal)]
    return {"天干五合": stems, "地支六合": pairs, "地支三合": triples, "地支三會": meetings, "地支六沖": clashes}


# 月支本氣依藏干順序取得, 未提供出生時間時不推定人元司令; 合會詳情按柱位查干支關係
def _following_month(month, visibility, relations):
    gods = month["藏干十神"]
    groups = [_god_groups[god] for god in gods]
    return {
        "月支": month["地支"],
        "本氣天干": month["藏干"][0],
        "本氣十神": gods[0],
        "本氣十神組別": groups[0],
        "人元司令": None,
        **visibility,
        "藏干十神": gods,
        "藏干十神組別": groups,
        "月令三合柱位": tuple(tuple(r["柱位"]) for r in relations["地支三合"] if "month" in r["柱位"]),
        "月令三會柱位": tuple(tuple(r["柱位"]) for r in relations["地支三會"] if "month" in r["柱位"]),
        "月令天干五合柱位": tuple(tuple(r["柱位"]) for r in relations["天干五合"] if r["月令藏干透出柱位"])
    }


# 印比合看時仍逐柱保留來源; 通根只描述透干在原局四支的根, 存在與否不推斷生扶有效性
def _following_support(sources, distribution, day_master):
    support = {"生扶力量": distribution["生扶力量"], "整體生扶": day_master["得勢"]}
    for name, groups in (("印星", ("印星",)), ("比劫", ("比劫",)), ("印比", ("印星", "比劫"))):
        visible = [r for group in groups for r in sources[group]["透干來源"]]
        hidden = [r for group in groups for r in sources[group]["藏干來源"]]
        if name == "印比":
            visible.sort(key = lambda r: constant.natal_pillars.index(r["柱位"]))
            hidden.sort(key = lambda r: constant.natal_pillars.index(r["柱位"]))
        support[name] = {
            "客觀存在": bool(visible or hidden),
            "透干柱位": tuple(r["柱位"] for r in visible),
            "藏干柱位": tuple(r["柱位"] for r in hidden),
            "通根透干柱位": tuple(r["柱位"] for r in visible if r["通根"]),
            "無根透干柱位": tuple(r["柱位"] for r in visible if not r["通根"])
        }
    return support


# 同一原局按天干共用根氣計算, 個別十神, 組別及各次透藏分別保存數值
def _attach_following_roots(natal, sources, day_master, roots):
    strengths = {day_master["日主"]: (day_master["根氣"], day_master["加權根氣"])}
    for evidence in sources.values():
        for key, field in (("透干來源", "天干"), ("藏干來源", "藏干")):
            for row in evidence[key]:
                stem = row[field]
                if stem not in strengths:
                    raw = analysis_five_elements.root_strength(stem, natal)
                    strengths[stem] = raw, analysis_five_elements._weight_roots(raw)
                raw, weighted = strengths[stem]
                row["通根"] = roots[stem] if stem in roots else any(raw)
                row["根氣"] = raw.copy()
                row["加權根氣"] = weighted.copy()

# 所有依賴柱位順序及權重的計算均限於年, 月, 日, 時四柱, 不讀取格局文獻
def collect_following_structure_features(four_pillars, birth_datetime = None, command_system = None, _ordinary = None):
    natal = {p: four_pillars[p] for p in constant.natal_pillars}
    external = external_structure_candidates(natal)
    visibility = monthly_hidden_stem_visibility(natal)
    relations = _following_relations(natal, visibility)
    if _ordinary is not None:
        _ordinary.update(全局格局候選 = external, 月令透干 = visibility, 干支關係 = relations)
    distribution, overall_support = _following_strength_distribution(natal)
    day_master = _following_day_master(natal, overall_support)
    roots = {day_master["日主"]: day_master["得地"]}
    sources = _structure_ten_god_sources(natal, _external = external, _combinations = relations, _root_cache = roots)
    for name, evidence in sources.items():
        evidence["十神組別"] = _god_groups.get(name, name)
        evidence["客觀存在"] = bool(evidence["透干來源"] or evidence["藏干來源"])
    _attach_following_roots(natal, sources, day_master, roots)
    month = _following_month(external["全局藏干分析"]["month"], visibility, relations)
    # 司令依實際交節時刻及獨立分日表, 不改寫月支本氣, 日主得令分數或原局力量
    if birth_datetime is not None:
        try:
            month["人元司令"] = analysis_seasonal.analyse_command(natal, birth_datetime, command_system)
        except (ModuleNotFoundError, FileNotFoundError, ValueError, TypeError) as error:
            month["司令未明原因"] = str(error)
    return {
        "日主依據": day_master,
        "十神依據": sources,
        "力量分布": distribution,
        "生扶依據": _following_support(sources, distribution, day_master),
        "月令依據": month,
        "干支關係": relations
    }


########## /////----------從格文獻條件匹配----------///// ##########
# 每行保有獨立來源及根氣列表, 合會柱位為不可變元組
def _copy_following_sources(source):
    result = source.copy()
    for key in ("透干來源", "藏干來源"):
        result[key] = [{**row, "根氣": row["根氣"].copy(), "加權根氣": row["加權根氣"].copy()} for row in source[key]]
    result["合會來源"] = [row.copy() for row in source["合會來源"]]
    return result

# 透干和藏干分列, 印比只合看印星及比劫, 日干不列入外來生扶
def _following_subject(subject, features, shared = False):
    if subject == "日主":
        day = features["日主依據"]
        if shared:
            return day
        return {**day, "根氣": day["根氣"].copy(), "加權根氣": day["加權根氣"].copy()}
    sources = features["十神依據"]
    if subject == "印比":
        return {
            **features["生扶依據"]["印比"],
            "印星": sources["印星"] if shared else _copy_following_sources(sources["印星"]),
            "比劫": sources["比劫"] if shared else _copy_following_sources(sources["比劫"])
        }
    return sources[subject] if shared else _copy_following_sources(sources[subject])


# 無來源時無法核對根氣; 各來源根氣不一致時, 保留原文未指定的量詞
def _following_direct_match(subject, condition, evidence):
    present = True if subject == "日主" else evidence["客觀存在"]
    if condition == "present":
        return present
    if condition == "absent":
        return rule_matcher.logical_not(present)
    if condition == "visible":
        if subject == "日主":
            return True
        return bool(evidence["透干柱位"] if subject == "印比" else evidence["透干來源"])
    if subject == "日主":
        rooted = evidence["得地"]
    else:
        groups = (evidence["印星"], evidence["比劫"]) if subject == "印比" else (evidence,)
        flags = {row["通根"] for group in groups for key in ("透干來源", "藏干來源") for row in group[key]}
        rooted = next(iter(flags)) if len(flags) == 1 else None
    if condition == "rooted":
        return rooted
    return rule_matcher.logical_not(rooted)


########## /////----------從格工程判定依據----------///// ##########
# 只匹配工程檔內同一條件的充分依據, 未達期望或缺值均不能據此否定文獻條件
def _following_sufficient(parameters, facts):
    for name, (_, expected) in parameters.items():
        if rule_matcher.match_condition(facts[name], "==", expected) is not True:
            return None
    return True


# combined 的合局存在及候選五行相符均可客觀核對, 全局合局可能生成原本未透藏的五行
# effective_transformation 只取第二階段的逐候選結果
def _following_combination_facts(action):
    return {"combination_present": action["客觀合會"], "target_element_match": action["候選化神相符"], "effective_transformation": action["有效合化"]}


# 組別核對三項數值, 具體十神另須符合組內比例, 布林期望值同樣取自工程檔
# 結構支持取本氣或司令, 透干且通根, 有效合化三者之一, 各層保留三值邏輯
def _following_dominant_checks(parameters, facts):
    metrics = _specific_dominant_metrics if "within_group_proportion" in facts else _dominant_metrics
    numeric = rule_matcher.logical_and(rule_matcher.match_condition(facts[name], *parameters[name][1]) for name in metrics if name in parameters)

    def matches(name):
        return rule_matcher.match_condition(facts[name], "==", parameters[name][1])

    return numeric, _structural_support(matches)


def _structural_support(matches):
    return rule_matcher.logical_or((matches("monthly_main_qi"), matches("human_command"), rule_matcher.logical_and((matches("visible"), matches("rooted"))), matches("combined")))


# 同一層級計算主體 J, 內部範圍 S 及競爭集合 C; 缺少成員時只保留仍有依據的量
def _dominance_metrics(strengths, subjects, internal_scope, competition = None):
    if subjects is None or internal_scope is None:
        raise ValueError("Missing dominance J or S")
    if isinstance(subjects, str) or isinstance(internal_scope, str) or isinstance(competition, str):
        raise ValueError("Dominance requires collections of subjects")
    subjects, scope = tuple(subjects), tuple(internal_scope)
    selected_set, scope_set = set(subjects), set(scope)
    if not subjects or not selected_set <= scope_set:
        raise ValueError("Dominance requires nonempty J within S")
    if len(subjects) != len(selected_set) or len(scope) != len(scope_set):
        raise ValueError("Duplicate dominance subjects")
    for names in (constant.ten_god_groups, constant.ten_gods, constant.five_elements):
        if subjects[0] in names:
            break
    else:
        raise ValueError(f"Invalid dominance subject: {subjects[0]}")
    if not set(names).issuperset((*strengths, *scope)):
        raise ValueError("Invalid or mixed dominance levels")
    if competition is None:
        rivals = tuple(name for name in names if name not in selected_set)
    else:
        rivals = tuple(competition)
        external = set(rivals)
        if len(external) != len(rivals) or not external.issubset(names) or selected_set & external:
            raise ValueError(f"Invalid dominance competition: {rivals}")

    # 未提供的同層成員視為未知; 空競爭集合的總和為零, 沒有最大值
    def weight(members):
        if len(members) == 1:
            return strengths.get(members[0])
        values = tuple(map(strengths.get, members))
        return None if None in values else sum(values)

    selected = weight(subjects)
    internal = selected if selected_set == scope_set else weight(scope)
    competitors = tuple(map(strengths.get, rivals))
    competing = None if None in competitors else sum(competitors)
    if competition is None:
        total = None if selected is None or competing is None else selected + competing
    else:
        total = weight(names)
    maximum = rest = None
    if total and selected is not None and competing is not None:
        if competitors:
            maximum = (selected - max(competitors)) / total
        rest = (selected - competing) / total
    return {
        "J": subjects, "S": scope, "C": rivals, "W": total, "W_J": selected, "W_S": internal,
        "W_C": competing, "P_J": _strength_ratio(selected, total), "Q_J": _strength_ratio(selected, internal),
        "D_max": maximum, "D_rest": rest
    }


# 從弱統計範圍以組別指定, 具體十神按組別展開, 不混合兩個層級
def _following_dominant_metrics(data, subjects, scope):
    field, members = "十神組別力量", scope
    if subjects and subjects[0] in constant.ten_gods:
        field = "具體十神力量"
        members = tuple(god for god in constant.ten_gods if _god_groups[god] in scope)
    try:
        return _dominance_metrics(data[field], subjects, members)
    except ValueError as error:
        # 保留原始例外與參數, 另列文獻主體, 設定和展開後的同層範圍
        if hasattr(error, "add_note"):
            error.add_note(f"{_following_decision_source} [dominant] internal_scope = {scope}, J = {subjects}, S = {members}")
        raise


# 組別模式只借用組別數值; 透干, 通根, 本氣, 司令, 合化及反證仍核對原主體
def _following_dominant(subject, features, decisions, trace, action, mode = None):
    data = features["力量分布"]
    source = features["十神依據"][subject]
    group = source["十神組別"]
    specific = subject != group
    parameters = decisions["dominant"]
    scope = parameters["internal_scope"][1]
    if mode is None:
        mode = parameters["mode"][1] if specific else "group"
    own = _following_dominant_metrics(data, (subject,), scope)
    if specific and mode == "group":
        trace["具體十神統計"] = own
        metrics = _following_dominant_metrics(data, (group,), scope)
    else:
        metrics = own
    trace.update(主勢模式 = mode, 主勢統計 = metrics, 統計範圍 = scope)
    trace["配置行號"] = {key: parameters[key][0] for key in ("mode", "internal_scope")}
    within = {}
    if specific:
        within["within_group_proportion"] = _strength_ratio(own["W_J"], data["十神組別力量"].get(group))
    return _single_dominant(parameters, metrics, source, action, trace, data["HHI"], data["標準化Entropy"], data["非生扶力量"], own["W_J"], decisions["combined"], within)


# 單一主勢共用數值及結構檢查; 從弱另有 combined 充分條件, 專旺不檢查組內比例
def _single_dominant(parameters, metrics, source, action, trace, hhi, entropy, scope_weight, own_weight, combined = None, within = None):
    actual = action["實際值"]
    combination = _following_combination_facts(action)
    facts = {
        "global_proportion": metrics["P_J"], "internal_proportion": metrics["Q_J"],
        "dominance_margin": metrics["D_max"], "D_max": metrics["D_max"], "D_rest": metrics["D_rest"],
        "HHI": hhi, "Entropy": entropy,
        "monthly_main_qi": actual["monthly_main_qi"], "human_command": actual["human_command"],
        "visible": actual["visible"], "rooted": actual["rooted"],
        "combined": _following_sufficient(combined, combination) if combined is not None else action["有效合化"]
    }
    if within:
        facts.update(within)
    numeric, structural = _following_dominant_checks(parameters, facts)
    trace.update(實際值 = facts, 數值主勢 = numeric, 結構支持 = structural, 合化依據 = combination)
    # 內部範圍有量, 目標無透藏, 無力量且無候選合化來源, 才有足夠反證
    if (scope_weight and source["客觀存在"] is False and own_weight == 0 and combination["target_element_match"] is False and actual["monthly_main_qi"] is False and actual["human_command"] is not True):
        trace["反證"] = "目標無透藏, 無力量且無候選合化來源"
        return False
    if (metrics["C"]) and (numeric is True) and (structural is True):
        return True
    return None


# 按來源柱位查天干五合及地支合會,保留參與的原字與候選五行
def _following_combined_evidence(evidence, relations):
    visible = {row["柱位"] for row in evidence["透干來源"]}
    hidden = {row["柱位"] for row in evidence["藏干來源"]}
    return {
        "天干五合": [row for row in relations["天干五合"] if visible.intersection(row["柱位"])],
        "地支六合": [row for row in relations["地支六合"] if hidden.intersection(row["柱位"])],
        "地支三合": [row for row in relations["地支三合"] if hidden.intersection(row["柱位"])],
        "地支三會": [row for row in relations["地支三會"] if hidden.intersection(row["柱位"])]
    }


# 從主體看目標的五行關係,生剋方向不代表原局已發生有效作用
def _following_interaction(action, features, shared = False):
    target = action["目標"]
    return {
        "目標": target,
        "目標依據": _following_subject(target, features, shared),
        "主體五行": action["來源五行"],
        "目標五行": action["目標五行"],
        "五行關係": action["五行關係"],
        "有效作用": action["有效作用"]
    }


# pure 的同組競爭只適用於具體十神; 組外透藏不等於競爭, 兩種主體均另查有效干擾
# support, control, weaken 分別核對主體生目標, 剋目標, 洩目標, source_present 只看透藏
# uncontrolled 須知有效受制與否, 不由剋制方向推定有效作用
# isolated 及 unable_to_stand 共用日主通根及有效生扶, 後者另查 weak
# no_effective_support 分列有效印星及比劫, 不以印比客觀存在或得勢代替
_day_support_conditions = ("isolated", "no_effective_support", "unable_to_stand")
_composite_conditions = ("pure", "uncontrolled", *_day_support_conditions)


def _following_sufficient_facts(item, features, weak):
    condition = item["條件"]
    subject = item["主體"]
    source = item["主體依據"]
    if condition == "pure":
        competing = None
        if subject in constant.ten_gods:
            other = next(god for god in item["十神組成"] if god != subject)
            competing = features["十神依據"][other]["客觀存在"]
        return {"competing_presence": competing, "effective_interference": item["工程作用依據"]["工程干擾"]}
    if condition == "combined":
        return _following_combination_facts(item["工程作用依據"])
    if condition in _action_directions:
        action = item["工程作用依據"]
        field = _action_directions[condition][0]
        return {"source_present": source["客觀存在"], field: action["方向符合"], "effective_action": action["有效作用"]}
    if condition == "uncontrolled":
        return {"effective_control": item["有效受制"]}
    if condition in _day_support_conditions:
        support = item["工程作用依據"]
        resource, companion = (support[name]["有效作用"] for name in ("印星", "比劫"))
        if condition == "no_effective_support":
            return {"effective_resource": resource, "effective_companion": companion}
        facts = {"rooted": source["得地"], "effective_support": rule_matcher.logical_or((resource, companion))}
        if condition == "unable_to_stand":
            facts["weak"] = weak
        return facts
    raise ValueError(f"Unknown following decision: {condition}")


def _following_composite(item, trace):
    # 只將客觀存在, 根氣或已確認的有效作用當作獨立反證; 單憑 weak 映射未達; 或某項作用未達數值門檻, 均不足以否定綜合條件
    checks = trace["條件結果"]
    counter = tuple(k for k, matched in checks.items() if matched is False and k != "weak")
    if counter:
        trace["反證"] = counter
        return False
    if item["條件"] in ("pure", "uncontrolled") and item["主體依據"]["客觀存在"] is not True:
        trace["未明原因"] = ("主體未見透藏",)
        return None
    if item["條件"] == "pure" and item["主體"] in constant.ten_god_groups:
        trace["未明原因"] = ("組外競爭範圍未明",) + item["工程作用依據"]["未明原因"]
        return None
    if rule_matcher.logical_and(checks.values()) is True:
        return True
    trace["未明原因"] = tuple(k + (" 未明" if value is None else " 未符合") for k, value in checks.items() if value is not True)
    return None


# 工程判定逐項附於文獻條件, 分開記錄工程檔行號, 實際值及模型結果
# weak 只查既有日主強弱的映射, 不重新執行決策樹, 亦不代表文獻原文的客觀結論
def _following_decision(item, features, joint):
    condition, subject = item["條件"], item["主體"]
    decisions = _load_following_decisions()
    parameters = decisions[condition]
    trace = {"規則檔案": _following_decision_source, "規則分類": condition}
    weak = None
    if condition in ("weak", "unable_to_stand"):
        strength = features["日主依據"]["日主強弱"]
        weak_line, weak = decisions["weak"][strength]
    if condition == "weak":
        trace.update(規則行號 = weak_line, 實際值 = {"strength": strength})
        result = weak
    elif condition == "monthly_command":
        main, command = _following_month_matches(subject, features["月令依據"])
        line, result = parameters[main, command]
        trace.update(規則行號 = line, 實際值 = {"monthly_main_qi": main, "human_command": command})
    elif condition == "dominant" and "工程作用依據" not in item:
        trace.update(規則行號 = None, 實際值 = {}, 未明原因 = "聯合主勢不逐項裁決" if joint else "不適用組別主勢模型")
        if not joint:
            trace["功能未支援"] = True
        result = None
    else:
        if condition == "dominant":
            result = _following_dominant(subject, features, decisions, trace, item["工程作用依據"], item.get("指定模式"))
        else:
            facts = _following_sufficient_facts(item, features, weak)
            if condition == "unable_to_stand":
                trace["強弱映射行號"] = weak_line
            trace["實際值"] = facts
            trace["條件結果"] = {name: rule_matcher.match_condition(facts[name], "==", expected) for name, (_, expected) in parameters.items()}
            if condition in _composite_conditions:
                result = _following_composite(item, trace)
            elif condition in _action_directions and facts["effective_action"] is False:
                result = False
            else:
                result = True if rule_matcher.logical_and(trace["條件結果"].values()) is True else None
        # 只列出本次適用的參數及行號, 組別主勢不含組內比例
        trace["參數"] = {name: value for name, (_, value) in parameters.items() if name in trace["實際值"]}
        trace["規則行號"] = tuple(parameters[name][0] for name in trace["參數"])
    trace["判定結果"] = result
    return trace


########## /////----------從格文獻條件與工程判定匹配----------///// ##########
# 客觀條件直接核對, 其餘保留文獻主體, 原局依據及獨立的工程判定
def _following_condition(subject, condition, features, model = None, target = None, joint = False, _decisions = None, mode = None, _shared = False):
    if condition == "excluded":
        stem = features["日主依據"]["日主"]
        return {
            "主體": subject,
            "條件": condition,
            "條件成立": rule_matcher.match_condition(stem, "==", subject),
            "主體依據": {"日主": stem}
        }
    key = (subject, condition, target, joint, mode)
    if _decisions is None:
        _decisions = {}
    # 總入口內部只讀同一命例的條件, 公開匹配仍逐行隔離
    if _shared and key in _decisions:
        return _decisions[key]
    evidence = _following_subject(subject, features, _shared)
    result = {"主體": subject, "條件": condition, "條件成立": None, "主體依據": evidence}
    # 同一原局的重複條件只判定一次, 聯合主勢和單一主勢分開; 每行保有獨立依據
    if mode is not None:
        if condition != "dominant" or joint or subject not in constant.ten_gods or mode not in _dominant_modes:
            raise ValueError(f"Invalid dominant mode for {subject}: {mode}")
        result["指定模式"] = mode
    if condition in ("present", "absent", "visible", "rooted", "rootless"):
        if key not in _decisions:
            _decisions[key] = _following_direct_match(subject, condition, evidence)
        result["條件成立"] = _decisions[key]
        if _shared:
            _decisions[key] = result
        return result
    if model is None and condition in (*_composite_conditions, *_action_directions, "combined", "dominant"):
        model = EffectiveRelationModel(features)
    if model is not None:
        evaluate = model._evaluate if _shared else model.evaluate
    # 文獻主勢的合化分支與 combined 共用同一目標的第二階段工程合化結果
    # 單一主勢只適用於非生扶組別及其具體十神, 聯合主勢在整行統計
    if condition == "combined" or (condition == "dominant" and not joint and evidence["十神組別"] in features["力量分布"]["非生扶內部比例"]):
        result["工程作用依據"] = evaluate("transformation", target = subject)
    if condition in ("dominant", "pure", "uncontrolled"):
        sources = features["十神依據"]
        # 排名為元組,力量與比例的組別字典則逐行複製
        result["力量分布"] = features["力量分布"] if _shared else _copy_evidence(features["力量分布"])
        result["十神組成"] = {god: {"透干數量": sources[god]["透干數量"], "藏干數量": len(sources[god]["藏干來源"])} for god in constant.ten_gods if sources[god]["十神組別"] == evidence["十神組別"]}
        if condition == "pure":
            action = evaluate("interference", target = subject)
            result["工程作用依據"] = action
            if subject in constant.ten_god_groups:
                # 組外透藏只記客觀來源; 剋制者另含可能的合化來源, 存在與有效性分開
                result["組外透藏"] = tuple(g for g in constant.ten_god_groups if g != subject and sources[g]["客觀存在"] is True)
                result["干擾來源存在"] = rule_matcher.logical_or(row["來源存在"] for row in action["干擾來源"])
        elif condition == "uncontrolled":
            result["工程作用依據"] = model._effective_control(subject) if _shared else model.effective_control(subject)
            result["有效受制"] = result["工程作用依據"]["有效受制"]
    elif condition == "monthly_command":
        result["月令依據"] = features["月令依據"] if _shared else deepcopy(features["月令依據"])
    elif condition == "combined":
        result["合會依據"] = _copy_evidence(_following_combined_evidence(evidence, features["干支關係"]))
    elif condition in _action_directions:
        result["工程作用依據"] = evaluate(condition, subject, target)
        result["作用依據"] = _following_interaction(result["工程作用依據"], features, _shared)
    elif condition in _day_support_conditions:
        result["工程作用依據"] = {name: evaluate("day_master_support", name) for name in ("印星", "比劫")}
        result["生扶依據"] = features["生扶依據"] if _shared else _copy_evidence(features["生扶依據"])
    if key in _decisions:
        decision = _copy_evidence(_decisions[key])
    else:
        decision = _decisions[key] = _following_decision(result, features, joint)
    result["工程判定依據"] = decision
    result["條件成立"] = decision["判定結果"]
    if _shared:
        _decisions[key] = result
    return result


def _following_joint_dominant(subjects, data):
    scope = _load_following_decisions()["dominant"]["internal_scope"][1]
    metrics = _following_dominant_metrics(data, subjects, scope)
    weight = metrics["W_J"]
    if weight is not None and set(subjects) == data["非生扶內部比例"].keys():
        proportions = {name: data["非生扶內部比例"][name] for name in subjects}
        hhi, entropy = data["HHI"], data["標準化Entropy"]
    else:
        strengths = data["具體十神力量" if subjects[0] in constant.ten_gods else "十神組別力量"]
        proportions = {name: _strength_ratio(strengths.get(name), weight) for name in subjects}
        hhi, entropy = _following_concentration(proportions.values())
    return {
        "聯合主體": subjects, "判定結果": None, "未明原因": "聯合主勢文獻語義未明",
        "聯合力量": weight, "剩餘力量": metrics["W_C"], "global_proportion": metrics["P_J"],
        "dominance_margin": metrics["D_rest"], "internal_proportion": proportions,
        "HHI": hhi, "Entropy": entropy, **metrics
    }


# 明列三組俱見與轉格前提兩種句式; 問號保留逐項依據, 不補上未知條件
def _following_record_result(values, states):
    if "?" in values:
        return None
    if len(states) == 1:
        return states[0]
    if values == ("財星", "官殺", "absent") or (len(values) == 5 and values[4] == "allow"):
        return rule_matcher.logical_and(states)
    if (len(values) == 4 and values[3] == "present") or (len(values) == 6 and values[4] == "transform"):
        return rule_matcher.logical_and(states)
    return None


# 文獻記錄
def _match_following_record(line_number, values, match):
    action = None
    if len(values) == 6:
        conditions = [match(values[0], values[1]), match(values[2], values[3])]
        action = {"動作": values[4], "目標": values[5]}
    elif len(values) in (4, 5):
        conditions = [match(subject, values[3], joint = True) for subject in values[:3]]
    else:
        subject, condition = values[:2]
        target = values[2] if condition in ("support", "control", "weaken") else None
        if condition == "dominant" and len(values) == 3:
            item = match(subject, condition, mode = values[2])
        else:
            item = match(subject, condition, target = target)
        if values[2:] == ("allow",):
            action = {"動作": "allow", "目標": None}
        conditions = [item]
    unknown = "?" in values
    record = {
        "規則行號": line_number,
        "原始規則": values,
        "條件成立": _following_record_result(values, tuple(item["條件成立"] for item in conditions)),
        "客觀依據": conditions,
        "含未明條件": unknown,
        "文獻動作": action
    }
    if len(values) == 5 and values[3] == "dominant":
        record["聯合主勢依據"] = _following_joint_dominant(values[:3], conditions[0]["力量分布"])
    return record


# 一次只讀取指定體系 各節獨立記錄原文狀態,真從及假從均不在此判定
def match_following_structure_rules(four_pillars, structure_system = None, _features = None, birth_datetime = None, command_system = None):
    structure_system = _resolve_following_structure_system(structure_system)
    rules_by_section = _load_following_structure(structure_system)
    features = collect_following_structure_features(four_pillars, birth_datetime, command_system) if _features is None else _features
    return _match_following_sections(structure_system, rules_by_section, features)


def _match_following_sections(structure_system, rules_by_section, features, model = None):
    shared = model is not None
    if shared:
        model._check_rules()
    else:
        model = EffectiveRelationModel(features)
    match = partial(_following_condition, features = features, model = model, _decisions = {}, _shared = shared)
    return _match_structure_sections(structure_system, rules_by_section, following_structure_sections, _match_following_record, match)


def _match_structure_sections(structure_system, rules_by_section, names, match_record, match):
    sections = {}
    for section in names:
        records = rules_by_section.get(section)
        marker = line = None
        rows = []
        if records is None:
            state = "缺失"
        elif records[0][1] in (("?",), ("-",)):
            line, marker = records[0]
            state = "未明" if marker == ("?",) else "排除"
        else:
            state = "有記錄"
            rows = [match_record(n, values, match) for n, values in records]
        sections[section] = {
            "規則存在": records is not None,
            "文獻狀態": state,
            "標記行號": line,
            "原始標記": marker,
            "規則記錄": rows
        }
    return {"規則版本": structure_system, "規則分類": sections}


########## /////----------從強, 從旺及專旺工程依據----------///// ##########
# 同一日干下五行與十神組別一一對應, 沿用三干及四支藏干力量, 日干只用於辨認日主
def collect_dominant_structure_features(four_pillars, birth_datetime = None, command_system = None):
    features = collect_following_structure_features(four_pillars, birth_datetime, command_system)
    return _add_dominant_features(four_pillars, features)


def _add_dominant_features(four_pillars, features):
    day = features["日主依據"]
    day["五行"] = constant.stems_elements(day["日主"])
    features["四支"] = tuple(four_pillars[p][1] for p in constant.natal_pillars)
    data = features["力量分布"]
    groups = {element: element_ten_god_group(day["日主"], element) for element in constant.five_elements}
    features["五行組別"] = groups
    data["五行力量"] = {element: data["十神組別力量"][group] for element, group in groups.items()}
    return features


# HHI 及標準化熵均按 S 正規化, 聯合主勢 J = S 時 Q 只供診斷
def _dominant_structure_metrics(subject, data, parameters, concentration = None):
    subjects = subject if isinstance(subject, tuple) else (subject,)
    scope = parameters["internal_scope"][1]
    field = "五行力量" if subject in constant.five_elements else "十神組別力量"
    strengths = data[field]
    # 專旺與化氣的同層同 J, S 可共用原始統計, 此處 C 固定為同層其餘成員
    # 僅限當次命盤, 各自核對工程門檻及合化來源, 不共用判定或可變輸出
    key = (field, scope)
    stats_key = (field, scope, subjects)
    if concentration is not None and stats_key in concentration:
        metrics = concentration[stats_key].copy()
    else:
        metrics = _dominance_metrics(strengths, subjects, scope)
        if concentration is not None:
            concentration[stats_key] = metrics.copy()
    # 集中度只依力量層級及 S
    if concentration is not None and key in concentration:
        proportions, hhi, entropy = concentration[key]
        proportions = proportions.copy()
    else:
        proportions = {name: _strength_ratio(strengths.get(name), metrics["W_S"]) for name in scope}
        hhi, entropy = _following_concentration(proportions.values())
        if concentration is not None:
            concentration[key] = (proportions, hhi, entropy)
    metrics.update(內部比例 = proportions, HHI = hhi, Entropy = entropy)
    return metrics


def _dominant_trace(section, parameters, facts, source = _dominant_decision_source):
    applied = {name: value for name, (_, value) in parameters.items() if name in facts}
    return {
        "規則檔案": source, "規則分類": section,
        "規則行號": tuple(parameters[name][0] for name in applied), "參數": applied, "實際值": facts
    }


# 各候選共用同一有效作用模型; 五行主勢只借用對應組別的透藏, 司令及合化依據
def _dominant_structure_item(subject, features, model, decisions, combination = None, concentration = None):
    element = subject in constant.five_elements
    section = "element_dominant" if element and combination is None else "dominant"
    source = _dominant_decision_source if combination is None else _transformation_decision_source
    parameters = decisions[section]
    metrics = _dominant_structure_metrics(subject, features["力量分布"], parameters, concentration)
    item = {"主體": subject, "條件": "dominant", "條件成立": None}
    if isinstance(subject, tuple):
        facts = {"global_proportion": metrics["P_J"], "internal_proportion": metrics["Q_J"], "D_max": metrics["D_max"], "D_rest": metrics["D_rest"], "HHI": metrics["HHI"], "Entropy": metrics["Entropy"]}
        trace = _dominant_trace(section, {}, facts)
        trace.update(主勢模式 = "joint", 數值主勢 = None, 結構支持 = None, 判定結果 = None, 未明原因 = "聯合主勢的判定標準尚未建立")
        item["覆蓋限制"] = trace["未明原因"]
    else:
        group = features["五行組別"].get(subject, subject)
        action = model._evaluate("transformation", target = group)
        if combination is not None:
            # 化氣格的合化支持只取本組日干五合, 其餘透藏及月令沿用原局
            action = {"實際值": action["實際值"], "客觀合會": combination["combination_present"], "候選化神相符": combination["target_element_match"], "有效合化": combination["effective_transformation"]}
        trace = {"主勢模式": "element" if element else parameters["mode"][1]}
        result = _single_dominant(parameters, metrics, features["十神依據"][group], action, trace, metrics["HHI"], metrics["Entropy"], metrics["W_S"], metrics["W_J"])
        trace.update(_dominant_trace(section, parameters, trace["實際值"], source))
        trace["判定結果"] = item["條件成立"] = result
        item["工程作用依據"] = action
        item["作用引用"] = ("effective", "transformation", None, group)
    trace.update(主勢統計 = metrics, 統計範圍 = metrics["S"])
    trace["配置行號"] = {key: parameters[key][0] for key in ("mode", "internal_scope") if key in parameters}
    item["工程判定依據"] = trace
    return item


# 日主生扶沿用專用門檻; 日主受剋沒有可代入的目標力量, 不從門檻未達推定文獻所指的無剋
def _dominant_day_action(subject, condition, target, expected, features, model):
    kind = "day_master_support" if condition == "support" else condition
    action = model._evaluate(kind, subject, target)
    present = action["來源存在"]
    effective = action["有效作用"]
    if present is False:
        effective = False
    elif present is None:
        effective = None
    result = rule_matcher.match_condition(effective, "==", expected)
    trace = {
        "規則檔案": action["規則檔案"], "規則分類": kind, "規則行號": tuple(action["規則行號"].values()),
        "實際值": {"來源存在": present, "方向符合": action["方向符合"], "有效作用": effective},
        "期望有效作用": expected, "判定結果": result
    }
    item = {
        "主體": subject, "條件": condition, "條件成立": result, "工程判定依據": trace,
        "作用依據": _following_interaction(action, features, shared = True),
        "工程作用依據": action, "作用引用": ("effective", kind, subject, target)
    }
    if condition == "control" and present is not False and effective is not True:
        item["覆蓋限制"] = "日主力量未定義, 無法確認無有效剋制"
    return item


def _dominant_condition(subject, condition, features, model, decisions, dominance, target = None, expected = True):
    if condition == "dominant" and subject in dominance:
        return dominance[subject]
    if condition in ("support", "control"):
        return _dominant_day_action(subject, condition, target, expected, features, model)
    day = features["日主依據"]
    item = {"主體": subject, "條件": condition}
    element = subject in constant.five_elements
    group = features["五行組別"].get(subject, subject)
    if condition == "?":
        result = None
    elif _branch_subject(subject):
        branches = features["四支"]
        item["主體依據"] = branches
        result = features["月令依據"]["月支"] in subject if condition == "month_branch" else set(subject).issubset(branches)
    elif subject == "日主" and condition in constant.five_elements:
        item["主體依據"] = day
        result = day["五行"] == condition
    elif condition in ("present", "absent", "visible", "rooted"):
        item = _following_condition(group, condition, features, model, _shared = True)
        item["主體"] = subject
        result = item["條件成立"]
        if element and subject == day["五行"]:
            result = day["得地"] if condition == "rooted" else condition != "absent"
        if condition == "absent":
            item["覆蓋限制"] = "客觀缺席與無氣或不雜的對應未明"
    elif condition == "monthly_command":
        # 日主核對同五行的月支本氣及人元司令, 不把偏強或極強當成得令
        item = _following_condition("比劫" if subject == "日主" else group, condition, features, model, _shared = True)
        item["主體"] = subject
        return item
    elif condition == "strong" and subject == "日主":
        strength = day["日主強弱"]
        line, result = decisions[condition][strength]
        trace = _dominant_trace(condition, {}, {"strength": strength})
        trace.update(規則行號 = line, 判定結果 = result)
        item["工程判定依據"] = trace
    elif element and condition in ("complete_combination", "pure"):
        if condition == "complete_combination":
            relations = features["干支關係"]
            facts = {key: any(row["候選五行"] == subject for row in relations[kind]) for key, kind in (("three_combine", "地支三合"), ("three_meeting", "地支三會"))}
        else:
            action = model._evaluate("interference", target = group)
            # 組外透藏是否算競爭未明, 沒有其他五行時才可確認無競爭
            others = tuple(e for e, g in features["五行組別"].items() if e != subject and (e == day["五行"] or features["十神依據"][g]["客觀存在"] is not False))
            facts = {"competing_presence": None if others else False, "effective_interference": action["工程干擾"]}
            item.update(工程作用依據 = action, 作用引用 = ("interference", group), 主體依據 = features["十神依據"][group], 組外透藏 = others)
            if others:
                item["覆蓋限制"] = "五行競爭範圍未明"
        parameters = decisions[condition]
        trace = _dominant_trace(condition, parameters, facts)
        checks = {name: rule_matcher.match_condition(facts[name], "==", expected) for name, (_, expected) in parameters.items()}
        trace["條件結果"] = checks
        if condition == "pure":
            result = _following_composite(item, trace)
        else:
            result = rule_matcher.logical_or(checks.values())
        trace["判定結果"] = result
        item["工程判定依據"] = trace
    else:
        result = None
        item["工程判定依據"] = {"功能未支援": True, "判定結果": None}
    item["條件成立"] = result
    return item


# 聯合主勢只查一次; 財官分列, allow 前的主勢與純度亦分列
def _match_dominant_record(line_number, values, match):
    action = None
    if len(values) == 5:
        conditions = [match(*values[:2]), match(*values[2:4])]
        action = {"動作": "allow", "目標": None}
    elif values[1] in ("support", "control"):
        conditions = [match(*values[:2], target = values[2], expected = values[3:] != ("False",))]
    elif values[-1] == "absent" and len(values) == 3:
        conditions = [match(subject, "absent") for subject in values[:2]]
    elif values[-1] == "dominant" and len(values) == 3:
        conditions = [match(values[:2], "dominant")]
    else:
        conditions = [match(*values[:2])]
    return {
        "規則行號": line_number, "原始規則": values,
        "條件成立": _following_record_result(values, tuple(item["條件成立"] for item in conditions)),
        "客觀依據": conditions, "含未明條件": "?" in values, "文獻動作": action
    }


def _match_dominant_sections(system, features, model, concentration = None):
    decisions = _load_dominant_decisions()
    dominance = {subject: _dominant_structure_item(subject, features, model, decisions, concentration = concentration) for _, subject in dominant_structures.values()}
    match = partial(_dominant_condition, features = features, model = model, decisions = decisions, dominance = dominance)
    matches = _match_structure_sections(system, _load_dominant_structure(system), dominant_structure_sections, _match_dominant_record, match)
    return matches, dominance


def match_dominant_structure_rules(four_pillars, structure_system = None, _features = None, birth_datetime = None, command_system = None):
    system = _resolve_dominant_structure_system(structure_system)
    features = collect_dominant_structure_features(four_pillars, birth_datetime, command_system) if _features is None else _features
    matches, _ = _match_dominant_sections(system, features, EffectiveRelationModel(features))
    return _copy_evidence(matches)


########## /////----------化氣格條件匹配----------///// ##########
def collect_transformation_structure_features(four_pillars, birth_datetime = None, command_system = None):
    features = collect_dominant_structure_features(four_pillars, birth_datetime, command_system)
    features["四干"] = tuple(four_pillars[p][0] for p in constant.natal_pillars)
    return features


# 同一化神可另有地支合會或其他柱位的五合, 只引用同一候選的第二階段結果
def _transformation_combined(pair, features, model, parameters):
    element = rules.stem_five_element(*pair)
    group = features["五行組別"][element]
    action = model._evaluate("transformation", target = group)
    checks = {row["候選"]: row["有效合化"] for row in action["候選判定"]}
    rows = []
    for relation in features["干支關係"]["天干五合"]:
        positions = tuple(p for p in constant.natal_pillars if p in relation["柱位"])
        stems = tuple(features["四干"][constant.natal_pillars.index(p)] for p in positions)
        if len(stems) != 2 or set(stems) != set(pair):
            continue
        candidate = ("天干五合", positions, relation["候選五行"])
        target = rule_matcher.match_condition(candidate[2], "==", element)
        effective = rule_matcher.logical_and((target, checks.get(candidate)))
        # 在同一組柱位內核對全部工程條件, 再對逐組結果取 OR
        facts = {"combination_present": True, "day_master_involved": "day" in positions, "target_element_match": target, "effective_transformation": effective}
        results = {name: rule_matcher.match_condition(facts[name], "==", expected) for name, (_, expected) in parameters.items()}
        rows.append({
            "柱位": positions, "天干": stems, "日干參與": facts["day_master_involved"],
            "候選化神相符": target, "有效合化": effective, "條件結果": results,
            "條件成立": rule_matcher.logical_and(results.values()),
            "候選依據": ("candidate", candidate, group) if candidate in checks else None
        })
    involved = [row for row in rows if row["日干參與"]]
    facts = {
        "combination_present": bool(rows), "day_master_involved": bool(involved),
        "target_element_match": rule_matcher.logical_or(row["候選化神相符"] for row in rows),
        "effective_transformation": rule_matcher.logical_or(row["有效合化"] for row in involved)
    }
    trace = _dominant_trace("combined", parameters, facts, _transformation_decision_source)
    result = rule_matcher.logical_or(row["條件成立"] for row in involved)
    trace.update(化神 = element, 候選判定 = rows, 判定結果 = result)
    return {"主體": pair, "條件": "combined", "條件成立": result, "工程判定依據": trace, "作用引用": ("effective", "transformation", None, group)}


# 阻隔只查兩端之間的天干; 日干有多個對象且結果不同時不替文獻取捨
def _transformation_intervening(stem, pair, features, combination, parameters):
    positions = constant.natal_pillars
    line, expected = parameters["intervening_stem_present"]
    rows = []
    for candidate in combination["工程判定依據"]["候選判定"]:
        left, right = (positions.index(p) for p in candidate["柱位"])
        between = tuple(positions[left + 1:right])
        stems = features["四干"][left + 1:right]
        present = rule_matcher.logical_or(rule_matcher.match_condition(value, "==", stem) for value in stems)
        matched = rule_matcher.match_condition(present, "==", expected)
        rows.append({
            "柱位": candidate["柱位"], "日干參與": candidate["日干參與"], "候選依據": candidate["候選依據"],
            "中間柱位": between, "中間天干": stems,
            "實際值": {"intervening_stem_present": present}, "條件成立": rule_matcher.logical_not(matched)
        })
    states = {row["條件成立"] for row in rows if row["日干參與"]}
    result = states.pop() if len(states) == 1 else None
    trace = {
        "規則檔案": _transformation_decision_source, "規則分類": "intervening", "規則行號": (line,),
        "參數": {"intervening_stem_present": expected}, "指定五合": pair, "候選判定": rows, "判定結果": result
    }
    return {"主體": stem, "條件": "intervening", "條件成立": result, "工程判定依據": trace}


def _undefined_transformation(section, decisions):
    line, result = decisions[section]["?"]
    return {"規則檔案": _transformation_decision_source, "規則分類": section, "規則行號": line, "原始標記": ("?",), "判定結果": result, "未明原因": "工程判定標準尚未建立"}


def _transformation_condition(values, features, model, decisions, combinations, dominance):
    subject, condition = values[:2]
    day = features["日主依據"]["日主"]
    if subject == "日主":
        result = rule_matcher.match_condition(day, "in", condition)
        return {"主體": subject, "條件": condition, "主體依據": day, "條件成立": result}
    if condition == "combined":
        return combinations[subject]
    if condition == "intervening":
        pair = values[2]
        return _transformation_intervening(subject, pair, features, combinations[pair], decisions[condition])
    if condition == "hour_command":
        return {"主體": subject, "條件": condition, "條件成立": None, "覆蓋限制": "時令判定標準未定義", "工程判定依據": _undefined_transformation(condition, decisions)}
    if condition == "hour_pillar":
        hour = (features["四干"][-1], features["四支"][-1])
        result = rule_matcher.match_condition(hour, "==", tuple(subject))
        return {"主體": subject, "條件": condition, "主體依據": hour, "條件成立": result}
    if condition == "visible":
        # 具體十神對應單一天干, 透干來源不含日干及藏干
        god = _ten_god(day, subject)
        source = features["十神依據"][god]
        visible = None if source["透干來源"] is None else _following_direct_match(god, condition, source)
        return {"主體": subject, "條件": condition, "主體依據": visible, "條件成立": rule_matcher.logical_not(visible)}
    return _dominant_condition(subject, condition, features, model, decisions, dominance)


def _match_transformation_record(line_number, values, match):
    item = match(values)
    return {"規則行號": line_number, "原始規則": values, "條件成立": item["條件成立"], "客觀依據": [item], "含未明條件": False, "文獻動作": None}


def _match_transformation_sections(system, features, model, concentration = None):
    decisions = _load_transformation_decisions()
    combinations, dominance = {}, {}
    for pair in transformation_structures.values():
        item = _transformation_combined(pair, features, model, decisions["combined"])
        combinations[pair] = item
        trace = item["工程判定依據"]
        element = trace["化神"]
        dominance[element] = _dominant_structure_item(element, features, model, decisions, combination = trace["實際值"], concentration = concentration)
        dominance[element]["工程判定依據"]["五合依據"] = ("structure", "combined", pair)
    match = partial(_transformation_condition, features = features, model = model, decisions = decisions, combinations = combinations, dominance = dominance)
    matches = _match_structure_sections(system, _load_transformation_structure(system), transformation_structure_sections, _match_transformation_record, match)
    return matches, combinations, dominance


def match_transformation_structure_rules(four_pillars, structure_system = None, _features = None, birth_datetime = None, command_system = None):
    system = _resolve_transformation_structure_system(structure_system)
    features = collect_transformation_structure_features(four_pillars, birth_datetime, command_system) if _features is None else _features
    matches, _, _ = _match_transformation_sections(system, features, EffectiveRelationModel(features))
    return _copy_evidence(matches)


########## /////----------從格工程證據匯出----------///// ##########
# 同一輸出只用一套工程參數; 主勢另按實際模式及統計集合區分, 指定模式仍見文獻原文
def _following_evidence(item, evidence, joint = None):
    name, subject = item["條件"], item["主體"]
    trace = item.get("工程判定依據")
    if trace is None:
        return {"主體": subject, "條件": name, "條件成立": item["條件成立"]}
    key = ("structure", name, subject)
    if name in _action_directions and "作用依據" in item:
        key += (item["作用依據"]["目標"],)
    elif name == "intervening" and "指定五合" in trace:
        key += (trace["指定五合"],)
    elif name == "dominant":
        stats = trace.get("主勢統計")
        if stats:
            key += (trace["主勢模式"], stats["J"], stats["S"], stats["C"])
        elif joint:
            key += (joint,)
    if key in evidence:
        return key
    # 主體及目標的透藏, 力量分布, 月令與生扶由客觀特徵按名稱取得
    row = {"工程判定依據": trace}
    for field in ("十神組成", "組外透藏", "干擾來源存在", "合會依據", "有效受制"):
        if field in item:
            row[field] = item[field]
    # 未支援條件可能與其他體系的作用同名, 只引用本次模型實際查過的作用
    if "工程作用依據" not in item and "作用引用" not in item:
        evidence[key] = row
        return key
    if name in _action_directions:
        row["作用依據"] = {k: v for k, v in item["作用依據"].items() if k != "目標依據"}
    if "作用引用" in item:
        row["工程作用依據"] = item["作用引用"]
    elif name in _action_directions:
        row["工程作用依據"] = ("effective", name, subject, key[3])
    elif name in _day_support_conditions:
        row["工程作用依據"] = {g: ("effective", "day_master_support", g, "日主") for g in item["工程作用依據"]}
    elif name == "pure":
        row["工程作用依據"] = ("interference", subject)
    elif name == "uncontrolled":
        row["工程作用依據"] = ("control", subject)
    else:
        row["工程作用依據"] = ("effective", "transformation", None, subject)
    evidence[key] = row
    return key


def _following_record_refs(record, evidence):
    joint = record.get("聯合主勢依據")
    key = None
    if joint:
        key = ("structure", "joint_dominant", joint["J"], joint["S"], joint["C"])
        evidence.setdefault(key, joint)
    refs = []
    for item in record["客觀依據"]:
        refs.append(_following_evidence(item, evidence, key))
    return tuple(refs), key


########## /////----------格局綜合特徵----------///// ##########
# 只在統一入口建立一次全局依據, 司令資料錯誤直接交由呼叫方處理
def collect_unified_structure_features(four_pillars, birth_datetime = None, command_system = None):
    ordinary = {}
    features = collect_following_structure_features(four_pillars, _ordinary = ordinary)
    _add_dominant_features(four_pillars, features)
    features["四干"] = tuple(four_pillars[p][0] for p in constant.natal_pillars)
    if birth_datetime is not None:
        import analysis_seasonal
        features["月令依據"]["人元司令"] = analysis_seasonal.analyse_command(four_pillars, birth_datetime, command_system)
    elif command_system is not None:
        import seasonal_rules
        seasonal_rules.get_command_metadata(command_system)
    return features, ordinary


# 普通格局只取月支參與的三合三會, 五合則核對月令藏干透出柱位
def _monthly_relations(relations):

    def monthly_rows(kind):
        rows = []
        for row in relations[kind]:
            if kind == "天干五合":
                if not row["月令藏干透出柱位"]:
                    continue
            elif "month" not in row["柱位"]:
                continue
            item = row.copy()
            item["五行"] = item.pop("候選五行")
            rows.append(item)
        return rows

    branches = {"月令三合": monthly_rows("地支三合"), "月令三會": monthly_rows("地支三會")}
    clashes = [p for row in relations["地支六沖"] if "month" in row["柱位"] for p in row["柱位"] if p != "month"]
    return branches, clashes, monthly_rows("天干五合")


# 整合原局格局基礎特徵,不判斷最終格局
def collect_structure_features(four_pillars, command_results = None, structure_system = None, _shared = None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    # 全局分析已校驗日干及月支, 月令明細獨立保存
    external_candidates = external_structure_candidates(four_pillars) if _shared is None else _shared["全局格局候選"]
    month = external_candidates["全局藏干分析"]["month"]
    hidden_ten_gods = month["藏干十神"].copy()
    visibility = monthly_hidden_stem_visibility(four_pillars) if _shared is None else _shared["月令透干"]
    main_qi = visibility["月令藏干"][0]
    main_qi_ten_god = hidden_ten_gods[0]
    main_qi_structure = month["藏干格局候選"][0]
    # 月令透干
    visible_ten_gods = monthly_visible_ten_gods(four_pillars, _visibility = visibility, _ten_gods = hidden_ten_gods)
    visible_candidates = monthly_visible_structure_candidates(four_pillars, _ten_gods = visible_ten_gods)
    # 月令地支關係
    if _shared is None:
        branch_combinations = monthly_branch_combinations(four_pillars)
        branch_clashes = monthly_branch_clashes(four_pillars)
        stem_combinations = monthly_stem_combinations(four_pillars, _visibility = visibility)
    else:
        branch_combinations, branch_clashes, stem_combinations = _monthly_relations(_shared["干支關係"])
    mixed_qi = monthly_mixed_qi_features(four_pillars, _clashes = branch_clashes) # 雜氣月令
    command_candidates = command_structure_candidates(command_results)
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
def collect_structure_selection(four_pillars, structure_system = None, _features = None):
    special_system = _resolve_monthly_special_system(structure_system)
    structure_system = _resolve_structure_selection_system(structure_system)
    special = _features["月令特殊格局"] if _features is not None else None
    if structure_system != special_system or (special is not None and special["規則版本"] != special_system):
        raise ValueError("Inconsistent structure systems")
    sections = _load_structure_selection(structure_system)
    # 半合與拱合僅保存原文,不據此推斷取格
    supported = ("monthly_basis", "visibility", "combination", "mixed_qi", "monthly_special", "structure_classification", "transformation", "coexisting", "conditional_structure", *_lu_jie_sections, *_yang_ren_sections)
    unsupported = {key: rows for key, rows in sections.items() if key not in supported}
    partial = tuple(row for row in sections.get("combination", ()) if row[1][0] in ("half_combine", "arched_combine"))
    if partial:
        unsupported["combination"] = partial
    # 只在同一次分析內共用客觀特徵
    visibility = monthly_hidden_stem_visibility(four_pillars) if _features is None else _features["月令透干"]
    visible = monthly_visible_ten_gods(four_pillars, _visibility = visibility) if _features is None else visibility
    combinations = monthly_branch_combinations(four_pillars) if _features is None else _features["月令地支關係"]
    combination_selection = monthly_branch_combination_selection(four_pillars, structure_system, _combinations = combinations)
    special_selection = monthly_special_structure_selection(four_pillars, structure_system, _candidates = special)
    conditional = _match_conditional_structure_rules(four_pillars, "conditional_structure", structure_system, _visibility = visibility, _combinations = combinations)
    applicable, evidence = _lu_jie_applicability(special_selection, conditional, structure_system)
    blade_applicable, blade_evidence = _yang_ren_applicability(special_selection)
    external = _features["全局格局候選"] if _features is not None else None
    if external is None and (applicable is True or blade_applicable is True):
        external = external_structure_candidates(four_pillars)
    lu_jie = yang_ren = None
    if applicable is True:
        lu_jie = lu_jie_use_candidates(four_pillars, structure_system, _external = external, _combinations = combinations)
    if blade_applicable is True:
        yang_ren = yang_ren_use_candidates(four_pillars, structure_system, _external = external, _combinations = combinations, _sources = lu_jie["十神依據"] if lu_jie is not None else None)
    return {
        "規則版本": structure_system,
        "月令基本取格": get_monthly_basis_rules(structure_system),
        "月令透干取格": monthly_visibility_selection(four_pillars, structure_system, _visibility = visibility),
        "月令地支合會取格": combination_selection,
        "雜氣月令取格": monthly_mixed_qi_selection(four_pillars, structure_system, _visible = visible, _combinations = combination_selection),
        "月令特殊格局取用": special_selection,
        "格局變化候選": _match_conditional_structure_rules(four_pillars, "transformation", structure_system, _visibility = visibility, _combinations = combinations),
        "主格兼格候選": structure_coexisting_candidates(four_pillars, structure_system, _visibility = visibility),
        "條件式格局候選": conditional,
        "祿劫取用": {"祿劫適用": applicable, "適用依據": evidence, "取用分析": lu_jie},
        "陽刃取用": {"陽刃適用": blade_applicable, "適用依據": blade_evidence, "取用分析": yang_ren},
        "尚未支援的規則": unsupported
    }


# 綜合分析時兩類規則須採用相同體系, 禁止默認版本交叉套用
def collect_structure_analysis(four_pillars, command_results = None, structure_system = None):
    features = collect_structure_features(four_pillars, command_results, structure_system)
    selection = collect_structure_selection(four_pillars, structure_system, _features = features)
    return {"格局基礎特徵": features, "格局取用規則": selection}


########## /////----------規則緩存管理----------///// ##########
# 清除所有格局規則緩存
def clear_structure_rules_cache():
    _quality_section.cache_clear()
    _quality_condition.cache_clear()
    _load_structure_quality.cache_clear()
    _load_quality_decisions.cache_clear()
    _ten_god.cache_clear()
    _load_transformation_decisions.cache_clear()
    _load_transformation_structure.cache_clear()
    _resolve_transformation_structure_system.cache_clear()
    _load_dominant_decisions.cache_clear()
    _load_dominant_structure.cache_clear()
    _resolve_dominant_structure_system.cache_clear()
    _load_following_decisions.cache_clear()
    _load_effective_relations.cache_clear()
    _resolve_following_structure_system.cache_clear()
    _load_following_structure.cache_clear()
    _resolve_structure_selection_system.cache_clear()
    _resolve_monthly_special_system.cache_clear()
    rule_loader.load_rule_registry.cache_clear()
    _load_monthly_special.cache_clear()
    _load_structure_selection.cache_clear()
    _structure_selection_index.cache_clear()


########## /////----------統一格局文獻覆蓋----------///// ##########
# 先核對各自的 registry, 只有規則文件缺失可降為覆蓋不足, 解析及校驗錯誤仍須拋出
def _structure_source(path, system, load):
    if system not in rule_loader.get_rule_systems(path):
        return {"文獻狀態": "未註冊", "文獻資訊": None}
    metadata = rule_loader.get_rule_metadata(path, system)
    try:
        load(system)
    except FileNotFoundError:
        return {"文獻狀態": "缺失", "文獻資訊": metadata}
    return {"文獻狀態": "有記錄", "文獻資訊": metadata}


# 未指定時統一採普通取格的默認體系, 各類別不得再回退到其他體系
def _resolve_unified_structure_system(structure_system):
    if structure_system is None:
        return get_default_structure_selection_system()
    paths = (structure_selection_path, monthly_special_path, following_structure_path, dominant_structure_path, transformation_structure_path)
    if not any(structure_system in rule_loader.get_rule_systems(path) for path in paths):
        raise ValueError(f"Invalid rule system: {structure_system}")
    return structure_system


########## /////----------格局成敗文獻及工程參數----------///// ##########
structure_quality_path = structure_data_path / "structure_quality"
_quality_decision_source = "decision_rules/structure_quality.txt"
structure_quality_decision_file = structure_data_path.parent / _quality_decision_source
quality_categories = ("success", "failure", "defect", "rescue")
quality_ordinary = {
    "正官": "officer", "七殺": "seven_killings", "食神": "food_god", "傷官": "hurting_officer",
    "正財": "wealth", "偏財": "wealth", "財星": "wealth", "正印": "resource", "偏印": "resource",
    "印星": "resource", "陽刃": "yang_ren", "建祿": "jian_lu_yue_jie", "月劫": "jian_lu_yue_jie"
}
_quality_ids = {
    *quality_ordinary.values(), *dominant_structures, *transformation_structures,
    "follow_wealth", "follow_officer", "follow_output", "follow_tendency",
    "following_weak", "following_strong", "dominant", "transformation"
}
_quality_fields = {
    **{name: ("global_proportion",) for name in ("insufficient", "light", "heavy", "excessive")},
    "prosperous": ("global_proportion", "monthly_main_qi", "human_command", "visible", "rooted", "combined"),
    "root_light": (("root_proportion", "lower"), ("root_proportion", "upper")),
    "day_master_light": tuple(constant.strength), "day_master_prosperous": tuple(constant.strength),
    "controlled": ("effective_control",), "uncontrolled": ("effective_control",),
    "mixed": ("all_subjects_present",),
    "compatible": ("forward_control", "reverse_control", "effective_interference"),
    "damaged": ("effective_control", "effective_interference", "structural_damage"),
    "punishment_clash": ("relation_present", "subject_involved"),
    "punishment_clash_resolved": ("relation_present", "subject_involved", "rescue_present", "effective_rescue", "original_damage"),
    "combined_away": ("combination_present", "subject_involved", "original_action_suppressed"),
    "storage_damaged": ("storage_present", "storage_involved", "structural_damage"),
    "preserved": ("original_action_present", "effective_action"),
    "rescue": ("original_adverse_action", "rescue_action_present", "effective_rescue", "target_match", "adverse_action_suppressed")
}


@lru_cache(maxsize = 1)
def _load_quality_decisions():
    sections = _read_decision_sections(structure_quality_decision_file, _quality_fields, {"global_proportion": 1, "root_proportion": 1}, interval_fields = (("root_light", "root_proportion"),))
    bounds = sections["root_light"]
    low, high = (bounds[key][1] for key in _quality_fields["root_light"])
    if low[1] >= high[1]:
        raise ValueError(f"{structure_quality_decision_file}: Invalid root_light interval")
    return sections


def get_structure_quality_decisions():
    return _copy_evidence(_load_quality_decisions())


def get_default_structure_quality_system():
    return rule_loader.get_default_rule_system(structure_quality_path)


def get_structure_quality_systems():
    return rule_loader.get_rule_systems(structure_quality_path)


def get_structure_quality_metadata(structure_system = None):
    return rule_loader.get_rule_metadata(structure_quality_path, structure_system)


@lru_cache(maxsize = 512)
def _quality_section(section):
    name, _, suffix = section.rpartition("_")
    if suffix.isascii() and suffix.isdecimal() and not suffix.startswith("0"):
        name, _, suffix = name.rpartition("_")
    if name not in _quality_ids or suffix not in quality_categories:
        raise ValueError(f"Invalid structure quality section: {section}")
    return name, suffix


_quality_subjects = frozenset((*constant.ten_gods, *constant.ten_god_groups, *constant.five_elements, "日主", "主勢", "化神"))
_quality_single = {
    "insufficient", "light", "heavy", "excessive", "prosperous", "root_light", "rooted",
    "controlled", "uncontrolled", "damaged", "punishment_clash", "punishment_clash_resolved",
    "combined", "combined_away", "storage_damaged", "preserved", "abandon", "adopted",
    "dominant", "pure", "monthly_command", "complete_combination"
}


# 只接受轉譯稿使用的句式; 計數範圍不從比較符或主體猜測
@lru_cache(maxsize = 512)
def _quality_condition(values):
    if values == ("金水傷官", "False") or values == ("金水傷官", "True"):
        return (), "金水傷官", "==", values[-1] == "True"
    subject = values[0]
    if len(values) == 4 and values[1] == "occurrence_count":
        if (subject in _quality_subjects or _branch_subject(subject)) and values[2] in rule_matcher.numeric_operators and values[3].isascii() and values[3].isdecimal():
            return (subject,), values[1], values[2], int(values[3])
        raise ValueError("Invalid occurrence_count")
    expected = True
    if values[-1] in ("True", "False"):
        expected = values[-1] == "True"
        values = values[:-1]
    if len(values) < 2:
        raise ValueError("Missing quality condition")
    if len(values) == 3 and values[1] in _action_directions:
        subjects, condition = values[::2], values[1]
        valid = all(s in _quality_subjects for s in subjects)
    else:
        subjects, condition = values[:-1], values[-1]
        valid = all(s in _quality_subjects for s in subjects)
        if condition in ("present", "absent", "visible"):
            valid = valid or (condition != "visible" and all(_branch_subject(s) for s in subjects))
        elif condition == "month_branch":
            valid = len(subjects) == 1 and _branch_subject(subject)
        elif condition in ("compatible", "mixed"):
            valid = valid and len(subjects) == 2
        elif condition in ("weak", "strong", "unable_to_stand"):
            valid = subjects == ("日主",)
        else:
            valid = valid and len(subjects) == 1 and condition in _quality_single
    if not valid or len(set(subjects)) != len(subjects):
        raise ValueError("Invalid quality subject or condition")
    return subjects, condition, "==", expected


# 元資料放在一般條件之後, 可省略, 不參與節內 AND; 前三欄限救應節使用
# cause 同書同格的破格或帶忌節名; 兩個 action 依次填來源, 作用類型, 目標
# 整欄或個別主體未明用 ?; 最後的 limit 依次填分類及說明
# applicability 為適用範圍, semantics 為語義, evidence 為該節缺少的證據
# 通用模型尚未支援的作用由工程層回報, 不寫成個別文獻的限制
_quality_metadata_fields = ("cause", "adverse_action", "rescue_action", "limit")
_quality_pending_actions = ("combined_away", "mediation", "punishment_clash_resolved")


def _quality_metadata_value(section, key, values):
    scope, category = _quality_section(section)
    if key == "limit":
        if len(values) < 2 or values[0] not in ("applicability", "semantics", "evidence"):
            raise ValueError("Invalid quality limit")
        return values[0], " ".join(values[1:])
    if category != "rescue":
        raise ValueError("Rescue metadata outside rescue section")
    if values == ("?",):
        return None
    if key == "cause":
        if len(values) != 1:
            raise ValueError("Invalid cause")
        other, kind = _quality_section(values[0])
        # 僅允許救應節單向指向原因節, 因而不能自引或成環
        if other != scope or kind not in ("failure", "defect"):
            raise ValueError("Invalid cause scope or category")
        return values[0]
    if len(values) != 3:
        raise ValueError("Invalid action fields")
    source, action, target = values
    if action not in _action_directions and action not in _quality_pending_actions:
        raise ValueError("Invalid action type")
    if any(s != "?" and s not in _quality_subjects for s in (source, target)) or source == target != "?":
        raise ValueError("Invalid action subject")
    return (None if source == "?" else source, action, None if target == "?" else target)


@lru_cache(maxsize = None)
def _load_structure_quality(system):
    path = rule_loader.get_rule_file(structure_quality_path, system)
    sections, metadata = {}, {}
    for number, section, line, fields in rule_loader.iter_section_rows(path):
        try:
            if fields is None:
                _quality_section(section)
                if section in sections:
                    raise ValueError("Duplicate section")
                sections[section] = []
                metadata[section] = {}
                continue
            if section is None:
                raise ValueError("Missing section")
            rows = sections[section]
            values = tuple(fields)
            key = fields[0]
            meta = metadata[section]
            if key in _quality_metadata_fields:
                if key in meta:
                    raise ValueError("Duplicate quality metadata")
                if not rows or rows[0][1] == ("?",):
                    raise ValueError("Missing quality conditions")
                meta[key] = (number, _quality_metadata_value(section, key, values[1:]))
                continue
            if meta:
                raise ValueError("Condition after quality metadata")
            if rows and (values == ("?",) or rows[0][1] == ("?",)):
                raise ValueError("Mixed ? and conditions")
            if values != ("?",):
                _quality_condition(values)
            rows.append((number, values))
        except ValueError as error:
            raise ValueError(f"{path}, line {number}: {error}: {line}") from error
    for section, rows in sections.items():
        if not rows:
            raise ValueError(f"{path}: Empty section: {section}")
        number, cause = metadata[section].get("cause", (None, None))
        if cause is not None and cause not in sections:
            raise ValueError(f"{path}, line {number}: Missing cause in this book: {cause}")
    return {section: tuple(rows) for section, rows in sections.items()}, metadata


def get_structure_quality_rules(structure_system = None):
    system = rule_loader.resolve_rule_system(structure_quality_path, structure_system)
    return _load_structure_quality(system)[0].copy()


def get_structure_quality_section(section, structure_system = None):
    _quality_section(section)
    system = rule_loader.resolve_rule_system(structure_quality_path, structure_system)
    sections, metadata = _load_structure_quality(system)
    result = _structure_section(system, section, sections.get(section))
    result["元資料"] = metadata.get(section, {}).copy()
    return result


########## /////----------格局狀態的原局依據----------///// ##########
def _quality_check(section, facts):
    parameters = _load_quality_decisions()[section]
    checks = {}
    for key, (_, expected) in parameters.items():
        value = facts[key[0] if isinstance(key, tuple) else key]
        comparison = expected if isinstance(expected, tuple) else ("==", expected)
        checks[key] = rule_matcher.match_condition(value, *comparison)
    if section == "prosperous":
        result = rule_matcher.logical_and((checks["global_proportion"], _structural_support(checks.__getitem__)))
    elif section == "damaged":
        result = rule_matcher.logical_or(checks.values())
    else:
        result = rule_matcher.logical_and(checks.values())
    return {"規則分類": section, "實際值": facts, "條件結果": checks, "判定結果": result, "缺失字段": tuple(name for name, value in facts.items() if value is None)}


# 只從具體十神逐一取回該支的原始根氣, 不重算位置權重, 也不再加計組別
def _quality_hidden_strengths(features):
    weights = dict.fromkeys(constant.ten_gods, 0)
    seen = set()
    for god in weights:
        rows = features["十神依據"][god].get("藏干來源")
        if rows is None:
            return None
        for row in rows:
            pos = constant.natal_pillars.index(row["柱位"])
            roots = row.get("根氣")
            key = (pos, constant.stems_elements(row["藏干"]))
            if key in seen or not roots or pos >= len(roots) or not roots[pos]:
                return None
            seen.add(key)
            weights[god] += roots[pos]
    if len(seen) != sum(len(constant.hidden_stems(b)) for b in features["四支"]):
        return None
    return weights


# 分列天干, 地支本身及藏干, 同一柱的多個藏干各有一筆
def _quality_positions(features, subject):
    pillars = constant.natal_pillars
    branches = features["四支"]
    if _branch_subject(subject):
        return {"天干": (), "地支": tuple(p for p, b in zip(pillars, branches) if b in subject), "藏干": ()}
    if subject == "日主":
        return {"天干": ("day",), "地支": (), "藏干": ()}
    source = features["十神依據"][features["五行組別"].get(subject, subject)]
    stems = tuple(row["柱位"] for row in source["透干來源"])
    hidden = tuple(row["柱位"] for row in source["藏干來源"])
    if subject in constant.five_elements:
        stems = tuple(p for p, s in zip(pillars, features["四干"]) if constant.stems_elements(s) == subject)
        positions = tuple(p for p, b in zip(pillars, branches) if constant.branches_elements(b) == subject)
    else:
        positions = None # 十神在地支的計數口徑未指定, 不代入本氣或全部藏干
    return {"天干": stems, "地支": positions, "藏干": hidden}


def _quality_count(positions, scope = None, pillar = None):
    if scope is None or positions[scope] is None:
        return None
    return len(positions[scope]) if pillar is None else positions[scope].count(pillar)


def _quality_relations(natal, features):
    relations = features["干支關係"]
    relations["地支相刑"] = [{"柱位": list(row[:-1]), "刑": row[-1]} for row in analysis_relations.analyse_branch_punishments(natal)]
    relations["墓庫"] = {p: monthly_storage_element(b) for p, b in zip(constant.natal_pillars, features["四支"]) if is_mixed_qi_month(b)}


class StructureQualityModel:
    def __init__(self, features, model, evidence):
        self.features = features
        self.model = model
        model._check_rules()
        self.structure = evidence
        self.parameters = get_structure_quality_decisions()
        self.index = {}
        self.positions = {}
        self.hidden = _quality_hidden_strengths(features)
        self.hidden_total = sum(self.hidden.values()) if self.hidden is not None else None

    def subject(self, name):
        return self.features["五行組別"].get(name, name)

    def locations(self, name):
        if name not in self.positions:
            self.positions[name] = _quality_positions(self.features, name)
        return self.positions[name]

    def presence(self, name, condition = "present"):
        if _branch_subject(name):
            if condition == "month_branch":
                return self.features["月令依據"]["月支"] in name
            branches = self.features["四支"]
            return set(name).isdisjoint(branches) if condition == "absent" else set(name).issubset(branches)
        day = self.features["日主依據"]
        if name == day["五行"]:
            return day["得地"] if condition == "rooted" else condition != "absent"
        subject = self.subject(name)
        return _following_direct_match(subject, condition, _following_subject(subject, self.features, True))

    def strength(self, name, condition):
        subject = self.subject(name)
        if subject == "日主":
            if condition not in ("light", "prosperous"):
                return {"判定結果": None, "缺失字段": ("日主原始力量",)}
            level = self.features["日主依據"]["日主強弱"]
            section = "day_master_" + condition
            return {"規則分類": section, "日主強弱": level, "判定結果": self.parameters[section].get(level, (None, None))[1]}
        if condition == "root_light":
            weight, total = None, self.hidden_total
            if self.hidden is not None:
                weight = sum(value for god, value in self.hidden.items() if subject in (god, _god_groups[god]))
            ratio = _strength_ratio(weight, total)
            trace = _quality_check(condition, {"root_proportion": ratio})
            if ratio is None:
                state = "根氣未明"
            elif weight == 0:
                state = "無根"
            else:
                state = "根輕" if trace["判定結果"] is True else "非根輕"
            trace.update(藏干力量 = weight, 藏干總力量 = total, 根氣狀態 = state)
            return trace
        data = self.features["力量分布"]
        field = "具體十神力量" if subject in constant.ten_gods else "十神組別力量"
        weight, total = data[field].get(subject), data["總力量"]
        if not total or weight is None:
            ratio = None
        elif subject in data.get("全局比例", {}):
            ratio = data["全局比例"][subject]
        else:
            ratio = _strength_ratio(weight, total)
        facts = {"global_proportion": ratio}
        if condition != "prosperous":
            return _quality_check(condition, facts)
        action = self.model._evaluate("transformation", target = subject)
        for key in ("monthly_main_qi", "human_command", "visible", "rooted"):
            facts[key] = action["實際值"][key]
        facts["combined"] = action["有效合化"]
        trace = _quality_check(condition, facts)
        trace["作用依據"] = ("effective", "transformation", None, subject)
        return trace

    def action(self, source, condition, target):
        source, target = self.subject(source), self.subject(target)
        if condition == "support" and target == "日主" and source in ("印星", "比劫"):
            condition = "day_master_support"
        ref = (condition, source, target)
        row = self.model._evaluate(*ref)
        objective = rule_matcher.logical_and((row["來源存在"], row["目標存在"], row["方向符合"]))
        before = rule_matcher.logical_and((objective, row["工程門檻成立"]))
        after = rule_matcher.logical_and((objective, row["有效作用"]))
        if "日主" in (source, target) and condition != "day_master_support" and objective is not False:
            before = after = None
        return {
            "作用依據": ("effective", *ref), "客觀作用": objective, "干擾前": before, "干擾後": after,
            "判定結果": after, "未明原因": row["未明原因"] if after is None else (),
            "缺失字段": ("日主原始力量",) if "日主" in (source, target) and after is None and condition != "day_master_support" else ()
        }

    def control(self, name, condition):
        subject = self.subject(name)
        trace = self.model._effective_control(subject)
        facts = {"effective_control": trace["有效受制"]}
        refs = [("control", subject)]
        if condition == "damaged":
            interference = self.model._evaluate("interference", target = subject)
            refs.append(("interference", subject))
            facts.update(effective_interference = interference["工程干擾"], structural_damage = None)
        result = _quality_check(condition, facts)
        result["作用依據"] = tuple(refs)
        if self.presence(name) is not True:
            result.update(判定結果 = None, 未明原因 = ("主體未見透藏",))
        return result

    def compatible(self, first, second):
        a, b = self.subject(first), self.subject(second)
        forward = self.action(a, "control", b)
        reverse = self.action(b, "control", a)
        interference = [self.model._evaluate("interference", target = name)["工程干擾"] for name in (a, b)]
        result = _quality_check("compatible", {"forward_control": forward["判定結果"], "reverse_control": reverse["判定結果"], "effective_interference": rule_matcher.logical_or(interference)})
        result["作用依據"] = (forward["作用依據"], reverse["作用依據"], ("interference", a), ("interference", b))
        if self.presence(first) is not True or self.presence(second) is not True:
            result.update(判定結果 = None, 未明原因 = ("兩主體未確認共存",))
        return result

    # 柱位相同仍須分干支; 客觀合會, 刑沖只定位參與者, 不推定合絆或破壞
    def relation(self, name, condition):
        positions = self.locations(name)
        relations = self.features["干支關係"]
        branches = positions["地支"] if positions["地支"] is not None else positions["藏干"]
        if condition == "storage_damaged":
            element = self.model.elements[self.features["十神依據"][self.subject(name)]["十神組別"]]
            branches = tuple(p for p, e in relations["墓庫"].items() if e == element)
        combined = condition in ("combined", "combined_away")
        kinds = ("天干五合", "地支六合", "地支三合", "地支三會") if combined else ("地支六沖", "地支相刑")
        refs = tuple((kind, i) for kind in kinds for i, row in enumerate(relations[kind]) if set(row["柱位"]).intersection(positions["天干"] if kind == "天干五合" else branches))
        present = any(relations[kind] for kind in kinds)
        if condition == "combined":
            return {"判定結果": bool(refs), "關係依據": refs, "合絆": None}
        if combined:
            facts = {"combination_present": present, "subject_involved": bool(refs), "original_action_suppressed": None}
        elif condition == "storage_damaged":
            facts = {"storage_present": bool(branches), "storage_involved": True if refs else None, "structural_damage": None}
        else:
            facts = {"relation_present": present, "subject_involved": bool(refs)}
            if condition == "punishment_clash_resolved":
                facts.update(rescue_present = None, effective_rescue = None, original_damage = None)
        return dict(_quality_check(condition, facts), 關係依據 = refs, 相關支位 = branches)

    # 優先指回既有判定; 化神的主勢含指定日干五合, 不可借專旺的同五行判定
    def structure_condition(self, name, condition, candidate):
        if condition == "dominant" and name in (candidate.get("化神"), candidate.get("主勢對象")) and "主勢依據" in candidate:
            category = "化氣格" if "化神" in candidate else "從強及專旺"
            key = candidate["主勢依據"]
        else:
            category = "從弱格局"
            subject = self.subject(name)
            if condition == "strong" or (condition in ("pure", "complete_combination") and name in constant.five_elements):
                category = "從強及專旺"
                subject = name
            key = ("structure", condition, subject)
            if condition == "dominant":
                key = next((k for k in self.structure[category] if k[:3] == key and (len(k) == 3 or k[3] != "joint")), key)
            if key not in self.structure[category]:
                if category == "從強及專旺":
                    item = _dominant_condition(name, condition, self.features, self.model, _load_dominant_decisions(), {})
                elif condition == "complete_combination" or name == "日主" and condition in ("pure", "dominant"):
                    return {"判定結果": None, "缺失字段": ("適用的結構條件",)}
                else:
                    item = _following_condition("比劫" if name == "日主" and condition == "monthly_command" else subject, condition, self.features, self.model, _shared = True)
                key = _following_evidence(item, self.structure[category])
        trace = self.structure[category][key]["工程判定依據"]
        return {"結構依據": (category, key), "判定結果": trace["判定結果"], "未明原因": trace.get("未明原因", ())}

    def _evaluate(self, names, condition, candidate):
        if condition == "金水傷官":
            return {"判定結果": None, "缺失字段": ("金水傷官適用標準",)}
        if any(not isinstance(s, str) for s in names):
            return {"判定結果": None, "缺失字段": ("單一主勢或化神",)}
        name = names[0]
        if condition in ("present", "absent", "visible", "rooted", "month_branch"):
            return {"判定結果": rule_matcher.logical_and(self.presence(s, condition) for s in names)}
        if condition == "occurrence_count":
            positions = self.locations(name)
            return {"判定結果": _quality_count(positions), "分項計數": {k: _quality_count(positions, k) for k in positions}, "缺失字段": ("occurrence_count.scope",)}
        if condition in ("insufficient", "light", "heavy", "excessive", "prosperous", "root_light"):
            return self.strength(name, condition)
        if condition in _action_directions:
            return self.action(name, condition, names[1])
        if condition == "mixed":
            return _quality_check(condition, {"all_subjects_present": rule_matcher.logical_and(self.presence(s) for s in names)})
        if condition in ("compatible", "controlled", "uncontrolled", "damaged", "storage_damaged") and "日主" in names:
            return {"判定結果": None, "缺失字段": ("日主受制及作用依據",)}
        if condition == "compatible":
            return self.compatible(*names)
        if condition in ("controlled", "uncontrolled", "damaged"):
            return self.control(name, condition)
        if condition in ("combined", "combined_away", "punishment_clash", "punishment_clash_resolved", "storage_damaged"):
            return self.relation(name, condition)
        if condition == "preserved":
            return _quality_check(condition, {"original_action_present": None, "effective_action": None})
        if condition in ("abandon", "adopted"):
            return {"判定結果": None, "客觀存在": self.presence(name), "缺失字段": ("格局作用選擇",)}
        return self.structure_condition(name, condition, candidate)

    def resolve_subjects(self, subjects, candidate):
        dynamic = {"主勢": candidate.get("主勢對象", candidate.get("十神組別")), "化神": candidate.get("化神")}
        return tuple(dynamic.get(s, s) for s in subjects)

    def match(self, number, values, candidate, scope = None):
        subjects, condition, operator, expected = _quality_condition(values)
        names = self.resolve_subjects(subjects, candidate)
        key = (condition, *names)
        if condition in ("damaged", "preserved", "combined_away", "adopted", "abandon", "dominant") or "化神" in subjects:
            key += (scope or candidate["格局候選"],)
        if key not in self.index:
            trace = self._evaluate(names, condition, candidate)
            if "化神" in subjects and condition == "complete_combination":
                trace.update(地支合會 = trace["判定結果"], 判定結果 = None, 未明原因 = ("化氣格所需的合會條件未明",))
            if trace["判定結果"] is None and not trace.get("未明原因"):
                trace["未明原因"] = trace.get("缺失字段") or ("必要結構證據不足",)
            self.index[key] = trace
        trace = self.index[key]
        matched = rule_matcher.match_condition(trace["判定結果"], operator, expected)
        return {"規則行號": number, "原始規則": values, "實際主體": names, "工程依據": key, "條件成立": matched}
