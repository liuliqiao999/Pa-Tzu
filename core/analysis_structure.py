from copy import deepcopy
from itertools import combinations
import rules
import rule_matcher
import constant
import structure_rules
from structure_rules import _copy_evidence

########## /////----------格局候選分類----------///// ##########
# 只按已知的十神對應組別, 不由組別反推正偏
_groups = {god: group for god, group in structure_rules._god_groups.items() if structure_rules.is_ordinary_structure(god)}
_group_names = tuple(constant.ten_god_groups[1:])

# 區分具體十神及格局組別
def ordinary_structure_candidate_type(candidate):
    if not isinstance(candidate, str):
        return None
    if candidate in _groups:
        return "具體格局"
    if candidate in _group_names:
        return "格局組別"
    return None

# 返回普通格局候選所屬的十神組別
def ordinary_structure_candidate_group(candidate):
    if candidate in _group_names:
        return candidate
    return _groups.get(candidate) if isinstance(candidate, str) else None


########## /////----------普通格局候選整合----------///// ##########
# 保留所有候選來源及規則依據, 不判斷成格
def collect_ordinary_structure_candidates(four_pillars, command_results = None, structure_system = None):
    analysis = structure_rules.collect_structure_analysis(four_pillars, command_results, structure_system)
    return _ordinary_candidates(analysis, command_results)


def _ordinary_candidates(analysis, command_results):
    features = analysis["格局基礎特徵"]
    selection = analysis["格局取用規則"]
    candidates = {}

    def add(candidate, source, evidence):
        kind = ordinary_structure_candidate_type(candidate)
        if kind is None:
            return
        if candidate not in candidates:
            candidates[candidate] = {"格局候選": candidate, "候選類型": kind, "十神組別": ordinary_structure_candidate_group(candidate), "來源依據": []}
        candidates[candidate]["來源依據"].append({"來源": source, "依據": evidence})

    main = features["月令本氣"]
    add(main["本氣格局候選"], "月令本氣", main.copy())
    visible = features["月令透干"]
    for index, candidate in enumerate(visible["透干格局候選"]):
        if candidate is None:
            continue
        add(candidate, "月令透干", {
            "藏干": visible["月令藏干"][index],
            "柱位": [p for p in visible["藏干天干柱位"][index] if p != "day"],
            "本氣": index == 0,
            "透月干": visible["藏干透月干"][index],
            "取格規則": selection["月令透干取格"].copy()
        })
    for relation, records in selection["月令地支合會取格"].items():
        for record in records:
            add(record["十神組別"], relation, _copy_evidence(record))
    command = features["人元司令格局候選"]
    if command is not None:
        for index, candidate in enumerate(command["司令格局候選"]):
            add(candidate, "人元司令", {"司令序號": index, "透干": command_results["司令透干"][index], "透月干": command_results["司令透月干"][index]})
    for source in ("格局變化候選", "條件式格局候選"):
        for record in selection[source]:
            if record["條件匹配"] is not False:
                add(record["格局候選"], source, record.copy())
    for record in selection["主格兼格候選"]:
        if record["條件匹配"] is not False:
            add(record["主格候選"], "主格候選", record.copy())
            add(record["兼格候選"], "兼格候選", record.copy())
    return {**analysis, "普通格局候選": candidates}


########## /////----------普通格局取用規則----------///// ##########
# 規則動作保留原值, 支持與否只描述該來源能否取用
_actions = {"月令透干": ("use_visible",), "月令三合": ("use_combined",), "月令三會": ("use_combined",), "雜氣月令取格": ("single_use", "joint_use")}

# 逐項判斷文獻是否支持該候選來源
def ordinary_structure_evidence_support(source, evidence):
    if source in ("格局變化候選", "條件式格局候選", "主格候選", "兼格候選"):
        return evidence["條件匹配"]
    if source not in _actions:
        return None
    rule = evidence["取格規則"] if source == "月令透干" else evidence
    if rule.get("規則存在") is False:
        return None
    result = rule["規則結果"]
    if result in _actions[source]:
        return True
    return False if result in ("retain", "-") else None


# 本氣及司令只提供客觀候選, 不參與文獻支持的三值運算
def evaluate_ordinary_structure_selection(analysis):
    mixed = analysis["格局取用規則"]["雜氣月令取格"]
    results = {}
    for candidate, record in analysis["普通格局候選"].items():
        evidence_results = _copy_evidence(record["來源依據"])
        if mixed and mixed["雜氣規則適用"] is True and (candidate in mixed.get("透干十神", ()) or candidate in mixed.get("合會十神組別", ())):
            evidence_results.append({"來源": "雜氣月令取格", "依據": _copy_evidence(mixed)})
        # 變化可與直接取用指向同一候選, 分開記錄, 不能當作兩票
        direct, changes = [], []
        for item in evidence_results:
            source, evidence = item["來源"], item["依據"]
            support = ordinary_structure_evidence_support(source, evidence)
            item["規則支持"] = support
            if source in ("月令本氣", "人元司令"):
                category = "客觀候選"
            else:
                rule = evidence["取格規則"] if source == "月令透干" else evidence
                # 缺失仍是文獻來源, 以 None 參與三值運算
                states = changes if source == "格局變化候選" else direct
                states.append(support)
                if rule.get("規則存在") is False:
                    category = "規則缺失"
                else:
                    category = "文獻未確定" if support is None else "文獻支持" if support else "文獻不支持"
            item["來源類型"] = category
        direct_support = rule_matcher.logical_or(direct) if direct else None
        change_support = rule_matcher.logical_or(changes) if changes else None
        if direct and changes:
            support = rule_matcher.logical_or((direct_support, change_support))
        else:
            support = direct_support if direct else change_support
        results[candidate] = {**record, "來源依據": evidence_results, "一般取格支持": direct_support, "格局變化支持": change_support, "存在支持規則": support}
    return {**analysis, "普通格局取用候選": results}


########## /////----------普通格局判定----------///// ##########
# 提取文獻指定的主格及兼格, 保留未確定條件
def ordinary_structure_coexisting(analysis):
    selection = analysis["格局取用規則"]
    results = []
    for record in selection["主格兼格候選"]:
        if record["條件匹配"] is False:
            continue
        primary = record["主格候選"]
        secondary = record["兼格候選"]
        results.append({
            "主格候選": primary,
            "兼格候選": secondary,
            "主格類型": ordinary_structure_candidate_type(primary),
            "兼格類型": ordinary_structure_candidate_type(secondary),
            "條件匹配": record["條件匹配"],
            "所需透干": record["所需透干"],
            "規則行號": record["規則行號"]
        })
    return results

# 提取文獻指定的格局變化及條件式格局
def ordinary_structure_changes(analysis):
    selection = analysis["格局取用規則"]
    results = []
    for source in ("格局變化候選", "條件式格局候選"):
        for record in selection[source]:
            if record["條件匹配"] is False:
                continue
            candidate = record["格局候選"]
            results.append({
                "來源": source,
                "格局候選": candidate,
                "候選類型": ordinary_structure_candidate_type(candidate),
                "十神組別": ordinary_structure_candidate_group(candidate),
                "條件匹配": record["條件匹配"],
                "匹配條件": record["匹配條件"],
                "規則行號": record["規則行號"]
            })
    return results


# 未支援的例外僅比對日干月支, 不解讀其餘文獻文字
def _pending_rules(analysis):
    selection = analysis["格局取用規則"]
    features = analysis["格局基礎特徵"]
    key = (features["日干"], features["月支"])
    pending = selection["尚未支援的規則"].copy()
    exceptions = tuple(row for row in pending.pop("exceptions", ()) if row[1][:2] == key)
    if exceptions:
        pending["exceptions"] = exceptions
    # 只縮小到與月支同一三合組的異支, 不推斷半合或拱合可以取格
    if "combination" in pending:
        month = features["月支"]
        group = rules.branch_three_combine_group_element(month)
        branches = features["全局格局候選"]["全局藏干分析"].values()
        related = {r["地支"] for r in branches if r["地支"] != month and rules.branch_three_combine_group_element(r["地支"]) == group}
        if not related:
            del pending["combination"]
        else:
            kinds = {"half_combine" if rules.branch_half_combine_relation(month, b) else "arched_combine" for b in related}
            rows = tuple(row for row in pending.pop("combination") if row[1][0] in kinds)
            if rows:
                pending["combination"] = rows
    return pending


