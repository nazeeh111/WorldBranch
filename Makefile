PYTHON ?= python3

.PHONY: test serve reproduce

test:
	$(PYTHON) -m unittest discover -v
	node tests/casebook.mjs
	PYTHON=$(PYTHON) node tests/session.mjs

serve:
	$(PYTHON) -m worldbranch serve

reproduce:
	$(PYTHON) -m research.rebuild build/replication
