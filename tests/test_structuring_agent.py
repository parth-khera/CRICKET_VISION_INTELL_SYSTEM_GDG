import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

from agents import vision_agent
from agents import structuring_agent
from agents.structuring_agent import extract_event, simulate_event
from agents.stats_agent import StatsTracker
from agents.intelligence_agent import generate_insights
import main


class ExtractEventTests(unittest.TestCase):
    def test_identical_inputs_produce_identical_events(self):
        vision_data = {
            "status": "success",
            "estimated_trajectory": "towards_off_stump",
        }

        with patch.object(
            structuring_agent.random,
            "choice",
            side_effect=lambda values: values[structuring_agent.random.choice.call_count % len(values)],
        ) as random_choice, patch.object(
            structuring_agent.random,
            "randint",
            side_effect=lambda low, high: high if structuring_agent.random.randint.call_count % 2 else low,
        ) as random_randint:
            first = extract_event(vision_data)
            second = extract_event(vision_data)

        self.assertEqual(first, second)
        random_choice.assert_not_called()
        random_randint.assert_not_called()

    def test_missing_observations_are_unknown(self):
        self.assertEqual(
            extract_event({"status": "success"}),
            {
                "ball_type": "unknown",
                "line": "unknown",
                "shot": "unknown",
                "runs": "unknown",
                "over": "unknown",
            },
        )

    def test_extracts_line_from_observed_trajectory(self):
        event = extract_event({
            "status": "success",
            "estimated_trajectory": "towards_leg_stump",
        })

        self.assertEqual(event["line"], "leg")
        for field in ("ball_type", "shot", "runs", "over"):
            self.assertEqual(event[field], "unknown")

    def test_simulation_is_explicitly_labeled(self):
        event = simulate_event()

        self.assertIs(event["simulated"], True)
        self.assertNotIn("simulated", extract_event({"status": "success"}))

    def test_vision_failure_preserves_error_response(self):
        self.assertEqual(
            extract_event({"status": "error", "message": "image unreadable"}),
            {"error": "Vision processing failed"},
        )

    def test_unknown_run_data_is_not_added_to_statistics(self):
        tracker = StatsTracker()

        tracker.update_stats(
            {"shot_type": "Unknown", "intent": "Rotational"},
            event={"runs": "unknown", "over": "unknown"},
        )

        stats = tracker.get_stats()
        self.assertEqual(stats["total_runs"], 0)
        self.assertEqual(stats["run_rate_chart"]["labels"], [])

    def test_missing_event_does_not_invent_runs(self):
        tracker = StatsTracker()

        tracker.update_stats({"shot_type": "Drive", "intent": "Rotational"})

        self.assertEqual(tracker.get_stats()["total_runs"], 0)
        self.assertEqual(tracker.get_stats()["run_rate_chart"]["labels"], [])

    def test_runs_without_known_over_do_not_create_over_bucket(self):
        tracker = StatsTracker()

        tracker.update_stats(
            {"shot_type": "Drive", "intent": "Rotational"},
            event={"runs": 4, "over": "unknown"},
        )

        self.assertEqual(tracker.get_stats()["total_runs"], 4)
        self.assertEqual(tracker.get_stats()["run_rate_chart"]["labels"], [])

    def test_unknown_runs_are_excluded_from_strike_rate_denominator(self):
        tracker = StatsTracker()
        insights = {"shot_type": "Drive", "intent": "Rotational"}

        tracker.update_stats(insights, event={"runs": 4, "over": 1})
        tracker.update_stats(insights, event={"runs": "unknown", "over": "unknown"})

        stats = tracker.get_stats()
        self.assertEqual(stats["total_balls_processed"], 2)
        self.assertEqual(stats["strike_rate"], 400.0)

    def test_strike_rate_is_unavailable_until_runs_are_known(self):
        tracker = StatsTracker()
        tracker.update_stats({"shot_type": "Drive"}, event={"runs": "unknown"})

        self.assertIsNone(tracker.get_stats()["strike_rate"])

    def test_simulated_events_do_not_update_match_statistics(self):
        tracker = StatsTracker()
        tracker.update_stats(
            {"shot_type": "Drive", "intent": "Aggressive", "simulated": True},
            event={"runs": 6, "over": 3, "simulated": True},
        )

        stats = tracker.get_stats()
        self.assertEqual(stats["total_balls_processed"], 0)
        self.assertEqual(stats["total_runs"], 0)
        self.assertEqual(stats["shot_distribution"], {})

    def test_analyze_endpoint_returns_failure_status_for_real_insight_errors(self):
        upload_path = "static/uploads/review-test.jpg"
        try:
            with patch.object(main, "process_image", return_value={"status": "success"}), \
                 patch.object(main, "get_live_context", return_value={}), \
                 patch.object(main, "generate_insights", return_value={"error": "Gemini unavailable"}), \
                 patch.object(main, "stats_tracker", StatsTracker()):
                response = TestClient(main.app).post(
                    "/api/analyze",
                    files={"file": ("review-test.jpg", b"image", "image/jpeg")},
                )
        finally:
            import os
            if os.path.exists(upload_path):
                os.remove(upload_path)

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["status"], "error")

    def test_dashboard_has_explicit_simulation_selector(self):
        with open("templates/index.html", encoding="utf-8") as template:
            html = template.read()
        with open("static/js/app.js", encoding="utf-8") as script:
            js = script.read()

        self.assertIn('id="analysisMode"', html)
        self.assertIn('value="simulation"', html)
        self.assertIn("formData.append('mode'", js)

    def test_vision_agent_reports_unsupported_observations_as_unknown(self):
        with patch.object(vision_agent.cv2, "imread", return_value=object()), \
             patch.object(vision_agent.cv2, "cvtColor", return_value="gray"), \
             patch.object(vision_agent.cv2, "Canny", return_value="edges"), \
             patch.object(vision_agent.cv2, "imwrite", return_value=True):
            result = vision_agent.process_image("sample.jpg")
            repeated_result = vision_agent.process_image("sample.jpg")

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["detection"], "unknown")
        self.assertIsNone(result["ball_position"])
        self.assertEqual(result["estimated_trajectory"], "unknown")
        self.assertEqual(result, repeated_result)

    def test_vision_agent_reports_unreadable_image_as_failure(self):
        with patch.object(vision_agent.cv2, "imread", return_value=None):
            result = vision_agent.process_image("missing.jpg")

        self.assertEqual(result["status"], "error")
        self.assertEqual(extract_event(result), {"error": "Vision processing failed"})

    def test_real_insights_do_not_fall_back_to_simulation_without_api_key(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            result = generate_insights("unused.jpg", {}, {}, mode="real")

        self.assertIn("error", result)
        self.assertNotIn("simulated", result)

    def test_simulation_mode_labels_generated_insights(self):
        result = generate_insights("unused.jpg", {"runs": 1, "shot": "drive"}, {}, mode="simulation")

        self.assertIs(result["simulated"], True)

    def test_existing_stats_response_shape_is_preserved(self):
        stats = StatsTracker().get_stats()

        self.assertEqual(
            set(stats),
            {
                "total_balls_processed", "total_runs", "wickets", "shot_distribution",
                "aggression_index", "strike_rate", "run_rate_chart", "pressure_distribution",
            },
        )


if __name__ == "__main__":
    unittest.main()