# 保留主兼, 變化, 條件及雜氣兼用的獨立依據
def collect_ordinary_structure_decisions(analysis):
    candidates = analysis["普通格局取用候選"]
    selection = analysis["格局取用規則"]
    supported, unsupported, unresolved, objective, missing = [], [], [], [], []
    transformed = []
    for candidate in sorted(candidates):
        record = candidates[candidate]
        categories = {item["來源類型"] for item in record["來源依據"]}
        if "客觀候選" in categories:
            objective.append(candidate)
        if "規則缺失" in categories:
            missing.append(candidate) # 即使另有明確支持, 仍保留缺失來源供查核
        support = record["存在支持規則"]
        if support is True:
            supported.append(candidate)
            if record["格局變化支持"] is True:
                transformed.append(candidate)
        elif support is False:
            unsupported.append(candidate)
        elif "文獻未確定" in categories:
            unresolved.append(candidate)
    mixed = selection["雜氣月令取格"]
    joint = []
    if mixed and mixed["雜氣規則適用"] is True and mixed["規則結果"] == "joint_use":
        joint = sorted(set(mixed["透干十神"]).union(mixed["合會十神組別"]))
    changes = ordinary_structure_changes(analysis)
    special = []
    for name, record in selection["月令特殊格局取用"].items():
        special.append({
            "來源": "月令特殊格局",
            "格局候選": name,
            "條件匹配": record["格局候選"],
            "格局取用規則": record["格局取用規則"].copy(),
            "格局分類規則": record["格局分類規則"].copy()
        })
    for record in changes:
        if record["格局候選"] is not None and record["候選類型"] is None:
            special.append(record.copy())
    pairs = ordinary_structure_coexisting(analysis)
    for record in pairs:
        for role in ("主格", "兼格"):
            name = record[role + "候選"]
            if name is not None and record[role + "類型"] is None:
                special.append({**record, "來源": role + "候選", "格局候選": name})
    return {
        "客觀候選": objective,
        "規則缺失候選": missing,
        "文獻支持候選": supported,
        "文獻不支持候選": unsupported,
        "文獻未確定候選": unresolved,
        "變化取格候選": transformed,
        "主格兼格判定依據": pairs,
        "格局變化判定依據": [r for r in changes if r["來源"] == "格局變化候選"],
        "條件式格局判定依據": [r for r in changes if r["來源"] == "條件式格局候選"],
        "雜氣兼用候選": joint,
        "特殊格局待判定": special,
        "可能適用的未支援規則": _pending_rules(analysis),
        "月令基本取格判定": {key: {**rule, "規則支持": None} for key, rule in selection["月令基本取格"].items()}
    }


########## /////----------普通格局衝突處理----------///// ##########
# 判斷普通格局候選是否兼容, 同組別仍區分正偏
def ordinary_structure_compatible(first, second):
    first_type = ordinary_structure_candidate_type(first)
    second_type = ordinary_structure_candidate_type(second)
    if first_type is None or second_type is None:
        return None
    if first == second:
        return True
    if first_type == "具體格局" and second_type == "具體格局":
        return False
    return (ordinary_structure_candidate_group(first) == ordinary_structure_candidate_group(second))

# 識別普通格局候選之間的衝突及兼容關係
def ordinary_structure_conflicts(candidates):
    candidates = sorted(set(candidates), key = str)
    pairs = {True: [], False: [], None: []}
    for first, second in combinations(candidates, 2):
        pairs[ordinary_structure_compatible(first, second)].append((first, second))
    return {"兼容候選": pairs[True], "衝突候選": pairs[False], "未確定關係": pairs[None]}

########## /////----------普通格局綜合判定----------///// ##########
# 組別與多個正偏候選均可相容, 仍需逐對檢查, 不能以組別消除正偏衝突
def resolve_ordinary_structure(analysis):
    decisions = analysis["普通格局判定依據"]
    supported = sorted(set(decisions["文獻支持候選"]))
    # 只將尚無明確支持的缺失候選納入各路徑的兼容性檢查
    unresolved = set(decisions["文獻未確定候選"])
    if decisions.get("規則缺失候選"):
        unresolved.update(decisions["規則缺失候選"])
        unresolved.difference_update(supported)
    unresolved = sorted(unresolved)
    coexisting = decisions["主格兼格判定依據"]
    changes = decisions["格局變化判定依據"] + decisions.get("條件式格局判定依據", [])
    special = decisions.get("特殊格局待判定")
    if special is None:
        special = [r for r in changes if r["格局候選"] is not None and r["候選類型"] is None]
    joint = sorted(set(decisions.get("雜氣兼用候選", ())))
    pairs = {(r["主格候選"], r["兼格候選"]) for r in coexisting if r["條件匹配"] is True and r["主格類型"] and r["兼格類型"]}
    pending = any(r["條件匹配"] is not True or r["格局候選"] is None for r in changes)
    pending_pair = any(r["條件匹配"] is not True or not r["主格類型"] or not r["兼格類型"] for r in coexisting)
    conflicts = ordinary_structure_conflicts(supported)
    # 只有文獻明定的不同取用方向才可並存, 不能藉組別掩蓋正偏衝突
    targets = next(iter(pairs)) if len(pairs) == 1 else joint
    if targets:

        def distinct_roles(a, b):
            if a in _groups and b in _groups and _groups[a] == _groups[b]:
                return a in targets and b in targets
            return any(x != y and ordinary_structure_compatible(a, x) and ordinary_structure_compatible(b, y) for x in targets for y in targets)

        conflicts["衝突候選"] = [(a, b) for a, b in conflicts["衝突候選"] if not distinct_roles(a, b)]
    primary = None
    secondary = []
    status = "未確定"
    if any(r["條件匹配"] is True for r in special):
        status = "待特殊格局判定"
        reason = "存在非普通格局的文獻候選"
    elif pending or pending_pair or decisions.get("可能適用的未支援規則", {}).get("exceptions"):
        reason = "存在尚未確定的文獻條件或例外"
    elif len(pairs) > 1:
        status = "候選衝突"
        reason = "存在多組不同的主兼格配對"
    elif conflicts["衝突候選"]:
        status = "候選衝突"
        reason = ("格局變化與其他取格方向衝突, 文獻未定優先次序" if any(c in decisions.get("變化取格候選", ()) for pair in conflicts["衝突候選"] for c in pair) else "存在多個不兼容的支持候選")
    elif pairs or joint:
        additional = [c for c in supported + unresolved if not any(ordinary_structure_compatible(c, t) is True for t in targets)]
        if additional or any(ordinary_structure_candidate_type(c) is None for c in joint):
            reason = "另有尚待釐清的取格方向"
        elif pairs:
            primary, other = targets
            secondary = [other]
            status = "已判定"
            reason = "文獻明確指定主格及兼格"
        else:
            status = "雜氣兼用"
            reason = "文獻指定兼用, 未指定主從"
    elif supported:
        target = next((c for c in supported if c in _groups), supported[0])
        if any(ordinary_structure_compatible(c, target) is not True for c in unresolved):
            reason = "存在其他尚未確定的文獻候選"
        else:
            primary = target
            status = "已判定" if target in _groups else "組別已判定"
            reason = ("格局變化與其他取格依據相容" if decisions.get("變化取格候選") else "存在唯一兼容的文獻支持方向")
    else:
        reason = "尚無明確支持的普通格局候選"
    return {
        "主格": primary,
        "兼格": secondary,
        "判定狀態": status,
        "判定依據": reason,
        "候選關係": conflicts,
        "文獻支持候選": supported,
        "文獻未確定候選": unresolved,
        "特殊格局待判定": _copy_evidence(special),
        "雜氣兼用候選": joint,
        "可能適用的未支援規則": decisions.get("可能適用的未支援規則", {}).copy()
    }


# 普通格局分析統一入口
def analyse_ordinary_structure(four_pillars, command_results = None, structure_system = None):
    analysis = collect_ordinary_structure_candidates(four_pillars, command_results, structure_system)
    return _ordinary_decisions(analysis)


def _ordinary_decisions(analysis):
    analysis = evaluate_ordinary_structure_selection(analysis)
    analysis["普通格局判定依據"] = collect_ordinary_structure_decisions(analysis)
    analysis["普通格局判定"] = resolve_ordinary_structure(analysis)
    return analysis

########## /////----------從格候選整合----------///// ##########
# 各格只列專屬文獻, 共用真從及假從規則保留於從格文獻規則
_following_candidates = (
    ("從財", "財星", (("follow_wealth", "基本條件"), ("follow_wealth_true", "真從條件"), ("follow_wealth_false", "假從條件"), ("follow_wealth_exceptions", "例外條件"))),
    ("從官殺", "官殺", (("follow_officer", "基本條件"), ("follow_officer_true", "真從條件"), ("follow_officer_false", "假從條件"), ("follow_officer_exceptions", "例外條件"))),
    ("從兒", "食傷", (("follow_output", "基本條件"), ("follow_output_exceptions", "例外條件"))),
    ("從勢", None, (("follow_tendency", "基本條件"), ("follow_tendency_support", "輔助條件")))
)


# 逐節保留完整匹配依據, 不合併條件或排除候選
def collect_following_structure_candidates(four_pillars, structure_system = None, birth_datetime = None, command_system = None):
    features = structure_rules.collect_following_structure_features(four_pillars, birth_datetime, command_system)
    matches = structure_rules.match_following_structure_rules(four_pillars, structure_system, _features = features)
    sections = matches["規則分類"]
    candidates = {}
    for name, group, sources in _following_candidates:
        candidates[name] = {
            "格局候選": name,
            "候選類型": "從弱格局",
            "十神組別": group,
            "來源依據": [{"來源": section, "用途": purpose, "依據": _copy_evidence(sections[section])} for section, purpose in sources]
        }
    return {"從格基礎特徵": features, "從格文獻規則": matches, "從格候選": candidates}

