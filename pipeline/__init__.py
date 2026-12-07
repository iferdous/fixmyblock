"""Philadelphia 311 source ingestion and maintenance commands."""

# A session writer lock spans the committed windows of an entire import.
INGEST_LOCK = 3112026
