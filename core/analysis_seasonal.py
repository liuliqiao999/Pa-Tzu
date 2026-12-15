import constant
import rules
import pa_tzu_calendar
import seasonal_rules

########## /////----------人元司令分析----------///// ##########
# 根據出生時間及指定流派分析人元司令; 司令判定使用實際出生時間, 不受子時換日影響
def analyse_monthly_command(birth_datetime, command_system = None):
    if command_system is None:
        command_system = seasonal_rules.get_default_command_system()
    month_interval = pa_tzu_calendar.get_month_term_interval(birth_datetime)
    month_branch = month_interval["月支"]
    month_progress = month_interval["月令進度"]
    command = seasonal_rules.get_monthly_command(month_branch, month_progress, command_system)
    elements = seasonal_rules.get_command_elements(command)
    return {"司令版本": command_system, "月令區間": month_interval, "司令符號": list(command), "司令五行": elements}

# 分析人元司令與日主之間的十神關係; 特殊司令符號只判定十神組別, 不判定具體十神
def analyse_command_ten_gods(day_stem, command):
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    day_element = constant.stems_elements(day_stem)
    elements = seasonal_rules.get_command_elements(command)
    ten_gods = []
    ten_god_groups = []
    for symbol, element in zip(command, elements):
        if symbol in constant.ten_stems:
            ten_gods.append(rules.ten_god(day_stem, symbol))
            ten_god_groups.append(rules.ten_god_group(day_stem, symbol))
        else:
            relation = rules.element_relation(day_element, element)
            ten_gods.append(None)
            ten_god_groups.append(constant.ten_god_groups[relation])
    return {"司令十神": ten_gods, "司令十神組別": ten_god_groups}

# 分析人元司令對日主的五行作用及生扶關係
def analyse_command_support(day_stem, command):
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    day_element = constant.stems_elements(day_stem)
    elements = seasonal_rules.get_command_elements(command)
    relations = [rules.element_relation(day_element, element) for element in elements]
    return {"司令五行關係": relations, "司令五行作用": [constant.five_element_actions[r + 2] for r in relations], "司令生扶": [r in (-1, 0) for r in relations]}

# 分析司令天干在原局中的出現位置及透干情況
# 艮, 坤沒有對應的具體天干, 因此返回 None
def analyse_command_visibility(four_pillars, command):
    seasonal_rules.get_command_elements(command)
    positions = []
    visible = []
    month_visible = []
    for symbol in command:
        if symbol not in constant.ten_stems:
            positions.append(None)
            visible.append(None)
            month_visible.append(None)
            continue
        matched = [pillar for pillar in constant.natal_pillars if four_pillars[pillar][0] == symbol]
        positions.append(matched)
        visible.append(any(p != "day" for p in matched))
        month_visible.append("month" in matched)
    return {"司令天干柱位": positions, "司令透干": visible, "司令透月干": month_visible}

# 分析人元司令與月支藏干的關係; 區分天干完全匹配及五行匹配
def analyse_command_hidden_stems(month_branch, command):
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    hidden_stems = constant.hidden_stems(month_branch)
    hidden_elements = [constant.stems_elements(stem) for stem in hidden_stems]
    elements = seasonal_rules.get_command_elements(command)
    stem_matches = []
    element_matches = []
    main_qi_matches = []
    for symbol, element in zip(command, elements):
        element_matches.append(element in hidden_elements)
        if symbol in constant.ten_stems:
            stem_matches.append(symbol in hidden_stems)
            main_qi_matches.append(symbol == hidden_stems[0])
        else:
            stem_matches.append(None)
            main_qi_matches.append(None)
    return {"司令藏干匹配": stem_matches, "司令藏干五行匹配": element_matches, "司令本氣匹配": main_qi_matches}

# 比較月支五行與人元司令對日主的生扶方向, 不修改現有得令分數及日主強弱判定
def analyse_command_seasonal_support(day_stem, month_branch, command):
    if day_stem not in constant.ten_stems:
        raise ValueError("Invalid day stem")
    if month_branch not in constant.twelve_branches:
        raise ValueError("Invalid month branch")
    day_element = constant.stems_elements(day_stem)
    month_element = constant.branches_elements(month_branch)
    month_relation = rules.element_relation(day_element, month_element)
    month_support = month_relation in (-1, 0)
    command_support = analyse_command_support(day_stem, command)["司令生扶"]
    return {"月支生扶": month_support, "司令月支生扶一致": [support == month_support for support in command_support]}