########## /////----------從格條件依據----------///// ##########
# 依據類型與條件成立結果相互獨立; 依據類型: -1 無法識別, 0 客觀匹配, 1 工程判定, 2 尚未支援
def following_condition_evidence_type(condition):
    if not isinstance(condition, dict):
        return -1
    if "工程判定依據" in condition:
        return 2 if condition["工程判定依據"].get("功能未支援") else 1
    if condition.get("條件") in ("present", "absent", "visible", "rooted", "rootless", "excluded", "month_branch", "complete_combination", "hour_pillar"):
        return 0
    if condition.get("主體") == "日主" and (condition.get("條件") in constant.five_elements or
            condition.get("條件") in structure_rules.transformation_structures.values()):
        return 0
    return -1

# 保留原始匹配結果, 逐項裁決文獻條件
def following_record_evidence(record):
    conditions = record["客觀依據"]
    evidence_types = []
    decisions = []
    for condition in conditions:
        kind = following_condition_evidence_type(condition)
        evidence_types.append(kind)
        decisions.append(_condition_decision(condition, kind))
    evidence_types = tuple(evidence_types)
    decisions = tuple(decisions)
    result = None if record["含未明條件"] else structure_rules._following_record_result(record["原始規則"], decisions)
    evidence = {
        "規則行號": record["規則行號"],
        "原始規則": record["原始規則"],
        "依據類型": evidence_types,
        "條件成立": record["條件成立"],
        "文獻條件初判": decisions,
        "文獻裁決": result,
        "含未明條件": record["含未明條件"],
        "文獻動作": (record["文獻動作"].copy() if record["文獻動作"] is not None else None)
    }
    if "聯合主勢依據" in record:
        evidence["聯合主勢依據"] = _copy_evidence(record["聯合主勢依據"])
    limit = next((c["覆蓋限制"] for c in conditions if c.get("覆蓋限制")), None)
    if limit and not record["文獻動作"]:
        evidence["覆蓋限制"] = limit
    elif 2 in evidence_types:
        evidence["覆蓋限制"] = "功能未支援"
    elif record["含未明條件"]:
        evidence["覆蓋限制"] = "文獻條件未明"
    elif -1 in evidence_types:
        evidence["覆蓋限制"] = "條件無法識別"
    elif record["文獻動作"] and record["文獻動作"]["動作"] == "allow" and record["文獻動作"]["目標"] is None:
        evidence["覆蓋限制"] = "豁免範圍未明"
    elif any(c.get("條件") == "pure" and c.get("主體") in constant.ten_god_groups for c in conditions):
        evidence["覆蓋限制"] = "組外競爭範圍未明"
    elif result is None and record["原始規則"][1:] == ("control", "日主"):
        evidence["覆蓋限制"] = "日主力量未定義"
    return evidence

# 複合條件的獨立反證及正向支持
def following_composite_decision(condition):
    name = condition["條件"]
    evidence = condition["工程判定依據"]
    facts = evidence["實際值"]
    action = condition["工程作用依據"]
    result = condition["條件成立"]
    if name == "pure":
        if facts["competing_presence"] is True or facts["effective_interference"] is True:
            return False
        if result is True and not action["干擾來源"]:
            return True
    elif name == "uncontrolled":
        if facts["effective_control"] is True:
            return False
        if result is True and not action["剋制來源"]:
            return True
    elif name in structure_rules._day_support_conditions:
        # 有效生扶及通根反證
        if any(action[group]["有效作用"] is True for group in ("印星", "比劫")):
            return False
        if name != "no_effective_support" and facts["rooted"] is True:
            return False
        # 真正無來源與基礎生扶受制分列; 受制可支持無有效生扶, 不能據此認定孤立
        if result is True and all(row["來源存在"] is False or
                (name != "isolated" and row["生扶受制"] is True) for row in action.values()):
            return True
    return None

# 區分工程判定與文獻條件初判
def following_condition_decision(condition):
    return _condition_decision(condition, following_condition_evidence_type(condition))


def _condition_decision(condition, evidence_type):
    if evidence_type not in (0, 1):
        return None
    result = condition["條件成立"]
    if evidence_type == 0:
        if condition["條件"] == "absent" and "覆蓋限制" in condition:
            return None
        return result
    name = condition["條件"]
    evidence = condition["工程判定依據"]
    if name in ("strong", "complete_combination", "intervening"):
        return result
    if "期望有效作用" in evidence:
        # 來源確定不存在或已確認有效時可核對正反兩種期望, 未達門檻不能證明無剋
        facts = evidence["實際值"]
        if facts["來源存在"] is False or facts["有效作用"] is True:
            return result
        return None
    if name == "monthly_command":
        # 本氣與司令均已核對時, 直接沿用分項查表的三態結果
        return result
    if name in structure_rules._composite_conditions: # 複合條件獨立裁決
        return following_composite_decision(condition)
    if name in ("support", "control", "weaken"): # 作用來源及目標的獨立反證
        action = condition["工程作用依據"]
        if action["來源存在"] is False or action["目標存在"] is False:
            return False
    if name == "dominant": # 保留主勢判定已有的獨立反證
        if result is False and evidence.get("反證"):
            return False
    if name == "combined": # 合會不存在或候選化神不符
        facts = evidence["實際值"]
        if facts["combination_present"] is False or facts["target_element_match"] is False or facts.get("day_master_involved") is False:
            return False
    # 工程成立結果作為文獻初步支持
    return True if result is True else None

########## /////----------從格文獻章節裁決----------///// ##########
# 保留各項成立, 反證及未明依據, 不自行推定必要條件
def following_section_evidence(section):
    state = section["文獻狀態"]
    records = []
    lines = {True: [], False: [], None: []}
    for row in section["規則記錄"]:
        record = following_record_evidence(row)
        records.append(record)
        lines[record["文獻裁決"]].append(record["規則行號"])
    result = None
    if state == "排除":
        result = False
    elif state == "有記錄" and records:
        if len(lines[True]) == len(records):
            result = True
        elif len(lines[False]) == len(records):
            result = False
    return {
        "規則存在": section["規則存在"],
        "文獻狀態": state,
        "標記行號": section["標記行號"],
        "原始標記": section["原始標記"],
        "成立依據": tuple(lines[True]),
        "反證依據": tuple(lines[False]),
        "未明依據": tuple(lines[None]),
        "章節裁決": result,
        "規則裁決": records
    }

# 統一裁決當前文獻體系的各個章節
def collect_following_section_decisions(matches):
    sections = matches["規則分類"]
    return {"規則版本": matches["規則版本"], "規則分類": {name: following_section_evidence(section) for name, section in sections.items()}}


########## /////----------從格專屬條件裁決----------///// ##########
# 按格局及文獻用途分配章節裁決, 不混合共用條件
def evaluate_following_structure_selection(section_decisions, _shared = False):
    sections = section_decisions["規則分類"]
    candidates = {}
    for name, group, sources in _following_candidates:
        evidence = {purpose: {"來源": section, "依據": sections[section] if _shared else _copy_evidence(sections[section])} for section, purpose in sources}
        basic = evidence["基本條件"]["依據"]
        status = {True: "基本格局成立", False: "基本格局未成立", None: "基本條件未明"}[basic["章節裁決"]]
        if basic.get("文獻狀態") in ("缺失", "未明"):
            status = "文獻" + basic["文獻狀態"]
        elif any(row.get("覆蓋限制") == "功能未支援" for row in basic.get("規則裁決", ())):
            status = "功能未支援"
        candidates[name] = {
            "格局候選": name,
            "候選類型": "從弱格局",
            "十神組別": group,
            "基本裁決": basic["章節裁決"],
            "基本判定狀態": status,
            "真從裁決": (evidence["真從條件"]["依據"]["章節裁決"] if "真從條件" in evidence else None),
            "假從裁決": (evidence["假從條件"]["依據"]["章節裁決"] if "假從條件" in evidence else None),
            "文獻依據": evidence
        }
    return candidates

########## /////----------共用真從及假從裁決----------///// ##########
# 共用條件獨立保留, 不直接覆蓋各格專屬裁決
def evaluate_following_common_selection(section_decisions, _shared = False):
    sections = section_decisions["規則分類"]
    true_evidence = sections["true_following"] if _shared else _copy_evidence(sections["true_following"])
    false_evidence = sections["false_following"] if _shared else _copy_evidence(sections["false_following"])
    return {
        "真從裁決": true_evidence["章節裁決"],
        "假從裁決": false_evidence["章節裁決"],
        "文獻依據": {
            "真從條件": {"來源": "true_following", "依據": true_evidence},
            "假從條件": {"來源": "false_following", "依據": false_evidence}
        }
    }

# 比較專屬及共用裁決, 不自行設定文獻優先順序
def following_selection_relation(specific, common):
    if specific is None and common is None:
        return "尚未確定"
    if specific is None:
        return "僅共用支持" if common is True else "僅共用反對"
    if common is None:
        return "僅專屬支持" if specific is True else "僅專屬反對"
    if specific is common:
        return "共同支持" if specific is True else "共同反對"
    return "存在衝突"

########## /////----------從格基本條件綜合裁決----------///// ##########
# 覆蓋只報告文獻及功能缺口; 共用章節只查一次, 原因均為不可變元組
def coverage(sources):
    limits = {}
    for purpose, source in sources.items():
        section = source["依據"]
        state = section.get("文獻狀態")
        if state in ("缺失", "未明"):
            limits[source["來源"]] = ("文獻" + state,)
        else:
            reasons = tuple(dict.fromkeys(r["覆蓋限制"] for r in section.get("規則裁決", ()) if "覆蓋限制" in r))
            if purpose == "例外條件" and section.get("未明依據"):
                reasons += ("例外條件未明",)
            if reasons:
                limits[source["來源"]] = reasons
    return limits

