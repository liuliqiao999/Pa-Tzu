import analysis_five_elements
import analysis_ten_gods
import analysis_relations
import analysis_combination
import analysis_shensha
import analysis_luck
import analysis_annual
import analysis_interaction
import analysis_seasonal


########## /////----------五行特徵----------///// ##########
def extract_element_features(four_pillars):
    results = {}
    day_stem = four_pillars["day"][0]
    results["五行統計"] = analysis_five_elements.analyse_five_elements(four_pillars)
    results["五行比例"] = analysis_five_elements.element_ratio(four_pillars)
    results["藏干五行統計"] = analysis_five_elements.analyse_hidden_elements(four_pillars)
    results["天干通根"] = analysis_five_elements.analyse_roots(four_pillars)
    results["日主根氣"] = analysis_five_elements.root_strength(day_stem, four_pillars)
    results["五行關係力量"] = analysis_five_elements.relation_strength(four_pillars)
    return results

########## /////----------十神特徵----------///// ##########
def extract_ten_god_features(four_pillars):
    results = {}
    results["天干十神"] = analysis_ten_gods.analyse_stem_ten_gods(four_pillars)
    results["藏干十神"] = analysis_ten_gods.analyse_hidden_ten_gods(four_pillars)
    results["十神數量"] = analysis_ten_gods.ten_god_counts(four_pillars)
    results["十神力量"] = analysis_ten_gods.ten_god_strength(four_pillars)
    results["十神組別力量"] = analysis_ten_gods.ten_god_groups_strength(four_pillars)
    return results

########## /////----------日主強弱特徵----------///// ##########
def extract_day_master_features(four_pillars):
    results = {}
    results["日主"] = four_pillars["day"][0]
    results["旺相休囚死"] = analysis_five_elements.seasonal_state(four_pillars)
    results["得令"] = analysis_five_elements.has_seasonal_support(four_pillars)
    results["得地"] = analysis_five_elements.has_root_support(four_pillars)
    results["得勢"] = analysis_five_elements.has_overall_support(four_pillars)
    results["得令分數"] = analysis_five_elements.season_score(four_pillars)
    results["得地分數"] = analysis_five_elements.root_score(four_pillars)
    results["得勢分數"] = analysis_five_elements.support_score(four_pillars)
    results["日主強弱"] = analysis_five_elements.day_master_strength(four_pillars)
    return results

########## /////----------格局與喜忌特徵----------///// ##########
def extract_structure_features(four_pillars):
    results = {}
    results["特殊格局"] = analysis_five_elements.special_structure(four_pillars)
    results["喜用關係"] = analysis_five_elements.favourable_relations(four_pillars)
    results["忌用關係"] = analysis_five_elements.unfavourable_relations(four_pillars)
    results["喜用五行"] = analysis_five_elements.favourable_elements(four_pillars)
    results["忌用五行"] = analysis_five_elements.unfavourable_elements(four_pillars)
    return results

########## /////----------原局干支關係----------///// ##########
def extract_relation_features(four_pillars):
    results = {}
    results["天干五合"] = analysis_relations.analyse_stem_combinations(four_pillars)
    results["地支六合"] = analysis_relations.analyse_branch_combinations(four_pillars)
    results["地支六沖"] = analysis_relations.analyse_branch_clashes(four_pillars)
    results["地支六害"] = analysis_relations.analyse_branch_harms(four_pillars)
    results["地支六破"] = analysis_relations.analyse_branch_breaks(four_pillars)
    results["地支三合"] = analysis_relations.analyse_branch_three_combinations(four_pillars)
    results["地支三會"] = analysis_relations.analyse_branch_three_meetings(four_pillars)
    results["地支相刑"] = analysis_relations.analyse_branch_punishments(four_pillars)
    return results

########## /////----------季節特徵----------///// ##########
def extract_seasonal_features(four_pillars, natal_datetime):
    return analysis_seasonal.analyse_seasonal(four_pillars, natal_datetime)

########## /////----------原局特徵總入口----------///// ##########
def extract_natal_features(four_pillars, natal_datetime = None):
    results = {}
    results["四柱"] = four_pillars
    results["五行"] = extract_element_features(four_pillars)
    results["十神"] = extract_ten_god_features(four_pillars)
    results["日主"] = extract_day_master_features(four_pillars)
    results["格局"] = extract_structure_features(four_pillars)
    results["神煞"] = analysis_shensha.analyse_all_shensha(four_pillars)
    results["干支關係"] = extract_relation_features(four_pillars)
    results["合化分析"] = analysis_combination.analyse_all_combinations(four_pillars)
    if natal_datetime is not None:
        results["季節"] = extract_seasonal_features(four_pillars, natal_datetime)
    return results

########## /////----------完整特徵提取----------///// ##########
def extract_all_features(four_pillars, luck_pillar = None, solar_date = None, natal_datetime = None):
    results = {}
    results["原局"] = extract_natal_features(four_pillars, natal_datetime)
    natal_seasonal = results["原局"].get("季節")
    if luck_pillar is not None:
        results["大運"] = analysis_luck.luck_basic_analysis(four_pillars, luck_pillar, natal_seasonal)
    if solar_date is not None:
        results["流年"] = analysis_annual.annual_basic_analysis(four_pillars, solar_date, natal_seasonal)
    if luck_pillar is not None and solar_date is not None:
        annual_pillar = results["流年"]["流年干支"]
        luck_seasonal = results["大運"].get("季節")
        annual_seasonal = results["流年"].get("季節")
        results["歲運交互"] = analysis_interaction.interaction_basic_analysis(four_pillars, luck_pillar, annual_pillar, luck_seasonal, annual_seasonal)
    return results

