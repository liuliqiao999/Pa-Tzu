import numpy as np
import constant
import feature_vector
import evaluation_utils

pillars = constant.natal_pillars

########## /////----------日主狀態評估----------///// ##########
def evaluate_day_master(features):
    results = {}
    day_master = features["原局"]["日主"]
    scores = np.array([day_master["得令分數"], day_master["得地分數"], day_master["得勢分數"]], dtype = float)
    maximum = np.max(scores)
    minimum = np.min(scores)
    results["日主強弱"] = day_master["日主強弱"]
    results["支持分數"] = scores
    sources = ["得令", "得地", "得勢"]
    results["主要支持來源"] = [source for source, score in zip(sources, scores) if score == maximum]
    results["最弱支持來源"] = [source for source, score in zip(sources, scores) if score == minimum]
    return results

########## /////----------五行平衡評估----------///// ##########
def evaluate_element_balance(features):
    results = {}
    elements = features["原局"]["五行"]
    counts = np.array(elements["五行統計"])
    ratios = np.array(elements["五行比例"], dtype = float)
    hidden = np.array(elements["藏干五行統計"])
    names = constant.five_elements
    maximum = np.max(ratios)
    minimum = np.min(ratios)
    results["主要五行"] = [element for element, ratio in zip(names, ratios) if ratio == maximum]
    results["最弱五行"] = [element for element, ratio in zip(names, ratios) if ratio == minimum]
    results["缺失五行"] = [element for element, count in zip(names, counts) if count == 0]
    results["完全缺失五行"] = [element for element, count, hidden_count in zip(names, counts, hidden) if count == 0 and hidden_count == 0]
    # Distribution statistics
    results["五行集中度"] = (evaluation_utils.calculate_normalised_HHI(ratios, normalised = True))
    results["五行信息熵"] = (evaluation_utils.calculate_normalised_entropy(ratios, normalised = True))
    return results


########## /////----------十神評估----------///// ##########
def evaluate_ten_gods(features):
    results = {}
    ten_gods = features["原局"]["十神"]
    counts = np.array(ten_gods["十神數量"], dtype = float)
    strengths = np.array(ten_gods["十神力量"], dtype = float)
    group_strengths = np.array(ten_gods["十神組別力量"], dtype = float)
    gods = constant.ten_gods
    groups = constant.ten_god_groups
    ########## Distribution Evaluation ##########
    count_distribution = evaluation_utils.evaluate_distribution(counts)
    strength_distribution = evaluation_utils.evaluate_distribution(strengths)
    group_distribution = evaluation_utils.evaluate_distribution(group_strengths)
    ########## Extremal Values ##########
    count_max = np.max(counts)
    count_min = np.min(counts)
    strength_max = np.max(strengths)
    strength_min = np.min(strengths)
    group_max = np.max(group_strengths)
    group_min = np.min(group_strengths)
    ########## 十神數量 ##########
    results["數量最多十神"] = [god for god, count in zip(gods, counts) if count == count_max]
    results["數量最少十神"] = [god for god, count in zip(gods, counts) if count == count_min]
    results["缺失十神"] = [god for god, count in zip(gods, counts) if count == 0]
    results["十神數量集中度"] = count_distribution["集中度"]
    results["十神數量信息熵"] = count_distribution["信息熵"]
    ########## 十神力量 ##########
    results["最強十神"] = [god for god, strength in zip(gods, strengths) if strength == strength_max]
    results["最弱十神"] = [god for god, strength in zip(gods, strengths) if strength == strength_min]
    strength_ratios = strength_distribution["比例"]
    results["十神力量比例"] = (strength_ratios if strength_ratios is not None else np.zeros_like(strengths))
    results["十神力量集中度"] = strength_distribution["集中度"]
    results["十神力量信息熵"] = strength_distribution["信息熵"]
    ########## 十神組別 ##########
    results["最強十神組別"] = [group for group, strength in zip(groups, group_strengths) if strength == group_max]
    results["最弱十神組別"] = [group for group, strength in zip(groups, group_strengths) if strength == group_min]
    results["缺失十神組別"] = [group for group, strength in zip(groups, group_strengths) if strength == 0]
    group_ratios = group_distribution["比例"]
    results["十神組別力量比例"] = (group_ratios if group_ratios is not None else np.zeros_like(group_strengths))
    results["十神組別集中度"] = group_distribution["集中度"]
    results["十神組別信息熵"] = group_distribution["信息熵"]
    return results


