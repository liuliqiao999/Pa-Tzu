import numpy as np
import evaluation_natal
import evaluation_luck
import evaluation_annual
import evaluation_interaction

########## /////----------綜合評估引擎----------///// ##########
# 不重新提取命理特徵，不重新判定原局格局
def evaluate_all_features(features, luck_weight = 1.0, annual_weight = 1.0):
    ########## Feature Validation ##########
    if not isinstance(features, dict):
        raise TypeError("Features must be a dictionary")
    if features.get("原局") is None:
        raise ValueError("Missing natal features")
    has_luck = features.get("大運") is not None
    has_annual = features.get("流年") is not None
    has_interaction = features.get("歲運交互") is not None
    if has_interaction != (has_luck and has_annual):
        raise ValueError("Inconsistent interaction features")
    ########## Weight Validation ##########
    if not np.isfinite(luck_weight) or luck_weight < 0:
        raise ValueError("Luck weight must be finite and non-negative")
    if not np.isfinite(annual_weight) or annual_weight < 0:
        raise ValueError("Annual weight must be finite and non-negative")
    ########## Natal Evaluation ##########
    results = {}
    results["原局"] = evaluation_natal.evaluate_natal(features)
    ########## Luck Evaluation ##########
    if has_luck:
        results["大運"] = evaluation_luck.evaluate_luck(features, luck_weight)
    ########## Annual Evaluation ##########
    if has_annual:
        results["流年"] = evaluation_annual.evaluate_annual(features, annual_weight)
    ########## Interaction Evaluation ##########
    if has_interaction:
        results["歲運交互"] = (evaluation_interaction.evaluate_interaction(features,results["大運"], results["流年"]))
    return results

