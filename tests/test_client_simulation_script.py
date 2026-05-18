import unittest

from scripts.simulate_client_runs import run_simulations


class ClientSimulationScriptTests(unittest.TestCase):
    def test_run_simulations_returns_all_passed(self):
        summary = run_simulations(runs=3, visible=False)

        self.assertEqual(summary.total, 3)
        self.assertEqual(summary.passed, 3)
        self.assertEqual(summary.failed, 0)


if __name__ == "__main__":
    unittest.main()