# 整合專屬及共用裁決, 保留各自的文獻依據及關係
def collect_following_structure_decisions(matches, _shared = False):
    section_decisions = collect_following_section_decisions(matches)
    candidates = evaluate_following_structure_selection(section_decisions, _shared = _shared)
    common = evaluate_following_common_selection(section_decisions, _shared = _shared)
    shared_limits = coverage(common["文獻依據"])
    for candidate in candidates.values():
        candidate["真從依據關係"] = following_selection_relation(candidate["真從裁決"], common["真從裁決"])
        candidate["假從依據關係"] = following_selection_relation(candidate["假從裁決"], common["假從裁決"])
        candidate["文獻覆蓋限制"] = {**coverage(candidate["文獻依據"]), **shared_limits}
    return {"規則版本": section_decisions["規則版本"], "文獻章節裁決": section_decisions["規則分類"], "共用從格裁決": common, "從格候選裁決": candidates}

########## /////----------從格例外條件裁決----------///// ##########
# 例外類型依據原始文獻條件及動作識別
def following_exception_type(record):
    action = record["文獻動作"]
    if action is not None:
        return {"allow": "允許", "transform": "轉格"}.get(action["動作"])
    values = record["原始規則"]
    if len(values) == 2 and values[1] == "excluded":
        return "排除"
    return "一般例外"

# 保留例外條件的原始裁決, 不直接執行格局動作
def following_exception_evidence(record, _shared = False):
    evidence = {
        "規則行號": record["規則行號"],
        "原始規則": record["原始規則"],
        "例外類型": following_exception_type(record),
        "例外成立": record["文獻裁決"],
        "含未明條件": record["含未明條件"],
        "文獻動作": record["文獻動作"] if _shared else _copy_evidence(record["文獻動作"]),
        "文獻依據": record if _shared else _copy_evidence(record)
    }
    if evidence["例外類型"] == "允許":
        # 現有 allow 只指明何時允許, 未指明解除哪條限制; 保留觸發結果, 不撤銷反證
        evidence["豁免範圍"] = record["文獻動作"]["目標"]
        evidence["豁免裁決"] = False if record["文獻裁決"] is False else None
    return evidence

# 逐行整合例外條件, 不要求整個章節全部成立
def following_exception_section(section, _shared = False):
    records = {True: [], False: [], None: []}
    for record in section["規則裁決"]:
        records[record["文獻裁決"]].append(following_exception_evidence(record, _shared = _shared))
    return {
        "規則存在": section["規則存在"],
        "文獻狀態": section["文獻狀態"],
        "標記行號": section["標記行號"],
        "原始標記": section["原始標記"],
        "章節裁決": section["章節裁決"],
        "成立例外": records[True],
        "不成立例外": records[False],
        "未明例外": records[None]
    }

# 按各格局的專屬文獻來源提取例外條件
def collect_following_exception_decisions(section_decisions, _shared = False):
    sections = section_decisions["規則分類"]
    candidates = {}
    for name, _, sources in _following_candidates:
        candidates[name] = {section: following_exception_section(sections[section], _shared = _shared) for section, purpose in sources if purpose == "例外條件"}
    return {"規則版本": section_decisions["規則版本"], "從格例外裁決": candidates}

########## /////----------從格例外動作裁決----------///// ##########
# 提取已成立及未明的例外動作, 不提前處理動作衝突
def evaluate_following_exception_actions(sections, _shared = False):
    actions = {"排除": [], "允許": [], "轉格": [], "一般例外": [], "未明例外": []}
    for name, section in sections.items():
        for key in ("成立例外", "未明例外"):
            for record in section[key]:
                category = record["例外類型"] if key == "成立例外" else "未明例外"
                action = actions.get(category, actions["未明例外"])
                action.append({"來源": name, "依據": record if _shared else _copy_evidence(record)})
    return actions

# 裁決當前文獻已記錄的例外動作, 文獻完整性由原始章節狀態獨立保留
# False 僅代表沒有已知成立或待判定的指定例外, 不代表文獻已完整記載
def following_exception_state(sections, actions, category):
    if actions[category]:
        return True
    for record in actions["未明例外"]:
        if record["依據"]["例外類型"] in (category, None):
            return None
    for section in sections.values():
        if section["文獻狀態"] == "未明":
            return None
    return False

########## /////----------從格例外綜合裁決----------///// ##########
# 整合各格局例外依據及動作裁決, 保留候選及動作衝突
def collect_following_exception_actions(section_decisions, _shared = False):
    decisions = collect_following_exception_decisions(section_decisions, _shared = _shared)
    candidates = {}
    for name, sections in decisions["從格例外裁決"].items():
        actions = evaluate_following_exception_actions(sections, _shared = _shared)
        candidates[name] = {
            "排除裁決": following_exception_state(sections, actions, "排除"),
            "允許裁決": following_exception_state(sections, actions, "允許"),
            "轉格裁決": following_exception_state(sections, actions, "轉格"),
            "一般例外裁決": following_exception_state(sections, actions, "一般例外"),
            "例外動作": actions,
            "例外依據": sections
        }
    return {"規則版本": decisions["規則版本"], "從格例外裁決": candidates}

########## /////----------從格綜合裁決----------///// ##########
# 整合基本從格及例外裁決, 不重複計算文獻章節
def collect_following_final_decisions(matches, _shared = False):
    decisions = collect_following_structure_decisions(matches, _shared = _shared)
    section_decisions = {"規則版本": decisions["規則版本"], "規則分類": decisions["文獻章節裁決"]}
    exceptions = collect_following_exception_actions(section_decisions, _shared = _shared)
    for name, candidate in decisions["從格候選裁決"].items():
        candidate["例外裁決"] = exceptions["從格例外裁決"][name]
    return decisions

# 基本條件及例外動作的綜合裁決, 允許條件不直接推翻基本反證
def following_candidate_decision(candidate):
    basic = candidate["基本裁決"]
    exceptions = candidate["例外裁決"]
    excluded = exceptions["排除裁決"]
    allowed = exceptions["允許裁決"]
    transformed = exceptions["轉格裁決"]
    general = exceptions["一般例外裁決"]
    if basic is False: # 基本條件明確不成立
        return False
    # 明確排除及例外動作衝突
    if excluded is True:
        if allowed is not False or transformed is not False:
            return None
        return False
    if basic is None: # 基本條件尚未取得充分支持
        return None
    # 存在尚未解決的阻斷例外
    if any(state is not False for state in (excluded, transformed, general)):
        return None
    return True

########## /////----------真假從綜合裁決----------///// ##########
# 共用條件不能單獨確認專屬格局, 衝突時保留未明
def following_subtype_decision(specific, common):
    return specific if common is None or specific is common else None


# 基本格局成立後才確認真假從類型, 保留單邊支持及文獻衝突
def following_subtype_selection(candidate, common, decision):
    true_specific = candidate["真從裁決"]
    false_specific = candidate["假從裁決"]
    true_common = common["真從裁決"]
    false_common = common["假從裁決"]
    true_result = following_subtype_decision(true_specific, true_common)
    false_result = following_subtype_decision(false_specific, false_common)
    # 專屬與共用文獻依據之間的衝突
    evidence_conflict = any(specific is not None and shared is not None and specific is not shared for specific, shared in ((true_specific, true_common), (false_specific, false_common)))
    # 真從與假從同時成立
    conflict = true_result is True and false_result is True
    subtype = None
    status = "尚未確定"
    if decision is False:
        status = "基本格局未成立" if candidate.get("基本裁決") is False else "候選已排除"
    elif decision is None:
        status = "例外未決" if candidate.get("基本裁決") is True else candidate.get("基本判定狀態", "基本條件未明")
    elif conflict or evidence_conflict:
        status = "存在衝突"
    elif true_result is True and false_result is False:
        subtype = "真從"
        status = "已確認"
    elif false_result is True and true_result is False:
        subtype = "假從"
        status = "已確認"
    elif true_result is True:
        status = "僅真從支持"
    elif false_result is True:
        status = "僅假從支持"
    elif true_result is False and false_result is False:
        status = "均不支持"
    return {
        "真從綜合裁決": true_result,
        "假從綜合裁決": false_result,
        "真假從衝突": conflict,
        "真假從文獻衝突": evidence_conflict,
        "從格類型": subtype,
        "從格類型判定狀態": status
    }

# 統一基本候選及真假從類型裁決
def evaluate_following_final_selection(decisions):
    common = decisions["共用從格裁決"]
    return _finialise_following_candidates(deepcopy(decisions["從格候選裁決"]), common)


# 入口新建的候選不另行返回, 直接補全裁決; 公開分段介面仍隔離呼叫方的資料
def _finialise_following_candidates(candidates, common):
    for candidate in candidates.values():
        decision = following_candidate_decision(candidate)
        candidate["候選裁決"] = decision
        candidate.update(following_subtype_selection(candidate, common, decision))
    return candidates

