import constant
import numpy as np
from itertools import combinations

########## /////----------常量定義----------///// ##########
pillars = constant.natal_pillars

punishment_types = ["寅巳申", "丑未戌", "子卯", "辰自刑", "午自刑", "酉自刑", "亥自刑"]

shensha_types = [
    # 天干類
    "祿神", "羊刃", "天乙貴人", "文昌", "金輿",
    "學堂", "詞館", "太極貴人", "國印貴人",
    "福星貴人", "天廚貴人",
    # 三合類
    "桃花", "驛馬", "華蓋", "將星", "劫煞", "亡神", "災煞",
    # 年支類
    "紅鸞", "天喜", "孤辰", "寡宿", "喪門",
    "弔客", "歲破", "披麻", "官符", "白虎",
    # 月令類
    "天德貴人", "月德貴人", "天醫", "德", "秀",
    # 日柱類
    "魁罡", "陰差陽錯", "十惡大敗", "孤鸞",
    "八專", "九醜", "空亡",
    # 綜合類
    "天赦", "四廢"
]

########## /////----------通用編碼函數----------///// ##########
# 單柱干支編碼
def single_pillar_vector(pillar):
    stem, branch = pillar
    return np.array([[constant.ten_stems.index(stem)], [constant.twelve_branches.index(branch)]], dtype = int)

# 喜忌編碼
def favourability_code(value):
    if value is True:
        return 1
    if value is False:
        return -1
    return 0

# 通用類別向量
def multi_hot_vector(values, categories):
    vector = np.zeros(len(categories), dtype = int)
    if values is not None:
        for value in values:
            vector[categories.index(value)] = 1
    return vector

# 相刑類型向量
def punishment_type_vector(punishments):
    return multi_hot_vector(punishments, punishment_types)

# 帶有效性標記的類別向量
def categorical_vector(values, categories):
    return {"向量": multi_hot_vector(values, categories), "有效": int(values is not None)}

########## /////----------五行向量----------///// ##########
def element_vectors(features):
    results = {}
    elements = features["原局"]["五行"]
    results["五行統計"] = np.array(elements["五行統計"], dtype = float)
    results["五行比例"] = np.array(elements["五行比例"], dtype = float)
    results["藏干五行統計"] = np.array(elements["藏干五行統計"], dtype = float)
    results["五行關係力量"] = np.array(elements["五行關係力量"], dtype = float)
    return results

########## /////----------十神向量----------///// ##########
def ten_god_vectors(features):
    results = {}
    ten_gods = features["原局"]["十神"]
    results["十神數量"] = np.array(ten_gods["十神數量"], dtype = float)
    results["十神力量"] = np.array(ten_gods["十神力量"], dtype = float)
    results["十神組別力量"] = np.array(ten_gods["十神組別力量"], dtype = float)
    return results

########## /////----------日主強弱向量----------///// ##########
def day_master_vector(features):
    day_master = features["原局"]["日主"]
    return np.array([day_master["得令分數"], day_master["得地分數"], day_master["得勢分數"]], dtype = float)

########## /////----------四柱矩陣----------///// ##########
def pillar_matrix(features):
    four_pillars = features["原局"]["四柱"]
    return np.hstack([single_pillar_vector(four_pillars[pillar]) for pillar in pillars]) # shape = (2,4) 

########## /////----------完整干支矩陣----------///// ##########
def full_pillar_matrix(features):
    matrices = [pillar_matrix(features)]
    for prefix in ["大運", "流年"]:
        if prefix in features:
            pillar = features[prefix][f"{prefix}干支"]
            matrices.append(single_pillar_vector(pillar))
        else:
            matrices.append(np.full((2, 1), -1, dtype = int))
    return np.hstack(matrices) # shape = (2,6) 

########## /////----------干支關係矩陣----------///// ##########
def relation_matrix(relations):
    n = len(pillars)
    matrix = np.zeros((n, n), dtype = int)
    for relation in relations:
        pillar_a, pillar_b = relation[:2] #analysis_relations.py
        i = pillars.index(pillar_a)
        j = pillars.index(pillar_b)
        matrix[i, j] = 1
        matrix[j, i] = 1
    return matrix

