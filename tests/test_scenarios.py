import unittest

from tests.scenario_fixtures import builtin_scenarios, scenario_preview_text


class ScenarioTests(unittest.TestCase):
    def test_builtin_scenarios_cover_twenty_naming_situations(self):
        scenarios = builtin_scenarios()

        self.assertEqual(len(scenarios), 20)
        self.assertEqual({scenario.mode for scenario in scenarios}, {"normal", "priority", "preexam"})
        self.assertGreaterEqual(sum(1 for scenario in scenarios if scenario.region_query), 6)
        self.assertGreaterEqual(sum(1 for scenario in scenarios if scenario.classifications), 8)
        self.assertTrue(all(scenario.title and scenario.field and scenario.manual_steps for scenario in scenarios))

    def test_scenario_preview_is_visible_and_actionable(self):
        scenario = builtin_scenarios()[0]
        preview = scenario_preview_text(scenario)

        self.assertIn("需求模式", preview)
        self.assertIn("技术领域/方案", preview)
        self.assertIn("人工操作", preview)
        self.assertIn(scenario.field, preview)


if __name__ == "__main__":
    unittest.main()
