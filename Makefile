PY ?= .venv/bin/python

.PHONY: tasks baselines test

tasks:
	$(PY) -m crebench.build

baselines:
	$(PY) -m crebench.baselines

test:
	$(PY) -m unittest discover -s tests
