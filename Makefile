PYTHON ?= python3

.PHONY: test serve reproduce

test:
	$(PYTHON) -m unittest discover -v
	node tests/casebook.mjs
	PYTHON=$(PYTHON) node tests/session.mjs
	PYTHON=$(PYTHON) node tests/market_ui.mjs
	PYTHON=$(PYTHON) node tests/builder_edit.mjs
	PYTHON=$(PYTHON) node tests/stockroom_ui.mjs output/casebook.html

serve:
	$(PYTHON) -m worldbranch serve

reproduce:
	$(PYTHON) -m research.rebuild build/replication
