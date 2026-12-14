import numpy as np
import constant
import rules
import feature_vector
import evaluation_utils
import analysis_five_elements

########## /////----------流年五行評估----------///// ##########
# 五行向量順序：[木, 火, 土, 金, 水]; 五行關係力量順序：[剋, 生, 扶, 洩, 耗]
# 明面五行：天干 + 地支; 五行力量：天干 + 地支藏干
# 天干權重 = 3, 藏干權重 = [3, 2, 1]
# 地支明面五行不額外計入力​​量，避免重複計算本氣
def evaluate_annual_elements(features):
    natal = features["原局"]
    annual = features["流年"]
    elements = constant.five_elements
    day_stem = natal["四柱"]["day"][0]
    day_element = constant.stems_elements(day_stem)
    stem, branch = annual["流年干支"]
    stem_element = constant.stems_elements(stem)
    branch_element = constant.branches_elements(branch)
    hidden_stems = constant.hidden_stems(branch)
    # 初始化向量
    counts = np.zeros(len(elements), dtype = int)
    hidden_counts = np.zeros(len(elements), dtype = int)
    strengths = np.zeros(len(elements), dtype = float)
    relation_strengths = np.zeros(len(constant.five_element_actions), dtype = float)
    # 明面五行統計
    stem_index = elements.index(stem_element)
    branch_index = elements.index(branch_element)
    counts[stem_index] += 1
    counts[branch_index] += 1
    # 天干力量
    strengths[stem_index] += 3
    # 藏干統計及力量
    for i, hidden_stem in enumerate(hidden_stems):
        element = constant.stems_elements(hidden_stem)
        index = elements.index(element)
        hidden_counts[index] += 1
        strengths[index] += 3 - i
    # 將五行力量映射到相對日主的五行關係
    for element, strength in zip(elements, strengths):
        relation = rules.element_relation(day_element, element)
        relation_strengths[relation + 2] += strength
    # normalised
    ########## Distribution Evaluation ##########
    count_distribution = evaluation_utils.evaluate_distribution(counts)
    strength_distribution = evaluation_utils.evaluate_distribution(strengths)
    maximum = np.max(strengths)
    ########## Results ##########
    results = {
        "天干五行": stem_element,
        "地支五行": branch_element,
        "五行統計": counts,
        "五行比例": count_distribution["比例"],
        "藏干五行統計": hidden_counts,
        "五行力量": strengths,
        "五行力量比例": strength_distribution["比例"],
        "五行關係力量": relation_strengths,
        "五行總力量": strength_distribution["總量"],
        "主要五行": [element for element, strength in zip(elements, strengths) if strength == maximum],
        "五行集中度": count_distribution["集中度"],
        "五行信息熵": count_distribution["信息熵"],
        "五行力量集中度": strength_distribution["集中度"],
        "五行力量信息熵": strength_distribution["信息熵"]
    }
    return results

########## /////----------流年十神評估----------///// ##########
# 天干十神向量：shape = (10,); 藏干十神矩陣：shape = (3, 10)
# 天干權重 = 3; 藏干權重 = [3, 2, 1]
def evaluate_annual_ten_gods(features):
    annual = features["流年"]
    ten_gods = constant.ten_gods
    groups = constant.ten_god_groups
    vectors = feature_vector.period_ten_god_vectors(annual, "流年")
    stem_vector = vectors["天干十神"]
    hidden_matrix = vectors["藏干十神"]
    hidden_weights = np.array([3, 2, 1], dtype = float)
    # 十神數量
    counts = stem_vector + np.sum(hidden_matrix, axis = 0)
    # 十神加權力量
    strengths = (3 * stem_vector + hidden_matrix.T @ hidden_weights)
    # 十神組別數量及力量
    group_counts = counts.reshape(len(groups), 2).sum(axis = 1)
    group_strengths = (strengths.reshape(len(groups), 2).sum(axis = 1))
    ########## Distribution Evaluation ##########
    count_distribution = evaluation_utils.evaluate_distribution(counts)
    strength_distribution = evaluation_utils.evaluate_distribution(strengths)
    group_distribution = evaluation_utils.evaluate_distribution(group_strengths)
    # 最大力量
    maximum = np.max(strengths)
    group_maximum = np.max(group_strengths)
    ########## Results ##########
    results = {
        "天干十神": annual["流年天干十神"],
        "藏干十神": annual["流年藏干十神"],
        "十神數量": counts,
        "十神數量比例": count_distribution["比例"],
        "十神力量": strengths,
        "十神力量比例": strength_distribution["比例"],
        "十神組別數量": group_counts,
        "十神組別力量": group_strengths,
        "十神組別力量比例": group_distribution["比例"],
        "十神總力量": strength_distribution["總量"],
        "主要十神": [ten_god for ten_god, strength in zip(ten_gods, strengths) if strength == maximum],
        "主要十神組別": [group for group, strength in zip(groups, group_strengths) if strength == group_maximum],
        "十神集中度": count_distribution["集中度"],
        "十神信息熵": count_distribution["信息熵"],
        "十神力量集中度": strength_distribution["集中度"],
        "十神力量信息熵": strength_distribution["信息熵"],
        "十神組別集中度": group_distribution["集中度"],
        "十神組別信息熵": group_distribution["信息熵"]
    }
    return results

