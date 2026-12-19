from copy import deepcopy
import rules
import rule_matcher
import constant
import structure_rules


########## /////----------格局候選分類----------///// ##########

# 只按已知的十神對應組別，不由組別反推正偏
_groups = {god: constant.ten_god_groups[i // 2] for i, god in enumerate(constant.ten_gods) if i >= 2}
_group_names = tuple(constant.ten_god_groups[1:])


def ordinary_structure_candidate_type(candidate):
    if not isinstance(candidate, str):
        return None
    if candidate in _groups:
        return "具體格局"
    if candidate in _group_names:
        return "格局組別"
    return None


def ordinary_structure_candidate_group(candidate):
    if candidate in _group_names:
        return candidate
    return _groups.get(candidate) if isinstance(candidate, str) else None


########## /////----------普通格局候選整合----------///// ##########
# 保留所有候選來源及規則依據; 不設定優先級或判斷成格
def collect_ordinary_structure_candidates(four_pillars, command_results = None, structure_system = None):
    analysis = structure_rules.collect_structure_analysis(four_pillars, command_results, structure_system)
    features = analysis["格局基礎特徵"]
    selection = analysis["格局取用規則"]
    candidates = {}
    def add(candidate, source, evidence):
        kind = ordinary_structure_candidate_type(candidate)
        if kind is None:
            return
        if candidate not in candidates:
            candidates[candidate] = {
                "格局候選": candidate, "候選類型": kind,
                "十神組別": ordinary_structure_candidate_group(candidate), "來源依據": []
            }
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
            add(record["十神組別"], relation, deepcopy(record))
    command = features["人元司令格局候選"]
    if command is not None:
        for index, candidate in enumerate(command["司令格局候選"]):
            add(candidate, "人元司令", {
                "司令序號": index,
                "透干": command_results["司令透干"][index],
                "透月干": command_results["司令透月干"][index]
            })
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
# 規則動作保留原值，支持與否只描述該來源能否取用
_actions = {
    "月令透干": ("use_visible",),
    "月令三合": ("use_combined",),
    "月令三會": ("use_combined",),
    "雜氣月令取格": ("single_use", "joint_use")
}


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


# 複製各階段獨立使用的證據，條件與規則原文均為不可變元組
def _copy_evidence(item):
    source = item["來源"]
    evidence = item["依據"].copy()
    if source == "月令透干":
        evidence["柱位"] = evidence["柱位"].copy()
        evidence["取格規則"] = evidence["取格規則"].copy()
    elif source in ("月令三合", "月令三會"):
        evidence["柱位"] = evidence["柱位"].copy()
        evidence["地支"] = evidence["地支"].copy()
    return {**item, "依據": evidence}


# 本氣及司令只提供客觀候選，不參與文獻支持的三值運算
def evaluate_ordinary_structure_selection(analysis):
    mixed = analysis["格局取用規則"]["雜氣月令取格"]
    results = {}
    for candidate, record in analysis["普通格局候選"].items():
        evidence_results = [_copy_evidence(item) for item in record["來源依據"]]
        if mixed and mixed["雜氣規則適用"] is True and (
            candidate in mixed.get("透干十神", ()) or candidate in mixed.get("合會十神組別", ())
        ):
            evidence_results.append({"來源": "雜氣月令取格", "依據": deepcopy(mixed)})
        # 變化可與直接取用指向同一候選，分開記錄，不能當作兩票
        direct, changes = [], []
        for item in evidence_results:
            source, evidence = item["來源"], item["依據"]
            support = ordinary_structure_evidence_support(source, evidence)
            item["規則支持"] = support
            if source in ("月令本氣", "人元司令"):
                category = "客觀候選"
            else:
                rule = evidence["取格規則"] if source == "月令透干" else evidence
                # 缺失仍是文獻來源，以 None 參與三值運算
                states = changes if source == "格局變化候選" else direct
                states.append(support)
                if rule.get("規則存在") is False:
                    category = "規則缺失"
                else:
                    category = "文獻未確定" if support is None else "文獻支持" if support else "文獻不支持"
            item["來源類型"] = category
        direct_support = rule_matcher.logical_or(direct) if direct else None
        change_support = rule_matcher.logical_or(changes) if changes else None
        support = direct_support if direct else change_support
        if changes and direct:
            support = rule_matcher.logical_or((direct_support, change_support))
        results[candidate] = {
            **record, "來源依據": evidence_results,
            "一般取格支持": direct_support,
            "格局變化支持": change_support,
            "存在支持規則": support
        }
    return {**analysis, "普通格局取用候選": results}


########## /////----------普通格局判定----------///// ##########
# 提取文獻明確指定的主格及兼格; 保留未確定條件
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

# 未支援的例外僅比對日干月支，不解讀其餘文獻文字
def _pending_rules(analysis):
    selection = analysis["格局取用規則"]
    features = analysis["格局基礎特徵"]
    key = (features["日干"], features["月支"])
    pending = selection["尚未支援的規則"].copy()
    exceptions = tuple(row for row in pending.pop("exceptions", ()) if row[1][:2] == key)
    if exceptions:
        pending["exceptions"] = exceptions
    # 只縮小到與月支同一三合組的異支，不推斷半合或拱合可以取格
    if "combination" in pending:
        month = features["月支"]
        group = rules.branch_three_combine_group_element(month)
        branches = features["全局格局候選"]["全局藏干分析"].values()
        related = {r["地支"] for r in branches if r["地支"] != month
                   and rules.branch_three_combine_group_element(r["地支"]) == group}
        if not related:
            del pending["combination"]
        else:
            kinds = {"half_combine" if rules.branch_half_combine_relation(month, b)
                     else "arched_combine" for b in related}
            rows = tuple(row for row in pending.pop("combination") if row[1][0] in kinds)
            if rows:
                pending["combination"] = rows
    return pending


# 保留主兼、變化、條件及雜氣兼用的獨立依據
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
            # 即使另有明確支持，仍保留缺失來源供查核
            missing.append(candidate)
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
        special.append({"來源": "月令特殊格局", "格局候選": name, "條件匹配": record["格局候選"],
                        "格局取用規則": record["格局取用規則"].copy(), "格局分類規則": record["格局分類規則"].copy()})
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
        "客觀候選": objective, "規則缺失候選": missing,
        "文獻支持候選": supported, "文獻不支持候選": unsupported, "文獻未確定候選": unresolved,
        "變化取格候選": transformed, "主格兼格判定依據": pairs,
        "格局變化判定依據": [r for r in changes if r["來源"] == "格局變化候選"],
        "條件式格局判定依據": [r for r in changes if r["來源"] == "條件式格局候選"],
        "雜氣兼用候選": joint, "特殊格局待判定": special,
        "可能適用的未支援規則": _pending_rules(analysis),
        "月令基本取格判定": {key: {**rule, "規則支持": None} for key, rule in selection["月令基本取格"].items()}
    }


########## /////----------普通格局衝突處理----------///// ##########
# 判斷兩個普通格局候選是否兼容; 不將同組別的正偏格局視為相同格局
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
    candidates = sorted(set(candidates), key=str)
    compatible = []
    conflicting = []
    unresolved = []
    for index, first in enumerate(candidates):
        for second in candidates[index + 1:]:
            relation = ordinary_structure_compatible(first, second)
            pair = (first, second)
            if relation is True:
                compatible.append(pair)
            elif relation is False:
                conflicting.append(pair)
            else:
                unresolved.append(pair)
    return {"兼容候選": compatible, "衝突候選": conflicting, "未確定關係": unresolved}

########## /////----------普通格局綜合判定----------///// ##########
# 組別與多個正偏候選均可相容，仍需逐對檢查，不能以組別消除正偏衝突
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
    pairs = {(r["主格候選"], r["兼格候選"]) for r in coexisting
             if r["條件匹配"] is True and r["主格類型"] and r["兼格類型"]}
    pending = any(r["條件匹配"] is not True or r["格局候選"] is None for r in changes)
    pending_pair = any(r["條件匹配"] is not True or not r["主格類型"] or not r["兼格類型"] for r in coexisting)
    conflicts = ordinary_structure_conflicts(supported)
    # 只有文獻明定的不同取用方向才可並存，不能藉組別掩蓋正偏衝突
    targets = next(iter(pairs)) if len(pairs) == 1 else joint
    if targets:
        def distinct_roles(a, b):
            if a in _groups and b in _groups and _groups[a] == _groups[b]:
                return a in targets and b in targets
            return any(x != y and ordinary_structure_compatible(a, x) and ordinary_structure_compatible(b, y)
                       for x in targets for y in targets)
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
        reason = ("格局變化與其他取格方向衝突，文獻未定優先次序"
                  if any(c in decisions.get("變化取格候選", ()) for pair in conflicts["衝突候選"] for c in pair)
                  else "存在多個不兼容的支持候選")
    elif pairs or joint:
        additional = [c for c in supported + unresolved
                      if not any(ordinary_structure_compatible(c, t) is True for t in targets)]
        if additional or any(ordinary_structure_candidate_type(c) is None for c in joint):
            reason = "另有尚待釐清的取格方向"
        elif pairs:
            primary, other = targets
            secondary = [other]
            status = "已判定"
            reason = "文獻明確指定主格及兼格"
        else:
            status = "雜氣兼用"
            reason = "文獻指定兼用，未指定主從"
    elif supported:
        target = next((c for c in supported if c in _groups), supported[0])
        if any(ordinary_structure_compatible(c, target) is not True for c in unresolved):
            reason = "存在其他尚未確定的文獻候選"
        else:
            primary = target
            status = "已判定" if target in _groups else "組別已判定"
            reason = ("格局變化與其他取格依據相容" if decisions.get("變化取格候選")
                      else "存在唯一兼容的文獻支持方向")
    else:
        reason = "尚無明確支持的普通格局候選"
    return {
        "主格": primary, "兼格": secondary, "判定狀態": status, "判定依據": reason,
        "候選關係": conflicts, "文獻支持候選": supported, "文獻未確定候選": unresolved,
        "特殊格局待判定": deepcopy(special), "雜氣兼用候選": joint.copy(),
        "可能適用的未支援規則": decisions.get("可能適用的未支援規則", {}).copy()
    }


# 普通格局分析統一入口
def analyse_ordinary_structure(four_pillars, command_results = None, structure_system = None):
    analysis = collect_ordinary_structure_candidates(four_pillars, command_results, structure_system)
    analysis = evaluate_ordinary_structure_selection(analysis)
    analysis["普通格局判定依據"] = collect_ordinary_structure_decisions(analysis)
    analysis["普通格局判定"] = resolve_ordinary_structure(analysis)
    return analysis
