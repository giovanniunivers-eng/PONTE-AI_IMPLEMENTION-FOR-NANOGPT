.PHONY: test validate env mock hash gates plan-training asset-plan g0-candidate offline-check

PYTHONPATH := src

test:
	PYTHONPATH=$(PYTHONPATH) pytest -q

validate:
	PYTHONPATH=$(PYTHONPATH) python -m femppim.cli validate

env:
	PYTHONPATH=$(PYTHONPATH) python -m femppim.cli inspect-env

mock:
	PYTHONPATH=$(PYTHONPATH) python -m femppim.cli mock-demo --out demo_output

hash:
	PYTHONPATH=$(PYTHONPATH) python -m femppim.cli hash-repo

gates:
	PYTHONPATH=$(PYTHONPATH) python -m femppim.cli gate-status

plan-training:
	PYTHONPATH=$(PYTHONPATH) python -m femppim.cli plan-cases --kind training --out dry_run_plans

asset-plan:
	PYTHONPATH=$(PYTHONPATH) python -m femppim.cli asset-plan

g0-candidate:
	PYTHONPATH=$(PYTHONPATH) python tools/build_model_lock_candidate.py

offline-check:
	bash tools/bootstrap_offline.sh
