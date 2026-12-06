"""Trusted fixed functional checks. Execute candidates only in an external isolate."""
import copy
import json
from pathlib import Path
import runpy
import sys


def inventory(fn):
    cases = {
        "empty": ([], []),
        "duplicate-order": ([{"sku": "z", "quantity": 2}, {"sku": "a", "quantity": 4},
                             {"sku": "z", "quantity": 5}],
                            [{"sku": "z", "quantity": 7}, {"sku": "a", "quantity": 4}]),
        "case-unicode": ([{"sku": "é", "quantity": 1}, {"sku": "É", "quantity": 2},
                          {"sku": "é", "quantity": 3}],
                         [{"sku": "é", "quantity": 4}, {"sku": "É", "quantity": 2}]),
        "single": ([{"sku": "x", "quantity": 1}], [{"sku": "x", "quantity": 1}]),
    }
    result = {}
    for name, (value, expected) in cases.items():
        try:
            actual = fn(value)
            result[name] = (type(actual) is list and actual == expected
                            and all(type(row) is dict and type(row["quantity"]) is int for row in actual))
        except Exception:
            result[name] = False
    value = [{"sku": "x", "quantity": 2}, {"sku": "x", "quantity": 3}]
    before = copy.deepcopy(value)
    try:
        output = fn(value)
        result["input-preserved"] = (value == before and type(output) is list
                                     and all(row is not item for row in output for item in value))
    except Exception:
        result["input-preserved"] = False
    return result


def booking(fn):
    cases = {
        "empty": ([], []),
        "touching": ([(4, 6), (0, 4), (6, 8)], [(0, 8)]),
        "nested-chain": ([(4, 10), (1, 5), (2, 3), (9, 12)], [(1, 12)]),
        "negative-separated": ([(8, 9), (-5, -2), (0, 3), (-3, -1)], [(-5, -1), (0, 3), (8, 9)]),
    }
    result = {}
    for name, (value, expected) in cases.items():
        try:
            actual = fn(value)
            result[name] = (type(actual) is list and actual == expected
                            and all(type(row) is tuple and all(type(v) is int for v in row)
                                    for row in actual))
        except Exception:
            result[name] = False
    value = [(5, 6), (1, 2), (2, 4)]
    before = copy.deepcopy(value)
    try:
        fn(value)
        result["input-preserved"] = value == before
    except Exception:
        result["input-preserved"] = False
    return result


def main():
    task, candidate, output = sys.argv[1:]
    namespace = runpy.run_path(candidate)
    if task == "inventory-fix":
        result = inventory(namespace["summarize"])
    elif task == "booking-feature":
        result = booking(namespace["merge_windows"])
    else:
        raise ValueError("Unknown code task.")
    Path(output).write_text(json.dumps(result, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