# 人元司令綜合分析; 整合司令時間, 五行, 十神, 透干, 藏干及月支生扶關係
def analyse_command(four_pillars, birth_datetime, command_system = None):
    if command_system is None:
        command_system = seasonal_rules.get_default_command_system()
    results = analyse_monthly_command(birth_datetime, command_system)
    month_branch = results["月令區間"]["月支"]
    day_stem = four_pillars["day"][0]
    command = "".join(results["司令符號"])
    if four_pillars["month"][1] != month_branch:
        raise ValueError("Month branch does not match birth datetime")
    results["司令版本資訊"] = seasonal_rules.get_command_metadata(command_system)
    results["司令時間分布"] = (seasonal_rules.get_command_distribution(month_branch, command_system))
    results.update(analyse_command_ten_gods(day_stem, command))
    results.update(analyse_command_support(day_stem, command))
    results.update(analyse_command_visibility(four_pillars, command))
    results.update(analyse_command_hidden_stems(month_branch, command))
    results.update(analyse_command_seasonal_support(day_stem, month_branch, command))
    return results

########## /////----------寒暖燥濕分析----------///// ##########
# 分析月令的寒暖燥濕背景
def analyse_monthly_climate(month_branch):
    return {"月令寒暖": seasonal_rules.monthly_thermal_state(month_branch), "月令燥濕": seasonal_rules.monthly_moisture_state(month_branch)}

# 分析原局四柱天干及地支的寒暖燥濕傾向
def analyse_natal_climate(four_pillars):
    stems = [four_pillars[pillar][0] for pillar in constant.natal_pillars]
    branches = [four_pillars[pillar][1] for pillar in constant.natal_pillars]
    return {
        "天干寒暖": [seasonal_rules.stem_thermal_state(stem) for stem in stems],
        "天干燥濕": [seasonal_rules.stem_moisture_state(stem) for stem in stems],
        "地支寒暖": [seasonal_rules.branch_thermal_state(branch) for branch in branches],
        "地支燥濕": [seasonal_rules.branch_moisture_state(branch) for branch in branches]
    }

# 分析當前人元司令的寒暖燥濕傾向
def analyse_command_climate(command):
    return {"司令寒暖": seasonal_rules.command_thermal_state(command), "司令燥濕": seasonal_rules.command_moisture_state(command)}

# 綜合分析月令、原局干支及人元司令的寒暖燥濕
def analyse_climate(four_pillars, command):
    month_branch = four_pillars["month"][1]
    results = analyse_monthly_climate(month_branch)
    results.update(analyse_natal_climate(four_pillars))
    results.update(analyse_command_climate(command))
    return results

########## /////----------調候分析----------///// ##########
# 調候分析以日干及原局月支為基礎; 分析取用天干的存在性、透干、藏干、通根及干支關係
# 特殊條件未能確定時保留 None, 不視為條件不成立; 調候取用不直接等同於命局喜用神

# 提取基礎調候規則
def analyse_climate_regulation_rules(day_stem, month_branch, regulation_system = None):
    if regulation_system is None:
        regulation_system = seasonal_rules.get_default_climate_regulation_system()
    return {
        "調候體系": regulation_system,
        "調候主要取用": seasonal_rules.climate_primary_stems(day_stem, month_branch, regulation_system),
        "調候輔助取用": seasonal_rules.climate_secondary_stems(day_stem, month_branch, regulation_system),
        "調候位置偏好": seasonal_rules.get_climate_preferences(day_stem, month_branch, regulation_system),
        "調候特殊條件": seasonal_rules.get_climate_conditional_rules(day_stem, month_branch, regulation_system)
    }

# 判斷調候天干是否存在於原局
def analyse_climate_stem_presence(four_pillars, climate_stems):
    if climate_stems is None:
        return None
    stems = [four_pillars[pillar][0] for pillar in constant.natal_pillars]
    hidden_stems = [stem for pillar in constant.natal_pillars for stem in constant.hidden_stems(four_pillars[pillar][1])]
    natal_stems = set(stems + hidden_stems)
    return [stem in natal_stems for stem in climate_stems]

