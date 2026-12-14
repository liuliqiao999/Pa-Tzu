import numpy as np
import constant
import feature_vector
import evaluation_utils
import analysis_five_elements


########## /////----------歲運共同五行評估----------///// ##########
# Linear Superposition Model; F_eff = F_0 + lambda_L * F_L + lambda_A * F_A
# 明面五行及藏干五行順序：[木, 火, 土, 金, 水]
# 五行關係力量順序：[剋, 生, 扶, 洩, 耗]
# 歲運增量不包含原局力量, 不考慮合化引起的五行力量轉移
def evaluate_joint_elements(features, luck_evaluation, annual_evaluation):
    natal = features["原局"]["五行"]
    luck = luck_evaluation["五行評估"]
    annual = annual_evaluation["五行評估"]
    luck_weight = luck_evaluation["大運權重"]
    annual_weight = annual_evaluation["流年權重"]
    ########## Validation ##########
    if not np.isfinite(luck_weight) or luck_weight < 0:
        raise ValueError("Luck weight must be finite and non-negative")
    if not np.isfinite(annual_weight) or annual_weight < 0:
        raise ValueError("Annual weight must be finite and non-negative")
    ########## Joint Element Vectors ##########
    results = {"大運權重": luck_weight, "流年權重": annual_weight}
    vector_types = ["五行統計", "藏干五行統計", "五行關係力量"]
    for vector_type in vector_types:
        baseline = evaluation_utils.validate_nonnegative_vector(natal[vector_type])
        luck_vector = evaluation_utils.validate_nonnegative_vector(luck[vector_type])
        annual_vector = evaluation_utils.validate_nonnegative_vector(annual[vector_type])
        if not (baseline.shape == luck_vector.shape == annual_vector.shape == (5,)):
            raise ValueError("Expected five-dimensional element vectors")
        # Weighted increments
        luck_increment = luck_weight * luck_vector
        annual_increment = annual_weight * annual_vector
        joint_increment = luck_increment + annual_increment
        # Effective vectors
        luck_effective = baseline + luck_increment
        annual_effective = baseline + annual_increment
        joint_effective = baseline + joint_increment
        results[vector_type] = {
            "原局向量": baseline,
            "大運向量": luck_vector,
            "流年向量": annual_vector,
            "大運加權增量": luck_increment,
            "流年加權增量": annual_increment,
            "歲運加權增量": joint_increment,
            "原局大運有效向量": luck_effective,
            "原局流年有效向量": annual_effective,
            "歲運有效向量": joint_effective
        }
    ########## 歲運五行力量 ##########
    luck_strengths = evaluation_utils.validate_nonnegative_vector(luck["五行力量"])
    annual_strengths = evaluation_utils.validate_nonnegative_vector(annual["五行力量"])
    if not luck_strengths.shape == annual_strengths.shape == (5,):
        raise ValueError("Expected five-dimensional strength vectors")
    luck_increment = luck_weight * luck_strengths
    annual_increment = annual_weight * annual_strengths
    joint_strengths = luck_increment + annual_increment
    results["歲運五行力量"] = {
        "大運五行力量": luck_strengths,
        "流年五行力量": annual_strengths,
        "大運加權力量": luck_increment,
        "流年加權力量": annual_increment,
        "歲運加權力量": joint_strengths,
        "歲運總力量": float(np.sum(joint_strengths))
    }
    return results


########## /////----------歲運共同十神評估----------///// ##########
# Linear Superposition Model
# 十神向量：shape = (10,); 十神組別向量：shape = (5,)
# 十神組別順序：[比劫, 食傷, 財星, 官殺, 印星]; 五行關係順序：[官殺, 印星, 比劫, 食傷, 財星]
def evaluate_joint_ten_gods(features, luck_evaluation, annual_evaluation, joint_elements):
    natal = features["原局"]["十神"]
    luck = luck_evaluation["十神評估"]
    annual = annual_evaluation["十神評估"]
    luck_weight = joint_elements["大運權重"]
    annual_weight = joint_elements["流年權重"]
    ten_gods = constant.ten_gods
    groups = constant.ten_god_groups
    ########## Joint Ten God Vectors ##########
    results = {"大運權重": luck_weight, "流年權重": annual_weight}
    vector_types = ["十神數量", "十神力量"]
    for vector_type in vector_types:
        baseline = evaluation_utils.validate_nonnegative_vector(natal[vector_type])
        luck_vector = evaluation_utils.validate_nonnegative_vector(luck[vector_type])
        annual_vector = evaluation_utils.validate_nonnegative_vector(annual[vector_type])
        if not (baseline.shape == luck_vector.shape == annual_vector.shape == (len(ten_gods),)):
            raise ValueError("Invalid ten god vector shape")
        # Weighted increments
        luck_increment = luck_weight * luck_vector
        annual_increment = annual_weight * annual_vector
        joint_increment = luck_increment + annual_increment
        # Effective vectors
        luck_effective = baseline + luck_increment
        annual_effective = baseline + annual_increment
        joint_effective = baseline + joint_increment
        results[vector_type] = {
            "原局向量": baseline,
            "大運向量": luck_vector,
            "流年向量": annual_vector,
            "大運加權增量": luck_increment,
            "流年加權增量": annual_increment,
            "歲運加權增量": joint_increment,
            "原局大運有效向量": luck_effective,
            "原局流年有效向量": annual_effective,
            "歲運有效向量": joint_effective
        }
    ########## Ten God Group Mapping ##########
    group_counts = {}
    group_strengths = {}
    for key, vector in results["十神數量"].items():
        group_counts[key] = (vector.reshape(len(groups), 2).sum(axis = 1))
    for key, vector in results["十神力量"].items():
        group_strengths[key] = (vector.reshape(len(groups), 2).sum(axis = 1))
    results["十神組別數量"] = group_counts
    results["十神組別力量"] = group_strengths
    ########## Cross-validation ##########
    relation_order = [3, 4, 0, 1, 2]
    relation_strengths = joint_elements["五行關係力量"]
    for key, vector in group_strengths.items():
        mapped_strengths = vector[relation_order]
        if not np.allclose(mapped_strengths, relation_strengths[key], rtol = 1e-12, atol = 0.0):
            raise ValueError(f"Inconsistent ten god and element " f"relation strengths: {key}")
    return results