########## /////----------從格候選衝突裁決----------///// ##########
# 區分有效競爭候選及文獻尚未支援的候選, 不自行設定格局優先順序
def resolve_following_structure(candidates, _shared = False):
    transformations = []
    for name, candidate in candidates.items():
        source_decision = candidate["候選裁決"]
        exceptions = candidate["例外裁決"]
        for record in exceptions["例外動作"]["轉格"]:
            target = record["依據"]["文獻動作"]["目標"]
            target_exists = target in candidates
            target_decision = candidates[target]["候選裁決"] if target_exists else None
            transformations.append({
                "來源格局": name,
                "目標格局": target,
                "來源裁決": source_decision,
                "目標存在": target_exists,
                "目標裁決": target_decision,
                "阻斷選格": source_decision is not False and target_decision is not False,
                "文獻依據": record if _shared else _copy_evidence(record)
            })
    return _resolve_structure_candidates(candidates, transformations)


def _resolve_structure_candidates(candidates, transformations):
    groups = {True: [], False: [], None: []}
    unsupported, competing = [], []
    for name, candidate in candidates.items():
        decision = candidate["候選裁決"]
        groups[decision].append(name)
        if decision is None:
            state = candidate.get("文獻狀態")
            if state is None:
                state = candidate["文獻依據"]["基本條件"]["依據"]["文獻狀態"]
            if state in ("缺失", "未明"):
                unsupported.append(name)
            else:
                competing.append(name)
    supported = tuple(groups[True])
    selected = None
    if len(supported) == 1 and not competing and not any(record["阻斷選格"] for record in transformations):
        selected = supported[0]
    return {
        "成立候選": supported,
        "排除候選": tuple(groups[False]),
        "未明候選": tuple(groups[None]),
        "未支援候選": tuple(unsupported),
        "未明競爭候選": tuple(competing),
        "候選衝突": len(supported) > 1,
        "轉格候選": transformations,
        "最終格局": selected,
        "文獻覆蓋受限": bool(unsupported) or any(c.get("文獻覆蓋限制") for c in candidates.values())
    }

########## /////----------從格文獻證據匯出----------///// ##########
# 章節只持有行引用; 缺失, 問號及明確排除仍由章節標記表示, 不補造文獻行
def _following_literature(matches, sections, evidence, metadata = None):
    system = matches["規則版本"]
    if metadata is None:
        metadata = structure_rules.get_following_structure_metadata(system)
    records = {}
    for name, section in sections.items():
        refs = []
        rows = matches["規則分類"][name]["規則記錄"]
        for raw, record in zip(rows, section["規則裁決"], strict = True):
            key = ("literature", system, metadata["file"], name, record["規則行號"])
            conditions, joint = structure_rules._following_record_refs(raw, evidence)
            if joint:
                record["聯合主勢依據"] = joint
            # 同一行主勢可由文獻指定模式或沿用設定, 引用包含實際採用的模式與統計集合
            if "dominant" in record["原始規則"]:
                key += (joint or conditions[0],)
            record["條件依據"] = conditions
            records[key] = record
            refs.append(key)
        section["規則裁決"] = tuple(refs)
    return {"規則版本": system, "文獻資訊": metadata, "章節": sections, "記錄": records}


# 取格和轉格已裁決, 保留各用途的章節名及例外動作的原始行引用
def _following_candidate_refs(candidates, common, resolution, literature):
    for candidate in (*candidates.values(), common):
        candidate["文獻依據"] = {purpose: source["來源"] for purpose, source in candidate["文獻依據"].items()}
    # 行號在同一檔案內唯一; 例外及轉格動作同指對應原文, 無須再複製記錄
    by_line = {ref[4]: ref for ref in literature["記錄"]}
    for candidate in candidates.values():
        exceptions = candidate["例外裁決"]
        for section in exceptions.pop("例外依據").values():
            for state in ("成立例外", "不成立例外", "未明例外"):
                for item in section[state]:
                    key = by_line[item["規則行號"]]
                    record = literature["記錄"][key]
                    record["例外類型"] = item["例外類型"]
                    if "豁免裁決" in item:
                        record.update(豁免範圍 = item["豁免範圍"], 豁免裁決 = item["豁免裁決"])
        for category, actions in exceptions["例外動作"].items():
            exceptions["例外動作"][category] = [by_line[row["依據"]["規則行號"]] for row in actions]
    for change in resolution["轉格候選"]:
        change["文獻依據"] = by_line[change["文獻依據"]["依據"]["規則行號"]]


########## /////----------從格分析總入口----------///// ##########
# 只在此入口共用未公開的中間資料; 先按原有完整依據裁決, 再移交本次輸出的所有權
def analyse_following_structure(four_pillars, structure_system = None, birth_datetime = None, command_system = None):
    features = structure_rules.collect_following_structure_features(four_pillars, birth_datetime, command_system)
    system = structure_rules._resolve_following_structure_system(structure_system)
    model = structure_rules.EffectiveRelationModel(features)
    return _structure_output(features, model, *_following_analysis(system, features, model))

# 獨立入口與統一入口共用分段裁決, 有效作用只在所有查詢完成後匯出
def _structure_output(features, model, evidence, literature, candidates, resolution):
    return {
        "客觀特徵": features,
        "工程證據": {"有效作用": model.export_evidence(), "結構判定": evidence},
        "文獻裁決": literature,
        "候選格局": candidates,
        "綜合裁決": resolution
    }

def _following_analysis(system, features, model, metadata = None):
    matches = structure_rules._match_following_sections(system, structure_rules._load_following_structure(system), features, model)
    decisions = collect_following_final_decisions(matches, _shared = True)
    common = decisions["共用從格裁決"]
    candidates = _finialise_following_candidates(decisions["從格候選裁決"], common)
    resolution = resolve_following_structure(candidates, _shared = True)
    evidence = {}
    literature = _following_literature(matches, decisions["文獻章節裁決"], evidence, metadata)
    del matches # 引用已轉存, 匯出模型快照前先釋放逐行匹配容器
    _following_candidate_refs(candidates, common, resolution, literature)
    literature["共用從格裁決"] = common
    return evidence, literature, candidates, resolution


# 固定欄位保留三態原值; 診斷按需獨立返回, 不把原文或工程鍵展成特徵列
def flatten_following_structure(analysis, diagnostics = False):
    features = analysis["客觀特徵"]
    distribution = features["力量分布"]
    literature = analysis["文獻裁決"]
    result = {"日主": features["日主依據"]["日主"], "日主強弱": features["日主依據"]["日主強弱"]}
    for field in ("總力量", "生扶比例", "非生扶比例", "HHI", "標準化Entropy"):
        result[field] = distribution[field]
    result["規則版本"] = literature["規則版本"]
    for section in structure_rules.following_structure_sections:
        for field in ("文獻狀態", "章節裁決"):
            result[section + "_" + field] = literature["章節"][section][field]
    for name, _, _ in _following_candidates:
        for field in ("基本裁決", "真從綜合裁決", "假從綜合裁決", "候選裁決", "從格類型", "從格類型判定狀態"):
            result[name + "_" + field] = analysis["候選格局"][name][field]
    for field in ("最終格局", "候選衝突", "文獻覆蓋受限"):
        result[field] = analysis["綜合裁決"][field]
    if diagnostics:
        return result, _copy_evidence(analysis["工程證據"])
    return result

########## /////----------從強, 從旺及專旺候選----------///// ##########
# 各格分列基本, 附加及例外章節; 文獻沒有指定豁免範圍, 不改寫基本裁決
def collect_dominant_structure_decisions(matches):
    sections = collect_following_section_decisions(matches)["規則分類"]
    candidates = {}
    for section, (name, subject) in structure_rules.dominant_structures.items():
        sources = {"基本條件": section, "附加條件": section + "_conditions", "例外條件": section + "_exceptions"}
        basic, conditions, exceptions = (sections[key] for key in sources.values())
        for record in exceptions["規則裁決"]:
            action = following_exception_evidence(record, _shared = True)
            record.update(例外類型 = action["例外類型"], 例外成立 = action["例外成立"], 豁免範圍 = action.get("豁免範圍"), 豁免裁決 = action.get("豁免裁決"))
        evidence = {purpose: {"來源": key, "依據": sections[key]} for purpose, key in sources.items() if purpose == "基本條件" or sections[key]["規則存在"]}
        decision = basic["章節裁決"]
        # 各節仍按共用三態規則整合; 日主五行與該格明列的五行不符時, 不列作未明競爭
        if any(row["原始規則"] == ("日主", subject) and row["文獻裁決"] is False for row in basic["規則裁決"]):
            decision = False
        candidates[name] = {
            "格局候選": name, "候選類型": "專旺格局" if subject in constant.five_elements else "從強從旺",
            "主勢對象": subject, "文獻依據": sources, "文獻覆蓋限制": coverage(evidence),
            "文獻狀態": basic["文獻狀態"], "基本裁決": basic["章節裁決"],
            "附加條件裁決": conditions["章節裁決"], "例外條件裁決": exceptions["章節裁決"],
            "豁免裁決": None, "候選裁決": decision
        }
    return {"規則版本": matches["規則版本"], "文獻章節裁決": sections, "候選格局": candidates}


def resolve_dominant_structure(candidates):
    return _resolve_structure_candidates(candidates, [])


