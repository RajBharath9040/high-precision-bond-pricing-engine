.PHONY: run test bench docker

run:
	PYTHONPATH=src pytest -v && PYTHONPATH=src python -m bond_engine.cli

test:
	PYTHONPATH=src pytest -v

bench:
	PYTHONPATH=src python -m bond_engine.cli

docker:
	docker build -t yubi-bond-engine . && docker run --rm yubi-bond-engine