########## /////----------原局兩柱關係----------///// ##########
def relation_matrices(features):
    results = {}
    relations = features["原局"]["干支關係"]
    relation_types = ["天干五合", "地支六合", "地支六沖", "地支六害", "地支六破"]
    for relation_type in relation_types:
        results[relation_type] = relation_matrix(relations[relation_type])
    return results

########## /////----------多柱關係----------///// ##########
def hyperedge_vectors(relations):
    results = []
    for relation in relations:
        positions = relation[:-1]
        element = relation[-1]
        results.append({"柱位": multi_hot_vector(positions, pillars), "五行": multi_hot_vector([element], constant.five_elements)})
    return results

def multi_pillar_relations(features):
    results = {}
    relations = features["原局"]["干支關係"]
    results["地支三合"] = hyperedge_vectors(relations["地支三合"])
    results["地支三會"] = hyperedge_vectors(relations["地支三會"])
    return results

########## /////----------地支相刑----------///// ##########
def punishment_vectors(relations):
    results = []
    for relation in relations:
        positions = relation[:-1]
        punishment = relation[-1]
        results.append({"柱位": multi_hot_vector(positions, pillars), "相刑類型": punishment_type_vector([punishment])})
    return results

########## /////----------格局與喜忌----------///// ##########
def structure_vectors(features):
    results = {}
    structure = features["原局"]["格局"]
    elements = constant.five_elements
    relations = constant.five_element_actions
    structure_types = list(constant.dominant_structures) + ["從強", "從弱", "從官殺", "從兒", "從財"]
    results["特殊格局"] = categorical_vector(structure["特殊格局"], structure_types)
    results["普通命局"] = int(structure["特殊格局"] is None)
    results["喜用關係"] = categorical_vector(structure["喜用關係"], relations)
    results["忌用關係"] = categorical_vector(structure["忌用關係"], relations)
    results["喜用五行"] = categorical_vector(structure["喜用五行"], elements)
    results["忌用五行"] = categorical_vector(structure["忌用五行"], elements)
    return results


########## /////----------合化狀態----------///// ##########
def combination_vectors(features):
    results = {}
    combinations = features["原局"]["合化分析"]
    elements = constant.five_elements
    combination_types = ["天干五合", "地支六合", "地支三合", "地支三會"]
    for combination_type in combination_types:
        results[combination_type] = []
        for combination in combinations[combination_type]:
            positions = multi_hot_vector(combination["柱位"], pillars)
            element = multi_hot_vector([combination["化神"]], elements)
            data = {
                "柱位": positions,
                "化神": element,
                "合化條件": combination["合化條件"],
                "最終狀態": combination["最終狀態"]
            }
            if combination_type == "天干五合":
                data["距離"] = combination["距離"]
            results[combination_type].append(data)
    return results

########## /////----------神煞矩陣----------///// ##########
def shensha_matrix(features):
    shensha = features["原局"]["神煞"]
    matrix = np.zeros((len(shensha_types), len(pillars)), dtype = int)
    for name, positions in shensha.items():
        matrix[shensha_types.index(name)] = multi_hot_vector(positions, pillars)
    return matrix

############### //////////？？？？？/////----------歲運----------/////？？？？？////////// ###############
########## /////----------歲運十神向量----------///// ##########
def period_ten_god_vectors(period, prefix):
    results = {}
    ten_gods = constant.ten_gods
    results["天干十神"] = multi_hot_vector([period[f"{prefix}天干十神"]], ten_gods)
    hidden = period[f"{prefix}藏干十神"]
    hidden_matrix = np.zeros((3, 10), dtype = int)
    for i, ten_god in enumerate(hidden):
        hidden_matrix[i] = multi_hot_vector([ten_god], ten_gods)
    results["藏干十神"] = hidden_matrix
    return results


########## /////----------歲運干支關係----------///// ##########
def period_relation_vectors(period):
    results = {}
    relations = period["刑沖合害"]
    relation_types = [
        "天干五合",
        "地支六沖",
        "地支六合",
        "地支六害",
        "地支六破",
        "地支半合",
        "地支半會"
    ]
    for relation_type in relation_types:
        results[relation_type] = multi_hot_vector(relations[relation_type], pillars)
    return results


