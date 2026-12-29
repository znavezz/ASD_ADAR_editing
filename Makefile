# One place for the commands that check this repository still reproduces the manuscript.
# docs/decisions/0015 explains the gate; scripts/verify/_common.sh says where paths come from.

PYTHON ?= python
MYPY ?= .typecheck/bin/mypy
V := scripts/verify

.PHONY: test typecheck lock gate verify-rebuild verify-compare verify-post

# The offline suite: everything that needs no database, no Docker and no network. Run it inside
# the project's environment, or name that environment's interpreter: make test PYTHON=<env>/bin/python
test: typecheck
	$(PYTHON) -m pytest

typecheck:
	$(MYPY) --python-executable "$(PYTHON)"

# Rewrite environment.lock.txt from the environment PYTHON runs in. The file is an input of every
# run, so read the difference before committing it.
lock:
	$(PYTHON) scripts/lock_environment.py

# What the paper gate would say about this branch against origin/main, before opening a pull request.
gate:
	$(PYTHON) scripts/gate/check_pr.py check --base origin/main --head HEAD --labels "$(LABELS)" --rebuild-status "$(STATUS)"

# A full rebuild of REF into a throwaway stack, on the database host. About three and a half hours.
#   make verify-rebuild NAME=mybranch REF=feature/x PG_PORT=5451 HASURA_PORT=8801
verify-rebuild:
	$(V)/new_run.sh $(NAME) $(REF) $(PG_PORT) $(HASURA_PORT)

# Judge a finished run against the published state: make verify-compare NAME=mybranch
verify-compare:
	$(V)/compare_run.sh $(NAME)

# Report a passed run to GitHub, which the gate requires: make verify-post NAME=mybranch
verify-post:
	$(V)/post_status.sh $(NAME) $(if $(FIGURES),--figures-verified "$(FIGURES)")
