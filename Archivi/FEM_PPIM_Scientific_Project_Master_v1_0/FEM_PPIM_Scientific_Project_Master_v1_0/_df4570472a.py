from pathlib import Path
from femppim.validation import validate_run_inputs
ROOT=Path(__file__).resolve().parents[1]
def test_locked_inputs():
    assert validate_run_inputs(ROOT)==[]
