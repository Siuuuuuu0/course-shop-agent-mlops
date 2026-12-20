from pipeline.validate import validate


def test_quality_gate_allows_candidate_and_blocks_bad_version():
    assert validate({"success_rate": 0.90}, 0.80)["passed"] is True
    assert validate({"success_rate": 0.60}, 0.80)["passed"] is False