########## /////----------格局評估----------///// ##########
def evaluate_structure(features):
    results = {}
    structure = features["原局"]["格局"]["特殊格局"]
    strengths = np.array(features["原局"]["五行"]["五行關係力量"], dtype = float)
    # [官殺, 印星, 比劫, 食傷, 財星]
    total = np.sum(strengths)
    # Supporting and non-supporting strengths
    support = strengths[1] + strengths[2]
    non_support = strengths[0] + strengths[3] + strengths[4]
    results["特殊格局"] = structure
    results["普通命局"] = structure is None
    results["生扶力量"] = float(support)
    results["非生扶力量"] = float(non_support)
    results["生扶比例"] = (float(support / total) if total > 0 else None)
    results["非生扶比例"] = (float(non_support / total) if total > 0 else None)
    results["生扶力量差"] = (float((support - non_support) / total) if total > 0 else None)
    # Special structure evaluation
    results["特殊格局評估"] = {}
    if structure is not None:
        for name in structure:
            results["特殊格局評估"][name] = (evaluation_utils.evaluate_single_structure(name, strengths))
    return results


# 原局干支關係評估
def evaluate_relations(features):
    results = {}
    matrices = feature_vector.relation_matrices(features)
    for relation_type, matrix in matrices.items():
        results[relation_type] = evaluation_utils.evaluate_relation_matrix(matrix, pillars)
    multi_relations = feature_vector.multi_pillar_relations(features)
    for relation_type, hyperedges in multi_relations.items():
        results[relation_type] = evaluation_utils.evaluate_hyperedges(hyperedges, pillars)
    punishments = feature_vector.punishment_vectors(features["原局"]["干支關係"]["地支相刑"])
    results["地支相刑"] = evaluation_utils.evaluate_hyperedges(punishments, pillars)
    return results

# 原局喜忌評估
def evaluate_favourability(features):
    results = {}
    elements = features["原局"]["五行"]
    structure = features["原局"]["格局"]
    favourable_elements = structure["喜用五行"]
    unfavourable_elements = structure["忌用五行"]
    favourable_relations = structure["喜用關係"]
    unfavourable_relations = structure["忌用關係"]
    results["喜用五行"] = favourable_elements
    results["忌用五行"] = unfavourable_elements
    results["喜用關係"] = favourable_relations
    results["忌用關係"] = unfavourable_relations
    # 五行喜忌
    results["明面五行喜忌"] = evaluation_utils.evaluate_favourability_distribution(elements["五行統計"], constant.five_elements, favourable_elements, unfavourable_elements)
    # 藏干喜忌
    results["藏干五行喜忌"] = evaluation_utils.evaluate_favourability_distribution(elements["藏干五行統計"], constant.five_elements, favourable_elements, unfavourable_elements)
    results["五行關係力量喜忌"] = evaluation_utils.evaluate_favourability_distribution( elements["五行關係力量"], constant.five_element_actions, favourable_relations, unfavourable_relations)
    return results


########## 合化五行分布評估 ##########
# 只統計最終狀態為 1 的合局; 每個符合條件的合局計為一次化神出現
# 此處統計的是化神分布，而非五行力量轉移; 不增加或扣除原局五行力量
def evaluate_transformed_elements(combinations, favourable, unfavourable):
    results = {}
    names = constant.five_elements
    counts = np.zeros(len(names), dtype = int)
    for combination in combinations:
        if combination["最終狀態"] != 1:
            continue
        element = combination["化神"]
        index = names.index(element)
        counts[index] += 1
    ########## Distribution Evaluation ##########
    distribution = evaluation_utils.evaluate_distribution(counts)
    maximum = np.max(counts)
    ########## Results ##########
    results["化神五行統計"] = counts
    results["化神五行比例"] = distribution["比例"]
    results["主要化神"] = [element for element, count in zip(names, counts) if count == maximum and count > 0]
    results["化神集中度"] = distribution["集中度"]
    results["化神信息熵"] = distribution["信息熵"]
    results["化神喜忌評估"] = (evaluation_utils.evaluate_favourability_distribution(counts, names, favourable, unfavourable))
    return results

