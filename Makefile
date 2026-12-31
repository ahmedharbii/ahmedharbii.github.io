.PHONY: help install fetch build serve clean test

help:
	@echo "Targets:"
	@echo "  make install      Install Ruby (Jekyll) and Python (fetch) dependencies"
	@echo "  make fetch        Check ORCID; write new publications to _data/publications.draft.yml"
	@echo "  make build        Build the site into _site/ with Jekyll"
	@echo "  make serve        Serve the site locally with live reload"
	@echo "  make test         Build the site and run the website test suite against _site/"
	@echo "  make clean        Remove the built site"

install:
	bundle install
	pip install -r scripts/requirements.txt

# Review _data/publications.draft.yml, then move checked entries into
# _data/publications.yml and delete the draft.
fetch:
	python scripts/fetch_publications.py

build:
	bundle exec jekyll build

serve:
	bundle exec jekyll serve --livereload

test: build
	SITE_DIR=_site python tests/test_website.py

clean:
	rm -rf _site
