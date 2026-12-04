"""DSE Course mode (ADR-006): the DSE curriculum, in its own Qdrant collection.

ingest.py   curriculum data -> chunks -> rupp_dse_curriculum_v1
service.py  hybrid search -> gate -> extractive or Gemma, with [Source: <title>] citations

Never imports legacy/. Only answer/service.py imports this package.
"""