########## /////----------從強, 從旺及專旺分析總入口----------///// ##########
def analyse_dominant_structure(four_pillars, structure_system = None, birth_datetime = None, command_system = None):
    system = structure_rules._resolve_dominant_structure_system(structure_system)
    features = structure_rules.collect_dominant_structure_features(four_pillars, birth_datetime, command_system)
    model = structure_rules.EffectiveRelationModel(features)
    return _structure_output(features, model, *_dominant_analysis(system, features, model))

def _dominant_analysis(system, features, model, concentration = None, metadata = None):
    matches, dominance = structure_rules._match_dominant_sections(system, features, model, concentration)
    decisions = collect_dominant_structure_decisions(matches)
    candidates = decisions["候選格局"]
    evidence = {}
    # 即使原文未列主勢, 仍可查閱該候選的工程統計, 不補入文獻條件
    for candidate in candidates.values():
        item = dominance[candidate["主勢對象"]]
        candidate["主勢依據"] = structure_rules._following_evidence(item, evidence)
    if metadata is None:
        metadata = structure_rules.get_dominant_structure_metadata(system)
    literature = _following_literature(matches, decisions["文獻章節裁決"], evidence, metadata)
    return evidence, literature, candidates, resolve_dominant_structure(candidates)

########## /////----------化氣格候選及文獻裁決----------///// ##########
# 基本章節僅確認日主及指定五合, 附加條件逐行保留, 不推定必要或充分條件
def collect_transformation_structure_decisions(matches):
    sections = collect_following_section_decisions(matches)["規則分類"]
    candidates = {}
    for section, pair in structure_rules.transformation_structures.items():
        element = rules.stem_five_element(*pair)
        name = pair + "化" + element
        sources = {"基本條件": section, "附加條件": section + "_conditions"}
        basic, conditions = (sections[key] for key in sources.values())
        if conditions["文獻狀態"] == "有記錄":
            conditions["章節裁決"] = None
        evidence = {purpose: {"來源": key, "依據": sections[key]} for purpose, key in sources.items()}
        limits = coverage(evidence)
        decision = None
        if basic["文獻狀態"] == "排除" or basic["反證依據"]:
            decision = False
        if basic["文獻狀態"] == "有記錄":
            limits[section] = ("基本規則不足以確認入格, 附加條件組合未明",)
        candidates[name] = {
            "格局候選": name, "候選類型": "化氣格", "指定五合": pair, "化神": element,
            "文獻依據": sources, "文獻覆蓋限制": limits, "文獻狀態": basic["文獻狀態"],
            "基本裁決": basic["章節裁決"], "附加條件裁決": conditions["章節裁決"],
            "真化裁決": None, "假化裁決": None, "候選裁決": decision
        }
    return {"規則版本": matches["規則版本"], "文獻章節裁決": sections, "候選格局": candidates}


def resolve_transformation_structure(candidates):
    return _resolve_structure_candidates(candidates, [])


########## /////----------化氣格分析總入口----------///// ##########
def analyse_transformation_structure(four_pillars, structure_system = None, birth_datetime = None, command_system = None):
    system = structure_rules._resolve_transformation_structure_system(structure_system)
    features = structure_rules.collect_transformation_structure_features(four_pillars, birth_datetime, command_system)
    model = structure_rules.EffectiveRelationModel(features)
    return _structure_output(features, model, *_transformation_analysis(system, features, model))


def _transformation_analysis(system, features, model, concentration = None, metadata = None):
    matches, combinations, dominance = structure_rules._match_transformation_sections(system, features, model, concentration)
    decisions = collect_transformation_structure_decisions(matches)
    candidates = decisions["候選格局"]
    evidence = {}
    parameters = structure_rules._load_transformation_decisions()
    for section in ("true_transformation", "false_transformation"):
        evidence["structure", section] = {"工程判定依據": structure_rules._undefined_transformation(section, parameters)}
    for candidate in candidates.values():
        item = combinations[candidate["指定五合"]]
        facts = item["工程判定依據"]["實際值"]
        candidate.update(
            客觀五合 = facts["combination_present"], 日干參與 = facts["day_master_involved"],
            有效合化 = facts["effective_transformation"], 五合依據 = structure_rules._following_evidence(item, evidence),
            主勢依據 = structure_rules._following_evidence(dominance[candidate["化神"]], evidence),
            真化依據 = ("structure", "true_transformation"), 假化依據 = ("structure", "false_transformation")
        )
    if metadata is None:
        metadata = structure_rules.get_transformation_structure_metadata(system)
    literature = _following_literature(matches, decisions["文獻章節裁決"], evidence, metadata)
    return evidence, literature, candidates, resolve_transformation_structure(candidates)


########## /////----------普通格局與特殊格局統一裁決----------///// ##########
# 月令特殊格局與外取用分列, 適用取用規則不等於確認成格
def _ordinary_analysis(natal, system, features, shared):
    source = structure_rules._structure_source(structure_rules.structure_selection_path, system, structure_rules._load_structure_selection)
    monthly = structure_rules._structure_source(structure_rules.monthly_special_path, system, structure_rules._load_monthly_special)
    coverage = {"取用": source["文獻狀態"], "月令特殊格局": monthly["文獻狀態"]}
    literature = dict(source, 規則版本 = system, 月令文獻資訊 = monthly["文獻資訊"], 月令文獻狀態 = monthly["文獻狀態"])
    candidates = {}
    resolution = {"主格": None, "判定狀態": "文獻覆蓋不足", "判定依據": coverage.copy()}
    if monthly["文獻狀態"] != "有記錄":
        return literature, candidates, resolution, coverage
    command = features["月令依據"]["人元司令"]
    basis = structure_rules.collect_structure_features(natal, command, system, _shared = shared)
    special = basis["月令特殊格局"]
    literature["月令特殊格局"] = special
    _, records = structure_rules._load_monthly_special(system)
    literature["月令原始規則"] = records[natal["day"][0]].copy()
    # 其餘月令及全局關係已在共用特徵中, 月令透藏只另列普通取格所需的分項
    features["普通格局"] = {
        "本氣格局候選": basis["月令本氣"]["本氣格局候選"],
        "月令透干": {k: v for k, v in basis["月令透干"].items() if k not in features["月令依據"]},
        "雜氣月令": basis["雜氣月令"], "全局格局候選": basis["全局格局候選"],
        "人元司令格局候選": basis["人元司令格局候選"]
    }
    selection = None
    if source["文獻狀態"] == "有記錄":
        selection = structure_rules.collect_structure_selection(natal, system, _features = basis)
        analysis = _ordinary_candidates({"格局基礎特徵": basis, "格局取用規則": selection}, command)
        analysis = _ordinary_decisions(analysis)
        resolution = analysis["普通格局判定"]
        evidence = analysis["普通格局判定依據"]
        literature.update(原始規則 = structure_rules.get_structure_selection_rules(system), 格局取用規則 = selection, 普通格局取用候選 = analysis["普通格局取用候選"], 普通格局判定依據 = evidence)
        coverage.update(規則缺失候選 = tuple(evidence["規則缺失候選"]), 尚未支援 = tuple(evidence["可能適用的未支援規則"]), 月令未明 = tuple(name for name, state in special.items() if state is None))
        for name, item in analysis["普通格局候選"].items():
            # 來源支持只用於選格, 未被選為主格不等於有反證
            state = True if name == resolution["主格"] or name in resolution["兼格"] else None
            candidates[name] = dict(item, 候選裁決 = state, 候選存在 = True)
    for name in ("建祿", "月劫", "陽刃"):
        use = "陽刃取用" if name == "陽刃" else "祿劫取用"
        present = special[name]
        if selection is not None and use == "祿劫取用":
            present = selection[use]["適用依據"][name]["格局候選"]
        candidates[name] = {
            "格局候選": name, "候選類型": "月令特殊格局", "月令候選": special[name], "候選存在": present,
            "取用依據": use if selection is not None else None,
            "候選裁決": False if selection is not None and present is False else None
        }
    return literature, candidates, resolution, coverage


# 普通格局沿用既有主兼, 兼用及相容性判定, 不把十神組別與其具體十神視為兩票
def _ordinary_relations(candidates, resolution):
    relations = {}
    # 其他方向尚未釐清時, 已匹配的主兼規則仍可確認兩者的關係
    for name, item in candidates.items():
        for source in item.get("來源依據", ()):
            if source["來源"] == "主格候選" and source["依據"]["條件匹配"] is True:
                pair = source["依據"]
                if name == pair["主格候選"] and pair["兼格候選"] in candidates:
                    relations[name, pair["兼格候選"]] = "主兼"
    joint = resolution.get("雜氣兼用候選", ())
    # 只從月令本氣或司令取得的客觀候選, 沒有文獻取用方向, 不擴大互斥範圍
    relevant = set(resolution.get("文獻支持候選", ())) | set(resolution.get("文獻未確定候選", ()))
    for first, second in combinations(sorted(relevant.intersection(candidates)), 2):
        if (first, second) in relations or (second, first) in relations:
            continue
        if first in joint and second in joint:
            relations[first, second] = "兼用"
            continue
        compatible = ordinary_structure_compatible(first, second)
        if compatible is not None:
            relations[first, second] = "相容" if compatible else "互斥"
    return relations