# 分析調候天干的透干及柱位
def analyse_climate_stem_visibility(four_pillars, climate_stems):
    if climate_stems is None:
        return None
    positions = [[pillar for pillar in constant.natal_pillars if four_pillars[pillar][0] == stem] for stem in climate_stems]
    return {
        "天干柱位": positions,
        "天干存在": [bool(position) for position in positions],
        "透干": [any(pillar != "day" for pillar in position) for position in positions],
        "透月干": ["month" in position for position in positions]
    }

# 分析調候天干的藏干位置及通根情況
def analyse_climate_stem_roots(four_pillars, climate_stems):
    if climate_stems is None:
        return None
    hidden_stems = [constant.hidden_stems(four_pillars[pillar][1]) for pillar in constant.natal_pillars]
    hidden_elements = [[constant.stems_elements(stem) for stem in stems] for stems in hidden_stems]
    hidden_positions = []
    root_positions = []
    root_levels = []
    main_qi_positions = []
    for stem in climate_stems:
        element = constant.stems_elements(stem)
        hidden_positions.append([pillar for pillar, stems in zip(constant.natal_pillars, hidden_stems) if stem in stems])
        root_positions.append([pillar for pillar, elements in zip(constant.natal_pillars, hidden_elements) if element in elements])
        root_levels.append([3 - elements.index(element) if element in elements else 0 for elements in hidden_elements])
        main_qi_positions.append([pillar for pillar, elements in zip(constant.natal_pillars, hidden_elements) if elements[0] == element])
    return {
        "藏干柱位": hidden_positions,
        "藏干存在": [bool(position) for position in hidden_positions],
        "通根柱位": root_positions,
        "通根": [bool(position) for position in root_positions],
        "通根層級": root_levels,
        "本氣根柱位": main_qi_positions,
        "月支通根": ["month" in position for position in root_positions]
    }


# 分析調候天干的透藏偏好是否得到滿足
def analyse_climate_preferences(four_pillars, preferences):
    results = []
    for preference_type, stems in preferences:
        if preference_type == "visible":
            visibility = analyse_climate_stem_visibility(four_pillars, stems)
            matched = visibility["透干"]
        elif preference_type == "hidden":
            roots = analyse_climate_stem_roots(four_pillars, stems)
            matched = roots["藏干存在"]
        else:
            raise ValueError("Invalid climate preference type")
        results.append({"偏好類型": preference_type, "調候天干": list(stems), "偏好匹配": matched})
    return results


# 判斷調候特殊條件是否成立
def evaluate_climate_condition(four_pillars, condition, birth_datetime = None, excessive_elements = None, excessive_stems = None):
    condition_type, condition_value = condition
    if condition_type == "element_excess":
        if excessive_elements is None:
            return None
        return condition_value in excessive_elements
    if condition_type == "stem_excess":
        if excessive_stems is None:
            return None
        return condition_value in excessive_stems
    if condition_type in ("stem_present", "stem_absent"):
        present = analyse_climate_stem_presence(
            four_pillars, [condition_value])[0]
        return present if condition_type == "stem_present" else not present
    if condition_type in ("before_solar_term", "on_or_after_solar_term"):
        if birth_datetime is None:
            return None
        interval = pa_tzu_calendar.get_month_term_interval(birth_datetime)
        if interval["月支"] != four_pillars["month"][1]:
            raise ValueError("Month branch does not match birth datetime")
        start_datetime = interval["起始時間"]
        end_datetime = interval["結束時間"]
        _, term_datetime = pa_tzu_calendar.get_nearest_solar_term(start_datetime, 1, [condition_value])
        if not start_datetime <= term_datetime < end_datetime:
            raise ValueError("Climate condition solar term outside monthly interval")
        if condition_type == "before_solar_term":
            return birth_datetime < term_datetime
        return birth_datetime >= term_datetime
    raise ValueError("Invalid climate condition type")


# 分析所有已記錄的調候特殊條件
def analyse_climate_conditional_rules(four_pillars, conditional_rules, birth_datetime = None, excessive_elements = None, excessive_stems = None):
    results = []
    for rule in conditional_rules:
        condition = rule["condition"]
        action_type, action_stems = rule["action"]
        satisfied = evaluate_climate_condition(four_pillars, condition, birth_datetime, excessive_elements, excessive_stems)
        results.append({"條件": condition, "操作": (action_type, list(action_stems)), "條件成立": satisfied})
    return results