########## /////----------流年喜忌評估----------///// ##########
# 喜忌加權向量順序：[喜, 忌, 中性, 未定]
# 喜忌淨分數 = (喜用力量 - 忌用力量) / 總力量
# 判定覆蓋率 = (喜用力量 + 忌用力量) / 總力量
# 已判定分數 = (喜用力量 - 忌用力量) / 已判定力量
# 中性與未定分開處理
def evaluate_annual_favourability(features, annual_elements):
    natal = features["原局"]
    structure = natal["格局"]
    elements = constant.five_elements
    favourable = structure["喜用五行"]
    unfavourable = structure["忌用五行"]
    strengths = annual_elements["五行力量"]
    total = annual_elements["五行總力量"]
    ########## 原局喜忌判定狀態 ##########
    if favourable is None or unfavourable is None:
        status = "無法判定"
    elif len(favourable) == 0 and len(unfavourable) == 0:
        status = "中和"
    else:
        status = "已判定"
    ########## 喜忌力量分布 ##########
    distribution = (evaluation_utils.evaluate_favourability_distribution(strengths, elements, favourable, unfavourable))
    if distribution is None:
        favourable_strength = 0.0
        unfavourable_strength = 0.0
        neutral_strength = 0.0
        undetermined_strength = total
    else:
        favourable_strength = distribution["喜用數值"]
        unfavourable_strength = distribution["忌用數值"]
        neutral_strength = distribution["中性數值"]
        undetermined_strength = 0.0
    weights = np.array([favourable_strength, unfavourable_strength, neutral_strength, undetermined_strength], dtype = float)
    ratios = weights / total if total > 0 else None
    ########## 喜忌指標 ##########
    determined = favourable_strength + unfavourable_strength
    difference = favourable_strength - unfavourable_strength
    coverage = (determined / total if total > 0 else None)
    net_score = (difference / total if total > 0 and distribution is not None else None)
    determined_score = (difference / determined if determined > 0 else None)
    ########## Results ##########
    results = {
        "喜忌判定狀態": status,
        "喜用五行": favourable,
        "忌用五行": unfavourable,
        "五行喜忌評估": distribution,
        "喜忌加權": weights,
        "喜忌比例": ratios,
        "喜用力量": favourable_strength,
        "忌用力量": unfavourable_strength,
        "中性力量": neutral_strength,
        "未定力量": undetermined_strength,
        "總力量": total,
        "已判定力量": determined,
        "喜忌淨力量": (difference if distribution is not None else None),
        "喜忌淨分數": net_score,
        "喜忌判定覆蓋率": coverage,
        "已判定喜忌分數": determined_score
    }
    return results

