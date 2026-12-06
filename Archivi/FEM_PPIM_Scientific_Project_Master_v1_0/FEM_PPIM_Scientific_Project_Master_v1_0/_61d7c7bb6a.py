from pathlib import Path
import pytest
from femppim.execution import _validation_execution_guard

def test_validation_execution_guard_blocks_without_freeze(tmp_path):
    with pytest.raises(RuntimeError): _validation_execution_guard(tmp_path,['V01'])

def test_training_does_not_require_validation_freeze(tmp_path):
    _validation_execution_guard(tmp_path,['C01','A01'])