# 分析已觸發及尚未確定的調候調整規則
def analyse_climate_adjustments(conditional_results):
    return {
        "已觸發操作": [result["操作"] for result in conditional_results if result["條件成立"] is True],
        "未觸發操作": [result["操作"] for result in conditional_results if result["條件成立"] is False],
        "待確定操作": [result["操作"] for result in conditional_results if result["條件成立"] is None]
    }

# 分析候選調候天干與原局天干的五行關係
def analyse_climate_stem_relations(four_pillars, climate_stems):
    if climate_stems is None:
        return None
    natal_stems = [four_pillars[pillar][0] for pillar in constant.natal_pillars]
    relations = [[rules.element_relation(constant.stems_elements(stem), constant.stems_elements(natal_stem))for natal_stem in natal_stems] for stem in climate_stems]
    return {
        "五行關係": relations,
        "五行作用": [[constant.five_element_actions[relation + 2] for relation in row] for row in relations],
        "生扶柱位": [[pillar for pillar, relation in zip(constant.natal_pillars, row) if relation in (-1, 0)]for row in relations],
        "受剋柱位": [[pillar for pillar, relation in zip(constant.natal_pillars, row) if relation == -2] for row in relations],
        "洩耗柱位": [[pillar for pillar, relation in zip(constant.natal_pillars, row) if relation in (1, 2)] for row in relations]
    }


# 分析候選調候天干的潛在天干五合關係
def analyse_climate_stem_combinations(four_pillars, climate_stems):
    if climate_stems is None:
        return None
    natal_stems = [four_pillars[pillar][0] for pillar in constant.natal_pillars]
    combination_positions = []
    combination_elements = []
    for stem in climate_stems:
        index = constant.ten_stems.index(stem)
        matched = [pillar for pillar, natal_stem in zip(constant.natal_pillars, natal_stems) if abs(index - constant.ten_stems.index(natal_stem)) == 5]
        combination_positions.append(matched)
        combination_elements.append(constant.five_elements[(index % 5 + 2) % 5] if matched else None)
    return {"潛在五合柱位": combination_positions, "潛在合化五行": combination_elements}


# 整合指定調候天干列表的分析結果
def analyse_climate_stems(four_pillars, climate_stems):
    if climate_stems is None:
        return None
    return {
        "調候天干": list(climate_stems),
        "存在性": analyse_climate_stem_presence(four_pillars, climate_stems),
        "透干分析": analyse_climate_stem_visibility(four_pillars, climate_stems),
        "藏干通根分析": analyse_climate_stem_roots(four_pillars, climate_stems),
        "五行關係分析": analyse_climate_stem_relations(four_pillars, climate_stems),
        "潛在五合分析": analyse_climate_stem_combinations(four_pillars, climate_stems)
    }

# 整合原局調候分析
def analyse_climate_regulation(four_pillars, birth_datetime = None, regulation_system = None, excessive_elements = None, excessive_stems = None):
    day_stem = four_pillars["day"][0]
    month_branch = four_pillars["month"][1]
    results = analyse_climate_regulation_rules(day_stem, month_branch, regulation_system)
    results["調候主要取用分析"] = analyse_climate_stems(four_pillars, results["調候主要取用"])
    results["調候輔助取用分析"] = analyse_climate_stems(four_pillars, results["調候輔助取用"])
    results["調候位置偏好分析"] = analyse_climate_preferences(four_pillars, results["調候位置偏好"])
    conditional_results = analyse_climate_conditional_rules(four_pillars, results["調候特殊條件"], birth_datetime, excessive_elements, excessive_stems)
    results["調候特殊條件分析"] = conditional_results
    results["調候調整分析"] = analyse_climate_adjustments(conditional_results)
    return results

