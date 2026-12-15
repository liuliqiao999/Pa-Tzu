import numpy as np
import constant
"""
Statistics; Information Theory; Graph Theory; Hypergraph Theory; State Transition; Distribution Analysis
"""


def validate_nonnegative_vector(values):
    values = np.asarray(values, dtype = float)
    if values.ndim != 1:
        raise ValueError("Expected a one-dimensional vector")
    if not np.all(np.isfinite(values)):
        raise ValueError("Vector contains non-finite values")
    if np.any(values < 0):
        raise ValueError("Vector contains negative values")
    return values

# Discrete value validation
def is_binary(values):
    values = np.asarray(values)
    return bool(np.all((values == 0) | (values == 1)))

def is_ternary(values):
    values = np.asarray(values)
    return bool(np.all((values == -1) | (values == 0) | (values == 1)))

def is_five_state(values):
    values = np.asarray(values)
    return bool(np.all((values == -2) | (values == -1) | (values == 0) | (values == 1) | (values == 2)))

def is_root_level(values):
    values = np.asarray(values)
    return bool(np.all((values == 0) | (values == 1) | (values == 2) | (values == 3)))

########## /////----------Linear Superposition----------///// ##########
# F_eff = F_0 + sum(weight_i * F_i)
# All vectors must have the same shape; All weights must be finite and non-negative
def linear_superposition(baseline, perturbations, weights):
    baseline = validate_nonnegative_vector(baseline)
    weights = validate_nonnegative_vector(weights)
    if len(perturbations) != len(weights):
        raise ValueError("Perturbation and weight count mismatch")
    vectors = []
    increments = []
    for perturbation, weight in zip(perturbations, weights):
        vector = validate_nonnegative_vector(perturbation)
        if vector.shape != baseline.shape:
            raise ValueError("Vectors must have the same shape")
        vectors.append(vector)
        increments.append(weight * vector)
    total_increment = np.zeros_like(baseline)
    for increment in increments:
        total_increment += increment
    effective = baseline + total_increment
    return {
        "原始向量": baseline,
        "擾動向量": vectors,
        "加權增量": increments,
        "總增量": total_increment,
        "有效向量": effective
    }

def normalise_distribution(values):
    values = validate_nonnegative_vector(values)
    total = np.sum(values)
    if total == 0:
        return None
    return values / total

# HHI: Herfindahl-Hirschman Index
# normalised = True assumes a valid probability distribution
def calculate_normalised_HHI(values, normalised = False):
    p = values if normalised else normalise_distribution(values)
    if p is None or len(p) <= 1:
        return None
    HHI = np.dot(p, p)
    HHI_min = 1.0 / len(p)
    HHI_max = 1.0
    score = float((HHI - HHI_min) / (HHI_max - HHI_min))
    return min(max(score, 0.0), 1.0)


# Shannon entropy
# normalised = True assumes a valid probability distribution
def calculate_normalised_entropy(values, normalised = False):
    p = values if normalised else normalise_distribution(values)
    if p is None or len(p) <= 1:
        return None
    p_nonzero = p[p > 0]
    entropy = -np.dot(p_nonzero, np.log2(p_nonzero))
    score = float(entropy / np.log2(len(p)))
    return min(max(score, 0.0), 1.0)

# Total Variation Distance (TVD)
# TVD = 0.5 * sum(|p_i - q_i|)
def calculate_total_variation_distance(vector_a, vector_b, normalised = False):
    if normalised:
        p = vector_a
        q = vector_b
    else:
        vector_a = validate_nonnegative_vector(vector_a)
        vector_b = validate_nonnegative_vector(vector_b)
        if vector_a.shape != vector_b.shape:
            raise ValueError("Distributions must have the same shape")
        total_a = np.sum(vector_a)
        total_b = np.sum(vector_b)
        p = vector_a / total_a if total_a > 0 else None
        q = vector_b / total_b if total_b > 0 else None
    if p is None or q is None:
        return None
    if p.shape != q.shape:
        raise ValueError("Distributions must have the same shape")
    distance = float(0.5 * np.sum(np.abs(p - q)))
    return min(max(distance, 0.0), 1.0)

