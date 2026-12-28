from functools import lru_cache
from pathlib import Path
import constant
import rules
import rule_matcher
from analysis_five_elements import _strength_ratio
from rule_loader import _read_decision_sections
from rules import _following_month_matches, _position_distances, element_ten_god_group

########## /////----------有效作用工程參數----------///// ##########
_effective_relation_source = "decision_rules/effective_relations.txt"
effective_relation_file = Path(__file__).resolve().parent / "data" / _effective_relation_source

# support, control, weaken 各四行數值條件, 欄位依序為 feature operator threshold
# source_proportion, target_proportion 各佔全局力量, relative_strength 為來源佔雙方力量, 三者範圍皆為 [0, 1]; position_distance 是最近柱距 [0, 3], 四項須同時符合
# transformation 的 target_proportion 同上, 其餘依序為 feature expected_value（True 或 False）
# 月支本氣 monthly_main_qi 或人元司令 human_command 符合, 且透干 visible、通根 rooted
# 皆符合, 才連同目標比例檢查合化支持; 各節的期望值均由檔案決定
# interference 同用 feature operator threshold; 剋制者佔雙方力量 [0, 1]、最近柱距 [0, 3]
# 與第一階段 control 門檻取 AND, 任一來源達標即確認干擾
# transformation_interference 依 feature expected_value（True 或 False）逐項比對
# 參與支受沖、爭合、化神受制, 三者取 OR, 逐一合會判定
# day_master_support 前兩項仍為 feature operator threshold（全局佔比、距日柱距離）,
# 後兩項為 feature expected_value; 比例 AND 距離 AND（透干 OR 通根）, 再排查干擾
_action_metrics = ("source_proportion", "target_proportion", "relative_strength", "position_distance")
_effective_relation_fields = {
    "support": _action_metrics, "control": _action_metrics, "weaken": _action_metrics,
    "transformation": ("target_proportion", "monthly_main_qi", "human_command", "visible", "rooted"),
    "interference": ("relative_strength", "position_distance"),
    "transformation_interference": ("branch_clash", "competing_combination", "effective_control"),
    "day_master_support": ("source_proportion", "position_distance", "visible", "rooted")
}


@lru_cache(maxsize = 1)
def _load_effective_relations():
    limits = dict.fromkeys(_action_metrics, 1)
    limits["position_distance"] = len(constant.natal_pillars) - 1
    return _read_decision_sections(effective_relation_file, _effective_relation_fields, limits)


########## /////----------共用有效作用模型 V0.2----------///// ##########
# rules.element_relation(來源, 目標) 的方向: 來源生目標, 來源剋目標, 目標生來源而洩
_action_directions = {"support": ("generating_relation", 1), "control": ("controlling_relation", 2), "weaken": ("weakening_relation", -1)}


def _effective_checks(section, facts):
    parameters = _load_effective_relations()[section]
    lines, values, checks = {}, {}, {}
    numeric = []
    for name, (line, expected) in parameters.items():
        lines[name] = line
        values[name] = expected
        if name in _action_metrics:
            checks[name] = rule_matcher.match_condition(facts[name], *expected)
            numeric.append(checks[name])
        else:
            checks[name] = rule_matcher.match_condition(facts[name], "==", expected)
    return {
        "規則檔案": _effective_relation_source, "規則分類": section,
        "規則行號": lines, "參數": values, "實際值": facts, "條件結果": checks,
        "數值條件成立": rule_matcher.logical_and(numeric) if numeric else None
    }


def _copy_relation_trace(trace, *, control_ref = None):
    # 規則, 實際值等字典只含純量和不可變元組; 逐層複製含有其他作用依據的容器
    result = trace.copy()
    if "規則行號" in trace:
        result["規則行號"] = trace["規則行號"].copy()
    if "實際值" in trace:
        result["參數"] = trace["參數"].copy()
        result["實際值"] = trace["實際值"].copy()
        result["條件結果"] = trace["條件結果"].copy()
    if "其他合會" in trace:
        result["其他合會"] = trace["其他合會"].copy()
    if control_ref is not None:
        result["剋制依據"] = control_ref
        return result
    for name in ("干擾依據", "剋制依據", "化神受制依據"):
        if name in trace and trace[name] is not None:
            result[name] = _copy_relation_trace(trace[name])
    for name in ("干擾來源", "剋制來源", "候選判定"):
        if name in trace:
            result[name] = [_copy_relation_trace(row) for row in trace[name]]
    return result


