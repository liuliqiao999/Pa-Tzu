import constant
import numpy as np
import seasonal_rules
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

# 季節特徵編碼類別
command_symbols = list(constant.ten_stems) + list(seasonal_rules.command_special_elements)
climate_condition_values = (list(constant.five_elements) + list(constant.ten_stems) + list(constant.solar_terms))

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

# 帶有效性標記的數值向量
def masked_numeric_vector(values, dtype = int):
    return {"向量": np.array([value if value is not None else 0 for value in values], dtype = dtype), "有效": np.array([int(value is not None) for value in values], dtype = int)}

# 帶有效性標記的有序類別向量
def ordinal_vector(values, categories, offset = 0):
    codes = [categories.index(value) - offset if value is not None else None for value in values]
    return masked_numeric_vector(codes)

# 逐項類別編碼, 保留類別排列順序
def categorical_matrix(values, categories):
    matrix = np.zeros((len(values), len(categories)), dtype = int)
    valid = np.zeros(len(values), dtype = int)
    for i, value in enumerate(values):
        if value is not None:
            matrix[i, categories.index(value)] = 1
            valid[i] = 1
    return {"矩陣": matrix, "有效": valid}

# 多組柱位編碼, 區分無匹配及未知柱位
def position_matrix(positions):
    matrix = np.zeros((len(positions), len(pillars)), dtype = int)
    valid = np.zeros(len(positions), dtype = int)
    for i, position in enumerate(positions):
        if position is not None:
            matrix[i] = multi_hot_vector(position, pillars)
            valid[i] = 1
    return {"矩陣": matrix, "有效": valid}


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

########## /////----------人元司令向量----------///// ##########

# 人元司令時間分布矩陣; 每行對應一個完整司令階段
def command_distribution_vectors(distribution):
    commands = list(distribution)

    matrix = np.array([
        multi_hot_vector(list(command), command_symbols)
        for command in commands
    ], dtype = int).reshape(len(commands), len(command_symbols))

    return {
        "司令階段": matrix,
        "時間比例": np.array(list(distribution.values()), dtype = float)
    }


# 人元司令特徵向量
def command_vectors(command):
    results = {}
    results["月令進度"] = float(command["月令區間"]["月令進度"])
    results["司令符號"] = multi_hot_vector(command["司令符號"], command_symbols)
    results["司令五行"] = categorical_matrix(command["司令五行"], constant.five_elements)
    results["司令十神"] = categorical_matrix(command["司令十神"], constant.ten_gods)
    results["司令十神組別"] = categorical_matrix(command["司令十神組別"], constant.ten_god_groups)
    results["司令五行關係"] = np.array(command["司令五行關係"], dtype = int)
    results["司令天干柱位"] = position_matrix(command["司令天干柱位"])
    for key in ["司令生扶", "司令透干", "司令透月干", "司令藏干匹配", "司令藏干五行匹配", "司令本氣匹配", "司令月支生扶一致"]:
        results[key] = masked_numeric_vector(command[key])
    results["月支生扶"] = int(command["月支生扶"])
    results["司令時間分布"] = command_distribution_vectors(command["司令時間分布"])
    return results

########## /////----------寒暖燥濕向量----------///// ##########
# 寒暖燥濕矩陣; 第一行為寒暖, 第二行為燥濕
def climatic_matrix(thermal_values, moisture_values):
    if len(thermal_values) != len(moisture_values):
        raise ValueError("Inconsistent climatic dimensions")
    thermal = ordinal_vector(thermal_values, seasonal_rules.thermal_states, offset = 2)
    moisture = ordinal_vector(moisture_values, seasonal_rules.moisture_states, offset = 2)
    return {
        "矩陣": np.vstack([thermal["向量"], moisture["向量"]]),
        "有效": np.vstack([thermal["有效"], moisture["有效"]])
    }


# 原局寒暖燥濕特徵
def climate_vectors(climate):
    return {
        "月令": climatic_matrix([climate["月令寒暖"]], [climate["月令燥濕"]]),
        "天干": climatic_matrix(climate["天干寒暖"],climate["天干燥濕"]),
        "地支": climatic_matrix(climate["地支寒暖"], climate["地支燥濕"]),
        "司令": climatic_matrix(climate["司令寒暖"], climate["司令燥濕"])
    }

