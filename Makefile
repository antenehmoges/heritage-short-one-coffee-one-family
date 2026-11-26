PYTHON ?= $(shell if [ -x .venv/bin/python ]; then echo .venv/bin/python; elif [ -x .venv/Scripts/python.exe ]; then echo .venv/Scripts/python.exe; else echo python3; fi)

.PHONY: film radio-cut validate prompts test clean-cache

film:
	$(PYTHON) -m pipeline.run --offline-fallback

film-live:
	$(PYTHON) -m pipeline.run

radio-cut:
	$(PYTHON) -m pipeline.run --radio-cut --offline-fallback

validate:
	$(PYTHON) pipeline/validate.py

prompts:
	$(PYTHON) pipeline/generate_prompts.py

test:
	$(PYTHON) -m unittest discover -s tests -v

clean-cache:
	rm -rf outputs/.cache