########## /////----------歲運共同喜忌評估----------///// ##########
# Favourability vector: [喜, 忌, 中性, 未定]
# Net strength: D = V_positive - V_negative
# Cancellation: Q = |D_L| + |D_A| - |D_L + D_A|
# Normalised cancellation: eta = Q / (|D_L| + |D_A|)
# 只評估歲運增量，不包含原局自身喜忌力量, 淨力量抵消不代表實際五行力量消失
def evaluate_joint_favourability(luck_evaluation, annual_evaluation, joint_elements):
    luck = luck_evaluation["喜忌評估"]
    annual = annual_evaluation["喜忌評估"]
    luck_weight = joint_elements["大運權重"]
    annual_weight = joint_elements["流年權重"]
    ########## Favourability Consistency ##########
    status = luck["喜忌判定狀態"]
    if status != annual["喜忌判定狀態"]:
        raise ValueError("Inconsistent favourability status")
    for key in ["喜用五行", "忌用五行"]:
        luck_elements = luck[key]
        annual_elements = annual[key]
        if luck_elements is None or annual_elements is None:
            consistent = (luck_elements is None and annual_elements is None)
        else:
            consistent = (set(luck_elements) == set(annual_elements))
        if not consistent:
            raise ValueError(f"Inconsistent favourability elements: {key}")
    ########## Joint Favourability Vector ##########
    luck_vector = evaluation_utils.validate_nonnegative_vector(luck["喜忌加權"])
    annual_vector = evaluation_utils.validate_nonnegative_vector(annual["喜忌加權"])
    if not luck_vector.shape == annual_vector.shape == (4,):
        raise ValueError("Invalid favourability vector shape")
    luck_increment = luck_weight * luck_vector
    annual_increment = annual_weight * annual_vector
    joint_vector = luck_increment + annual_increment
    if not np.all(np.isfinite(joint_vector)):
        raise ValueError("Non-finite joint favourability strengths")
    ########## Joint Favourability Strengths ##########
    favourable_strength = float(joint_vector[0])
    unfavourable_strength = float(joint_vector[1])
    neutral_strength = float(joint_vector[2])
    undetermined_strength = float(joint_vector[3])
    total = float(np.sum(joint_vector))
    if not np.isfinite(total):
        raise ValueError("Non-finite total favourability strength")
    determined = favourable_strength + unfavourable_strength
    ratios = (joint_vector / total if total > 0 else None)
    ########## Cross-validation ##########
    expected_total = joint_elements["歲運五行力量"]["歲運總力量"]
    if not np.isclose(total, expected_total, rtol = 1e-12, atol = 0.0):
        raise ValueError("Inconsistent joint favourability strengths")
    ########## Favourability Scores ##########
    difference = favourable_strength - unfavourable_strength
    identifiable = status != "無法判定"
    coverage = (determined / total if total > 0 else None)
    net_score = (difference / total if total > 0 and identifiable else None)
    determined_score = (difference / determined if determined > 0 and identifiable else None)
    ########## Cross-layer Net Strengths ##########
    luck_net = None
    annual_net = None
    joint_net = None
    cancellation = None
    cancellation_ratio = None
    direction = "無法判定"
    if identifiable:
        luck_net = float(luck_increment[0] - luck_increment[1])
        annual_net = float(annual_increment[0] - annual_increment[1])
        joint_net = luck_net + annual_net
        luck_absolute = abs(luck_net)
        annual_absolute = abs(annual_net)
        absolute_total = luck_absolute + annual_absolute
        # Numerically stable cancellation
        opposite_direction = ((luck_net > 0 and annual_net < 0) or (luck_net < 0 and annual_net > 0))
        cancellation = (2.0 * min(luck_absolute, annual_absolute) if opposite_direction else 0.0)
        if absolute_total > 0:
            cancellation_ratio = float(np.clip(cancellation / absolute_total, 0.0, 1.0))
        ########## Interaction Direction ##########
        if total == 0:
            direction = "無有效歲運力量"
        elif luck_net == 0 and annual_net == 0:
            direction = "無淨作用"
        elif luck_net == 0 or annual_net == 0:
            direction = "單向作用"
        elif luck_net > 0 and annual_net > 0:
            direction = "同向喜用"
        elif luck_net < 0 and annual_net < 0:
            direction = "同向忌用"
        else:
            direction = "反向抵消"
    ########## Results ##########
    results = {
        "大運權重": luck_weight,
        "流年權重": annual_weight,
        "喜忌判定狀態": status,
        "喜用五行": luck["喜用五行"],
        "忌用五行": luck["忌用五行"],
        "大運喜忌加權": luck_vector,
        "流年喜忌加權": annual_vector,
        "大運喜忌增量": luck_increment,
        "流年喜忌增量": annual_increment,
        "歲運喜忌加權": joint_vector,
        "歲運喜忌比例": ratios,
        "喜用力量": favourable_strength,
        "忌用力量": unfavourable_strength,
        "中性力量": neutral_strength,
        "未定力量": undetermined_strength,
        "總力量": total,
        "已判定力量": determined,
        "喜忌淨力量": (difference if identifiable else None),
        "喜忌淨分數": net_score,
        "喜忌判定覆蓋率": coverage,
        "已判定喜忌分數": determined_score,
        "歲運喜忌交互": {
            "大運加權淨力量": luck_net,
            "流年加權淨力量": annual_net,
            "歲運加權淨力量": joint_net,
            "共同作用方向": direction,
            "淨力量抵消量": cancellation,
            "淨力量抵消率": cancellation_ratio
        }
    }
    return results