# Jaccard Similarity； J(A, B) = |A intersection B| / |A union B|
# Empty union -> None
def calculate_jaccard_similarity(a, b, binary=False):
    if binary:
        a = np.asarray(a)
        b = np.asarray(b)
        if a.shape != b.shape:
            raise ValueError("Binary arrays must have the same shape")
        if not is_binary(a) or not is_binary(b):
            raise ValueError("Expected binary arrays")
        intersection = np.count_nonzero(np.logical_and(a, b))
        union = np.count_nonzero(np.logical_or(a, b))
    else:
        a = set(a)
        b = set(b)
        intersection = len(a & b)
        union = len(a | b)
    return float(intersection / union) if union > 0 else None

########## /////----------分布統計評估----------///// ##########
# Single validation and normalisation
def evaluate_distribution(values):
    values = validate_nonnegative_vector(values)
    total = float(np.sum(values))
    ratios = values / total if total > 0 else None
    return {
        "總量": total,
        "比例": ratios,
        "集中度": calculate_normalised_HHI(ratios, normalised = True),
        "信息熵": calculate_normalised_entropy(ratios, normalised = True)
    }

# 帶有效性標記的二元特徵評估
def evaluate_masked_binary(data):
    values = np.asarray(data["向量"])
    valid = np.asarray(data["有效"])
    if values.ndim != 1 or values.shape != valid.shape:
        raise ValueError("Invalid masked binary vector shape")
    if not is_binary(values):
        raise ValueError("Expected binary values")
    if not is_binary(valid):
        raise ValueError("Expected binary validity mask")
    total = len(values)
    valid_count = int(np.count_nonzero(valid))
    positive_count = int(np.count_nonzero((values == 1) & (valid == 1)))
    return {
        "總數量": total,
        "有效數量": valid_count,
        "未知數量": total - valid_count,
        "成立數量": positive_count,
        "不成立數量": valid_count - positive_count,
        "成立比例": (float(positive_count / valid_count) if valid_count > 0 else None),
        "有效比例": (float(valid_count / total) if total > 0 else None)
    }

########## /////----------柱位矩陣評估----------///// ##########
# Rows: candidate features; Columns: pillar positions
# Invalid rows are excluded using the validity mask
def evaluate_position_matrix(data, positions):
    results = {}
    matrix = np.asarray(data["矩陣"])
    valid = np.asarray(data["有效"])
    ########## Validation ##########
    if matrix.ndim != 2:
        raise ValueError("Invalid position matrix dimension")
    if matrix.shape[1] != len(positions):
        raise ValueError("Invalid number of pillar positions")
    if valid.shape != (matrix.shape[0],):
        raise ValueError("Invalid position validity mask shape")
    if not is_binary(matrix):
        raise ValueError("Position matrix must be binary")
    if not is_binary(valid):
        raise ValueError("Invalid position validity mask")
    ########## Valid Position Matrix ##########
    valid_matrix = matrix[valid == 1]
    total = matrix.shape[0]
    valid_count = valid_matrix.shape[0]
    ########## Candidate Coverage ##########
    candidate_counts = np.sum(matrix, axis = 1)
    candidate_counts = np.where(valid == 1, candidate_counts, 0)
    ########## Position Distribution ##########
    position_counts = np.sum(valid_matrix, axis = 0)
    statistics = evaluate_distribution(position_counts)
    ########## Results ##########
    results["柱位順序"] = list(positions)
    results["柱位矩陣"] = matrix
    results["有效向量"] = valid.astype(int)
    results["總數量"] = total
    results["有效數量"] = valid_count
    results["未知數量"] = total - valid_count
    results["候選柱位數量"] = {"向量": candidate_counts, "有效": valid.astype(int)}
    results["各柱位數量"] = position_counts
    results["各柱位比例"] = statistics["比例"]
    results["柱位集中度"] = statistics["集中度"]
    results["柱位信息熵"] = statistics["信息熵"]
    results["覆蓋柱位"] = [position for position, count in zip(positions, position_counts) if count > 0]
    results["柱位覆蓋比例"] = (float(np.count_nonzero(position_counts) / len(positions)) if len(positions) > 0 and valid_count > 0 else None)
    return results