########## /////----------歲運多柱關係----------///// ##########
def period_multi_pillar_vectors(period, prefix):
    results = {}
    relations = period["刑沖合害"]
    if prefix == "大運":
        positions = constant.luck_pillars
        period_position = "luck"
    elif prefix == "流年":
        positions = constant.annual_pillars
        period_position = "annual"
    else:
        raise ValueError("Invalid period prefix")
    for relation_type in ["地支三合", "地支三會"]:
        results[relation_type] = []
        for combination in relations[relation_type]:
            vector = multi_hot_vector(list(combination) + [period_position], positions)
            results[relation_type].append(vector)
    return results


########## /////----------歲運相刑向量----------///// ##########
def period_punishment_vectors(features, prefix):
    results = []
    four_pillars = features["原局"]["四柱"]
    period = features[prefix]
    period_pillar = period[f"{prefix}干支"]
    branches = [four_pillars[pillar][1] for pillar in pillars]
    branches.append(period_pillar[1])
    n = len(branches)
    period_index = n - 1
    punishments = period["刑沖合害"]["地支相刑"]
    for punishment in punishments:
        if punishment.endswith("自刑"):
            target = [punishment[0]] * 2
        else:
            target = list(punishment)
        for indices in combinations(range(n), len(target)):
            # 必須包含大運或流年
            if period_index not in indices:
                continue
            selected = [branches[i] for i in indices]
            if sorted(selected) != sorted(target):
                continue
            vector = np.zeros(n, dtype = int)
            vector[list(indices)] = 1
            results.append({"柱位": vector, "相刑類型": punishment_type_vector([punishment])})
    return results


########## /////----------歲運合局向量----------///// ##########
def period_combination_vectors(period):
    results = {}
    combination_types = [("天干五合五行", "天干五合喜忌"), ("地支六合五行", "地支六合喜忌"), ("地支三合五行", "地支三合喜忌"), ("地支三會五行", "地支三會喜忌")]
    for element_key, favourability_key in combination_types:
        results[element_key] = []
        elements = period[element_key]
        favourabilities = period[favourability_key]
        for element, favourable in zip(elements, favourabilities):
            vector = multi_hot_vector([element], constant.five_elements)
            results[element_key].append({"五行": vector,"喜忌": favourability_code(favourable)})
    return results

########## /////----------歲運神煞向量----------///// ##########
def period_shensha_vector(period, prefix):
    names = []
    for group in period[f"{prefix}神煞"].values():
        names.extend(group)
    return multi_hot_vector(names, shensha_types)


########## /////----------歲運向量整合----------///// ##########
def period_vectors(features, prefix):
    results = {}
    period = features[prefix]
    results["干支"] = single_pillar_vector(period[f"{prefix}干支"])
    results["十神"] = period_ten_god_vectors(period, prefix)
    results["天干喜忌"] = favourability_code(period[f"{prefix}天干喜忌"])
    results["地支喜忌"] = favourability_code(period[f"{prefix}地支喜忌"])
    results["藏干喜忌"] = np.array([favourability_code(value) for value in period[f"{prefix}藏干喜忌"]], dtype = int)
    results["喜忌加權"] = np.array(period[f"{prefix}喜忌加權"], dtype = float)
    results["干支關係"] = period_relation_vectors(period)
    results["多柱關係"] = period_multi_pillar_vectors(period, prefix)
    results["地支相刑"] = period_punishment_vectors(features, prefix)
    results["合局"] = period_combination_vectors(period)
    results["神煞"] = period_shensha_vector(period, prefix)
    return results

############### //////////？？？？？/////----------交互作用----------/////？？？？？////////// ###############
########## /////----------大運流年關係----------///// ##########
def luck_annual_relation_vector(interaction):
    relations = interaction["大運流年關係"]
    relation_types = ["天干五合", "地支六沖", "地支六合", "地支六害", "地支六破", "地支相刑", "地支半合", "地支半會"]
    return np.array([int(bool(relations[name])) for name in relation_types], dtype = int)

########## /////----------大運流年合局向量----------///// ##########
def luck_annual_combination_vectors(interaction):
    results = {}
    elements = {**interaction["大運流年合局五行"],**interaction["大運流年半合半會五行"]}
    favourabilities = interaction["大運流年合局喜忌"]
    combination_types = ["天干五合", "地支六合", "地支半合", "地支半會"]
    for name in combination_types:
        element = elements[f"{name}五行"]
        favourable = favourabilities[f"{name}喜忌"]
        vector = multi_hot_vector([element] if element is not None else [], constant.five_elements)
        results[name] = {"五行": vector, "喜忌": favourability_code(favourable)}
    return results

