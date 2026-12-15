import numpy as np
import constant
import seasonal_rules
import evaluation_utils

########## /////----------人元司令評估----------///// ##########
# 時間分布
# A: Command stage matrix, shape = (m, n); p: Normalised stage duration vector, shape = (m,)
# q = A.T @ p: Command symbol temporal coverage
# 聯合司令視為完整階段, 不拆分其時間比例
def evaluate_command_distribution(distribution):
    results = {}
    symbols = list(constant.ten_stems) + list(seasonal_rules.command_special_elements)
    stages = np.asarray(distribution["司令階段"])
    durations = evaluation_utils.validate_nonnegative_vector(distribution["時間比例"])
    ########## Validation ##########
    if stages.shape != (len(durations), len(symbols)):
        raise ValueError("Invalid command stage matrix shape")
    if not evaluation_utils.is_binary(stages):
        raise ValueError("Command stage matrix must be binary")
    if len(durations) == 0 or np.any(durations <= 0):
        raise ValueError("Command stage durations must be positive")
    if np.any(np.sum(stages, axis = 1) == 0):
        raise ValueError("Command stages must contain at least one symbol")
    if not np.isclose(np.sum(durations), 1.0):
        raise ValueError("Command duration ratios must sum to one")
    ########## Stage Distribution ##########
    statistics = evaluation_utils.evaluate_distribution(durations)
    ratios = statistics["比例"]
    ########## Symbol Coverage ##########
    coverage = stages.T @ ratios
    ########## Dominant Stages and Symbols ##########
    dominant_stage_indices = np.flatnonzero(np.isclose(ratios, np.max(ratios)))
    dominant_symbol_indices = np.flatnonzero(np.isclose(coverage, np.max(coverage)))
    ########## Results ##########
    results["司令階段數量"] = len(durations)
    results["司令階段矩陣"] = stages.astype(int)
    results["司令時間比例"] = ratios
    results["司令時間集中度"] = statistics["集中度"]
    results["司令時間信息熵"] = statistics["信息熵"]
    results["司令符號順序"] = symbols
    results["司令符號時間覆蓋率"] = coverage
    results["司令符號種類數量"] = int(np.count_nonzero(coverage))
    results["主要司令階段"] = [[symbol for symbol, active in zip(symbols, stages[i]) if active] for i in dominant_stage_indices]
    results["主要司令符號"] = [symbols[i] for i in dominant_symbol_indices]
    return results

# 原局人元司令評估
def evaluate_natal_command(command):
    results = {}
    results["司令時間分布"] = evaluate_command_distribution(command["司令時間分布"])
    results["月令進度"] = float(command["月令進度"])
    results["司令五行關係"] = (evaluation_utils.evaluate_element_relations(command["司令五行關係"]))
    results["司令透干評估"] = {
        "透干": evaluation_utils.evaluate_masked_binary(command["司令透干"]),
        "透月干": evaluation_utils.evaluate_masked_binary(command["司令透月干"])
    }
    results["司令根氣評估"] = {
        "藏干匹配": evaluation_utils.evaluate_masked_binary(command["司令藏干匹配"]),
        "藏干五行匹配": evaluation_utils.evaluate_masked_binary(command["司令藏干五行匹配"]),
        "本氣匹配": evaluation_utils.evaluate_masked_binary(command["司令本氣匹配"])
    }
    results["司令生扶評估"] = (evaluation_utils.evaluate_masked_binary(command["司令生扶"]))
    results["月支生扶"] = int(command["月支生扶"])
    results["司令月支生扶一致性"] = (evaluation_utils.evaluate_masked_binary(command["司令月支生扶一致"]))
    return results

# 歲運人元司令評估
def evaluate_period_command(command):
    results = {}
    results["司令天干五行關係"] = (evaluation_utils.evaluate_element_relations(command["司令天干五行關係"]))
    results["司令地支五行關係"] = (evaluation_utils.evaluate_element_relations(command["司令地支五行關係"]))
    results["司令天干匹配評估"] = (evaluation_utils.evaluate_masked_binary(command["司令天干匹配"]))
    results["司令根氣評估"] = {
        "藏干匹配": evaluation_utils.evaluate_masked_binary(command["司令藏干匹配"]),
        "藏干五行匹配": evaluation_utils.evaluate_masked_binary(command["司令藏干五行匹配"]),
        "本氣匹配": evaluation_utils.evaluate_masked_binary(command["司令本氣匹配"])
    }
    results["司令天干生扶評估"] = (evaluation_utils.evaluate_masked_binary(command["司令天干生扶"]))
    results["司令地支生扶評估"] = (evaluation_utils.evaluate_masked_binary(command["司令地支生扶"]))
    return results