# 五行生剋關係分布評估 Relation order: [-2, -1, 0, 1, 2]
def evaluate_element_relations(relations):
    relations = np.asarray(relations)
    if relations.ndim != 1:
        raise ValueError("Expected a one-dimensional relation vector")
    if not is_five_state(relations):
        raise ValueError("Invalid element relation")
    counts = np.array([np.count_nonzero(relations == relation) for relation in [-2, -1, 0, 1, 2]], dtype = int)
    statistics = evaluate_distribution(counts)
    ratios = statistics["比例"]
    return {
        "關係順序": list(constant.five_element_actions),
        "關係數量": counts,
        "關係比例": ratios,
        "關係集中度": statistics["集中度"],
        "關係信息熵": statistics["信息熵"],
        "生扶比例": (float(ratios[1] + ratios[2]) if ratios is not None else None),
        "受剋比例": (float(ratios[0]) if ratios is not None else None),
        "洩耗比例": (float(ratios[3] + ratios[4]) if ratios is not None else None)
    }

def evaluate_single_structure(structure, strengths, include_alignment = False):
    results = {}
    strengths = np.asarray(strengths)
    if strengths.shape != (5,):
        raise ValueError("Expected five-element relation strength vector")
    total = np.sum(strengths) # [官殺, 印星, 比劫, 食傷, 財星]
    support = strengths[1] + strengths[2]
    non_support = strengths[0] + strengths[3] + strengths[4]
    # Core strength
    if structure in constant.dominant_structures:
        core = strengths[2]
    elif structure == "從強":
        core = support
    elif structure == "從弱":
        core = non_support
    elif structure == "從官殺":
        core = strengths[0]
    elif structure == "從兒":
        core = strengths[3]
    elif structure == "從財":
        core = strengths[4]
    else:
        raise ValueError("Unknown special structure")
    # Following and opposing strengths
    if structure in constant.dominant_structures or structure == "從強":
        following = support
        opposing = non_support
    else:
        following = non_support
        opposing = support
    # Absolute strengths
    results["主勢力量"] = float(core)
    results["順勢力量"] = float(following)
    results["逆勢力量"] = float(opposing)
    # Relative strengths
    results["全局主勢比例"] = (float(core / total) if total > 0 else None)
    results["陣營內主勢比例"] = (float(core / following) if following > 0 else None)
    results["順勢力量比例"] = (float(following / total) if total > 0 else None)
    results["逆勢力量比例"] = (float(opposing / total) if total > 0 else None)
    # Alignment Index; Range: [-1, 1]
    if include_alignment:
        following_ratio = results["順勢力量比例"]
        opposing_ratio = results["逆勢力量比例"]
        results["順逆勢指標"] = (following_ratio - opposing_ratio if following_ratio is not None and opposing_ratio is not None else None)
    return results

########## /////----------喜忌評估----------///// ##########
# 通用喜忌分布評估
def evaluate_favourability_distribution(values, categories, favourable, unfavourable):
    if favourable is None or unfavourable is None:
        return None
    results = {}
    values = validate_nonnegative_vector(values)
    if len(values) != len(categories):
        raise ValueError("Value and category count mismatch")
    if set(favourable) & set(unfavourable):
        raise ValueError("Favourable and unfavourable categories overlap")
    # Favourability vector
    codes = np.array([1 if category in favourable else -1 if category in unfavourable else 0 for category in categories], dtype = int)
    total = np.sum(values)
    # Absolute values
    favourable_value = np.sum(values[codes == 1])
    unfavourable_value = np.sum(values[codes == -1])
    neutral_value = np.sum(values[codes == 0])
    results["喜忌向量"] = codes
    results["喜用數值"] = float(favourable_value)
    results["忌用數值"] = float(unfavourable_value)
    results["中性數值"] = float(neutral_value)
    # Relative values
    results["喜用比例"] = (float(favourable_value / total) if total > 0 else None)
    results["忌用比例"] = (float(unfavourable_value / total) if total > 0 else None)
    results["中性比例"] = (float(neutral_value / total) if total > 0 else None)
    # Normalised favourability difference
    results["喜忌差"] = (float(np.dot(values, codes) / total) if total > 0 else None)
    return results