########## /////----------流年日主評估----------///// ##########
# Baseline–Perturbation Model
# 得令：保持原局月令不變
# 得地：加入流年地支根氣
# 得勢：加入流年天干生剋分數
# 整體生扶：加入流年五行關係力量
# annual_weight >= 0; annual_weight = 0 時退化為原局模型; 不重新判定原局日主強弱
def evaluate_annual_day_master(features, annual_element_balance, annual_weight):
    # 流年相對權重檢查
    if not np.isfinite(annual_weight) or annual_weight < 0:
        raise ValueError("Annual weight must be finite and non-negative")
    natal = features["原局"]
    annual = features["流年"]
    day_master = natal["日主"]
    day_stem = natal["四柱"]["day"][0]
    day_element = constant.stems_elements(day_stem)
    stem, branch = annual["流年干支"]
    ########## 原局基準 ##########
    natal_season = float(day_master["得令分數"])
    natal_root = float(day_master["得地分數"])
    natal_support = float(day_master["得勢分數"])
    ########## 得令 ##########
    effective_season = natal_season
    ########## 得地 ##########
    hidden_stems = constant.hidden_stems(branch)
    annual_root = 0
    for i, hidden_stem in enumerate(hidden_stems):
        hidden_element = constant.stems_elements(hidden_stem)
        if hidden_element == day_element:
            annual_root = 3 - i
            break
    root_weight_sum = sum(analysis_five_elements.root_position_weights)
    # 流年自身得地分數
    annual_root_score = annual_root / 3
    # 絕對根氣力量
    natal_raw_root = natal_root * 3 * root_weight_sum
    root_increment = annual_weight * annual_root
    effective_raw_root = natal_raw_root + root_increment
    # 相對得地分數（Weighted Arithmetic Mean）
    effective_root = (effective_raw_root / (3 * (root_weight_sum + annual_weight)))
    # 絕對根氣力量增長率
    root_growth = (root_increment / natal_raw_root if natal_raw_root > 0 else None)
    ########## 得勢 ##########
    stem_element = constant.stems_elements(stem)
    relation = rules.element_relation(day_element, stem_element)
    annual_stem_support = (analysis_five_elements.stem_support_relation_score[relation + 2])
    annual_support_score = (annual_stem_support + 1) / 2
    natal_raw_support = 6 * natal_support - 3
    support_increment = (annual_weight * annual_stem_support)
    effective_raw_support = (natal_raw_support + support_increment)
    effective_support = ((effective_raw_support + 3 + annual_weight)/ (2 * (3 + annual_weight)))
    ########## 整體生扶力量 ##########
    # 向量順序：[官殺, 印星, 比劫, 食傷, 財星]
    # Reuse the distribution perturbation results
    distribution = annual_element_balance["五行關係力量"]
    natal_strengths = distribution["原始向量"]
    annual_strengths = distribution["擾動向量"]
    effective_strengths = distribution["有效向量"]
    natal_ratios = distribution["原始比例"]
    annual_ratios = distribution["擾動比例"]
    effective_ratios = distribution["有效比例"]
    natal_support_ratio = float(natal_ratios[1] + natal_ratios[2])
    annual_support_ratio = float(annual_ratios[1] + annual_ratios[2])
    effective_support_ratio = float(effective_ratios[1] + effective_ratios[2])
    ########## 日主評估向量 ##########
    natal_vector = np.array([natal_season, natal_root, natal_support], dtype = float)
    effective_vector = np.array([effective_season, effective_root, effective_support], dtype = float)
    delta_vector = effective_vector - natal_vector
    ########## 結果 ##########
    results = {
        "日主": day_stem,
        "日主五行": day_element,
        "原局日主強弱": day_master["日主強弱"],
        "流年權重": annual_weight,
        "得令": {
            "原局分數": natal_season,
            "有效分數": effective_season,
            "分數變化": 0.0
        },
        "得地": {
           "原局分數": natal_root,
           "流年根氣": annual_root,
           "流年通根": annual_root > 0,
           "流年得地分數": annual_root_score,
           "原局根氣力量": natal_raw_root,
           "根氣力量增量": root_increment,
           "有效根氣力量": effective_raw_root,
           "根氣力量增長率": root_growth,
           "有效分數": effective_root,
           "分數變化": effective_root - natal_root
       },
        "得勢": {
            "原局分數": natal_support,
            "流年天干作用": constant.five_element_actions[relation + 2],
            "流年天干生扶分數": annual_stem_support,
            "流年得勢分數": annual_support_score,
            "原局天干生扶力量": natal_raw_support,
            "天干生扶力量增量": support_increment,
            "有效天干生扶力量": effective_raw_support,
            "有效分數": effective_support,
            "分數變化": effective_support - natal_support
        },
        "整體生扶": {
            "原局五行關係力量": natal_strengths,
            "流年五行關係力量": annual_strengths,
            "有效五行關係力量": effective_strengths,
            "原局生扶比例": natal_support_ratio,
            "流年生扶比例": annual_support_ratio,
            "有效生扶比例": effective_support_ratio,
            "生扶比例變化": (effective_support_ratio - natal_support_ratio)
        },
        "原局日主向量": natal_vector,
        "有效日主向量": effective_vector,
        "日主變化向量": delta_vector
    }
    return results

