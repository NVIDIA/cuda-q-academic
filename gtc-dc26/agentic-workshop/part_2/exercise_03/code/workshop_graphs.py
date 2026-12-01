"""Graph inputs shared by the workshop QAOA examples."""

# The large graph is the QED-C 24-node cubic instance; see graphs/SOURCES.md.
GRAPHS = {
    "small": (
        6,
        [
            (0, 1, 0.288),
            (0, 2, 0.63),
            (0, 3, 0.639),
            (0, 4, 0.449),
            (0, 5, 0.347),
            (1, 2, 0.266),
            (1, 3, 0.545),
            (1, 4, 0.535),
            (1, 5, 0.268),
            (2, 3, 0.429),
            (2, 4, 0.841),
            (2, 5, 0.713),
            (3, 4, 0.987),
            (3, 5, 0.896),
            (4, 5, 0.724),
        ],
    ),
    "large": (
        24,
        [
            (6, 15, 1.0),
            (6, 14, 1.0),
            (6, 7, 1.0),
            (15, 0, 1.0),
            (15, 18, 1.0),
            (21, 22, 1.0),
            (21, 5, 1.0),
            (21, 20, 1.0),
            (22, 2, 1.0),
            (22, 13, 1.0),
            (3, 10, 1.0),
            (3, 19, 1.0),
            (3, 1, 1.0),
            (10, 7, 1.0),
            (10, 16, 1.0),
            (19, 17, 1.0),
            (19, 1, 1.0),
            (9, 14, 1.0),
            (9, 11, 1.0),
            (9, 12, 1.0),
            (14, 23, 1.0),
            (8, 18, 1.0),
            (8, 20, 1.0),
            (8, 5, 1.0),
            (18, 5, 1.0),
            (11, 2, 1.0),
            (11, 17, 1.0),
            (2, 4, 1.0),
            (1, 12, 1.0),
            (17, 16, 1.0),
            (12, 20, 1.0),
            (13, 23, 1.0),
            (13, 0, 1.0),
            (23, 4, 1.0),
            (7, 4, 1.0),
            (0, 16, 1.0),
        ],
    ),
}

# Change this to "large" to run the 24-qubit cubic graph.
SELECTED_GRAPH = "small"

NUM_QUBITS, WEIGHTED_EDGES = GRAPHS[SELECTED_GRAPH]
EDGES = [(source, target) for source, target, _ in WEIGHTED_EDGES]
EDGE_WEIGHTS = [weight for _, _, weight in WEIGHTED_EDGES]