# Graph Theory / Hypergraph Theory
# 將柱位視為 vertices，干支關係視為 edges 或 hyperedges
# Natal Graph: undirected simple graph, maximum topology K_n
# Cross-layer Graph: star graph, maximum topology K_(1, n)
# Multiplex Network: multiple relation layers sharing the same vertices
# Hypergraph: multi-pillar relations represented by incidence matrices
# 不同干支關係分開評估，多層網絡只統計整體拓撲特徵; 所有拓撲指標不直接代表實際作用力量、喜忌或吉凶

# 柱位參與程度評估 Vertex degree
# Graph 中，degree 表示與該 vertex 相連的 edge 數量
# Hypergraph 中，degree 表示包含該 vertex 的 hyperedge 數量
# Vertex coverage = 非零度數的節點數 / 總節點數
# degree 只代表關係參與次數，不代表實際作用強度
def validate_adjacency_matrix(matrix, pillars):
    matrix = np.asarray(matrix)
    n = len(pillars)
    if matrix.shape != (n, n):
        raise ValueError("Invalid adjacency matrix shape")
    if not is_binary(matrix):
        raise ValueError("Adjacency matrix must be binary")
    if not np.array_equal(matrix, matrix.T):
        raise ValueError("Adjacency matrix must be symmetric")
    if np.any(np.diag(matrix) != 0):
        raise ValueError("Self-loops are not allowed")
    return matrix.astype(int)

def evaluate_pillar_degrees(degrees, pillars):
    results = {}
    degrees = validate_nonnegative_vector(degrees)
    if len(degrees) != len(pillars):
        raise ValueError("Degree vector and pillar count mismatch")
    if np.any(degrees != np.floor(degrees)):
        raise ValueError("Vertex degrees must be integers")
    degrees = degrees.astype(int)
    results["柱位度數"] = degrees
    # Active and inactive vertices
    results["涉及柱位"] = [pillar for i, pillar in enumerate(pillars) if degrees[i] > 0]
    results["未涉及柱位"] = [pillar for i, pillar in enumerate(pillars) if degrees[i] == 0]
    # Most involved vertices
    maximum = np.max(degrees) if len(degrees) > 0 else 0
    results["主要涉及柱位"] = [pillar for pillar, degree in zip(pillars, degrees)if degree == maximum and degree > 0]
    # Vertex coverage
    results["柱位覆蓋率"] = (float(np.count_nonzero(degrees) / len(degrees)) if len(degrees) > 0 else None)
    # Degree distribution
    total = np.sum(degrees)
    ratios = degrees / total if total > 0 else None
    results["柱位關係集中度"] = (calculate_normalised_HHI(ratios, normalised = True))
    results["柱位關係信息熵"] = (calculate_normalised_entropy(ratios, normalised = True))
    return results