########## /////----------歲運共同日主評估----------///// ##########
# Baseline–Perturbation Model
# 得令：保持原局月令不變
# 得地：共同加權根氣力量
# 得勢：共同加權天干生扶力量
# 整體生扶：共同五行關係力量
# Mixed Finite Difference: I_D = D_0LA - D_0L - D_0A + D_0
# 不重新判定原局日主強弱
def evaluate_joint_day_master(luck_evaluation, annual_evaluation, joint_elements, joint_element_balance):
    luck = luck_evaluation["日主評估"]
    annual = annual_evaluation["日主評估"]
    luck_weight = joint_elements["大運權重"]
    annual_weight = joint_elements["流年權重"]
    joint_weight = luck_weight + annual_weight
    ########## Baseline Consistency ##########
    for key in ["日主", "日主五行", "原局日主強弱"]:
        if luck[key] != annual[key]:
            raise ValueError(f"Inconsistent natal day master: {key}")
    natal_vector = np.asarray(luck["原局日主向量"], dtype = float)
    annual_natal_vector = np.asarray(annual["原局日主向量"], dtype = float)
    if not (natal_vector.shape == annual_natal_vector.shape == (3,)):
        raise ValueError("Invalid day master vector shape")
    if not np.array_equal(natal_vector, annual_natal_vector):
        raise ValueError("Inconsistent natal day master vectors")
    natal_season, natal_root, natal_support = natal_vector
    ########## 得令 ##########
    effective_season = natal_season
    ########## 得地 ##########
    root_weight_sum = sum(analysis_five_elements.root_position_weights)
    luck_root = luck["得地"]["大運根氣"]
    annual_root = annual["得地"]["流年根氣"]
    luck_root_score = luck["得地"]["大運得地分數"]
    annual_root_score = annual["得地"]["流年得地分數"]
    # Absolute root strengths
    natal_raw_root = natal_root * 3 * root_weight_sum
    luck_root_increment = luck_weight * luck_root
    annual_root_increment = annual_weight * annual_root
    joint_root_increment = (luck_root_increment + annual_root_increment)
    effective_raw_root = (natal_raw_root + joint_root_increment)
    # Relative root score
    effective_root = (effective_raw_root / (3 * (root_weight_sum + joint_weight)))
    root_growth = (joint_root_increment / natal_raw_root if natal_raw_root > 0 else None)
    ########## 得勢 ##########
    luck_stem_support = luck["得勢"]["大運天干生扶分數"]
    annual_stem_support = annual["得勢"]["流年天干生扶分數"]
    luck_support_score = luck["得勢"]["大運得勢分數"]
    annual_support_score = annual["得勢"]["流年得勢分數"]
    # Signed stem support strengths
    natal_raw_support = 6 * natal_support - 3
    luck_support_increment = (luck_weight * luck_stem_support)
    annual_support_increment = (annual_weight * annual_stem_support)
    joint_support_increment = (luck_support_increment + annual_support_increment)
    effective_raw_support = (natal_raw_support + joint_support_increment)
    # Relative stem support score
    effective_support = ((effective_raw_support + 3 + joint_weight) / (2 * (3 + joint_weight)))
    ########## 整體生扶力量 ##########
    # 五行關係力量順序：[官殺, 印星, 比劫, 食傷, 財星]
    # Reuse previously evaluated distributions
    strengths = joint_elements["五行關係力量"]
    distribution = joint_element_balance["五行關係力量"]
    support_ratios = {}
    for state, ratios in distribution["比例"].items():
        support_ratios[state] = (float(ratios[1] + ratios[2]) if ratios is not None else None)
    natal_support_ratio = support_ratios["原局"]
    luck_support_ratio = support_ratios["大運"]
    annual_support_ratio = support_ratios["流年"]
    joint_support_ratio = support_ratios["歲運增量"]
    luck_effective_ratio = support_ratios["原局大運"]
    annual_effective_ratio = support_ratios["原局流年"]
    effective_support_ratio = support_ratios["有效"]
    ########## 日主評估向量 ##########
    luck_effective_vector = np.asarray(luck["有效日主向量"], dtype = float)
    annual_effective_vector = np.asarray(annual["有效日主向量"], dtype = float)
    effective_vector = np.array([effective_season, effective_root, effective_support], dtype = float)
    delta_vector = effective_vector - natal_vector
    # Mixed finite difference
    interaction_vector = (delta_vector - (luck_effective_vector - natal_vector) - (annual_effective_vector - natal_vector))
    ########## Results ##########
    results = {
        "日主": luck["日主"],
        "日主五行": luck["日主五行"],
        "原局日主強弱": luck["原局日主強弱"],
        "大運權重": luck_weight,
        "流年權重": annual_weight,
        "得令": {
            "原局分數": natal_season,
            "有效分數": effective_season,
            "分數變化": 0.0
        },
        "得地": {
            "原局分數": natal_root,
            "大運根氣": luck_root,
            "流年根氣": annual_root,
            "大運通根": luck_root > 0,
            "流年通根": annual_root > 0,
            "大運得地分數": luck_root_score,
            "流年得地分數": annual_root_score,
            "原局根氣力量": natal_raw_root,
            "大運根氣力量增量": luck_root_increment,
            "流年根氣力量增量": annual_root_increment,
            "歲運根氣力量增量": joint_root_increment,
            "有效根氣力量": effective_raw_root,
            "根氣力量增長率": root_growth,
            "原局大運有效分數": luck_effective_vector[1],
            "原局流年有效分數": annual_effective_vector[1],
            "有效分數": effective_root,
            "分數變化": effective_root - natal_root
        },
        "得勢": {
            "原局分數": natal_support,
            "大運天干作用": luck["得勢"]["大運天干作用"],
            "流年天干作用": annual["得勢"]["流年天干作用"],
            "大運天干生扶分數": luck_stem_support,
            "流年天干生扶分數": annual_stem_support,
            "大運得勢分數": luck_support_score,
            "流年得勢分數": annual_support_score,
            "原局天干生扶力量": natal_raw_support,
            "大運天干生扶力量增量": luck_support_increment,
            "流年天干生扶力量增量": annual_support_increment,
            "歲運天干生扶力量增量": joint_support_increment,
            "有效天干生扶力量": effective_raw_support,
            "原局大運有效分數": luck_effective_vector[2],
            "原局流年有效分數": annual_effective_vector[2],
            "有效分數": effective_support,
            "分數變化": effective_support - natal_support
        },
        "整體生扶": {
            "原局五行關係力量": strengths["原局向量"],
            "大運五行關係力量": strengths["大運向量"],
            "流年五行關係力量": strengths["流年向量"],
            "歲運五行關係力量增量": strengths["歲運加權增量"],
            "有效五行關係力量": strengths["歲運有效向量"],
            "原局生扶比例": natal_support_ratio,
            "大運生扶比例": luck_support_ratio,
            "流年生扶比例": annual_support_ratio,
            "歲運生扶比例": joint_support_ratio,
            "原局大運生扶比例": luck_effective_ratio,
            "原局流年生扶比例": annual_effective_ratio,
            "有效生扶比例": effective_support_ratio,
            "生扶比例變化": (effective_support_ratio - natal_support_ratio)
        },
        "原局日主向量": natal_vector,
        "原局大運日主向量": luck_effective_vector,
        "原局流年日主向量": annual_effective_vector,
        "有效日主向量": effective_vector,
        "日主變化向量": delta_vector,
        "日主非加性變化向量": interaction_vector
    }
    return results


