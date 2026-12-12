# Luminal Compiler Take Home — Submission

## Time spent

Approximately 3hrs 45mins, including reading the machine specification, implementation, testing, benchmarking and documentation.

## Implementation approach

I implemented the compiler in four main stages:

1. **Dependency graph:** Build dependencies between operations using SSA producer-consumer relationships, operation latencies, and memory ordering constraints.
2. **Operation scheduling:** Schedule independent operations together while respecting dependency delays and engine capacity limits.
3. **Live interval analysis:** Calculate the lifetime of each SSA value from its result write cycle to its last consumer. Unused results are also accounted for.
4. **Scratch allocation:** Use a first-fit allocation strategy to reuse scratch addresses for values with non-overlapping lifetimes while maintaining vector alignment.

The compiler evaluates two scheduling strategies: source-order scheduling and latency-weighted critical-path scheduling. It selects the compilation with the lowest product of execution cycles and scratch footprint.

## Public benchmark results

| Program | Baseline cycles | Optimized cycles | Baseline scratch | Optimized scratch |
|---|---:|---:|---:|---:|
| scalar_pipeline | 18 | 14 | 15 | 6 |
| scalar_dual_chain | 12 | 8 | 9 | 3 |
| vector_axpy | 14 | 10 | 73 | 24 |
| vector_bitmix | 16 | 9 | 89 | 40 |
| mixed_broadcast | 11 | 9 | 42 | 17 |
| parallel_memory | 21 | 13 | 128 | 40 |
| scalar_selects | 20 | 9 | 16 | 6 |
| vector_reduction | 19 | 12 | 137 | 40 |

- Geometric-mean execution speedup: **1.550x**
- Geometric-mean scratch reduction: **2.789x**
- Combined score: **2.079x**

## Optimization progression

| Approach | Combined score |
|---|---:|
| Original baseline | 1.000x |
| List scheduling and scratch reuse | 2.008x |
| Critical-path scheduling | 2.042x |
| Multi-heuristic scheduling | 2.079x |

## Design decisions and tradeoffs

I initially used operation ID ordering for list scheduling because it was simple and deterministic.

Critical-path scheduling improved execution time for some programs but increased scratch usage for vector_axpy from 24 to 32 words without reducing its execution cycles.

Instead of using one scheduling strategy for every program, the final implementation evaluates both strategies and selects the better result based on the combined objective.

For scratch allocation, I used first-fit because it is straightforward to implement and handles both scalar and aligned vector allocations. Lifetimes are treated as inclusive to prevent overwriting values during their final read cycle.

## Testing and validation

All 11 supplied tests passed, and all eight public benchmark programs completed successfully.

I also added six separate allocator tests covering:

- Non-overlapping lifetimes
- Same-cycle lifetime boundaries
- Vector alignment
- Unused result writes
- Partial scalar-vector memory reuse
- Empty allocation input

All 17 tests passed. The supplied simulator, benchmark programs, and original tests were not modified.

## Limitations and future improvements

The current implementation uses greedy scheduling and allocation heuristics and does not guarantee an optimal solution.

With more time, I would explore:

- Memory-pressure-aware scheduling that prioritizes releasing live values.
- Allocation strategies that reduce fragmentation between scalar and vector values.
- Ready queues to avoid repeatedly scanning unscheduled operations.
- Additional fallback strategies when scratch allocation fails.
- Randomized and larger end-to-end test programs.

Correctness and compilation performance on hidden programs have not been verified.

## AI tool usage

I used ChatGPT to help understand the machine constraints and write additional tests, analyze benchmark results and draft this documentation.
