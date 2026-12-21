import operator

########## /////----------三值邏輯----------///// ##########
# 三值邏輯 AND
def logical_and(values):
    has_false = False
    has_unknown = False
    for value in values:
        if value is False:
            has_false = True
        elif value is None:
            has_unknown = True
        elif value is not True:
            raise ValueError(f"Invalid logical value: {value!r}")
    if has_false:
        return False
    return None if has_unknown else True


# 三值邏輯 OR
def logical_or(values):
    has_true = False
    has_unknown = False
    for value in values:
        if value is True:
            has_true = True
        elif value is None:
            has_unknown = True
        elif value is not False:
            raise ValueError(f"Invalid logical value: {value!r}")
    if has_true:
        return True
    return None if has_unknown else False


# 三值邏輯 NOT
def logical_not(value):
    if value is None:
        return None
    if value is True:
        return False
    if value is False:
        return True
    raise ValueError(f"Invalid logical value: {value!r}")


########## /////----------條件操作符----------///// ##########
comparison_operators = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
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