########## /////----------三層干支關係----------///// ##########
def three_layer_relation_vectors(interaction):
    results = {}
    relations = interaction["三層關係"]
    positions = constant.all_pillars
    for name in ["地支三合", "地支三會"]:
        results[name] = []
        for pillar in relations[name]:
            vector = multi_hot_vector([pillar, "luck", "annual"], positions)
            results[name].append(vector)
    return results

########## /////----------三層合局向量----------///// ##########
def three_layer_combination_vectors(interaction):
    results = {}
    elements = interaction["三層合局五行"]
    favourabilities = interaction["三層合局喜忌"]
    for name in ["地支三合", "地支三會"]:
        results[name] = []
        for element, favourable in zip(elements[f"{name}五行"], favourabilities[f"{name}喜忌"]):
            vector = multi_hot_vector([element], constant.five_elements)
            results[name].append({"五行": vector, "喜忌": favourability_code(favourable)})
    return results

########## /////----------歲運特殊關係----------///// ##########
def special_interaction_vector(interaction):
    special = interaction["歲運特殊關係"]
    special_types = ["歲運並臨", "伏吟", "反吟"]
    return np.array([int(special[name]) for name in special_types], dtype = int)

########## /////----------原局歲運特殊關係----------///// ##########
def original_period_special_matrix(special):
    special_types = ["伏吟", "反吟"]
    return np.array([multi_hot_vector(special[name], pillars) for name in special_types], dtype = int)

########## /////----------三層相刑向量----------///// ##########
def three_layer_punishment_vectors(features):
    results = []
    four_pillars = features["原局"]["四柱"]
    luck_branch = features["大運"]["大運干支"][1]
    annual_branch = features["流年"]["流年干支"][1]
    interaction = features["歲運交互"]
    punishments = interaction["三層關係"]["地支三刑"]
    for pillar in punishments:
        branch = four_pillars[pillar][1]
        branches = {branch, luck_branch, annual_branch}
        if branches == {"寅", "巳", "申"}:
            punishment = "寅巳申"
        elif branches == {"丑", "未", "戌"}:
            punishment = "丑未戌"
        else:
            raise ValueError("Invalid three-layer punishment")
        vector = multi_hot_vector([pillar, "luck", "annual"], constant.all_pillars)
        results.append({"柱位": vector,"相刑類型": punishment_type_vector([punishment])})
    return results

########## /////----------歲運交互向量整合----------///// ##########
def interaction_vectors(features):
    results = {}
    interaction = features["歲運交互"]
    results["大運流年關係"] = luck_annual_relation_vector(interaction)
    results["大運流年相刑類型"] = punishment_type_vector(interaction["大運流年關係"]["地支相刑"])
    results["大運流年合局"] = luck_annual_combination_vectors(interaction)
    results["三層關係"] = three_layer_relation_vectors(interaction)
    results["三層相刑"] = three_layer_punishment_vectors(features)
    results["三層合局"] = three_layer_combination_vectors(interaction)
    results["歲運特殊關係"] = special_interaction_vector(interaction)
    results["原局大運特殊關係"] = original_period_special_matrix(interaction["原局大運特殊關係"])
    results["原局流年特殊關係"] = original_period_special_matrix(interaction["原局流年特殊關係"])
    return results


########## /////----------數值特徵總入口----------///// ##########
def extract_feature_vectors(features):
    results = {}
    relations = features["原局"]["干支關係"]
    # 原局
    results["四柱"] = pillar_matrix(features)
    results["完整干支"] = full_pillar_matrix(features)
    results["五行"] = element_vectors(features)
    results["十神"] = ten_god_vectors(features)
    results["日主強弱"] = day_master_vector(features)
    results["干支關係"] = relation_matrices(features)
    results["多柱關係"] = multi_pillar_relations(features)
    results["地支相刑"] = punishment_vectors(relations["地支相刑"])
    results["格局"] = structure_vectors(features)
    results["合化狀態"] = combination_vectors(features)
    results["神煞"] = shensha_matrix(features)
    # 大運及流年
    for prefix in ["大運", "流年"]:
        if prefix in features:
            results[prefix] = period_vectors(features, prefix)
    # 歲運交互
    if "歲運交互" in features:
        results["歲運交互"] = interaction_vectors(features)
    return results


