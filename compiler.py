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


def compute_priorities(
    program: dict,
    dependencies: dict[int, dict[int, int]]
) -> dict[int, int]:

    operations = program["operations"]
    successors = {op["id"]: [] for op in operations}

    # Reverse predecessor edges to find successors.
    for op_id, predecessors in dependencies.items():
        for pred_id, delay in predecessors.items():
            successors[pred_id].append((op_id, delay))

    priorities = {}

    # Operations are already in topological order.
    # Traverse backwards so successor priorities are available.
    for operation in reversed(operations):
        op_id = operation["id"]
        latency = machine.OP_SPECS[operation["op"]]["latency"]

        priorities[op_id] = max(
            [latency] + [
                delay + priorities[succ_id]
                for succ_id, delay in successors[op_id]
            ]
        )

    return priorities


def schedule_operations(program: dict, strategy: str = "critical_path") -> list[dict]:
    operations = program["operations"]
    dependencies = build_dependencies(program)
    
    if strategy == "critical_path":
        priorities = compute_priorities(program, dependencies)
    else:
        priorities = {op["id"]: 0 for op in operations}

    unscheduled = {op["id"] for op in operations}
    issue_cycles = {}
    bundles = []
    cycle = 0

    while unscheduled:
        bundle = {}

        for op_id in sorted(unscheduled, key=lambda op_id: (-priorities[op_id], op_id)):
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


def allocate_scratch(
    intervals: dict[str, tuple[int, int, int]]
) -> dict[str, int]:

    scratch = {}
    active = []

    ordered = sorted(
        intervals.items(),
        key=lambda item: (item[1][0], -item[1][2], item[0])
    )

    for name, (start, end, width) in ordered:

        # Remove values whose lifetimes have ended.
        active = [
            (live_end, addr, size)
            for live_end, addr, size in active
            if live_end >= start
        ]

        alignment = machine.VLEN if width == machine.VLEN else 1

        # Find the first available aligned address.
        address = 0

        while address + width <= machine.SCRATCH_WORDS:

            overlaps = any(
                address < addr + size
                and addr < address + width
                for _, addr, size in active
            )

            if not overlaps:
                break

            address += alignment

        if address + width > machine.SCRATCH_WORDS:
            raise machine.CompileError(
                f"Unable to allocate scratch for {name}"
            )

        scratch[name] = address
        active.append((end, address, width))

    return scratch


def compile_program(program: dict) -> dict:
    """Compile using the best available scheduling strategy."""

    best_compilation = None
    best_cost = float("inf")

    for strategy in ("source_order", "critical_path"):
        bundles = schedule_operations(program, strategy)
        intervals = compute_live_intervals(program, bundles)

        try:
            scratch = allocate_scratch(intervals)
        except machine.CompileError:
            continue

        footprint = max(
            (
                scratch[name] + width
                for name, (_, _, width) in intervals.items()
            ),
            default=0,
        )

        cost = len(bundles) * footprint

        if cost < best_cost:
            best_cost = cost
            best_compilation = {
                "scratch": scratch,
                "bundles": bundles,
            }

    if best_compilation is None:
        raise machine.CompileError("No feasible compilation found")

    return best_compilation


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