# 只按已知關係判斷競爭, 未明關係另列, 不由類別次序推算優先級
def _resolve_unified_candidates(states, relations, unsupported = (), blocked = ()):
    groups = {True: [], False: [], None: []}
    subordinate = {child for (_, child), kind in relations.items() if kind in ("主兼", "子類型", "外取用")}
    for name in sorted(states):
        if name not in subordinate:
            groups[states[name]].append(name)
    supported, pending = groups[True], groups[None]
    active = sorted(set(supported + pending).difference(unsupported))
    unknown, conflicts, competing = [], [], set()
    for first, second in combinations(active, 2):
        relation = relations.get((first, second), relations.get((second, first)))
        if relation == "互斥":
            competing.update((first, second))
            if states[first] is states[second] is True:
                conflicts.append((first, second))
        elif relation is None:
            unknown.append((first, second))
    selected = result = None
    if conflicts:
        reason = "多個互斥候選成立"
    elif len(supported) > 1:
        reason = "多個候選成立, 尚無唯一主格依據"
    elif supported:
        name = supported[0]
        if name in competing:
            reason = "成立候選仍有未明互斥候選"
        elif name in blocked:
            reason = "所屬類別尚有未決競爭或轉格"
        else:
            selected, result = name, True
            reason = "已評估範圍內唯一成立, 無已知互斥候選待決"
    elif pending or not states:
        reason = "尚無成立候選, 文獻或條件未明"
    else:
        result = False
        reason = "已評估範圍內所有候選均已排除"
    return {
        "最終格局": selected, "判定結果": result, "成立候選": tuple(supported), "排除候選": tuple(groups[False]),
        "未明候選": tuple(pending), "未支援候選": tuple(sorted(unsupported)), "競爭候選": tuple(sorted(competing)),
        "候選衝突": tuple(conflicts), "候選關係": relations, "候選關係未明": tuple(unknown), "裁決依據": reason
    }


def resolve_structure(candidates, decisions, coverage):
    ordinary = candidates["普通格局"]
    relations = _ordinary_relations(ordinary, decisions["普通格局"])
    states, unsupported, blocked = {}, set(), set()
    for category, items in candidates.items():
        local = decisions[category]
        unsupported.update(local.get("未支援候選", ()))
        if local.get("最終格局") is None:
            blocked.update(local.get("成立候選", ()))
        for name, item in items.items():
            states[name] = item["候選裁決"]
            if category == "普通格局":
                if item.get("取用依據") and item["候選存在"] is True:
                    relations[name, item["取用依據"]] = "外取用" if name in ("建祿", "月劫") else "陽刃取用"
                if local["判定狀態"] == "文獻覆蓋不足":
                    unsupported.add(name)
            elif item.get("從格類型"):
                relations[name, item["從格類型"]] = "子類型"
    result = _resolve_unified_candidates(states, relations, unsupported, blocked)
    # 保留類別內原有競爭, 不據此宣告跨類別互斥
    local_competition = set()
    for local in decisions.values():
        if local.get("成立候選") and (local.get("未明競爭候選") or local.get("候選衝突")):
            local_competition.update(local["成立候選"])
            local_competition.update(local["未明競爭候選"])
    result["競爭候選"] = tuple(sorted(local_competition.union(result["競爭候選"])))
    result.update(分類裁決 = decisions, 文獻覆蓋 = coverage, 文獻覆蓋受限 = any(item["覆蓋受限"] for item in coverage.values()))
    return result


# 每一類的結構引用只在本類工程索引內查找, 有效作用引用則共用同一快照
def analyse_structure(four_pillars, structure_system = None, birth_datetime = None, command_system = None):
    return _structure_output(*_unified_analysis(four_pillars, structure_system, birth_datetime, command_system))


def _unified_analysis(four_pillars, structure_system, birth_datetime, command_system):
    system = structure_rules._resolve_unified_structure_system(structure_system)
    natal = {p: four_pillars[p] for p in constant.natal_pillars}
    features, shared = structure_rules.collect_unified_structure_features(natal, birth_datetime, command_system)
    evidence, literature, candidates, decisions, coverage = {}, {}, {}, {}, {}
    name = "普通格局"
    literature[name], candidates[name], decisions[name], limits = _ordinary_analysis(natal, system, features, shared)
    limited = (limits["取用"] != "有記錄") or (limits["月令特殊格局"] != "有記錄") or (bool(limits.get("規則缺失候選"))) or (limits.get("尚未支援")) or (limits.get("月令未明"))
    coverage[name] = dict(limits, 覆蓋受限 = limited)
    evidence[name] = {}
    model = structure_rules.EffectiveRelationModel(features)
    concentration = {}
    categories = (
        ("從弱格局", structure_rules.following_structure_path, structure_rules._load_following_structure, _following_analysis, ()),
        ("從強及專旺", structure_rules.dominant_structure_path, structure_rules._load_dominant_structure, _dominant_analysis, (concentration,)),
        ("化氣格", structure_rules.transformation_structure_path, structure_rules._load_transformation_structure, _transformation_analysis, (concentration,))
    )
    for name, path, load, analyse, args in categories:
        source = structure_rules._structure_source(path, system, load)
        if source["文獻狀態"] != "有記錄":
            literature[name] = dict(source, 規則版本 = system)
            candidates[name], evidence[name] = {}, {}
            decisions[name] = {"最終格局": None, "文獻覆蓋受限": True}
        else:
            # 沿用覆蓋檢查取得的同一體系文獻資訊
            evidence[name], literature[name], candidates[name], decisions[name] = analyse(system, features, model, *args, metadata = source["文獻資訊"])
        coverage[name] = {"文獻狀態": source["文獻狀態"], "覆蓋受限": decisions[name]["文獻覆蓋受限"]}
    resolution = resolve_structure(candidates, decisions, coverage)
    return features, model, evidence, literature, candidates, resolution


########## /////----------格局成敗、帶忌及救應----------///// ##########
_quality_scopes = {name: (section,) for name, section in structure_rules.quality_ordinary.items()}
_quality_scopes.update({name: (sections[0][0], "following_weak") for name, _, sections in _following_candidates})
_quality_scopes.update({
    name: (section, "dominant" if subject in constant.five_elements else "following_strong")
    for section, (name, subject) in structure_rules.dominant_structures.items()
})
_quality_scopes.update({
    pair + "化" + rules.stem_five_element(*pair): (section, "transformation")
    for section, pair in structure_rules.transformation_structures.items()
})


# 同一原作用僅在救應及追溯原因時查干擾前快照, 常規匹配始終保留干擾後結果
def _quality_before(path, original, index):
    states = []
    for row in path["條件"]:
        key = row["工程依據"]
        if key == original and row["原始規則"][-1] != "False":
            states.append(index[key]["干擾前"])
        else:
            states.append(row["條件成立"])
    return rule_matcher.logical_and(states) if states else None


# 元資料只定位普通條件已查詢的作用。沒有相符證據時不以宣告補足事實
def _quality_action_ref(field, action, rows, reasons):
    source, kind, target = action
    if kind is None:
        reasons.append(field + " 未指定")
        return None
    if kind in structure_rules._quality_pending_actions:
        reasons.append(field + " 模型尚未支援 " + kind)
        return None
    if not isinstance(source, str) or not isinstance(target, str):
        reasons.append(field + " 作用主體未明")
        return None
    for row in rows:
        key = row["工程依據"]
        if key[:3] == (kind, source, target) and row["原始規則"][-1] != "False":
            return key
    reasons.append(field + " 缺少相符的作用條件")
    return None


# 原因節須能定位不利來源。受損主體可由本候選補足, 仍須有原作用及實際柱位
def _quality_target(source, target, affected, candidate, original, rescue, reasons):
    if source not in affected:
        return False
    if target not in affected:
        roles = (candidate["格局候選"], candidate.get("十神組別"), candidate.get("主勢對象"), candidate.get("化神"))
        if target not in roles:
            return False
        if not original["來源柱位"] or not original["目標柱位"]:
            reasons.append("缺少候選主體的原作用柱位")
            return None
    if rescue["目標"] == structure_rules._god_groups.get(original["來源"]):
        reasons.append("組別受制不足以定位具體十神")
        return None
    if rescue["目標"] != original["來源"]:
        return False
    if not set(rescue["目標柱位"]).intersection(original["來源柱位"]):
        reasons.append("缺少救應目標與原作用來源的共同柱位")
        return None
    return True