########## /////----------季節綜合分析----------///// ##########
# 整合人元司令、寒暖燥濕及調候分析
def analyse_seasonal(four_pillars, birth_datetime, command_system = None, regulation_system = None, excessive_elements = None, excessive_stems = None):
    command_results = analyse_command(four_pillars, birth_datetime, command_system)
    command = "".join(command_results["司令符號"])
    climate_results = analyse_climate(four_pillars, command)
    regulation_results = analyse_climate_regulation(four_pillars, birth_datetime, regulation_system, excessive_elements, excessive_stems)
    return {
        "人元司令": command_results,
        "寒暖燥濕": climate_results,
        "調候": regulation_results
    }


########## /////----------歲運季節分析----------///// ##########
# 分析單柱干支的寒暖燥濕
def analyse_period_climate(period_pillar):
    stem, branch = period_pillar
    return {
        "天干寒暖": seasonal_rules.stem_thermal_state(stem),
        "天干燥濕": seasonal_rules.stem_moisture_state(stem),
        "地支寒暖": seasonal_rules.branch_thermal_state(branch),
        "地支燥濕": seasonal_rules.branch_moisture_state(branch)
    }

# 分析歲運干支對原局人元司令的作用
def analyse_period_command(period_pillar, command):
    stem, branch = period_pillar
    symbols = command["司令符號"]
    elements = command["司令五行"]
    stem_element = constant.stems_elements(stem)
    branch_element = constant.branches_elements(branch)
    stem_relations = [rules.element_relation(element, stem_element) for element in elements]
    branch_relations = [rules.element_relation(element, branch_element) for element in elements]
    results = {
        "司令符號": list(symbols),
        "司令五行": list(elements),
        "司令天干匹配": [symbol == stem if symbol in constant.ten_stems else None for symbol in symbols],
        "司令天干五行關係": stem_relations,
        "司令地支五行關係": branch_relations,
        "司令天干五行作用": [constant.five_element_actions[r + 2] for r in stem_relations],
        "司令地支五行作用": [constant.five_element_actions[r + 2] for r in branch_relations],
        "司令天干生扶": [r in (-1, 0) for r in stem_relations],
        "司令地支生扶": [r in (-1, 0) for r in branch_relations]
    }
    results.update(analyse_command_hidden_stems(branch, "".join(symbols)))
    return results

# 分析歲運干支對指定調候天干的作用
def analyse_period_climate_stems(period_pillar, climate_stems):
    if climate_stems is None:
        return None
    stem, branch = period_pillar
    stem_element = constant.stems_elements(stem)
    branch_element = constant.branches_elements(branch)
    hidden_stems = constant.hidden_stems(branch)
    hidden_elements = [constant.stems_elements(s) for s in hidden_stems]
    elements = [constant.stems_elements(s) for s in climate_stems]
    visible = [s == stem for s in climate_stems]
    hidden = [s in hidden_stems for s in climate_stems]
    stem_relations = [rules.element_relation(e, stem_element) for e in elements]
    branch_relations = [rules.element_relation(e, branch_element) for e in elements]
    combination_matches = [abs(constant.ten_stems.index(s) - constant.ten_stems.index(stem)) == 5 for s in climate_stems]
    return {
        "調候天干": list(climate_stems),
        "存在性": [v or h for v, h in zip(visible, hidden)],
        "透干": visible,
        "藏干存在": hidden,
        "通根": [e in hidden_elements for e in elements],
        "通根層級": [3 - hidden_elements.index(e) if e in hidden_elements else 0 for e in elements],
        "本氣通根": [e == hidden_elements[0] for e in elements],
        "天干五行關係": stem_relations,
        "地支五行關係": branch_relations,
        "天干生扶": [r in (-1, 0) for r in stem_relations],
        "地支生扶": [r in (-1, 0) for r in branch_relations],
        "潛在五合": combination_matches,
        "潛在合化五行": [constant.five_elements[(constant.ten_stems.index(s) % 5 + 2) % 5] if matched else None for s, matched in zip(climate_stems, combination_matches)]
    }

# 分析歲運對原局調候取用及位置偏好的補充
def analyse_period_climate_regulation(period_pillar, regulation):
    results = {}
    results["調候主要取用分析"] = analyse_period_climate_stems(period_pillar, regulation["調候主要取用"])
    results["調候輔助取用分析"] = analyse_period_climate_stems(period_pillar, regulation["調候輔助取用"])
    preferences = []
    for preference_type, stems in regulation["調候位置偏好"]:
        analysis = analyse_period_climate_stems(period_pillar, stems)
        if preference_type == "visible":
            matched = analysis["透干"]
        elif preference_type == "hidden":
            matched = analysis["藏干存在"]
        else:
            raise ValueError("Invalid climate preference type")
        preferences.append({"偏好類型": preference_type, "調候天干": list(stems), "偏好匹配": matched})
    results["調候位置偏好分析"] = preferences
    return results