# 歲運人元司令交互評估
def evaluate_interaction_command(command):
    results = {}
    for position in ["天干", "地支"]:
        results[position] = {}
        for relation in ["共同生扶", "共同受剋", "生扶方向一致"]:
            key = f"司令{position}{relation}"
            results[position][relation] = (evaluation_utils.evaluate_masked_binary(command[key]))
    return results

########## /////----------寒暖燥濕評估----------///// ##########
# 狀態分布
# Discrete climatic state space: S = {-2, -1, 0, 1, 2}
# Invalid states are excluded using the validity mask
def evaluate_climate_distribution(values, valid):
    results = {}
    values = np.asarray(values)
    valid = np.asarray(valid)
    ########## Validation ##########
    if values.ndim != 1 or values.shape != valid.shape:
        raise ValueError("Invalid climatic vector shape")
    if not evaluation_utils.is_binary(valid):
        raise ValueError("Invalid climatic validity mask")
    states = np.arange(-2, 3)
    valid_values = values[valid == 1]
    if not evaluation_utils.is_five_state(valid_values):
        raise ValueError("Invalid climatic state")
    ########## State Distribution ##########
    counts = np.array([np.count_nonzero(valid_values == state) for state in states], dtype = int)
    statistics = evaluation_utils.evaluate_distribution(counts)
    ratios = statistics["比例"]
    total = len(values)
    valid_count = len(valid_values)
    dominant_states = (states[counts == np.max(counts)].tolist() if valid_count > 0 else [])
    ########## Results ##########
    results["狀態順序"] = states
    results["總數量"] = total
    results["有效數量"] = valid_count
    results["未知數量"] = total - valid_count
    results["有效比例"] = (float(valid_count / total) if total > 0 else None)
    results["狀態數量"] = counts
    results["狀態比例"] = ratios
    results["狀態集中度"] = statistics["集中度"]
    results["狀態信息熵"] = statistics["信息熵"]
    results["主要狀態"] = dominant_states
    ########## Directional Distribution ##########
    results["負向比例"] = (float(ratios[0] + ratios[1]) if ratios is not None else None)
    results["中和比例"] = (float(ratios[2]) if ratios is not None else None)
    results["正向比例"] = (float(ratios[3] + ratios[4]) if ratios is not None else None)
    results["極端狀態比例"] = (float(ratios[0] + ratios[4]) if ratios is not None else None)
    return results

# 寒暖燥濕偏離程度評估
# Discrete ordinal state space: S = {-2, -1, 0, 1, 2}
# Population variance: Var(X) = E[X^2] - E[X]^2
# All normalised indices are based on ordinal codes
def evaluate_climate_deviation(distribution):
    results = {
        "平均狀態": None,
        "一階絕對矩": None,
        "二階矩": None,
        "方差": None,
        "標準差": None,
        "方向性偏離": None,
        "絕對偏離": None,
        "均方根偏離": None,
        "離散程度": None,
        "正負抵消程度": None
    }
    ratios = distribution["狀態比例"]
    if ratios is None:
        return results
    ########## Validation ##########
    states = np.arange(-2, 3, dtype = float)
    ratios = evaluation_utils.validate_nonnegative_vector(ratios)
    if ratios.shape != states.shape:
        raise ValueError("Invalid climatic distribution shape")
    if not np.isclose(np.sum(ratios), 1.0):
        raise ValueError("Climatic state ratios must sum to one")
    ratios = ratios / np.sum(ratios)
    ########## Statistical Moments ##########
    mean = float(np.dot(states, ratios))
    absolute_moment = float(np.dot(np.abs(states), ratios))
    second_moment = float(np.dot(states ** 2, ratios))
    variance = max(0.0, second_moment - mean ** 2)
    std = float(np.sqrt(variance))
    ########## Normalised Deviation ##########
    directional = mean / 2.0
    absolute = absolute_moment / 2.0
    rms = float(np.sqrt(second_moment) / 2.0)
    dispersion = std / 2.0
    cancellation = max(0.0, absolute - abs(directional))
    ########## Results ##########
    results["平均狀態"] = mean
    results["一階絕對矩"] = absolute_moment
    results["二階矩"] = second_moment
    results["方差"] = variance
    results["標準差"] = std
    results["方向性偏離"] = directional
    results["絕對偏離"] = absolute
    results["均方根偏離"] = rms
    results["離散程度"] = dispersion
    results["正負抵消程度"] = cancellation
    return results

