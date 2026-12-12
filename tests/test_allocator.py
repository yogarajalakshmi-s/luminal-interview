import unittest

from compiler import allocate_scratch


class AllocatorTests(unittest.TestCase):

    def test_non_overlapping_lifetimes(self):
        intervals = {
            "a": (1, 3, 8),
            "b": (4, 6, 8),
        }

        scratch = allocate_scratch(intervals)

        self.assertEqual(scratch["a"], scratch["b"])

    def test_same_cycle_boundary(self):
        intervals = {
            "a": (1, 3, 8),
            "b": (3, 5, 8),
        }

        scratch = allocate_scratch(intervals)

        self.assertNotEqual(scratch["a"], scratch["b"])

    def test_vector_alignment(self):
        intervals = {
            "scalar": (1, 5, 1),
            "vector": (2, 4, 8),
        }

        scratch = allocate_scratch(intervals)

        self.assertEqual(scratch["vector"] % 8, 0)
        self.assertGreaterEqual(scratch["vector"], 8)

    def test_unused_result_write(self):
        intervals = {
            "live": (1, 5, 8),
            "unused": (3, 3, 8),
        }

        scratch = allocate_scratch(intervals)

        self.assertNotEqual(scratch["live"], scratch["unused"])

    def test_partial_scalar_vector_reuse(self):
        intervals = {
            "vector": (1, 3, 8),
            "scalar": (4, 6, 1),
        }

        scratch = allocate_scratch(intervals)

        self.assertEqual(scratch["vector"], scratch["scalar"])

    def test_empty_intervals(self):
        self.assertEqual(allocate_scratch({}), {})


if __name__ == "__main__":
    unittest.main()