# 整合單柱歲運季節分析
def analyse_period_seasonal(period_pillar, natal_seasonal):
    return {
        "人元司令": analyse_period_command(period_pillar, natal_seasonal["人元司令"]),
        "寒暖燥濕": analyse_period_climate(period_pillar),
        "調候": analyse_period_climate_regulation(period_pillar, natal_seasonal["調候"])
    }

########## /////----------歲運季節交互分析----------///// ##########
# 分析大運及流年寒暖燥濕的相對關係
def analyse_interaction_climate(luck_pillar, annual_pillar):
    luck = analyse_period_climate(luck_pillar)
    annual = analyse_period_climate(annual_pillar)
    results = {}
    for position in ["天干", "地支"]:
        for dimension, states in [("寒暖", seasonal_rules.thermal_states), ("燥濕", seasonal_rules.moisture_states)]:
            key = position + dimension
            luck_index = states.index(luck[key])
            annual_index = states.index(annual[key])
            results[key] = {
                "大運": luck[key],
                "流年": annual[key],
                "狀態一致": luck_index == annual_index,
                "狀態相反": (luck_index - 2) * (annual_index - 2) < 0
            }
    return results

# 分析大運及流年對原局人元司令的共同作用
def analyse_interaction_command(luck_command, annual_command):
    results = {}
    results["司令符號"] = list(luck_command["司令符號"])
    for position in ["天干", "地支"]:
        luck_relations = luck_command[f"司令{position}五行關係"]
        annual_relations = annual_command[f"司令{position}五行關係"]
        results[f"司令{position}共同生扶"] = [l in (-1, 0) and a in (-1, 0) for l, a in zip(luck_relations, annual_relations)]
        results[f"司令{position}共同受剋"] = [l == -2 and a == -2 for l, a in zip(luck_relations, annual_relations)]
        results[f"司令{position}生扶方向一致"] = [(l in (-1, 0)) == (a in (-1, 0)) for l, a in zip(luck_relations, annual_relations)]
    return results

# 分析大運及流年對調候天干的共同補充
def analyse_interaction_climate_stems(luck_analysis, annual_analysis):
    if luck_analysis is None or annual_analysis is None:
        return None
    stems = luck_analysis["調候天干"]
    if stems != annual_analysis["調候天干"]:
        raise ValueError("Inconsistent climate regulation stems")
    results = {"調候天干": list(stems)}
    for key in ["存在性", "透干", "藏干存在", "通根", "本氣通根"]:
        results[f"歲運共同{key}"] = [l and a for l, a in zip(luck_analysis[key], annual_analysis[key])]
        results[f"歲運綜合{key}"] = [l or a for l, a in zip(luck_analysis[key], annual_analysis[key])]
    results["大運透干流年通根"] = [visible and root for visible, root in zip(luck_analysis["透干"], annual_analysis["通根"])]
    results["流年透干大運通根"] = [visible and root for visible, root in zip(annual_analysis["透干"], luck_analysis["通根"])]
    return results

# 整合主要及輔助調候天干的歲運交互分析
def analyse_interaction_climate_regulation(luck_regulation, annual_regulation):
    results = {}
    for key in ["調候主要取用分析", "調候輔助取用分析"]:
        results[key] = analyse_interaction_climate_stems(luck_regulation[key], annual_regulation[key])
    return results

# 整合大運及流年的季節交互分析
def analyse_interaction_seasonal(luck_pillar, annual_pillar, luck_seasonal, annual_seasonal):
    return {
        "人元司令": analyse_interaction_command(luck_seasonal["人元司令"], annual_seasonal["人元司令"]),
        "寒暖燥濕": analyse_interaction_climate(luck_pillar, annual_pillar),
        "調候": analyse_interaction_climate_regulation(luck_seasonal["調候"], annual_seasonal["調候"])
    }