# 寒暖燥濕矩陣評估
# Climatic matrix C, shape = (2, n) ; Row 0: Thermal states; Row 1: Moisture states
# Validity matrix M, shape = (2, n)
def evaluate_climate_matrix(climate):
    results = {}
    matrix = np.asarray(climate["矩陣"])
    valid = np.asarray(climate["有效"])
    ########## Validation ##########
    if matrix.ndim != 2 or matrix.shape[0] != 2:
        raise ValueError("Invalid climatic matrix shape")
    if valid.shape != matrix.shape:
        raise ValueError("Invalid climatic validity matrix shape")
    ########## Individual Dimension Evaluation ##########
    dimensions = ["寒暖", "燥濕"]
    for i, dimension in enumerate(dimensions):
        distribution = evaluate_climate_distribution(matrix[i], valid[i])
        deviation = evaluate_climate_deviation(distribution)
        results[dimension] = {"狀態分布": distribution, "偏離程度": deviation}
    ########## Climatic Vectors ##########
    deviation_types = ["平均狀態", "方向性偏離", "絕對偏離", "均方根偏離", "離散程度", "正負抵消程度"]
    for deviation_type in deviation_types:
        values = [results[dimension]["偏離程度"][deviation_type] for dimension in dimensions]
        results[f"{deviation_type}向量"] = {
            "向量": np.array([value if value is not None else 0.0 for value in values], dtype = float),
            "有效": np.array([int(value is not None) for value in values], dtype = int)
        }
    ########## Matrix Information ##########
    results["氣候維度順序"] = dimensions
    results["氣候矩陣"] = matrix
    results["有效矩陣"] = valid.astype(int)
    results["特徵數量"] = matrix.shape[1]
    return results


# 原局寒暖燥濕評估
# Background layer: Monthly climatic state
# Structural layer: Natal stems and branches
# Command layer: Active monthly command
# Baseline climatic matrix: C_0 = [C_s | C_b]
# 月令及司令獨立保留, 避免與月支重複計算
def evaluate_natal_climate(climate):
    results = {}
    ########## Individual Climatic Sources ##########
    for source in ["月令", "天干", "地支", "司令"]:
        results[source] = evaluate_climate_matrix(climate[source])
    ########## Matrix Extraction ##########
    stem_matrix = results["天干"]["氣候矩陣"]
    branch_matrix = results["地支"]["氣候矩陣"]
    stem_valid = results["天干"]["有效矩陣"]
    branch_valid = results["地支"]["有效矩陣"]
    ########## Validation ##########
    n = len(constant.natal_pillars)
    if stem_matrix.shape != (2, n):
        raise ValueError("Invalid natal stem climatic matrix")
    if branch_matrix.shape != (2, n):
        raise ValueError("Invalid natal branch climatic matrix")
    if results["月令"]["氣候矩陣"].shape != (2, 1):
        raise ValueError("Invalid monthly climatic matrix")
    ########## Baseline Climatic Matrix ##########
    baseline_matrix = np.concatenate([stem_matrix, branch_matrix], axis = 1)
    baseline_valid = np.concatenate([stem_valid, branch_valid], axis = 1)
    ########## Baseline Evaluation ##########
    results["原局基準氣候"] = evaluate_climate_matrix({"矩陣": baseline_matrix, "有效": baseline_valid})
    ########## Column Information ##########
    results["原局基準氣候"]["柱位順序"] = (list(constant.natal_pillars) * 2)
    results["原局基準氣候"]["干支順序"] = (["天干"] * n + ["地支"] * n)
    return results

