import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.models import Report

SAMPLE = Path(__file__).resolve().parents[2] / "contract" / "sample_report.json"


@pytest.fixture
def sample() -> dict:
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_sample_report_loads(sample):
    report = Report.model_validate(sample)
    assert report.id == "sample-hare-tortoise"
    assert report.is_sample is True


def test_wrong_score_is_rejected(sample):
    sample["scores"]["before"] += 1
    with pytest.raises(ValidationError, match="before is wrong"):
        Report.model_validate(sample)
