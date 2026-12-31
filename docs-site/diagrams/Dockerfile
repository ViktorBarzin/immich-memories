# The renderer for docs-site/diagrams. Pinned end to end: Graphviz moves boxes between releases,
# and docs-diagrams-check compares bytes. Alpine for Graphviz 12: Debian's 2.42 crashes on
# orthogonal edges (maze.c chkSgraph).
FROM python:3.12-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89

RUN apk add --no-cache graphviz=12.2.1-r3 font-dejavu=2.37-r6 fontconfig

# --no-deps: diagrams declares pre-commit, which drawing never imports.
COPY requirements.txt /tmp/diagram-requirements.txt
RUN pip install --no-cache-dir --no-deps --require-hashes \
    -r /tmp/diagram-requirements.txt
