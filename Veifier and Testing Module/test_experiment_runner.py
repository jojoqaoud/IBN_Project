import json
from experiment_runner import ExperimentRunner


def test_simulated_experiments_full_accuracy_and_rollback(tmp_path):
    runner = ExperimentRunner()
    report = runner.run_simulated_experiments(rollback_trials=10)

    summary = report["summary"]
    assert summary["total_scenarios"] == 12
    assert summary["detection_accuracy_pct"] == 100.0
    assert summary["rollback_trigger_rate_pct"] == 100.0
    assert summary["recovery_rate_pct"] == 100.0

    rb = report["rollback_benchmark"]
    assert rb["trials"] == 10
    assert rb["success_rate_pct"] == 100.0
    assert rb["avg_rollback_time_ms"] >= 0.0

    json_path = tmp_path / "results.json"
    csv_path = tmp_path / "results.csv"
    runner.export_json(report, str(json_path))
    runner.export_csv(report, str(csv_path))

    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["summary"]["total_scenarios"] == 12
    assert csv_path.exists()
    assert "block_enforced_pass" in csv_path.read_text(encoding="utf-8")