########## /////----------歲運共同五行平衡評估----------///// ##########
# Distribution Analysis
# Normalised HHI: concentration
# Normalised Entropy: uniformity
# Total Variation Distance: distribution displacement
# Mixed Finite Difference: I_g = g_0LA - g_0L - g_0A + g_0
# 五行缺失採用精確零值判定, 五行分布均勻程度不直接代表命局吉凶
def evaluate_joint_element_balance(joint_elements):
    luck_weight = joint_elements["大運權重"]
    annual_weight = joint_elements["流年權重"]
    elements = constant.five_elements
    results = {"大運權重": luck_weight, "流年權重": annual_weight}
    ########## Distribution Types ##########
    vector_types = {
        "明面五行": "五行統計",
        "藏干五行": "藏干五行統計",
        "五行關係力量": "五行關係力量"
    }
    state_keys = {
        "原局": "原局向量",
        "大運": "大運向量",
        "流年": "流年向量",
        "歲運增量": "歲運加權增量",
        "原局大運": "原局大運有效向量",
        "原局流年": "原局流年有效向量",
        "有效": "歲運有效向量"
    }
    distance_pairs = {
        "原局與大運有效": ("原局", "原局大運"),
        "原局與流年有效": ("原局", "原局流年"),
        "原局與有效": ("原局", "有效"),
        "大運有效與歲運有效": ("原局大運", "有效"),
        "流年有效與歲運有效": ("原局流年", "有效"),
        "大運有效與流年有效": ("原局大運", "原局流年")
    }
    ########## Distribution Evaluation ##########
    for name, vector_type in vector_types.items():
        source = joint_elements[vector_type]
        vectors = {state: source[key] for state, key in state_keys.items()}
        totals = {}
        ratios = {}
        concentrations = {}
        entropies = {}
        for state, vector in vectors.items():
            distribution = evaluation_utils.evaluate_distribution(vector)
            totals[state] = distribution["總量"]
            ratios[state] = distribution["比例"]
            concentrations[state] = distribution["集中度"]
            entropies[state] = distribution["信息熵"]
        ########## Distribution Changes ##########
        changes = {}
        for metric, values in [("比例", ratios), ("集中度", concentrations), ("信息熵", entropies)]:
            changes[metric] = evaluation_utils.evaluate_joint_changes(values["原局"], values["原局大運"], values["原局流年"], values["有效"])
        ########## Total Variation Distance ##########
        distances = {}
        for key, (state_a, state_b) in distance_pairs.items():
            distances[key] = (evaluation_utils.calculate_total_variation_distance(ratios[state_a], ratios[state_b], normalised = True))
        ########## Distribution Stability ##########
        joint_distance = distances["原局與有效"]
        stability = (1.0 - joint_distance if joint_distance is not None else None)
        ########## Distribution Results ##########
        results[name] = {
            "總量": totals,
            "比例": ratios,
            "集中度": concentrations,
            "信息熵": entropies,
            "分布變化": changes,
            "分布距離": distances,
            "力量分布穩定度": stability
        }
    ########## 五行缺失及補充 ##########
    visible = joint_elements["五行統計"]
    baseline = visible["原局向量"]
    luck_increment = visible["大運加權增量"]
    annual_increment = visible["流年加權增量"]
    effective = visible["歲運有效向量"]
    natal_missing = {element for i, element in enumerate(elements) if baseline[i] == 0}
    effective_missing = {element for i, element in enumerate(elements) if effective[i] == 0}
    luck_supplement = {element for i, element in enumerate(elements) if baseline[i] == 0 and luck_increment[i] > 0}
    annual_supplement = {element for i, element in enumerate(elements) if baseline[i] == 0 and annual_increment[i] > 0}
    joint_supplement = luck_supplement | annual_supplement
    common_supplement = luck_supplement & annual_supplement
    luck_only = luck_supplement - annual_supplement
    annual_only = annual_supplement - luck_supplement
    missing_sets = {
        "原局缺失": natal_missing,
        "有效缺失": effective_missing,
        "大運補充": luck_supplement,
        "流年補充": annual_supplement,
        "歲運補充": joint_supplement,
        "歲運共同補充": common_supplement,
        "僅大運補充": luck_only,
        "僅流年補充": annual_only
    }
    results["五行缺失"] = {key: [element for element in elements if element in element_set] for key, element_set in missing_sets.items()} # 保持木火土金水順序
    return results