# 寒暖燥濕擾動評估
# Baseline–Perturbation Model n_eff = n_0 + weight * n_P
# Superposition is performed on non-negative state counts
def evaluate_climate_perturbation(baseline, perturbation, weight):
    results = {}
    ########## Distribution Perturbation ##########
    distribution = evaluation_utils.evaluate_distribution_perturbation(baseline["狀態數量"], perturbation["狀態數量"], weight)
    results["分布擾動"] = distribution
    ########## Climatic Deviation ##########
    states = {"原始": distribution["原始比例"], "擾動": distribution["擾動比例"], "有效": distribution["有效比例"]}
    deviations = {name: evaluate_climate_deviation({"狀態比例": ratios}) for name, ratios in states.items()}
    ########## Deviation Changes ##########
    delta = {key: (deviations["有效"][key] - deviations["原始"][key] if deviations["有效"][key] is not None and deviations["原始"][key] is not None else None) for key in deviations["原始"]}
    deviations["變化"] = delta
    results["偏離程度"] = deviations
    return results

# 歲運寒暖燥濕評估
# Period climatic matrix: C_P = [C_s | C_b]
# Applicable to both luck and annual pillars
def evaluate_period_climate(natal_climate, period_climate, weight = 1.0):
    results = {}
    ########## Individual Climatic Sources ##########
    for source in ["天干", "地支"]:
        results[source] = evaluate_climate_matrix(period_climate[source])
    ########## Matrix Extraction ##########
    stem_matrix = results["天干"]["氣候矩陣"]
    branch_matrix = results["地支"]["氣候矩陣"]
    stem_valid = results["天干"]["有效矩陣"]
    branch_valid = results["地支"]["有效矩陣"]
    ########## Validation ##########
    if stem_matrix.shape != (2, 1):
        raise ValueError("Invalid period stem climatic matrix")
    if branch_matrix.shape != (2, 1):
        raise ValueError("Invalid period branch climatic matrix")
    ########## Period Climatic Matrix ##########
    period_matrix = np.concatenate([stem_matrix, branch_matrix], axis = 1)
    period_valid = np.concatenate([stem_valid, branch_valid], axis = 1)
    results["歲運氣候"] = evaluate_climate_matrix({"矩陣": period_matrix, "有效": period_valid})
    results["歲運氣候"]["干支順序"] = ["天干", "地支"]
    ########## Baseline Climatic State ##########
    baseline = natal_climate["原局基準氣候"]
    perturbation = results["歲運氣候"]
    ########## Climatic Perturbation ##########
    results["權重"] = weight
    results["氣候擾動"] = {}
    for dimension in ["寒暖", "燥濕"]:
        results["氣候擾動"][dimension] = (evaluate_climate_perturbation(baseline[dimension]["狀態分布"], perturbation[dimension]["狀態分布"], weight))
    return results

# 寒暖燥濕共同擾動評估
# Joint climatic superposition; n_eff = n_0 + lambda_L * n_L + lambda_A * n_A
# Non-additive changes arise from normalisation
# and nonlinear statistical measures
def evaluate_joint_climate_perturbation(luck, annual):
    results = {}
    luck_distribution = luck["分布擾動"]
    annual_distribution = annual["分布擾動"]
    ########## Baseline Consistency ##########
    baseline = luck_distribution["原始向量"]
    if not np.array_equal(baseline, annual_distribution["原始向量"]):
        raise ValueError("Inconsistent natal climatic baseline")
    ########## Weighted Increments ##########
    luck_increment = luck_distribution["加權增量"]
    annual_increment = annual_distribution["加權增量"]
    joint_increment = luck_increment + annual_increment
    joint_effective = baseline + joint_increment
    ########## Joint Distribution ##########
    joint_distribution = evaluation_utils.evaluate_distribution(joint_effective)
    joint_ratio = joint_distribution["比例"]
    results["歲運加權增量"] = joint_increment
    results["歲運有效向量"] = joint_effective
    results["歲運有效分布"] = joint_distribution
    results["比例變化"] = (evaluation_utils.evaluate_joint_changes(luck_distribution["原始比例"], luck_distribution["有效比例"], annual_distribution["有效比例"], joint_ratio))
    results["集中度變化"] = (evaluation_utils.evaluate_joint_changes(luck_distribution["集中度"]["原始"], luck_distribution["集中度"]["有效"], annual_distribution["集中度"]["有效"], joint_distribution["集中度"]))
    results["信息熵變化"] = (evaluation_utils.evaluate_joint_changes(luck_distribution["信息熵"]["原始"], luck_distribution["信息熵"]["有效"], annual_distribution["信息熵"]["有效"], joint_distribution["信息熵"]))
    results["歲運分布距離"] = (evaluation_utils.calculate_total_variation_distance(luck_distribution["原始比例"], joint_ratio, normalised = True))
    deviations = {
        "原局": luck["偏離程度"]["原始"],
        "原局大運": luck["偏離程度"]["有效"],
        "原局流年": annual["偏離程度"]["有效"],
        "歲運有效": evaluate_climate_deviation({"狀態比例": joint_ratio})
    }
    results["偏離程度"] = deviations
    results["偏離程度變化"] = {}
    for key in deviations["原局"]:
        results["偏離程度變化"][key] = (evaluation_utils.evaluate_joint_changes(deviations["原局"][key], deviations["原局大運"][key], deviations["原局流年"][key], deviations["歲運有效"][key]))
    return results

