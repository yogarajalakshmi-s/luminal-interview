#!/usr/bin/env python3
"""Luminal Compiler Take Home — compiler engineering candidate implementation.

The starter is intentionally conservative: it allocates every SSA value once
and emits at most one operation per bundle. Improve compile_program without
changing its input or output contract. Reuse scratch for values whose scheduled
lifetimes do not overlap to improve the scratch-footprint component of the score.
"""

from __future__ import annotations

import json
import sys

import machine


def build_dependencies(program: dict) -> dict[int, dict[int, int]]:
    operations = program["operations"]
    producers = machine.producer_map(program)
    dependencies = {}

    for operation in operations:
        op_id = operation["id"]
        predecessors = {}

        for arg in operation.get("args", []):
            pred_id = producers[arg]
            pred_op = operations[pred_id]
            latency = machine.OP_SPECS[pred_op["op"]]["latency"]

            predecessors[pred_id] = latency

        for pred_id in machine.memory_predecessors(program, op_id):
            predecessors[pred_id] = max(
                predecessors.get(pred_id, 0), 1
            )

        dependencies[op_id] = predecessors

    return dependencies


def schedule_operations(program: dict) -> list[dict]:
    operations = program["operations"]
    dependencies = build_dependencies(program)

    unscheduled = {op["id"] for op in operations}
    issue_cycles = {}
    bundles = []
    cycle = 0

    while unscheduled:
        bundle = {}

        for op_id in sorted(unscheduled):
            operation = operations[op_id]
            spec = machine.OP_SPECS[operation["op"]]
            engine = spec["engine"]

            ready = all(
                pred_id in issue_cycles
                and cycle >= issue_cycles[pred_id] + delay
                for pred_id, delay in dependencies[op_id].items()
            )

            if not ready:
                continue

            if len(bundle.get(engine, [])) >= machine.ENGINE_LIMITS[engine]:
                continue

            bundle.setdefault(engine, []).append(op_id)
            issue_cycles[op_id] = cycle

        for op_ids in bundle.values():
            unscheduled.difference_update(op_ids)

        bundles.append(bundle)
        cycle += 1

    return bundles


def compute_live_intervals(
    program: dict, bundles: list[dict]
) -> dict[str, tuple[int, int, int]]:

    operations = program["operations"]
    issue_cycles = {}
    intervals = {}

    # Map each operation to its scheduled cycle.
    for cycle, bundle in enumerate(bundles):
        for op_ids in bundle.values():
            for op_id in op_ids:
                issue_cycles[op_id] = cycle

    # Initialize lifetimes using result write cycles.
    for operation in operations:
        spec = machine.OP_SPECS[operation["op"]]
        result_kind = spec["result"]

        if result_kind not in ("scalar", "vector"):
            continue

        dest = operation["dest"]
        start = issue_cycles[operation["id"]] + spec["latency"]
        width = machine.VLEN if result_kind == "vector" else 1

        intervals[dest] = (start, start, width)

    # Extend lifetimes to include the last consumer.
    for operation in operations:
        cycle = issue_cycles[operation["id"]]

        for arg in operation.get("args", []):
            start, end, width = intervals[arg]
            intervals[arg] = (start, max(end, cycle), width)

    return intervals


def compile_program(program: dict) -> dict:
    """Compile one validated IR program into scratch allocations and bundles."""

    # A simple non-overlapping allocation. Vectors are placed first so their
    # alignment does not create holes between scalar values.
    scratch: dict[str, int] = {}
    cursor = 0
    operations = program["operations"]

    for result_kind in ("vector", "scalar"):
        for operation in operations:
            spec = machine.OP_SPECS[operation["op"]]
            if spec["result"] != result_kind:
                continue
            dest = operation["dest"]
            if result_kind == "vector":
                cursor = machine.align_up(cursor, machine.VLEN)
                scratch[dest] = cursor
                cursor += machine.VLEN
            else:
                scratch[dest] = cursor
                cursor += 1

    if cursor > machine.SCRATCH_WORDS:
        raise machine.CompileError(
            f"program requires {cursor} scratch words, limit is {machine.SCRATCH_WORDS}"
        )

    bundles = schedule_operations(program)

    return {"scratch": scratch, "bundles": bundles}


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python3 compiler.py <program.json>", file=sys.stderr)
        return 2

    program = machine.load_program(argv[0])
    compilation = compile_program(program)
    machine.check_compilation(program, compilation)
    json.dump(compilation, sys.stdout, indent=2, sort_keys=True)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