########## /////----------歲運共同格局評估----------///// ##########
# Baseline–Perturbation Model
# F_eff = F_0 + lambda_L * F_L + lambda_A * F_A
# Support balance: B = 2P - 1
# Dominant group similarity: Jaccard similarity
# Special structure: core / following / opposing strengths
# Mixed Finite Difference:
# I_g = g_0LA - g_0L - g_0A + g_0
# 只評估原局格局受到的擾動，不重新判定格局
def evaluate_joint_structure(features, joint_elements, joint_day_master, joint_element_balance):
    natal = features["原局"]
    structures = natal["格局"]["特殊格局"]
    luck_weight = joint_elements["大運權重"]
    annual_weight = joint_elements["流年權重"]
    groups = [constant.ten_god_groups[i] for i in [3, 4, 0, 1, 2]]# 五行關係力量順序：[官殺, 印星, 比劫, 食傷, 財星]
    ########## Joint Relation Strengths ##########
    source = joint_elements["五行關係力量"]
    state_keys = {
        "原局": "原局向量",
        "大運": "大運向量",
        "流年": "流年向量",
        "歲運增量": "歲運加權增量",
        "原局大運": "原局大運有效向量",
        "原局流年": "原局流年有效向量",
        "有效": "歲運有效向量"
    }
    vectors = {state: source[key] for state, key in state_keys.items()}
    ########## 生扶力量評估 ##########
    support = joint_day_master["整體生扶"]
    support_ratios = {
        "原局": support["原局生扶比例"],
        "大運": support["大運生扶比例"],
        "流年": support["流年生扶比例"],
        "歲運增量": support["歲運生扶比例"],
        "原局大運": support["原局大運生扶比例"],
        "原局流年": support["原局流年生扶比例"],
        "有效": support["有效生扶比例"]
    }
    support_strengths = {}
    non_support_strengths = {}
    support_balances = {}
    for state, vector in vectors.items():
        support_strengths[state] = float(vector[1] + vector[2])
        non_support_strengths[state] = float(vector[0] + vector[3] + vector[4])
        ratio = support_ratios[state]
        support_balances[state] = (2 * ratio - 1 if ratio is not None else None)
    support_changes = {}
    for metric, values in [("生扶力量", support_strengths), ("非生扶力量", non_support_strengths), ("生扶比例", support_ratios), ("生扶力量差", support_balances)]:
        support_changes[metric] = evaluation_utils.evaluate_joint_changes(values["原局"], values["原局大運"], values["原局流年"], values["有效"], include_mixed = metric in ["生扶比例", "生扶力量差"])
    support_results = {
        "生扶力量": support_strengths,
        "非生扶力量": non_support_strengths,
        "生扶比例": support_ratios,
        "生扶力量差": support_balances,
        "生扶力量變化": support_changes
    }
    ########## 主導力量評估 ##########
    dominant_groups = {}
    for state, vector in vectors.items():
        maximum = np.max(vector)
        dominant_groups[state] = [group for group, value in zip(groups, vector) if value == maximum and value > 0]
    natal_dominant = set(dominant_groups["原局"])
    dominant_changes = {}
    for state in ["原局大運", "原局流年", "有效"]:
        current = set(dominant_groups[state])
        retained = natal_dominant & current
        gained = current - natal_dominant
        lost = natal_dominant - current
        union = natal_dominant | current
        jaccard = (len(retained) / len(union) if union else None)
        dominant_changes[state] = {
            "保留主導力量": [group for group in groups if group in retained],
            "新增主導力量": [group for group in groups if group in gained],
            "失去主導力量": [group for group in groups if group in lost],
            "主導力量改變": natal_dominant != current,
            "主導力量相似度": jaccard
        }
    dominant_results = {"各狀態主導力量": dominant_groups, "主導力量變化": dominant_changes}
    ########## 力量分布穩定性 ##########
    distribution = joint_element_balance["五行關係力量"]
    stability_results = {
        "集中度變化": distribution["分布變化"]["集中度"],
        "信息熵變化": distribution["分布變化"]["信息熵"],
        "力量分布距離": distribution["分布距離"],
        "力量分布穩定度": distribution["力量分布穩定度"]
    }
    ########## 特殊格局評估 ##########
    special_results = {}
    if structures is not None:
        for structure in structures:
            state_results = {}
            for state, vector in vectors.items():
                state_results[state] = (evaluation_utils.evaluate_single_structure(structure, vector, include_alignment = True))
            ########## Structure Perturbation ##########
            structure_changes = {}
            for metric in state_results["原局"]:
                structure_changes[metric] = (
                    evaluation_utils.evaluate_joint_changes(
                        state_results["原局"][metric],
                        state_results["原局大運"][metric],
                        state_results["原局流年"][metric],
                        state_results["有效"][metric],
                        include_mixed = metric not in ["主勢力量", "順勢力量", "逆勢力量"]
                    )
                )
            special_results[structure] = {"格局": structure,"各狀態評估": state_results,"格局力量變化": structure_changes}
    results = {
        "原局特殊格局": structures,
        "普通命局": structures is None,
        "大運權重": luck_weight,
        "流年權重": annual_weight,
        "生扶力量評估": support_results,
        "主導力量評估": dominant_results,
        "力量分布穩定性": stability_results,
        "特殊格局評估": special_results
    }
    return results