# 歲運寒暖燥濕交互評估
# Direct interaction between luck and annual climatic states
# Joint perturbation of the natal climatic distribution
def evaluate_interaction_climate(climate, luck_climate, annual_climate):
    results = {}
    ########## Direct Climatic Interaction ##########
    results["歲運狀態交互"] = {}
    for position in ["天干", "地支"]:
        for dimension in ["寒暖", "燥濕"]:
            key = position + dimension
            data = climate[key]
            states = data["歲運狀態"]
            results["歲運狀態交互"][key] = {"狀態分布": evaluate_climate_distribution(states["向量"], states["有效"]), "狀態一致": int(data["狀態一致"]), "狀態相反": int(data["狀態相反"])}
    ########## Joint Climatic Perturbation ##########
    results["歲運共同擾動"] = {}
    for dimension in ["寒暖", "燥濕"]:
        results["歲運共同擾動"][dimension] = (evaluate_joint_climate_perturbation(luck_climate["氣候擾動"][dimension], annual_climate["氣候擾動"][dimension]))
    return results


########## /////----------調候評估----------///// ##########
# 原局調候天干評估 
# Applicable to primary and secondary regulation stems
# Presence, visibility, rooting and elemental relations; No composite favourability score is introduced
def evaluate_natal_climate_stems(analysis):
    if analysis is None:
        return None
    results = {}
    positions = constant.natal_pillars
    results["調候天干"] = analysis["調候天干"]
    results["存在性評估"] = (evaluation_utils.evaluate_masked_binary(analysis["存在性"]))
    results["透干評估"] = {}
    for key in ["天干存在", "透干", "透月干"]:
        results["透干評估"][key] = (evaluation_utils.evaluate_masked_binary(analysis[key]))
    results["透干評估"]["天干柱位"] = (evaluation_utils.evaluate_position_matrix(analysis["天干柱位"], positions))
    results["通根評估"] = {}
    for key in ["藏干存在", "通根", "月支通根"]:
        results["通根評估"][key] = (evaluation_utils.evaluate_masked_binary(analysis[key]))
    for key in ["藏干柱位", "通根柱位", "本氣根柱位"]:
        results["通根評估"][key] = (evaluation_utils.evaluate_position_matrix(analysis[key], positions))
    root_levels = np.asarray(analysis["通根層級"])
    if root_levels.shape != (len(analysis["存在性"]["向量"]), len(positions)):
        raise ValueError("Invalid climate stem root matrix")
    if not evaluation_utils.is_root_level(root_levels):
        raise ValueError("Invalid climate stem root level")
    results["通根評估"]["通根層級"] = root_levels
    results["通根評估"]["各天干根氣總量"] = (np.sum(root_levels, axis = 1))
    results["通根評估"]["各柱位根氣總量"] = (np.sum(root_levels, axis = 0))
    results["通根評估"]["各天干最高根氣層級"] = (np.max(root_levels, axis = 1))
    relations = np.asarray(analysis["五行關係"])
    if relations.shape != root_levels.shape:
        raise ValueError("Invalid climate stem relation matrix")
    results["五行關係評估"] = {}
    results["五行關係評估"]["各天干五行關係"] = [evaluation_utils.evaluate_element_relations(row) for row in relations]
    results["五行關係評估"]["整體五行關係"] = (evaluation_utils.evaluate_element_relations(relations.ravel()))
    for key in ["生扶柱位", "受剋柱位", "洩耗柱位"]:
        results["五行關係評估"][key] = (evaluation_utils.evaluate_position_matrix(analysis[key], positions))
    results["潛在五合評估"] = {"潛在五合柱位": evaluation_utils.evaluate_position_matrix(analysis["潛在五合柱位"], positions), "潛在合化五行": analysis["潛在合化五行"]}
    return results