# 兩柱關係評估
# G = (V, E), undirected simple graph
# Adjacency matrix A: A[i, j] = 1 or 0
# Handshake Lemma: sum(d) = 2 * |E|
# Graph density: rho = 2 * |E| / (|V| * (|V| - 1))
# 四柱undirected simple graph最多存在 C(4, 2) = 6 edges
def evaluate_relation_matrix(matrix, pillars):
    results = {}
    matrix = validate_adjacency_matrix(matrix, pillars)
    n = matrix.shape[0]
    degrees = np.sum(matrix, axis = 1)
    edge_count = int(np.sum(degrees) // 2)
    max_edges = n * (n - 1) / 2
    results["關係數量"] = edge_count
    results["關係密度"] = (float(edge_count / max_edges) if max_edges > 0 else None)
    results.update(evaluate_pillar_degrees(degrees, pillars))
    return results


# 多柱關係評估
# H = (V, E), E -> hyperedge collection, 每條 hyperedge 可以包含兩個或以上的 vertices
# Incidence matrix B, dimension: n x m
# n = number of vertices; m = number of hyperedges
# B[i, j] = 1, 若 vertex i 屬於 hyperedge j
# Vertex degree: d = B @ 1.m;  Hyperedge cardinality: k = B.T @ 1.n)
# Generalised Handshake Lemma: sum(d) = sum(k)
# hyperedge 的 cardinality 不一定為 2; 不能直接使用 sum(d) / 2 計算關係數量
# 三合、三會保留為完整 hyperedge，而非拆成多條 pairwise edges
# 避免丟失多柱關係的原始結構
def validate_incidence_matrix(matrix, pillars):
    matrix = np.asarray(matrix)
    if matrix.ndim != 2:
        raise ValueError("Expected a two-dimensional matrix")
    if matrix.shape[0] != len(pillars):
        raise ValueError("Invalid incidence matrix shape")
    if not is_binary(matrix):
        raise ValueError("Incidence matrix must be binary")
    if np.any(np.sum(matrix, axis = 0) < 2):
        raise ValueError("Each hyperedge must contain at least two vertices")
    return matrix.astype(int)

def evaluate_hyperedges(hyperedges, pillars):
    results = {}
    n = len(pillars)
    # Incidence matrix
    if hyperedges:
        incidence = np.column_stack([edge["柱位"] for edge in hyperedges])
    else:
        incidence = np.zeros((n, 0), dtype = int)
    incidence = validate_incidence_matrix(incidence, pillars)
    # Vertex degrees
    degrees = np.sum(incidence, axis = 1)
    # Hyperedge cardinalities
    cardinalities = np.sum(incidence, axis = 0)
    results["關係數量"] = len(hyperedges)
    results["關聯矩陣"] = incidence
    results["關係階數"] = cardinalities
    results.update(evaluate_pillar_degrees(degrees, pillars))
    return results

# 跨層二元關係評估
# Star topology: K_(1, n); Relation vector: b in {0, 1}^n
# Edge count: |E| = sum(b); Cross-layer density: rho = |E| / n
# Reference vertex degrees: d_ref = b; External vertex degree: d_ext = |E|
# Handshaking Lemma: sum(d_ref) + d_ext = 2 * |E|
# 只評估外部柱位與基準柱位之間的新增關係
def evaluate_cross_layer_relations(vector, pillars):
    results = {}
    vector = np.asarray(vector)
    n = len(pillars)
    # Validation
    if vector.shape != (n,):
        raise ValueError("Invalid cross-layer relation vector shape")
    if not is_binary(vector):
        raise ValueError("Cross-layer relation vector must be binary")
    vector = vector.astype(int)
    edge_count = int(np.sum(vector))
    # Cross-layer density
    density = (float(edge_count / n) if n > 0 else None)
    results["關係向量"] = vector
    results["關係數量"] = edge_count
    results["跨層關係密度"] = density
    results["外部柱位度數"] = edge_count
    # Reference vertex degree evaluation
    results.update(evaluate_pillar_degrees(vector, pillars))
    return results

# 多層關係網絡評估
# Multiplex Network
# Relation matrix B, dimension: m x n
# m = number of relation types; n = number of reference vertices
# Relation type counts: r = B @ 1_n; Reference vertex degrees: c = B.T @ 1_m
# Total relation count: N = sum(r) = sum(c)
# Matrix occupancy: rho = N / (m * n) does not represent physical strength
def evaluate_multiplex_relations(relations, pillars):
    results = {}
    relation_types = list(relations.keys())
    m = len(relation_types)
    n = len(pillars)
    ########## Individual Relation Evaluation ##########
    individual_results = {}
    for relation_type in relation_types:
        individual_results[relation_type] = (evaluate_cross_layer_relations(relations[relation_type], pillars))
    ########## Multiplex Relation Matrix ##########
    if m > 0:
        matrix = np.vstack([individual_results[relation_type]["關係向量"]for relation_type in relation_types])
    else:
        matrix = np.zeros((0, n), dtype = int)
    ########## Reference Vertex Distribution ##########
    degrees = np.sum(matrix, axis = 0)
    pillar_results = evaluate_pillar_degrees(degrees, pillars)
    ########## Relation Type Distribution ##########
    relation_counts = np.sum(matrix, axis = 1)
    total = int(np.sum(relation_counts))
    relation_ratios = (relation_counts / total if total > 0 else None)
    active_relations = [relation_type for relation_type, count in zip(relation_types, relation_counts) if count > 0]
    inactive_relations = [relation_type for relation_type, count in zip(relation_types, relation_counts) if count == 0]
    maximum = (np.max(relation_counts) if m > 0 else 0)
    dominant_relations = [relation_type for relation_type, count in zip(relation_types, relation_counts) if count == maximum and count > 0]
    ########## Overall Network ##########
    capacity = m * n
    occupancy = (float(total / capacity) if capacity > 0 else None)
    relation_coverage = (float(np.count_nonzero(relation_counts) / m) if m > 0 else None)
    ########## Results ##########
    results["關係類型"] = relation_types
    results["關係矩陣"] = matrix
    results["總關係數量"] = total
    results["矩陣容量"] = capacity
    results["矩陣佔用率"] = occupancy
    results["外部柱位總度數"] = total
    results["關係類型數量"] = relation_counts
    results["關係類型比例"] = relation_ratios
    results["涉及關係類型"] = active_relations
    results["未涉及關係類型"] = inactive_relations
    results["主要關係類型"] = dominant_relations
    results["關係類型覆蓋率"] = relation_coverage
    results["關係類型集中度"] = (calculate_normalised_HHI(relation_ratios, normalised = True))
    results["關係類型信息熵"] = (calculate_normalised_entropy(relation_ratios, normalised = True))
    # Reference vertex distribution
    results.update(pillar_results)
    results["各類關係評估"] = individual_results
    return results

# 雙柱多層關係評估
# Pairwise Multiplex Network
# Each relation layer is a subgraph of K_2
# Adjacency tensor: m x 2 x 2, Adjacency tensor and top-level degrees describe both vertices
# Relation matrix uses the first pillar as the reference vertex
def evaluate_pair_multiplex_relations(relation_vector, relation_types, pillars):
    relation_vector = np.asarray(relation_vector)
    if len(pillars) != 2:
        raise ValueError("Expected exactly two pillars")
    if relation_vector.shape != (len(relation_types),):
        raise ValueError("Invalid pairwise relation vector shape")
    if not is_binary(relation_vector):
        raise ValueError("Relation vector must be binary")
    if len(set(relation_types)) != len(relation_types):
        raise ValueError("Relation types must be unique")
    if len(set(pillars)) != 2:
        raise ValueError("Expected two distinct pillars")
    relation_vector = relation_vector.astype(int)
    ########## Multiplex Relation Evaluation ##########
    relations = {name: np.array([value], dtype = int) for name, value in zip(relation_types, relation_vector)}
    results = evaluate_multiplex_relations(relations, [pillars[0]])
    ########## Adjacency Tensor ##########
    adjacency_tensor = np.zeros((len(relation_types), 2, 2), dtype = int)
    adjacency_tensor[:, 0, 1] = relation_vector
    adjacency_tensor[:, 1, 0] = relation_vector
    adjacency_matrix = np.sum(adjacency_tensor, axis = 0)
    ########## Full Vertex Degrees ##########
    total = results["總關係數量"]
    degrees = np.full(2, total, dtype = int)
    ########## Results ##########
    results["柱位順序"] = pillars
    results["關係向量"] = relation_vector
    results["鄰接張量"] = adjacency_tensor
    results["多層鄰接矩陣"] = adjacency_matrix
    results.update(evaluate_pillar_degrees(degrees, pillars))
    return results

########## /////----------候選合局五行評估----------///// ##########
# Candidate combination element distribution
# Element order: 木, 火, 土, 金, 水
# Candidate elements do not imply successful transformation
def evaluate_combination_distribution(counts, favourable, unfavourable):
    counts = validate_nonnegative_vector(counts)
    if counts.shape != (len(constant.five_elements),):
        raise ValueError("Invalid combination element vector shape")
    if np.any(counts != np.floor(counts)):
        raise ValueError("Combination counts must be integers")
    counts = counts.astype(int)
    ########## Distribution ##########
    total = int(np.sum(counts))
    ratios = counts / total if total > 0 else None
    maximum = np.max(counts)
    ########## Candidate Elements ##########
    elements = [element for element, count in zip(constant.five_elements, counts) if count > 0]
    dominant_elements = [element for element, count in zip(constant.five_elements, counts) if count == maximum and count > 0]
    ########## Results ##########
    results = {
        "候選五行總數量": total,
        "候選五行種類數量": len(elements),
        "候選五行統計": counts,
        "候選五行比例": ratios,
        "候選五行": elements,
        "主要候選五行": dominant_elements,
        "候選五行集中度": calculate_normalised_HHI(ratios, normalised = True),
        "候選五行信息熵": calculate_normalised_entropy(ratios, normalised = True),
        "候選五行喜忌評估": evaluate_favourability_distribution(counts, constant.five_elements, favourable, unfavourable)
    }
    return results

########## 合化狀態分布 ##########
# State space: S = {-1, 0, 1}
# -1 -> 條件不足
#  0 -> 條件待定或存在衝突
#  1 -> 條件較充分
# Normalised state distribution: R_i = N_i / N;   sum(R_i) = 1, if N > 0
def evaluate_combination_status(statuses):
    results = {}
    statuses = np.asarray(statuses)
    if statuses.ndim != 1:
        raise ValueError("Expected a one-dimensional state vector")
    if not is_ternary(statuses):
        raise ValueError("Invalid combination state")
    total = len(statuses)
    # State counts, order: [-1, 0, 1]
    counts = np.array([np.count_nonzero(statuses == state) for state in [-1, 0, 1]], dtype = int)
    results["合局數量"] = total
    results["狀態數量"] = counts
    # Normalised state distribution
    results["狀態比例"] = (counts / total if total > 0 else None)
    results["條件不足數量"] = int(counts[0])
    results["待定數量"] = int(counts[1])
    results["條件充分數量"] = int(counts[2])
    return results

########## 合化狀態轉移評估 ##########
# Discrete State Transition Model -> Transition Count Matrix
# Discrete state space: S = {-1, 0, 1}; -1 -> 條件不足; 0 -> 條件待定或存在衝突; 1 -> 條件較充分
# Transition Count Matrix T, dimension: 3 x 3
# T[i, j] = number of combinations transitioning from initial state i to final state j
# Row -> initial state;  Column -> final state;  State order: [-1, 0, 1]
# 現有合化規則允許的狀態轉移： -1 -> -1; 0 ->  0; 1 ->  1; 1 ->  0 (demotion)
def evaluate_combination_transition(combinations):
    results = {}
    transition = np.zeros((3, 3), dtype = int)
    for combination in combinations:
        initial = combination["合化條件"]
        final = combination["最終狀態"]
        if initial not in (-1, 0, 1) or final not in (-1, 0, 1):
            raise ValueError("Invalid combination state")
        transition[int(initial) + 1, int(final) + 1] += 1 # Map states [-1, 0, 1] to indices [0, 1, 2]
    # Initial and final state distributions
    initial_counts = np.sum(transition, axis = 1)
    final_counts = np.sum(transition, axis = 0)
    # Initially sufficient combinations
    initial_positive = initial_counts[2]
    # State transition: 1 -> 0
    demoted = transition[2, 1]
    # State retention: 1 -> 1
    retained = transition[2, 2]
    results["狀態轉移矩陣"] = transition
    results["初步狀態數量"] = initial_counts
    results["最終狀態數量"] = final_counts
    results["降級數量"] = int(demoted)
    results["保留數量"] = int(retained)
    results["降級比例"] = (float(demoted / initial_positive) if initial_positive > 0 else None)
    results["保留比例"] = (float(retained / initial_positive)if initial_positive > 0 else None)
    return results

# 分布擾動評估
# Baseline–Perturbation Model
# effective = baseline + weight * perturbation
# weight >= 0
def evaluate_distribution_perturbation(baseline, perturbation, weight):
    ########## Linear Superposition ##########
    superposition = linear_superposition(baseline, [perturbation], [weight])
    baseline = superposition["原始向量"]
    perturbation = superposition["擾動向量"][0]
    increment = superposition["加權增量"][0]
    effective = superposition["有效向量"]
    ########## Distribution Evaluation ##########
    baseline_distribution = evaluate_distribution(baseline)
    perturbation_distribution = evaluate_distribution(perturbation)
    effective_distribution = evaluate_distribution(effective)
    baseline_ratio = baseline_distribution["比例"]
    perturbation_ratio = perturbation_distribution["比例"]
    effective_ratio = effective_distribution["比例"]
    ########## Distribution Changes ##########
    delta_ratio = (effective_ratio - baseline_ratio if baseline_ratio is not None and effective_ratio is not None else None)
    ########## HHI ##########
    baseline_hhi = baseline_distribution["集中度"]
    perturbation_hhi = perturbation_distribution["集中度"]
    effective_hhi = effective_distribution["集中度"]
    delta_hhi = (effective_hhi - baseline_hhi if baseline_hhi is not None and effective_hhi is not None else None)
    ########## Entropy ##########
    baseline_entropy = baseline_distribution["信息熵"]
    perturbation_entropy = perturbation_distribution["信息熵"]
    effective_entropy = effective_distribution["信息熵"]
    delta_entropy = (effective_entropy - baseline_entropy if baseline_entropy is not None and effective_entropy is not None else None)
    ########## Distribution Distance ##########
    perturbation_distance = calculate_total_variation_distance(baseline_ratio, perturbation_ratio, normalised = True)
    effective_distance = calculate_total_variation_distance(baseline_ratio, effective_ratio, normalised = True)
    ########## Results ##########
    results = {
        "權重": weight,
        "原始向量": baseline,
        "擾動向量": perturbation,
        "加權增量": increment,
        "有效向量": effective,
        "原始總量": baseline_distribution["總量"],
        "擾動總量": perturbation_distribution["總量"],
        "有效總量": effective_distribution["總量"],
        "原始比例": baseline_ratio,
        "擾動比例": perturbation_ratio,
        "有效比例": effective_ratio,
        "比例變化": delta_ratio,
        "集中度": {
            "原始": baseline_hhi,
            "擾動": perturbation_hhi,
            "有效": effective_hhi,
            "變化": delta_hhi
        },
        "信息熵": {
            "原始": baseline_entropy,
            "擾動": perturbation_entropy,
            "有效": effective_entropy,
            "變化": delta_entropy
        },
        "分布距離": {
            "原始與擾動": perturbation_distance,
            "原始與有效": effective_distance
        }
    }
    return results

########## /////----------格局擾動評估----------///// ##########
# 五行關係力量順序：[官殺, 印星, 比劫, 食傷, 財星]
# Baseline–Perturbation Model
# effective = baseline + weight * perturbation
# Alignment Index: Range [-1, 1]
# If effective is supplied, reuse previously validated vectors
# Caller must ensure effective = baseline + weight * perturbation
# All vectors and weights must be finite and non-negative
def evaluate_structure_perturbation(structure, baseline, perturbation, weight, effective = None):
    ########## Linear Superposition ##########
    if effective is None:
        superposition = linear_superposition(baseline, [perturbation], [weight])
        baseline = superposition["原始向量"]
        perturbation = superposition["擾動向量"][0]
        effective = superposition["有效向量"]
    else:
        # Reuse previously evaluated effective vector
        baseline = np.asarray(baseline, dtype = float)
        perturbation = np.asarray(perturbation, dtype = float)
        effective = np.asarray(effective, dtype = float)
    if any(vector.shape != (5,) for vector in (baseline, perturbation, effective)):
        raise ValueError("Expected five-element relation strength vectors")
    ########## Structure Evaluation ##########
    natal_results = evaluate_single_structure(structure, baseline, include_alignment = True)
    perturbation_results = evaluate_single_structure(structure, perturbation, include_alignment = True)
    effective_results = evaluate_single_structure(structure, effective, include_alignment = True)
    ########## Structure Changes ##########
    delta = {key: (effective_results[key] - natal_results[key] if effective_results[key] is not None and natal_results[key] is not None else None) for key in natal_results}
    ########## Results ##########
    results = {
        "格局": structure,
        "權重": weight,
        "原局": natal_results,
        "擾動": perturbation_results,
        "有效": effective_results,
        "變化": delta
    }
    return results

########## /////----------共同擾動評估----------///// ##########
# Joint Perturbation Analysis
# Mixed Finite Difference: I = delta_joint - delta_luck - delta_annual
def evaluate_joint_changes(baseline, luck_effective, annual_effective, joint_effective, include_mixed = True):
    results = {}
    states = {"大運變化": luck_effective, "流年變化": annual_effective, "歲運變化": joint_effective}
    for key, current in states.items():
        results[key] = (current - baseline if baseline is not None and current is not None else None)
    if include_mixed:
        luck_delta = results["大運變化"]
        annual_delta = results["流年變化"]
        joint_delta = results["歲運變化"]
        results["非加性變化"] = (joint_delta - luck_delta - annual_delta if all (delta is not None for delta in (luck_delta, annual_delta, joint_delta)) else None)
    return results