########## /////----------流年五行平衡評估----------///// ##########
# 明面五行及藏干五行順序：[木, 火, 土, 金, 水]； 五行關係力量順序：[剋, 生, 扶, 洩, 耗]
# Baseline–Perturbation Model
# 評估五行比例、HHI、Entropy 及 TVD 的變化
def evaluate_annual_element_balance(features, annual_elements, annual_weight):
    natal_elements = features["原局"]["五行"]
    # 明面五行 
    visible = (evaluation_utils.evaluate_distribution_perturbation(natal_elements["五行統計"], annual_elements["五行統計"], annual_weight))
    # 藏干五行 
    hidden = (evaluation_utils.evaluate_distribution_perturbation(natal_elements["藏干五行統計"], annual_elements["藏干五行統計"], annual_weight))
    ########## 五行關係力量 ##########
    strengths = (evaluation_utils.evaluate_distribution_perturbation(natal_elements["五行關係力量"], annual_elements["五行關係力量"], annual_weight))
    ########## 五行缺失變化 ##########
    baseline = visible["原始向量"]
    effective = visible["有效向量"]
    elements = constant.five_elements
    natal_missing = [element for element, value in zip(elements, baseline) if value == 0]
    effective_missing = [element for element, value in zip(elements, effective) if value == 0]
    supplemented = [element for element, original, current in zip(elements, baseline, effective) if original == 0 and current > 0]
    ########## Results ##########
    results = {
        "流年權重": annual_weight,
        "明面五行": visible,
        "藏干五行": hidden,
        "五行關係力量": strengths,
        "五行缺失": {
            "原局缺失": natal_missing,
            "有效缺失": effective_missing,
            "流年補充": supplemented
        }
    }
    return results

########## /////----------流年格局評估----------///// ##########
# 五行關係力量順序：[官殺, 印星, 比劫, 食傷, 財星]
# 普通命局：生扶力量及主導力量變化; 特殊格局：主勢、順勢、逆勢及順逆勢指標
# 不重新判定原局格局, 不直接將格局穩定程度等同於喜忌
def evaluate_annual_structure(features, annual_day_master, annual_element_balance):
    natal = features["原局"]
    structures = natal["格局"]["特殊格局"]
    annual_weight = annual_day_master["流年權重"]
    support = annual_day_master["整體生扶"]
    baseline = support["原局五行關係力量"]
    perturbation = support["流年五行關係力量"]
    effective = support["有效五行關係力量"]
    # 五行關係對應十神組別
    groups = ["官殺", "印星", "比劫", "食傷", "財星"]
    ########## 生扶力量變化 ##########
    natal_support_ratio = support["原局生扶比例"]
    annual_support_ratio = support["流年生扶比例"]
    effective_support_ratio = support["有效生扶比例"]
    support_results = {
        "原局生扶力量": float(baseline[1] + baseline[2]),
        "流年生扶力量": float(perturbation[1] + perturbation[2]),
        "有效生扶力量": float(effective[1] + effective[2]),
        "原局生扶比例": natal_support_ratio,
        "流年生扶比例": annual_support_ratio,
        "有效生扶比例": effective_support_ratio,
        "生扶比例變化": (effective_support_ratio - natal_support_ratio),
        "原局生扶力量差": (2 * natal_support_ratio - 1),
        "流年生扶力量差": (2 * annual_support_ratio - 1),
        "有效生扶力量差": (2 * effective_support_ratio - 1)
    }
    ########## 主導力量變化 ##########
    natal_maximum = np.max(baseline)
    annual_maximum = np.max(perturbation)
    effective_maximum = np.max(effective)
    natal_dominant = [group for group, value in zip(groups, baseline) if value == natal_maximum]
    annual_dominant = [group for group, value in zip(groups, perturbation) if value == annual_maximum]
    effective_dominant = [group for group, value in zip(groups, effective) if value == effective_maximum]
    retained = [group for group in natal_dominant if group in effective_dominant]
    gained = [group for group in effective_dominant if group not in natal_dominant]
    lost = [group for group in natal_dominant if group not in effective_dominant]
    dominant_results = {
        "原局主導力量": natal_dominant,
        "流年主導力量": annual_dominant,
        "有效主導力量": effective_dominant,
        "保留主導力量": retained,
        "新增主導力量": gained,
        "失去主導力量": lost,
        "主導力量改變": (set(natal_dominant) != set(effective_dominant))
    }
    ########## 力量分布穩定性 ##########
    distribution = annual_element_balance["五行關係力量"]
    distance = distribution["分布距離"]["原始與有效"]
    stability = (1.0 - distance if distance is not None else None)
    stability_results = {
        "集中度變化": distribution["集中度"]["變化"],
        "信息熵變化": distribution["信息熵"]["變化"],
        "力量分布距離": distance,
        "力量分布穩定度": stability
    }
    ########## 特殊格局評估 ##########
    special_results = {}
    if structures is not None:
        for structure in structures:
            special_results[structure] = (evaluation_utils.evaluate_structure_perturbation(structure, baseline, perturbation, annual_weight, effective = effective))
    ########## Results ##########
    results = {
        "原局特殊格局": structures,
        "普通命局": structures is None,
        "流年權重": annual_weight,
        "生扶力量評估": support_results,
        "主導力量評估": dominant_results,
        "力量分布穩定性": stability_results,
        "特殊格局評估": special_results
    }
    return results