########## /////----------調候向量----------///// ##########
# 調候候選天干的存在性、透藏、通根及干支關係向量
def climate_stem_vectors(analysis):
    if analysis is None:
        return None
    results = {}
    stems = analysis["調候天干"]
    visibility = analysis["透干分析"]
    roots = analysis["藏干通根分析"]
    relations = analysis["五行關係分析"]
    combinations = analysis["潛在五合分析"]
    results["調候天干"] = categorical_matrix(stems, constant.ten_stems)
    results["存在性"] = masked_numeric_vector(analysis["存在性"])
    results["天干柱位"] = position_matrix(visibility["天干柱位"])
    for key in ["天干存在", "透干", "透月干"]:
        results[key] = masked_numeric_vector(visibility[key])
    for key in ["藏干柱位", "通根柱位", "本氣根柱位"]:
        results[key] = position_matrix(roots[key])
    for key in ["藏干存在", "通根", "月支通根"]:
        results[key] = masked_numeric_vector(roots[key])
    results["通根層級"] = np.array(roots["通根層級"], dtype = int).reshape(len(stems), len(pillars))
    results["五行關係"] = np.array(relations["五行關係"], dtype = int).reshape(len(stems), len(pillars))
    for key in ["生扶柱位", "受剋柱位", "洩耗柱位"]:
        results[key] = position_matrix(relations[key])
    results["潛在五合柱位"] = position_matrix(combinations["潛在五合柱位"])
    results["潛在合化五行"] = categorical_matrix(combinations["潛在合化五行"], constant.five_elements)
    return results

# 調候位置偏好向量
def climate_preference_vectors(preferences):
    results = []
    for preference in preferences:
        results.append({
            "偏好類型": multi_hot_vector([preference["偏好類型"]], seasonal_rules.climate_preference_types),
            "調候天干": categorical_matrix(preference["調候天干"], constant.ten_stems),
            "偏好匹配": masked_numeric_vector(preference["偏好匹配"])
        })
    return results


# 調候特殊條件及操作向量
def climate_conditional_vectors(conditional_rules):
    results = []
    for rule in conditional_rules:
        condition_type, condition_value = rule["條件"]
        action_type, action_stems = rule["操作"]
        results.append({
            "條件類型": multi_hot_vector([condition_type], seasonal_rules.climate_condition_types),
            "條件參數": multi_hot_vector([condition_value], climate_condition_values),
            "操作類型": multi_hot_vector([action_type], seasonal_rules.climate_action_types),
            "操作天干": categorical_matrix(action_stems, constant.ten_stems),
            "條件成立": masked_numeric_vector([rule["條件成立"]])
        })
    return results


# 調候特徵向量整合
def climate_regulation_vectors(regulation):
    return {
        "調候主要取用": categorical_vector(regulation["調候主要取用"], constant.ten_stems),
        "調候輔助取用": categorical_vector(regulation["調候輔助取用"], constant.ten_stems),
        "調候主要取用分析": climate_stem_vectors(regulation["調候主要取用分析"]),
        "調候輔助取用分析": climate_stem_vectors(regulation["調候輔助取用分析"]),
        "調候位置偏好": climate_preference_vectors(regulation["調候位置偏好分析"]),
        "調候特殊條件": climate_conditional_vectors(regulation["調候特殊條件分析"])
    }

########## /////----------季節向量整合----------///// ##########
def seasonal_vectors(features):
    seasonal = features["原局"]["季節"]
    return {
        "人元司令": command_vectors(seasonal["人元司令"]),
        "寒暖燥濕": climate_vectors(seasonal["寒暖燥濕"]),
        "調候": climate_regulation_vectors(seasonal["調候"])
    }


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

########## /////----------歲運人元司令向量----------///// ##########
# 歲運干支與原局人元司令的關係向量
def period_command_vectors(command):
    results = {}
    results["司令符號"] = multi_hot_vector(command["司令符號"], command_symbols)
    results["司令五行"] = categorical_matrix(command["司令五行"], constant.five_elements)
    for key in ["司令天干五行關係", "司令地支五行關係"]:
        results[key] = np.array(command[key], dtype = int)
    for key in ["司令天干匹配", "司令天干生扶", "司令地支生扶", "司令藏干匹配", "司令藏干五行匹配", "司令本氣匹配"]:
        results[key] = masked_numeric_vector(command[key])
    return results

########## /////----------歲運寒暖燥濕向量----------///// ##########
# 單柱歲運干支的寒暖燥濕矩陣
def period_climate_vectors(climate):
    return {
        "天干": climatic_matrix([climate["天干寒暖"]], [climate["天干燥濕"]]),
        "地支": climatic_matrix([climate["地支寒暖"]], [climate["地支燥濕"]])
    }