########## /////----------歲運干支交互關係評估----------///// ##########
# Direct Graph: K_2 = K_(1, 1)
# Multiplex Network: 8 relation types
# Adjacency Tensor: shape = (8, 2, 2)
# Three-layer Hypergraph: 6 vertices
# Hyperedge Cardinality = 3
# 每類三層關係最多包含4條候選超邊, 拓撲關係不乘以歲運權重
def evaluate_interaction_relations(features):
    results = {}
    interaction = features["歲運交互"]
    all_pillars = constant.all_pillars
    period_pillars = ["luck", "annual"]
    ########## Direct Multiplex Relations ##########
    relation_types = ["天干五合", "地支六沖", "地支六合", "地支六害", "地支六破", "地支相刑", "地支半合", "地支半會"]
    relation_vector = (feature_vector.luck_annual_relation_vector(interaction))
    direct_results = (evaluation_utils.evaluate_pair_multiplex_relations(relation_vector, relation_types, period_pillars))
    # 保留直接相刑的具體類型
    direct_results["相刑類型向量"] = (feature_vector.punishment_type_vector(interaction["大運流年關係"]["地支相刑"]))
    results["大運流年關係"] = direct_results
    ########## Three-layer Hypergraph ##########
    three_layer_vectors = (feature_vector.three_layer_relation_vectors(interaction))
    hyperedge_groups = {relation_type: [{"柱位": vector} for vector in vectors] for relation_type, vectors in three_layer_vectors.items()}
    # Three-layer punishments
    punishment_vectors = (feature_vector.three_layer_punishment_vectors(features))
    hyperedge_groups["地支三刑"] = punishment_vectors
    three_layer_results = {}
    all_hyperedges = []
    natal_capacity = len(constant.natal_pillars)
    for relation_type, hyperedges in hyperedge_groups.items():
        evaluation = (evaluation_utils.evaluate_hyperedges(hyperedges, all_pillars))
        incidence = evaluation["關聯矩陣"]
        edge_count = evaluation["關係數量"]
        ########## Three-layer Validation ##########
        if not np.all(evaluation["關係階數"] == 3):
            raise ValueError("Three-layer hyperedges must have cardinality 3")
        if not np.all(incidence[-2:, :] == 1):
            raise ValueError("Three-layer hyperedges must include luck and annual")
        if edge_count > natal_capacity:
            raise ValueError("Too many three-layer hyperedges")
        if np.unique(incidence, axis = 1).shape[1] != edge_count:
            raise ValueError("Duplicate three-layer hyperedges")
        ########## Hyperedge Occupancy ##########
        evaluation["候選關係容量"] = natal_capacity
        evaluation["關係佔用率"] = (edge_count / natal_capacity)
        if relation_type == "地支三刑":
            evaluation["相刑明細"] = punishment_vectors
        three_layer_results[relation_type] = evaluation
        for edge in hyperedges:
            all_hyperedges.append({**edge, "關係類型": relation_type})
    ########## Overall Three-layer Hypergraph ##########
    overall = evaluation_utils.evaluate_hyperedges(all_hyperedges, all_pillars)
    three_layer_types = list(hyperedge_groups.keys())
    relation_counts = np.array([len(hyperedge_groups[name]) for name in three_layer_types], dtype = int)
    distribution = evaluation_utils.evaluate_distribution(relation_counts)
    capacity = len(three_layer_types) * natal_capacity
    overall["柱位順序"] = all_pillars
    overall["關係類型"] = three_layer_types
    overall["關係類型數量"] = relation_counts
    overall["關係類型比例"] = distribution["比例"]
    overall["關係類型集中度"] = distribution["集中度"]
    overall["關係類型信息熵"] = distribution["信息熵"]
    overall["候選關係容量"] = capacity
    overall["關係佔用率"] = (overall["關係數量"] / capacity)
    overall["關係明細"] = all_hyperedges
    results["三層關係"] = three_layer_results
    results["整體三層關係"] = overall
    return results