def _engineering_effectiveness(threshold, interference):
    # 三態 AND: 門檻未達或干擾成立, 任一項即足以否定工程有效性
    # False 只表示不符合目前模型, 無法據此斷定命理上的實際作用不存在
    return rule_matcher.logical_and((threshold, rule_matcher.logical_not(interference)))


class EffectiveRelationModel:
    """「有效作用」及「有效合化」均為工程判定; 更換或修改原局特徵時須新建模型"""
    def __init__(self, features):
        self.features = features
        stem = features["日主依據"]["日主"]
        self.elements = {element_ten_god_group(stem, e): e for e in constant.five_elements}
        self._controller_groups = {constant.element_consume(e): group for group, e in self.elements.items()}
        self.elements["日主"] = constant.stems_elements(stem)
        self._subjects = {}
        self._base = {}
        self._results = {}
        self._interferences = {}
        self._controls = {}
        self._candidate_checks = {}
        self._rules = None
        # 按「種類, 實際參與柱位, 候選化神」去重, 不把同柱天干和地支視為同一參與者
        order = constant.natal_pillars
        self._candidates = tuple(dict.fromkeys((kind, tuple(p for p in order if p in row["柱位"]), row["候選五行"]) for kind in ("天干五合", "地支六合", "地支三合", "地支三會") for row in features["干支關係"][kind]))

    def _check_rules(self):
        parameters = _load_effective_relations()
        if self._rules is not parameters:
            self._rules = parameters
            self._base.clear()
            self._results.clear()
            self._interferences.clear()
            self._controls.clear()
            self._candidate_checks.clear()

    def _subject(self, name):
        if name not in self._subjects:
            # 日干有確定柱位, 但不計入 relation_strength, 不能以比劫替代
            if name == "日主":
                self._subjects[name] = (self.elements[name], None, ("day",))
            else:
                evidence = self.features["十神依據"][name]
                group = evidence["十神組別"]
                field = "十神組別力量" if name == group else "具體十神力量"
                weight = self.features["力量分布"][field][name]
                positions = {row["柱位"] for key in ("透干來源", "藏干來源") for row in evidence[key]}
                ordered = tuple(p for p in constant.natal_pillars if p in positions)
                self._subjects[name] = (self.elements[group], weight, ordered)
        return self._subjects[name]

    def _direct(self, section, source, target):
        a, source_weight, source_positions = self._subject(source)
        b, target_weight, target_positions = self._subject(target)
        relation = rules.element_relation(a, b)
        direction = rule_matcher.match_condition(relation, "==", _action_directions[section][1])
        total = self.features["力量分布"]["總力量"]
        combined = None if None in (source_weight, target_weight) else source_weight + target_weight
        pairs, distance = _position_distances(source_positions, target_positions)
        trace = _effective_checks(section, {
            "source_proportion": _strength_ratio(source_weight, total),
            "target_proportion": _strength_ratio(target_weight, total),
            "relative_strength": _strength_ratio(source_weight, combined),
            "position_distance": distance
        })
        reasons = []
        if combined is None:
            reasons.append("日主力量未定義" if "日主" in (source, target) else "來源或目標力量未明")
        if not total or combined == 0:
            reasons.append("全局或雙方總力量為零")
        if distance is None:
            reasons.append("缺少來源或目標柱位")
        trace.update(
            來源 = source, 目標 = target, 來源五行 = a, 目標五行 = b, 五行關係 = relation, 方向符合 = direction,
            來源力量 = source_weight, 目標力量 = target_weight, 總力量 = total,
            來源柱位 = source_positions, 目標柱位 = target_positions, 柱位配對 = pairs, 最小距離 = distance,
            工程門檻成立 = rule_matcher.logical_and((direction, trace["數值條件成立"])),
            未明原因 = tuple(reasons)
        )
        return trace

    def _transformation(self, target):
        element, weight, positions = self._subject(target)
        # 合會來源依序為種類, 參與柱位, 候選化神; 即使原局未透藏目標, 仍可有候選化神
        candidates = self._candidates
        matched = rule_matcher.logical_or (rule_matcher.match_condition(candidate, "==", element) for _, _, candidate in candidates)
        total = self.features["力量分布"]["總力量"]
        main, command = _following_month_matches(target, self.features["月令依據"])
        evidence = self.features["十神依據"][target]
        trace = _effective_checks("transformation", {
            "target_proportion": _strength_ratio(weight, total),
            "monthly_main_qi": main, "human_command": command,
            "visible": bool(evidence["透干來源"]), "rooted": evidence["存在透干通根"]
        })
        checks = trace["條件結果"]
        seasonal = rule_matcher.logical_or((checks["monthly_main_qi"], checks["human_command"]))
        rooted = rule_matcher.logical_and((checks["visible"], checks["rooted"]))
        support = rule_matcher.logical_and((bool(candidates), matched, checks["target_proportion"], seasonal, rooted))
        reasons = []
        if matched is None:
            reasons.append("候選化神未明")
        if not total:
            reasons.append("全局總力量為零")
        elif weight is None:
            reasons.append("目標力量未明")
        if seasonal is None:
            reasons.append("人元司令未明")
        if checks["rooted"] is None:
            reasons.append("無透干可核對通根")
        # 不改寫原局力量, 候選化神與工程支持皆不足以確認有效合化
        trace.update(
            來源 = candidates, 客觀合會 = bool(candidates), 候選化神相符 = matched,
            目標 = target, 目標五行 = element, 目標力量 = weight, 目標柱位 = positions, 總力量 = total,
            工程合化支持 = support, 未明原因 = tuple(reasons)
        )
        return trace

    def _presence(self, name):
        if name == "日主":
            return True
        element, weight, positions = self._subject(name)
        present = self.features["十神依據"][name]["客觀存在"]
        if present is True:
            return True
        # 合會僅提供可能來源, 不補入原局; 客觀資料不完整或互相矛盾時亦不宣告缺席
        if present is None or weight != 0 or positions or any(c[2] in (None, element) for c in self._candidates):
            return None
        return False

    def _controllers(self, target):
        # 分別驗證組別和各具體十神, 不加總兩種視角; 日干本身不是外來十神來源
        element = self._subject(target)[0]
        group = self._controller_groups[element]
        names = [group] if self._presence(group) is not False else []
        for god in constant.ten_gods:
            evidence = self.features["十神依據"][god]
            if evidence["十神組別"] == group and evidence["客觀存在"] is not False:
                names.append(god)
        return tuple(sorted(names))

    def _day_support(self, source):
        element, weight, positions = self._subject(source)
        day, _, day_positions = self._subject("日主")
        evidence = self.features["十神依據"][source]
        total = self.features["力量分布"]["總力量"]
        pairs, distance = _position_distances(positions, day_positions)
        relation = rules.element_relation(element, day)
        direction = relation == (1 if source == "印星" else 0)
        # 藏干本身可提供同五行根氣, 無須先透干; 原局透干來源已排除日干
        visible = tuple(row["柱位"] for row in evidence["透干來源"] if row["柱位"] not in day_positions)
        hidden = tuple(row["柱位"] for row in evidence["藏干來源"])
        rooted = bool(hidden) or (bool(visible) and evidence["存在透干通根"])
        trace = _effective_checks("day_master_support", {"source_proportion": _strength_ratio(weight, total), "position_distance": distance, "visible": bool(visible), "rooted": rooted})
        checks = trace["條件結果"]
        evidence_match = rule_matcher.logical_or((checks["visible"], checks["rooted"]))
        trace.update(
            來源 = source, 目標 = "日主", 來源五行 = element, 目標五行 = day, 五行關係 = relation, 方向符合 = direction,
            來源力量 = weight, 總力量 = total, 來源柱位 = positions, 目標柱位 = day_positions,
            透干柱位 = visible, 藏干柱位 = hidden, 柱位配對 = pairs, 最小距離 = distance,
            工程門檻成立 = rule_matcher.logical_and((direction, trace["數值條件成立"], evidence_match)),
            未明原因 = tuple(name + " 未明" for name, value in checks.items() if value is None)
        )
        return trace

    # 第一階段只讀取原局, 按需建立固定快照, 絕不查詢第二階段的有效性
    def _stage_one(self, section, source, target):
        key = (section, source, target)
        if key not in self._base:
            if section == "transformation" and source is None and target in self.features["十神依據"]:
                result = self._transformation(target)
            elif section == "day_master_support" and source in ("印星", "比劫") and target == "日主":
                result = self._day_support(source)
            elif section in _action_directions and all(name == "日主" or name in self.features["十神依據"] for name in (source, target)):
                result = self._direct(section, source, target)
            else:
                raise ValueError(f"Invalid effective relation: {key}")
            self._base[key] = result
        return self._base[key]

    def stage_one(self, section, source = None, target = None):
        self._check_rules()
        if section == "day_master_support" and target is None:
            target = "日主"
        return _copy_relation_trace(self._stage_one(section, source, target))

    def _interference(self, target):
        if target not in self._interferences:
            rows = []
            for name in self._controllers(target):
                # 即使五行形成剋制循環, 也只引用第一階段 control, 不查剋制者是否再受制
                base = self._stage_one("control", name, target)
                facts = {k: base["實際值"][k] for k in ("relative_strength", "position_distance")}
                row = _effective_checks("interference", facts)
                present = self._presence(name)
                passed = rule_matcher.logical_and((base["工程門檻成立"], row["數值條件成立"], present))
                row.update(來源 = name, 來源存在 = present, 剋制依據 = base, 干擾門檻成立 = passed, 狀態 = {True: "達標", False: "未達工程干擾門檻", None: "必要資料未明"}[passed])
                rows.append(row)
            # 逐來源三態 OR; 沒有來源或全部未達標均為 False, 原始剋制依據仍保留
            effective = rule_matcher.logical_or(r["干擾門檻成立"] for r in rows)
            self._interferences[target] = {
                "規則檔案": _effective_relation_source, "規則分類": "interference",
                "規則行號": {k: line for k, (line, _) in self._rules["interference"].items()},
                "目標": target, "干擾來源": rows, "干擾門檻成立": effective, "工程干擾": effective,
                "未明原因": tuple(r["來源"] + "干擾門檻未明" for r in rows if r["干擾門檻成立"] is None) if effective is None else ()
            }
        return self._interferences[target]

    def _effective_direct(self, section, source, target):
        key = (section, source, target)
        if key not in self._results:
            base = self._stage_one(*key)
            interference = self._interference(source)
            present = self._presence(source)
            target_present = self._presence(target)
            result = _engineering_effectiveness(base["工程門檻成立"], interference["工程干擾"])
            reasons = ()
            if result is None:
                if base["工程門檻成立"] is None:
                    reasons = base["未明原因"]
                reasons += interference["未明原因"]
            # 只在新字典附加第二階段結果, 不改寫第一階段快照
            self._results[key] = dict(base, 來源存在 = present, 目標存在 = target_present, 干擾依據 = interference, 有效作用 = result, 未明原因 = reasons)
            if section == "day_master_support":
                # 候選合化不作實際透藏, 未達工程門檻也無法證實來源已受制
                blocked = rule_matcher.logical_and((present, base["工程門檻成立"], interference["工程干擾"]))
                self._results[key].update(客觀存在 = self.features["十神依據"][source]["客觀存在"], 基礎生扶 = base["工程門檻成立"], 生扶受制 = blocked)
        return self._results[key]

    def _effective_control(self, target):
        if target not in self._controls:
            rows = [self._effective_direct("control", name, target) for name in self._controllers(target)]
            self._controls[target] = {"目標": target, "剋制來源": rows, "有效受制": rule_matcher.logical_or(r["有效作用"] for r in rows)}
        return self._controls[target]

    def _competition(self, candidate):
        kind, positions, element = candidate
        competing, compatible, pending = [], [], []
        for other in self._candidates:
            other_kind, other_positions, other_element = other
            if other == candidate or (kind == "天干五合") != (other_kind == "天干五合"):
                continue
            if not set(positions).intersection(other_positions):
                continue
            # 共用同一干支且化神相異, 或同一干, 支有不同五合, 六合對象, 視為競爭
            # 同向異類支合可相容; 同類三合, 三會有重複成員時尚無取捨依據
            if kind == other_kind and kind in ("天干五合", "地支六合"):
                competing.append(other)
            elif None in (element, other_element):
                pending.append(other)
            elif element != other_element:
                competing.append(other)
            elif kind != other_kind:
                compatible.append(other)
            else:
                pending.append(other)
        return {"競爭": tuple(competing), "相容": tuple(compatible), "未明": tuple(pending)}

    def _transformation_interference(self, candidate, control):
        # 同一候選化神的干擾可供組別與具體十神共用, 兩者的合化支持仍分別核對
        # 化神未明時, 同一候選可涉及不同目標, 須分開保存各組受制結果
        key = (candidate, control["目標"])
        if key not in self._candidate_checks:
            kind, positions, _ = candidate
            clashes = tuple(tuple(row["柱位"]) for row in self.features["干支關係"]["地支六沖"] if kind != "天干五合" and set(positions).intersection(row["柱位"]))
            others = self._competition(candidate)
            competing = True if others["競爭"] else (None if others["未明"] else False)
            row = _effective_checks("transformation_interference", {"branch_clash": bool(clashes), "competing_combination": competing, "effective_control": control["有效受制"]})
            row.update(候選 = candidate, 六沖柱位 = clashes, 其他合會 = others, 工程干擾 = rule_matcher.logical_or(row["條件結果"].values()))
            self._candidate_checks[key] = row
        return self._candidate_checks[key]

    def _effective_transformation(self, target):
        base = self._stage_one("transformation", None, target)
        # 化神按五行所屬組別查已完成的直接剋制, 不反查任何有效合化
        group = self.features["十神依據"][target]["十神組別"]
        control = self._effective_control(group) if base["候選化神相符"] is not False else None
        rows = []
        for candidate in self._candidates:
            match = rule_matcher.match_condition(candidate[2], "==", base["目標五行"])
            if match is False:
                continue
            row = self._transformation_interference(candidate, control)
            support = rule_matcher.logical_and((match, base["工程合化支持"]))
            passed = _engineering_effectiveness(support, row["工程干擾"])
            reasons = ()
            if passed is None:
                reasons = base["未明原因"]
                if match is None and "候選化神未明" not in reasons:
                    reasons += ("候選化神未明",)
                reasons += tuple(name + " 未明" for name, value in row["條件結果"].items() if value is None)
            rows.append(dict(row, 有效合化 = passed, 未明原因 = reasons))
        # 無相符候選時 OR 為 False, 有未明候選時, 其他候選仍可獨立成立
        effective = rule_matcher.logical_or(r["有效合化"] for r in rows)
        reasons = tuple(dict.fromkeys(reason for r in rows for reason in r["未明原因"])) if effective is None else ()
        return dict(base, 化神受制依據 = control, 候選判定 = rows, 有效合化 = effective, 未明原因 = reasons)

    def evaluate(self, section, source = None, target = None):
        """直接作用指定來源及目標, 合化及干擾指定目標, 日主生扶指定印星或比劫"""
        return _copy_relation_trace(self._evaluate(section, source, target))

    def _evaluate(self, section, source = None, target = None):
        self._check_rules()
        if section == "day_master_support" and target is None:
            target = "日主"
        key = (section, source, target)
        if section == "interference" and source is None and target in self.features["十神依據"]:
            result = self._interference(target)
        elif section == "transformation" and source is None:
            if key not in self._results:
                self._results[key] = self._effective_transformation(target)
            result = self._results[key]
        elif section in _action_directions or section == "day_master_support":
            result = self._effective_direct(*key)
        else:
            raise ValueError(f"Invalid effective relation: {key}")
        return result

    def effective_control(self, target):
        self._check_rules()
        return _copy_relation_trace(self._effective_control(target))

    def export_evidence(self):
        """只匯出本命例已查詢的依據。第二階段以基礎依據加上覆寫欄位表示。"""
        evidence = {("base", *key): _copy_relation_trace(row) for key, row in self._base.items()}
        for target, trace in self._interferences.items():
            sources = []
            for row in trace["干擾來源"]:
                base = ("base", "control", row["來源"], target)
                sources.append(_copy_relation_trace(row, control_ref = base))
            evidence["interference", target] = dict(trace, 規則行號 = trace["規則行號"].copy(), 干擾來源 = sources)
        for target, trace in self._controls.items():
            refs = [("effective", "control", row["來源"], target) for row in trace["剋制來源"]]
            evidence["control", target] = dict(trace, 剋制來源 = refs)
        for (candidate, group), row in self._candidate_checks.items():
            evidence["candidate", candidate, group] = _copy_relation_trace(row)

        for key, trace in self._results.items():
            section, source, target = key
            if section == "transformation":
                control = trace["化神受制依據"]
                control_ref = ("control", control["目標"]) if control is not None else None
                rows = []
                for row in trace["候選判定"]:
                    rows.append({
                        "候選依據": ("candidate", row["候選"], control["目標"]),
                        "有效合化": row["有效合化"], "未明原因": row["未明原因"]
                    })
                result = {
                    "未明原因": trace["未明原因"], "化神受制依據": control_ref,
                    "候選判定": rows, "有效合化": trace["有效合化"]
                }
            else:
                result = {
                    "未明原因": trace["未明原因"], "來源存在": trace["來源存在"], "目標存在": trace["目標存在"],
                    "干擾依據": ("interference", source), "有效作用": trace["有效作用"]
                }
                if section == "day_master_support":
                    for field in ("客觀存在", "基礎生扶", "生扶受制"):
                        result[field] = trace[field]
            result["基礎依據"] = ("base", *key)
            evidence["effective", *key] = result
        return evidence