# 調候附加規則評估
# Preferences: preferred positions of regulation stems; Conditions: conditional adjustments to regulation rules
# Conditional actions are recorded but not applied
def evaluate_climate_rules(preferences, conditions):
    results = {}
    ########## Position Preferences ##########
    preference_results = []
    for preference in preferences:
        preference_results.append({
            "偏好類型": preference["偏好類型"],
            "調候天干": preference["調候天干"],
            "偏好匹配評估":evaluation_utils.evaluate_masked_binary(preference["偏好匹配"])
        })
    results["調候位置偏好"] = preference_results
    ########## Conditional Rules ##########
    condition_results = []
    triggered = []
    inactive = []
    pending = []
    for i, condition in enumerate(conditions):
        evaluation = evaluation_utils.evaluate_masked_binary(condition["條件成立"])
        if evaluation["總數量"] != 1:
            raise ValueError("Expected a single conditional state")
        ########## Condition Status ##########
        # -1: Unknown; 0: Inactive; 1: Triggered
        if evaluation["有效數量"] == 0:
            status = -1
            pending.append(i)
        elif evaluation["成立數量"] == 1:
            status = 1
            triggered.append(i)
        else:
            status = 0
            inactive.append(i)
        ########## Conditional Evaluation ##########
        condition_results.append({
            "條件類型": condition["條件類型"],
            "條件參數": condition["條件參數"],
            "操作類型": condition["操作類型"],
            "操作天干": condition["操作天干"],
            "條件成立評估": evaluation,
            "條件狀態": status
        })
    results["調候特殊條件"] = condition_results
    ########## Conditional Rule Summary ##########
    total = len(conditions)
    valid_count = len(triggered) + len(inactive)
    results["調候條件統計"] = {
        "條件總數量": total,
        "有效條件數量": valid_count,
        "已觸發數量": len(triggered),
        "未觸發數量": len(inactive),
        "待確定數量": len(pending),
        "條件觸發比例": (float(len(triggered) / valid_count) if valid_count > 0 else None),
        "條件有效比例": (float(valid_count / total) if total > 0 else None)
    }
    ########## Conditional Action Classification ##########
    results["調候調整評估"] = {
        "已觸發操作": [condition_results[i] for i in triggered],
        "未觸發操作": [condition_results[i] for i in inactive],
        "待確定操作": [condition_results[i] for i in pending]
    }
    return results

# 原局調候評估
# Primary and secondary regulation stems are evaluated separately
# Conditional actions are recorded without modifying the original rules
def evaluate_natal_climate_regulation(regulation):
    results = {}
    results["調候主要取用"] = regulation["調候主要取用"]
    results["調候輔助取用"] = regulation["調候輔助取用"]
    for key in ["調候主要取用分析", "調候輔助取用分析"]:
        results[key] = evaluate_natal_climate_stems(regulation[key])
    results.update(evaluate_climate_rules(regulation["調候位置偏好"], regulation["調候特殊條件"]))
    return results

# 歲運調候天干評估
# Applicable to both luck and annual pillars
# Primary and secondary regulation stems are evaluated separately
def evaluate_period_climate_stems(analysis):
    if analysis is None:
        return None
    results = {}
    results["調候天干"] = analysis["調候天干"]
    results["存在性評估"] = (evaluation_utils.evaluate_masked_binary(analysis["存在性"]))
    results["透干評估"] = (evaluation_utils.evaluate_masked_binary(analysis["透干"]))
    results["通根評估"] = {}
    for key in ["藏干存在", "通根", "本氣通根"]:
        results["通根評估"][key] = (evaluation_utils.evaluate_masked_binary(analysis[key]))
    root_levels = np.asarray(analysis["通根層級"]["向量"])
    root_valid = np.asarray(analysis["通根層級"]["有效"])
    if root_levels.ndim != 1 or root_levels.shape != root_valid.shape:
        raise ValueError("Invalid period climate stem root vector")
    if not evaluation_utils.is_binary(root_valid):
        raise ValueError("Invalid root validity mask")
    valid_levels = root_levels[root_valid == 1]
    if not evaluation_utils.is_root_level(valid_levels):
        raise ValueError("Invalid climate stem root level")
    results["通根評估"]["通根層級"] = {"向量": root_levels, "有效": root_valid}
    results["通根評估"]["根氣總量"] = (int(np.sum(valid_levels)) if len(valid_levels) > 0 else None)
    results["通根評估"]["平均根氣層級"] = (float(np.mean(valid_levels)) if len(valid_levels) > 0 else None)
    results["通根評估"]["最高根氣層級"] = (int(np.max(valid_levels)) if len(valid_levels) > 0 else None)
    results["五行關係評估"] = {}
    for position in ["天干", "地支"]:
        results["五行關係評估"][f"{position}五行關係"] = (evaluation_utils.evaluate_element_relations(analysis[f"{position}五行關係"]))
        results["五行關係評估"][f"{position}生扶"] = (evaluation_utils.evaluate_masked_binary(analysis[f"{position}生扶"]))
    ########## Potential Combinations ##########
    results["潛在五合評估"] = {"潛在五合":evaluation_utils.evaluate_masked_binary(analysis["潛在五合"]), "潛在合化五行":analysis["潛在合化五行"]}
    return results