########## /////----------流年干支關係評估----------///// ##########
# Cross-layer Graph: K_(1, 4)
# Multiplex Network: 7 relation types x 4 natal vertices
# Hypergraph: 5 vertices, including the annual pillar
# Binary relations: Star Graph / Multiplex Network
# Multi-pillar relations: Hypergraph
# 只評估流年引入的新增關係，不重複計算原局內部關係; 拓撲指標不乘以流年權重，不直接代表作用力量或喜忌
def evaluate_annual_relations(features):
    results = {}
    annual = features["流年"]
    natal_pillars = constant.natal_pillars
    annual_pillars = constant.annual_pillars
    ########## Cross-layer / Multiplex Relations ##########
    relation_vectors = feature_vector.period_relation_vectors(annual)
    results["二元關係"] = (evaluation_utils.evaluate_multiplex_relations(relation_vectors, natal_pillars))
    ########## Multi-pillar Relations ##########
    multi_pillar_vectors = (feature_vector.period_multi_pillar_vectors(annual, "流年"))
    multi_pillar_results = {}
    for relation_type, vectors in multi_pillar_vectors.items():
        hyperedges = [{"柱位": vector} for vector in vectors]
        multi_pillar_results[relation_type] = (evaluation_utils.evaluate_hyperedges(hyperedges, annual_pillars))
    results["多柱關係"] = multi_pillar_results
    ########## Punishment Relations ##########
    punishment_vectors = (feature_vector.period_punishment_vectors(features, "流年"))
    punishment_results = (evaluation_utils.evaluate_hyperedges(punishment_vectors, annual_pillars))
    # 保留每條相刑的柱位及類型
    punishment_results["相刑明細"] = punishment_vectors
    results["地支相刑"] = punishment_results
    return results

########## /////----------流年合局評估----------///// ##########
# Combination != Transformation
# Candidate element vector: C = [木, 火, 土, 金, 水]
# Normalised distribution: p = C / sum(C)
# Favourability difference: S = dot(C, s) / sum(C)
# 同一類合局的候選五行已在 Analysis Layer 去重; 只評估候選合化方向，不代表實際合化成立; 不修改原局及流年五行力量
def evaluate_annual_combinations(features):
    results = {}
    natal = features["原局"]
    annual = features["流年"]
    elements = constant.five_elements
    favourable = natal["格局"]["喜用五行"]
    unfavourable = natal["格局"]["忌用五行"]
    ########## Combination Vectors ##########
    combination_vectors = feature_vector.period_combination_vectors(annual)
    ########## Individual Combination Evaluation ##########
    individual_results = {}
    total_counts = np.zeros(len(elements), dtype = int)
    for combination_type, vectors in combination_vectors.items():
        counts = np.zeros(len(elements), dtype = int)
        for vector in vectors:
            counts += vector["五行"]
        total_counts += counts
        distribution = evaluation_utils.evaluate_combination_distribution(counts, favourable, unfavourable)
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
    overall_results = evaluation_utils.evaluate_combination_distribution(total_counts, favourable, unfavourable)
    ########## Results ##########
    results["各類合局評估"] = individual_results
    results["整體合局評估"] = overall_results
    return results