def _quality_rescue(section, paths, model, candidate):
    path = paths[section]
    metadata = path["元資料"]
    cause = metadata.get("cause", (None, None))[1]

    def resolve(field):
        value = metadata.get(field, (None, None))[1]
        if value is None:
            return None, None, None
        start, end = model.resolve_subjects(value[::2], candidate)
        return start, value[1], end

    adverse, aid = resolve("adverse_action"), resolve("rescue_action")
    source, _, target = adverse
    refs = tuple(row["工程依據"] for row in path["條件"] if row["原始規則"][-1] != "False")
    adverse_rows = paths.get(cause, {}).get("條件", ())
    affected = {s for row in adverse_rows for s in row["實際主體"]}
    reasons = [] if adverse_rows else ["救應原因未指定或未明"]
    original = _quality_action_ref("adverse_action", adverse, (*adverse_rows, *path["條件"]), reasons)
    rescue = _quality_action_ref("rescue_action", aid, path["條件"], reasons)
    before = after = present = effective = suppressed = matched = blocking = None
    original_ref = rescue_ref = None
    if original is not None:
        action = model.index[original]
        before, after = action["干擾前"], action["干擾後"]
        original_ref = action["作用依據"]
    if rescue is not None:
        action = model.index[rescue]
        present, effective = action["客觀作用"], action["干擾後"]
        rescue_ref = action["作用依據"]
        if adverse_rows and original_ref:
            original_action = model.model._evaluate(*original_ref[1:])
            rescue_action = model.model._evaluate(*rescue_ref[1:])
            matched = _quality_target(source, target, affected, candidate, original_action, rescue_action, reasons)
            if matched is True:
                # 須由指定救應來源通過同一條原作用的干擾門檻, 不接受其他來源代替
                interference = original_action["干擾依據"]
                blocking = next((row["干擾門檻成立"] for row in interference["干擾來源"] if row["來源"] == rescue_ref[-2] and row["剋制依據"]["規則分類"] == rescue_ref[1]), None)
                if blocking is None:
                    reasons.append("缺少該救應作用抑制原作用的干擾證據")
                suppressed = rule_matcher.logical_and((before, rule_matcher.logical_not(after), blocking))
    reason = _quality_before(paths[cause], original, model.index) if adverse_rows else None
    if reason is True and paths[cause].get("覆蓋限制"):
        reason = None
    facts = {
        "original_adverse_action": rule_matcher.logical_and((reason, before)),
        "rescue_action_present": present, "effective_rescue": effective,
        "target_match": matched, "adverse_action_suppressed": suppressed
    }
    trace = structure_rules._quality_check("rescue", facts)
    conditions = _quality_before(path, original, model.index)
    result = rule_matcher.logical_and((conditions, trace["判定結果"]))
    if path["覆蓋限制"]:
        reasons.append(path["覆蓋限制"])
        if result is True:
            result = None
    participants = tuple(dict.fromkeys(s for row in (*adverse_rows, *path["條件"]) for s in row["實際主體"] if s in structure_rules._quality_subjects))
    trace.update(
        原因章節 = cause, 作用來源 = source, 受損主體 = target, 救應來源 = aid[0],
        受損主體依據 = "原因章節" if target in affected else ("候選格局" if matched is True else None),
        位置引用 = participants, 指定來源干擾達標 = blocking,
        原因條件引用 = tuple(row["工程依據"] for row in adverse_rows), 救應條件引用 = refs,
        原有作用證據 = original_ref, 救應作用證據 = rescue_ref, 原因干擾前 = reason,
        干擾前 = before, 干擾後 = after, 救應條件 = conditions, 救應成立 = result,
        未明原因 = tuple(reasons) + trace["缺失字段"] + (("救應文獻條件未明",) if conditions is None else ())
    )
    for name in participants:
        model.locations(name)
    return trace


def _quality_paths(metadata, sections, candidate, model, scope):
    paths = {}
    for section, rows in sections.items():
        if rows[0][1] == ("?",):
            paths[section] = {"文獻狀態": "未明", "規則行號": rows[0][0], "條件": [], "文獻裁決": None}
            continue
        conditions = [model.match(number, values, candidate, scope) for number, values in rows]
        raw = rule_matcher.logical_and(row["條件成立"] for row in conditions)
        meta = metadata[section].copy()
        kind, limit = meta.get("limit", (None, (None, None)))[1]
        result = None if limit and raw is True else raw
        paths[section] = {"文獻狀態": "有記錄", "條件": conditions, "工程匹配": raw, "元資料": meta, "限制分類": kind, "覆蓋限制": limit, "文獻裁決": result}
    for section, path in paths.items():
        if structure_rules._quality_section(section)[1] == "rescue" and path["條件"]:
            trace = _quality_rescue(section, paths, model, candidate)
            path.update(救應依據 = trace, 文獻裁決 = trace["救應成立"])
    return paths


# 單一格局範圍內各路徑取 OR。逐因保留已解除、未解除、尚待確認的項目
def _resolve_quality_paths(paths):
    groups = {kind: [] for kind in structure_rules.quality_categories}
    links = {}
    for section, path in paths.items():
        kind = structure_rules._quality_section(section)[1]
        groups[kind].append(section)
        rescue = path.get("救應依據")
        if rescue and rescue["原因章節"] in paths:
            links.setdefault(rescue["原因章節"], []).append(section)
    raw = {kind: rule_matcher.logical_or(paths[s]["文獻裁決"] for s in names) if names else None for kind, names in groups.items()}
    remaining = {"failure": [], "defect": []}
    released, pending, uncertain = [], [], []
    for kind in remaining:
        for section in groups[kind]:
            path = paths[section]
            rescues = links.get(section, ())
            rescued = rule_matcher.logical_or(paths[s]["文獻裁決"] for s in rescues)
            if rescued is True:
                released.append(section)
            elif path["文獻裁決"] is True:
                remaining[kind].append(section)
                if rescued is None:
                    uncertain.append(section)
            elif path["文獻裁決"] is None:
                pending.append(section)
    failure, defect = remaining.values()
    success = raw["success"] is True
    missing = tuple(kind for kind, names in groups.items() if not names)
    status = "未明"
    if failure and any(s not in uncertain for s in failure):
        status = "成敗並見" if success else "破格"
    elif released and not failure and not defect and not pending and "failure" not in missing and "defect" not in missing:
        status = "破格有救" if any(s in groups["failure"] for s in released) else "帶忌有救"
    elif success and raw["failure"] is False and not pending and not uncertain and "defect" not in missing:
        status = "成格帶忌" if defect else "成格"
    return {
        "原始裁決": raw, "缺少類別": missing, "未明路徑": tuple(s for s, row in paths.items() if row["文獻裁決"] is None),
        "救應對應": links, "已解除原因": tuple(released), "未解除破格": tuple(failure), "未解除帶忌": tuple(defect),
        "待定原因": tuple(pending), "救應未明原因": tuple(uncertain), "條件性狀態": status,
        "裁決範圍": "僅限本體系已列路徑, 不排除未載原因"
    }


def _quality_literature(system, candidates, model, selected):
    path = structure_rules.structure_quality_path
    source = structure_rules._structure_source(path, system, structure_rules._load_structure_quality)
    rules_by_scope = {}
    individual = {"dominant", "transformation", "following_weak", "following_strong"}
    if source["文獻狀態"] == "有記錄":
        records, metadata = structure_rules._load_structure_quality(system)
        if not records:
            source["文獻狀態"] = "空文件"
        for section, rows in records.items():
            scope, _ = structure_rules._quality_section(section)
            rules_by_scope.setdefault(scope, {})[section] = rows
            # 正偏同用一節時, 指定具體十神的受損主體只能由相應候選補足
            adverse = metadata[section].get("adverse_action", (None, None))[1]
            if adverse and structure_rules.quality_ordinary.get(structure_rules._god_groups.get(adverse[2])) == scope:
                individual.add(scope)
    # 不含動態主體的同一組文獻只匹配一次, 如正偏財及建祿月劫
    scopes = {}
    for items in candidates.values():
        for name, candidate in items.items():
            refs = []
            for scope in _quality_scopes.get(name, ()):
                sections = rules_by_scope.get(scope)
                if not sections:
                    continue
                key = (scope, name if scope in individual else None)
                if key not in scopes:
                    paths = _quality_paths(metadata, sections, candidate, model, key)
                    scopes[key] = {"章節": paths, **_resolve_quality_paths(paths)}
                refs.append(key)
            state = scopes[refs[0]]["條件性狀態"] if len(refs) == 1 else "未明"
            candidate["格局狀態依據"] = tuple(refs)
            limit = None
            if len(refs) > 1:
                limit = "格局類別與具體格局的規則適用關係未明"
            elif not refs:
                limit = "未覆蓋格局"
            elif state == "未明":
                limit = "文獻覆蓋或條件不足以裁決"
            candidate["狀態限制"] = limit
            candidate["條件性狀態"] = state
            candidate["確認"] = selected == name and candidate["候選裁決"] is True
    return dict(source, 規則版本 = system, 格局裁決 = scopes)


def analyse_structure_quality(four_pillars, structure_system = None, birth_datetime = None, command_system = None):
    if structure_system is None:
        structure_system = structure_rules.get_default_structure_quality_system()
    features, model, evidence, literature, candidates, resolution = _unified_analysis(four_pillars, structure_system, birth_datetime, command_system)
    structure_rules._quality_relations(four_pillars, features)
    quality = structure_rules.StructureQualityModel(features, model, evidence)
    selected = resolution["最終格局"]
    book = _quality_literature(structure_system, candidates, quality, selected)
    literature["格局狀態"] = book
    confirmed = next((item for items in candidates.values() for item in items.values() if item["確認"]), None)
    resolution.update(
        格局狀態 = confirmed["條件性狀態"] if confirmed else "未明",
        格局狀態依據 = confirmed["格局狀態依據"] if confirmed else (),
        狀態限制 = confirmed["狀態限制"] if confirmed else "未確認唯一格局",
        狀態裁決範圍 = "僅限所選文獻的已評估路徑, 轉譯稿待校勘"
    )
    result = _structure_output(features, model, evidence, literature, candidates, resolution)
    result["工程證據"]["格局狀態"] = {
        "規則檔案": structure_rules._quality_decision_source, "參數": quality.parameters,
        "條件索引": quality.index, "主體位置": quality.positions, "藏干原始力量": quality.hidden
    }
    return result