# 歲運調候評估
# Natal conditional rules are not re-evaluated at this stage
def evaluate_period_climate_regulation(regulation):
    results = {}
    ########## Regulation Stem Evaluation ##########
    for key in ["調候主要取用分析", "調候輔助取用分析"]:
        results[key] = evaluate_period_climate_stems(regulation[key])
    ########## Position Preference Evaluation ##########
    rules = evaluate_climate_rules(regulation["調候位置偏好"],[])
    results["調候位置偏好"] = rules["調候位置偏好"]
    return results

# 歲運調候天干交互評估
# Common, combined and complementary regulation effects
def evaluate_interaction_climate_stems(analysis):
    if analysis is None:
        return None
    results = {}
    results["調候天干"] = analysis["調候天干"]
    results["歲運共同評估"] = {}
    results["歲運綜合評估"] = {}
    for key in ["存在性", "透干", "藏干存在", "通根", "本氣通根"]:
        for prefix in ["歲運共同", "歲運綜合"]:
            results[f"{prefix}評估"][key] = (evaluation_utils.evaluate_masked_binary(analysis[prefix + key]))
    results["歲運互補評估"] = {}
    for key in ["大運透干流年通根", "流年透干大運通根"]:
        results["歲運互補評估"][key] = (evaluation_utils.evaluate_masked_binary(analysis[key]))
    return results

# 歲運調候交互評估
# Primary and secondary regulation interactions
def evaluate_interaction_climate_regulation(regulation):
    results = {}
    for key in ["調候主要取用分析", "調候輔助取用分析"]:
        results[key] = evaluate_interaction_climate_stems(regulation[key])
    return results

########## /////----------季節綜合評估----------///// ##########
# 原局季節評估
def evaluate_natal_seasonal(seasonal):
    if seasonal is None:
        return None
    results = {}
    results["人元司令"] = evaluate_natal_command(seasonal["人元司令"])
    results["寒暖燥濕"] = evaluate_natal_climate(seasonal["寒暖燥濕"])
    results["調候"] = evaluate_natal_climate_regulation(seasonal["調候"])
    return results

# 歲運季節評估
def evaluate_period_seasonal(natal_seasonal, period_seasonal, weight = 1.0):
    if period_seasonal is None:
        return None
    if natal_seasonal is None:
        raise ValueError("Missing natal seasonal evaluation")
    results = {}
    results["人元司令"] = evaluate_period_command(period_seasonal["人元司令"])
    results["寒暖燥濕"] = evaluate_period_climate(natal_seasonal["寒暖燥濕"], period_seasonal["寒暖燥濕"], weight)
    results["調候"] = evaluate_period_climate_regulation(period_seasonal["調候"])
    return results

# 歲運季節交互評估
def evaluate_interaction_seasonal(seasonal, luck_seasonal, annual_seasonal):
    if seasonal is None:
        return None
    if luck_seasonal is None or annual_seasonal is None:
        raise ValueError("Missing period seasonal evaluation")
    results = {}
    results["人元司令"] = evaluate_interaction_command(seasonal["人元司令"])
    results["寒暖燥濕"] = evaluate_interaction_climate(seasonal["寒暖燥濕"], luck_seasonal["寒暖燥濕"], annual_seasonal["寒暖燥濕"])
    results["調候"] = evaluate_interaction_climate_regulation(seasonal["調候"])
    return results