########## /////----------流年神煞評估----------///// ##########
# Bipartite Graph: single external pillar
# Shensha vector: s in {0, 1}^m 
# Shensha count: N = sum(s); Shensha coverage: rho = N / m
# Group distribution: g = [g_1, ..., g_k]
# 神煞數量及分布不直接代表吉凶或作用力量
def evaluate_annual_shensha(features):
    results = {}
    annual = features["流年"]
    names = feature_vector.shensha_types
    vector = feature_vector.period_shensha_vector(annual, "流年")
    m = len(names)
    ########## Shensha Distribution ##########
    distribution = evaluation_utils.evaluate_distribution(vector)
    total = int(distribution["總量"])
    active_shensha = [name for name, value in zip(names, vector) if value > 0]
    inactive_shensha = [name for name, value in zip(names, vector) if value == 0]
    results["神煞向量"] = vector
    results["神煞總數"] = total
    results["神煞種類數"] = total
    results["出現神煞"] = active_shensha
    results["未出現神煞"] = inactive_shensha
    results["神煞種類覆蓋率"] = (float(total / m) if m > 0 else None)
    results["神煞種類集中度"] = distribution["集中度"]
    results["神煞種類信息熵"] = distribution["信息熵"]
    ########## Shensha Group Distribution ##########
    groups = annual["流年神煞"]
    group_names = list(groups.keys())
    group_counts = np.array([len(set(groups[group])) for group in group_names], dtype = int)
    group_distribution = evaluation_utils.evaluate_distribution(group_counts)
    group_total = int(group_distribution["總量"])
    maximum = np.max(group_counts) if len(group_counts) > 0 else 0
    results["神煞分類評估"] = {
        "神煞分類": group_names,
        "各類神煞數量": group_counts,
        "各類神煞比例": group_distribution["比例"],
        "分類神煞總數": group_total,
        "涉及神煞分類": [group for group, count in zip(group_names, group_counts) if count > 0],
        "未涉及神煞分類": [group for group, count in zip(group_names, group_counts) if count == 0],
        "主要神煞分類": [group for group, count in zip(group_names, group_counts) if count == maximum and count > 0],
        "神煞分類覆蓋率": (float(np.count_nonzero(group_counts) / len(group_names)) if len(group_names) > 0 else None),
        "神煞分類集中度": group_distribution["集中度"],
        "神煞分類信息熵": group_distribution["信息熵"]
    }
    return results

########## /////----------流年綜合評估----------///// ##########
def evaluate_annual(features, annual_weight):
    # Validation
    if not np.isfinite(annual_weight) or annual_weight < 0:
        raise ValueError("Annual weight must be finite and non-negative")
    ########## Intermediate Results ##########
    annual_elements = evaluate_annual_elements(features)
    annual_element_balance = evaluate_annual_element_balance(features, annual_elements, annual_weight)
    annual_day_master = evaluate_annual_day_master(features, annual_element_balance, annual_weight)
    ########## Results ##########
    results = {
        "流年權重": annual_weight,
        "五行評估": annual_elements,
        "十神評估": evaluate_annual_ten_gods(features),
        "喜忌評估": evaluate_annual_favourability(features, annual_elements),
        "日主評估": annual_day_master,
        "五行平衡評估": annual_element_balance,
        "格局評估": evaluate_annual_structure(features, annual_day_master, annual_element_balance),
        "干支關係評估": evaluate_annual_relations(features),
        "合局評估": evaluate_annual_combinations(features),
        "神煞評估": evaluate_annual_shensha(features)
    }
    return results