########## /////----------歲運調候向量----------///// ##########
# 歲運對調候候選天干的作用向量
def period_climate_stem_vectors(analysis):
    if analysis is None:
        return None
    results = {}
    results["調候天干"] = categorical_matrix(analysis["調候天干"], constant.ten_stems)
    for key in ["存在性", "透干", "藏干存在", "通根", "通根層級", "本氣通根", "天干生扶", "地支生扶", "潛在五合"]:
        results[key] = masked_numeric_vector(analysis[key])
    for key in ["天干五行關係", "地支五行關係"]:
        results[key] = np.array(analysis[key], dtype = int)
    results["潛在合化五行"] = categorical_matrix(analysis["潛在合化五行"], constant.five_elements)
    return results

# 歲運調候特徵向量整合
def period_climate_regulation_vectors(regulation):
    return {
        "調候主要取用分析": period_climate_stem_vectors(regulation["調候主要取用分析"]),
        "調候輔助取用分析": period_climate_stem_vectors(regulation["調候輔助取用分析"]),
        "調候位置偏好": climate_preference_vectors(regulation["調候位置偏好分析"])
    }

########## /////----------歲運季節向量整合----------///// ##########
def period_seasonal_vectors(seasonal):
    return {
        "人元司令": period_command_vectors(seasonal["人元司令"]),
        "寒暖燥濕": period_climate_vectors(seasonal["寒暖燥濕"]),
        "調候": period_climate_regulation_vectors(seasonal["調候"])
    }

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
    if "季節" in period:
        results["季節"] = period_seasonal_vectors(period["季節"])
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

########## /////----------歲運人元司令交互向量----------///// ##########
def interaction_command_vectors(command):
    results = {}
    results["司令符號"] = multi_hot_vector(command["司令符號"], command_symbols)
    for position in ["天干", "地支"]:
        for relation in ["共同生扶", "共同受剋", "生扶方向一致"]:
            key = f"司令{position}{relation}"
            results[key] = masked_numeric_vector(command[key])
    return results

########## /////----------歲運寒暖燥濕交互向量----------///// ##########
def interaction_climate_vectors(climate):
    results = {}
    for position in ["天干", "地支"]:
        for dimension, states in [("寒暖", seasonal_rules.thermal_states), ("燥濕", seasonal_rules.moisture_states)]:
            key = position + dimension
            data = climate[key]
            results[key] = {
                "歲運狀態": ordinal_vector([data["大運"], data["流年"]], states, offset = 2),
                "狀態一致": int(data["狀態一致"]),
                "狀態相反": int(data["狀態相反"])
            }
    return results

########## /////----------歲運調候交互向量----------///// ##########
def interaction_climate_stem_vectors(analysis):
    if analysis is None:
        return None
    results = {}
    results["調候天干"] = categorical_matrix(analysis["調候天干"], constant.ten_stems)
    for key in ["存在性", "透干", "藏干存在", "通根", "本氣通根"]:
        for prefix in ["歲運共同", "歲運綜合"]:
            name = prefix + key
            results[name] = masked_numeric_vector(analysis[name])
    for key in ["大運透干流年通根", "流年透干大運通根"]:
        results[key] = masked_numeric_vector(analysis[key])
    return results

# 歲運調候交互向量整合
def interaction_climate_regulation_vectors(regulation):
    return {
        "調候主要取用分析": interaction_climate_stem_vectors(regulation["調候主要取用分析"]),
        "調候輔助取用分析": interaction_climate_stem_vectors(regulation["調候輔助取用分析"])
    }

########## /////----------歲運季節交互向量整合----------///// ##########
def interaction_seasonal_vectors(seasonal):
    return {
        "人元司令": interaction_command_vectors(seasonal["人元司令"]),
        "寒暖燥濕": interaction_climate_vectors(seasonal["寒暖燥濕"]),
        "調候": interaction_climate_regulation_vectors(seasonal["調候"])
    }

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
    if "季節" in interaction:
        results["季節"] = interaction_seasonal_vectors(interaction["季節"])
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
    # 季節
    if "季節" in features["原局"]:
        results["季節"] = seasonal_vectors(features)
    # 大運及流年
    for prefix in ["大運", "流年"]:
        if prefix in features:
            results[prefix] = period_vectors(features, prefix)
    # 歲運交互
    if "歲運交互" in features:
        results["歲運交互"] = interaction_vectors(features)
    return results