########## 單類合局評估 ##########
def evaluate_combination_group(combinations, favourable, unfavourable):
    results = {}
    # Initial and final states
    initial_statuses = [combination["合化條件"] for combination in combinations]
    final_statuses = [combination["最終狀態"]for combination in combinations]
    results["初步合化評估"] = (evaluation_utils.evaluate_combination_status(initial_statuses))
    results["最終合化評估"] = (evaluation_utils.evaluate_combination_status(final_statuses))
    results["狀態轉移評估"] = (evaluation_utils.evaluate_combination_transition(combinations))# State transition
    results["化神評估"] = (evaluate_transformed_elements(combinations, favourable, unfavourable))
    return results


########## 原局合化綜合評估 ##########
def evaluate_combinations(features):
    results = {}
    combinations = features["原局"]["合化分析"]
    structure = features["原局"]["格局"]
    favourable = structure["喜用五行"]
    unfavourable = structure["忌用五行"]
    combination_types = ["天干五合", "地支六合", "地支三合", "地支三會"]
    all_combinations = []
    for name in combination_types:
        groups = combinations[name]
        results[name] = evaluate_combination_group(groups, favourable, unfavourable)
        all_combinations.extend(groups)
    # Overall combination distribution
    results["整體合化評估"] = (evaluate_combination_group(all_combinations, favourable, unfavourable))
    results["天干爭合數量"] = len(combinations["天干爭合候選"])
    results["地支合局重疊數量"] = len(combinations["地支合局重疊"])
    results["未定優先級數量"] = sum(conflict["優先合局"] is None for conflict in combinations["地支合局優先級"])
    return results


########## /////----------神煞評估----------///// ##########
# Bipartite Graph Theory
# G = (U, V, E)
# U -> 神煞種類集合
# V -> 四柱柱位集合
# E -> 神煞與柱位之間的關係
# Biadjacency matrix S, dimension: m x n;  m = number of shensha types;  n = number of pillars
# S[i, j] = 1, 若第 i 種神煞出現在第 j 柱
# Shensha degree vector: r = S @ 1_n
# Pillar degree vector:  c = S.T @ 1_m
# Bipartite Handshake Lemma: sum(r) = sum(c) = |E|
# Maximum possible edges: m * n
# Bipartite graph density: |E| / (m * n)
# 此處僅描述神煞的分布及拓撲結構, 不代表神煞的實際力量、喜忌或吉凶
def evaluate_shensha(features):
    results = {}
    matrix = feature_vector.shensha_matrix(features)
    names = feature_vector.shensha_types
    m, n = matrix.shape
    ########## Degree Vectors ##########
    shensha_degrees = np.sum(matrix, axis = 1)
    pillar_degrees = np.sum(matrix, axis = 0)
    ########## Overall Distribution ##########
    total = int(np.sum(shensha_degrees))
    active_count = int(np.count_nonzero(shensha_degrees))
    maximum = np.max(shensha_degrees) if m > 0 else 0
    ratios = shensha_degrees / total if total > 0 else None
    ########## 神煞統計 ##########
    results["神煞總數"] = total
    results["神煞種類數"] = active_count
    results["各類神煞數量"] = shensha_degrees
    results["各柱神煞數量"] = pillar_degrees
    results["出現神煞"] = [name for name, degree in zip(names, shensha_degrees) if degree > 0]
    results["重複神煞"] = {name: int(degree) for name, degree in zip(names, shensha_degrees) if degree > 1}
    results["主要神煞"] = [name for name, degree in zip(names, shensha_degrees) if degree == maximum and degree > 0]
    results["神煞種類覆蓋率"] = (float(active_count / m) if m > 0 else None)
    ########## Overall Network ##########
    capacity = m * n
    results["神煞關係密度"] = (float(total / capacity) if capacity > 0 else None)
    results["神煞種類集中度"] = (evaluation_utils.calculate_normalised_HHI(ratios, normalised = True))
    results["神煞種類信息熵"] = (evaluation_utils.calculate_normalised_entropy(ratios, normalised = True))
    ########## Pillar Distribution ##########
    results["柱位分布評估"] = (evaluation_utils.evaluate_pillar_degrees(pillar_degrees, pillars))
    return results

########## /////----------原局綜合評估----------///// ##########
def evaluate_natal(features):
    results = {}
    results["日主評估"] = evaluate_day_master(features)
    results["五行評估"] = evaluate_element_balance(features)
    results["十神評估"] = evaluate_ten_gods(features)
    results["格局評估"] = evaluate_structure(features)
    results["喜忌評估"] = evaluate_favourability(features)
    results["干支關係評估"] = evaluate_relations(features)
    results["合化評估"] = evaluate_combinations(features)
    results["神煞評估"] = evaluate_shensha(features)
    return results
