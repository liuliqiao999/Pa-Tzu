import operator

########## /////----------三值邏輯----------///// ##########
def _logical_result(values, decisive):
    neutral = not decisive
    result = neutral
    for value in values:
        if value is decisive:
            result = decisive
        elif value is None:
            if result is neutral:
                result = None
        elif value is not neutral:
            raise ValueError(f"Invalid logical value: {value!r}")
    return result

# 三值邏輯 AND
def logical_and(values):
    return _logical_result(values, False)

# 三值邏輯 OR
def logical_or(values):
    return _logical_result(values, True)

# 三值邏輯 NOT
def logical_not(value):
    if value is None:
        return None
    if type(value) is not bool:
        raise ValueError(f"Invalid logical value: {value!r}")
    return not value


########## /////----------條件操作符----------///// ##########
numeric_operators = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le
}
comparison_operators = {
    **numeric_operators,
    "in": lambda value, target: value in target,
    "not_in": lambda value, target: value not in target,
    "contains": lambda value, target: target in value,
    "not_contains": lambda value, target: target not in value
}

########## /////----------條件匹配----------///// ##########
# 判斷單一條件是否成立
def match_condition(value, comparison, target):
    if comparison not in comparison_operators:
        raise ValueError(f"Invalid comparison operator: {comparison}")
    if value is None or target is None:
        return None
    return bool(comparison_operators[comparison](value, target))

# 判斷多個條件的組合是否成立
def match_conditions(conditions, logic = "and"):
    if logic not in ("and", "or"):
        raise ValueError(f"Invalid logical operator: {logic}")
    results = (match_condition(value, comparison, target) for value, comparison, target in conditions)
    if logic == "and":
        return logical_and(results)
    return logical_or(results)