########## /////----------歲運交互合局評估----------///// ##########
# Attributed Graph / Hypergraph
# Candidate Element Vector: [木, 火, 土, 金, 水]
# Combination != Transformation
def evaluate_interaction_combinations(features):
    results = {}
    interaction = features["歲運交互"]
    structure = features["原局"]["格局"]
    elements = constant.five_elements
    favourable = structure["喜用五行"]
    unfavourable = structure["忌用五行"]
    ########## Combination Vectors ##########
    direct_vectors = (feature_vector.luck_annual_combination_vectors(interaction))
    three_layer_vectors = (feature_vector.three_layer_combination_vectors(interaction))
    # Unified list-based representation
    combination_groups = {name: [vector] for name, vector in direct_vectors.items()}
    combination_groups.update(three_layer_vectors)
    ########## Individual Combination Evaluation ##########
    individual_results = {}
    direct_counts = np.zeros(len(elements), dtype = int)
    three_layer_counts = np.zeros(len(elements), dtype = int)
    for combination_type, vectors in combination_groups.items():
        counts = np.zeros(len(elements), dtype = int)
        for entry in vectors:
            vector = np.asarray(entry["五行"])
            if vector.shape != (len(elements),):
                raise ValueError("Invalid candidate element vector shape")
            if not np.all(np.isin(vector, [0, 1])):
                raise ValueError("Candidate element vector must be binary")
            if np.sum(vector) > 1:
                raise ValueError("Multiple elements in one candidate vector")
            counts += vector.astype(int)
        # Analysis Layer already removes duplicates
        if np.any(counts > 1):
            raise ValueError("Duplicate elements within combination type")
        if combination_type in direct_vectors:
            direct_counts += counts
        else:
            three_layer_counts += counts
        distribution = (evaluation_utils.evaluate_combination_distribution(counts, favourable, unfavourable))
        individual_results[combination_type] = {
            "候選五行數量": distribution["候選五行總數量"],
            "候選五行統計": distribution["候選五行統計"],
            "候選五行比例": distribution["候選五行比例"],
            "候選五行": distribution["候選五行"],
            "候選五行集中度": distribution["候選五行集中度"],
            "候選五行信息熵": distribution["候選五行信息熵"],
            "候選五行喜忌評估": distribution["候選五行喜忌評估"]
        }
    ########## Overall Combination Evaluation ##########
    total_counts = direct_counts + three_layer_counts
    count_groups = {"大運流年合局": direct_counts, "三層合局": three_layer_counts, "整體合局": total_counts}
    overall_results = {}
    for name, counts in count_groups.items():
        overall_results[name] = (evaluation_utils.evaluate_combination_distribution(counts, favourable, unfavourable))
    ########## Common Candidate Elements ##########
    direct_mask = direct_counts > 0
    three_layer_mask = three_layer_counts > 0
    common_mask = direct_mask & three_layer_mask
    union_mask = direct_mask | three_layer_mask
    union_count = int(np.count_nonzero(union_mask))
    common_count = int(np.count_nonzero(common_mask))
    similarity = (common_count / union_count if union_count > 0 else None)
    overlap_results = {
        "共同候選五行": [element for element, active in zip(elements, common_mask) if active],
        "僅歲運直接候選五行": [element for element, active in zip(elements, direct_mask & ~three_layer_mask) if active],
        "僅三層候選五行": [element for element, active in zip(elements, three_layer_mask & ~direct_mask) if active],
        "候選五行相似度": similarity
    }
    ########## Results ##########
    results["各類合局評估"] = individual_results
    results["大運流年合局評估"] = (overall_results["大運流年合局"])
    results["三層合局評估"] = (overall_results["三層合局"])
    results["整體合局評估"] = (overall_results["整體合局"])
    results["候選五行重疊評估"] = overlap_results
    return results

