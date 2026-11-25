PYTHON ?= python3
.PHONY: test demo check
test:
	$(PYTHON) -m unittest discover -s tests -v
demo:
	$(PYTHON) -m monitoring --input data/demo.json
check: test demo
