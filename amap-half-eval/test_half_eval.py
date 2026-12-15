import unittest
from pathlib import Path

import numpy as np

from half_eval import evaluate, load_records, patches, prepare, match


class HalfMapTests(unittest.TestCase):
    def test_example(self):
        directory = Path(__file__).parent / "examples"
        pred = load_records(directory / "predictions.json", "results")
        gt = load_records(directory / "ground_truth.json", "GTs")
        result = evaluate(pred, gt, "maptr", np.array([30, 60]), 1,
                          np.array([0.5, 1, 1.5]), ["divider"])
        self.assertEqual([x["mAP"] for x in result.values()], [0.5, 0, 1])

    def test_disconnected_crossing_keeps_longest(self):
        rows = [(np.array([[2, 1], [-1, 1], [-1, 3], [4, 3]]), .9)]
        patch = patches(np.array([60, 30]), 0)["ahead"]
        result = prepare(rows, patch, 0, False)
        np.testing.assert_allclose(result[0][0], [[0, 3], [4, 3]])

    def test_duplicate_and_threshold_equality(self):
        p = np.array([[0, 0], [5, 0]])
        pred = prepare([(p, .1), (p, .9)], None, 100, True)
        gt = prepare([(p + [0, 1], None)], None, 100, True)
        _, hits = match(pred, gt, np.array([.5, 1]))
        np.testing.assert_array_equal(hits, [[False, False], [False, True]])


if __name__ == "__main__":
    unittest.main()