########## /////----------歲運特殊關係評估----------///// ##########
# Direct Special Relations: K_2 multiplex network
# Natal-period Special Relations: K_(2, 4) multiplex network
# Special Relation Tensor: shape = (2, 2, 4)
# Axis 0: luck / annual; Axis 1: 伏吟 / 反吟; Axis 2: year / month / day / hour
# Boolean intersection / union / difference
# 現行規則下歲運並臨與歲運伏吟完全等價; 保留兩種命理標籤，但不視為獨立作用力量
def evaluate_special_interactions(features):
    results = {}
    interaction = features["歲運交互"]
    natal_pillars = constant.natal_pillars
    period_pillars = ["luck", "annual"]
    ########## Direct Special Relations ##########
    direct_types = ["歲運並臨", "伏吟", "反吟"]
    direct_vector = (feature_vector.special_interaction_vector(interaction))
    direct_results = (evaluation_utils.evaluate_pair_multiplex_relations(direct_vector, direct_types, period_pillars))
    # Preserve the original special relation key
    direct_results["特殊關係向量"] = direct_results.pop("關係向量")
    results["歲運特殊關係"] = direct_results
    ########## Natal-period Special Relations ##########
    special_types = ["伏吟", "反吟"]
    luck_matrix = (feature_vector.original_period_special_matrix(interaction["原局大運特殊關係"]))
    annual_matrix = (feature_vector.original_period_special_matrix(interaction["原局流年特殊關係"]))
    expected_shape = (len(special_types), len(natal_pillars))
    if not (luck_matrix.shape == annual_matrix.shape == expected_shape):
        raise ValueError("Invalid natal-period special relation matrix shape")
    luck_relations = {name: luck_matrix[i] for i, name in enumerate(special_types)}
    annual_relations = {name: annual_matrix[i] for i, name in enumerate(special_types)}
    results["原局大運特殊關係"] = (evaluation_utils.evaluate_multiplex_relations(luck_relations, natal_pillars))
    results["原局流年特殊關係"] = (evaluation_utils.evaluate_multiplex_relations(annual_relations, natal_pillars))
    ########## Special Relation Tensor ##########
    tensor = np.stack([luck_matrix, annual_matrix], axis = 0)
    # Sum over period and relation axes
    natal_degrees = np.sum(tensor, axis = (0, 1))
    # Sum over relation and natal axes
    period_degrees = np.sum(tensor, axis = (1, 2))
    # Sum over period and natal axes
    relation_counts = np.sum(tensor, axis = (0, 2))
    # Relation type distribution
    distribution = evaluation_utils.evaluate_distribution(relation_counts)
    total = int(distribution["總量"])
    capacity = tensor.size
    ########## Full Bipartite Adjacency Tensor ##########
    # Convert to shape: (relation, natal, period)
    bipartite_tensor = np.transpose(tensor, (1, 2, 0))
    n = len(natal_pillars)
    p = len(period_pillars)
    full_adjacency_tensor = np.zeros((len(special_types), n + p, n + p),dtype = int)
    full_adjacency_tensor[:, :n, n:] = (bipartite_tensor)
    full_adjacency_tensor[:, n:, :n] = (np.transpose(bipartite_tensor, (0, 2, 1)))
    full_adjacency_matrix = np.sum(full_adjacency_tensor, axis = 0)
    # Reuse previously calculated vertex degrees
    all_degrees = np.concatenate((natal_degrees, period_degrees))
    ########## Overall Special Relation Network ##########
    overall = {
        "柱位順序": constant.all_pillars,
        "歲運順序": period_pillars,
        "關係類型": special_types,
        "特殊關係張量": tensor,
        "鄰接張量": full_adjacency_tensor,
        "多層鄰接矩陣": full_adjacency_matrix,
        "原局柱位度數": natal_degrees,
        "歲運柱位度數": period_degrees,
        "關係類型數量": relation_counts,
        "關係類型比例": distribution["比例"],
        "關係類型集中度": distribution["集中度"],
        "關係類型信息熵": distribution["信息熵"],
        "總關係數量": total,
        "張量容量": capacity,
        "張量佔用率": total / capacity
    }
    overall.update(evaluation_utils.evaluate_pillar_degrees(all_degrees, constant.all_pillars))
    results["整體原局歲運特殊關係"] = overall
    ########## Relation-level Overlap ##########
    common_matrix = np.minimum(luck_matrix, annual_matrix)
    union_matrix = np.maximum(luck_matrix, annual_matrix)
    luck_only_matrix = luck_matrix - common_matrix
    annual_only_matrix = annual_matrix - common_matrix
    common_count = int(np.sum(common_matrix))
    union_count = int(np.sum(union_matrix))
    relation_similarity = (common_count / union_count if union_count > 0 else None)
    ########## Pillar-level Overlap ##########
    luck_mask = np.any(luck_matrix > 0, axis = 0)
    annual_mask = np.any(annual_matrix > 0, axis = 0)
    common_mask = luck_mask & annual_mask
    union_mask = luck_mask | annual_mask
    common_pillar_count = int(np.count_nonzero(common_mask))
    union_pillar_count = int(np.count_nonzero(union_mask))
    pillar_similarity = (common_pillar_count / union_pillar_count if union_pillar_count > 0 else None)
    ########## Overlap Results ##########
    results["特殊關係重疊評估"] = {
        "共同關係矩陣": common_matrix,
        "聯合關係矩陣": union_matrix,
        "僅大運關係矩陣": luck_only_matrix,
        "僅流年關係矩陣": annual_only_matrix,
        "共同關係數量": common_count,
        "聯合關係數量": union_count,
        "關係重疊相似度": relation_similarity,
        "共同涉及柱位向量": common_mask.astype(int),
        "共同涉及柱位": [pillar for pillar, active in zip(natal_pillars, common_mask) if active],
        "共同涉及柱位數量": common_pillar_count,
        "柱位重疊相似度": pillar_similarity
    }
    return results

########## /////----------歲運交互評估總入口----------///// ##########
# Joint Evaluation: Linear Superposition & Perturbation Analysis
# Interaction Evaluation: Graph & Hypergraph Analysis
# 歲運權重繼承自大運及流年評估; 不重複計算原局、大運及流年評估; 拓撲關係獨立於歲運權重
def evaluate_interaction(features, luck_evaluation, annual_evaluation):
    results = {}
    ########## Feature Validation ##########
    required_features = ["原局", "大運", "流年", "歲運交互"]
    for key in required_features:
        if key not in features:
            raise ValueError(f"Missing interaction features: {key}")
    ########## Joint Evaluation ##########
    joint_elements = evaluate_joint_elements(features, luck_evaluation, annual_evaluation)
    joint_ten_gods = evaluate_joint_ten_gods(features, luck_evaluation, annual_evaluation, joint_elements)
    joint_favourability = evaluate_joint_favourability(luck_evaluation, annual_evaluation, joint_elements)
    joint_element_balance = evaluate_joint_element_balance(joint_elements)
    joint_day_master = evaluate_joint_day_master(luck_evaluation, annual_evaluation, joint_elements, joint_element_balance)
    joint_structure = evaluate_joint_structure(features, joint_elements, joint_day_master, joint_element_balance)
    ########## Interaction Evaluation ##########
    interaction_relations = evaluate_interaction_relations(features)
    interaction_combinations = evaluate_interaction_combinations(features)
    special_interactions = evaluate_special_interactions(features)
    ########## Results ##########
    results["大運權重"] = joint_elements["大運權重"]
    results["流年權重"] = joint_elements["流年權重"]
    results["五行評估"] = joint_elements
    results["十神評估"] = joint_ten_gods
    results["喜忌評估"] = joint_favourability
    results["日主評估"] = joint_day_master
    results["五行平衡評估"] = joint_element_balance
    results["格局評估"] = joint_structure
    results["干支關係評估"] = interaction_relations
    results["合局評估"] = interaction_combinations
    results["特殊關係評估"] = special_interactions
    return results
