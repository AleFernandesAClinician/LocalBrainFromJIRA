SHELL := /bin/zsh

PYTHON := .venv/bin/python
PIP := .venv/bin/pip
PYTHONPATH := src

# ULTRA_FAST default profile (optimized for low latency local chat)
JQL ?=
MAX_RESULTS ?= 1000
IN_FILE ?= data/issues.jsonl
BRAIN_DIR ?= data/brain
BACKEND ?= chroma
COLLECTION ?= jira_tickets
EMBED_PROVIDER ?= sentence-transformers
EMBED_MODEL ?= sentence-transformers/all-MiniLM-L6-v2
CHAT_MODEL ?= qwen2.5:1.5b
OLLAMA_URL ?= http://127.0.0.1:11434
HOST ?= 127.0.0.1
PORT ?= 8000
INCLUDE_EPIC_CHILDREN ?= 1
EPIC_CHILDREN_MAX_RESULTS ?= 1000

FETCH_EPIC_CHILDREN_FLAG := --include-epic-children
ifeq ($(INCLUDE_EPIC_CHILDREN),0)
FETCH_EPIC_CHILDREN_FLAG := --no-include-epic-children
endif

JQL_FLAG :=
ifneq ($(strip $(JQL)),)
JQL_FLAG := --jql "$(JQL)"
endif

.PHONY: help install-deps fetch clean-index clean-data run-server run-local

help:
	@echo "make install-deps  -> create .venv and install Python deps"
	@echo "make fetch         -> fetch Jira tickets into $(IN_FILE)"
	@echo "make clean-index   -> remove current local index at $(BRAIN_DIR)"
	@echo "make clean-data    -> remove all local artifacts under data/"
	@echo "make run-server    -> start API using existing index (no reindex)"
	@echo "make run-local     -> clean-data + fetch + build index + start API on http://$(HOST):$(PORT)/demo"

install-deps:
	python3 -m venv .venv
	$(PIP) install -e '.[dev]'

fetch:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m local_jira_brain fetch $(JQL_FLAG) --max-results $(MAX_RESULTS) --out-file $(IN_FILE) $(FETCH_EPIC_CHILDREN_FLAG) --epic-children-max-results $(EPIC_CHILDREN_MAX_RESULTS)

clean-index:
	rm -rf $(BRAIN_DIR)

clean-data:
	rm -rf data

run-server:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m local_jira_brain serve-api --brain-dir $(BRAIN_DIR) --backend $(BACKEND) --collection-name $(COLLECTION) --embed-provider $(EMBED_PROVIDER) --embed-model $(EMBED_MODEL) --chat-model $(CHAT_MODEL) --ollama-base-url $(OLLAMA_URL) --host $(HOST) --port $(PORT)

run-local:
	$(MAKE) clean-data
	$(MAKE) fetch
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m local_jira_brain build-index --in-file $(IN_FILE) --output-dir $(BRAIN_DIR) --backend $(BACKEND) --collection-name $(COLLECTION) --embedding-provider $(EMBED_PROVIDER) --model-name $(EMBED_MODEL) --ollama-base-url $(OLLAMA_URL)
	$(MAKE) run-server
