.PHONY: build serve clean

build:
	.venv/bin/python build.py

serve: build
	python3 -m http.server 4173 --directory docs

clean:
	rm -rf docs
