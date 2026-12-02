"""Bounded open-source metadata collection with provenance and human review.

Additive module (DL-OSINT-018 lineage): source-specific public API/RSS/CDX
adapters, incremental SQLite metadata storage, byte-level request and record
hashes, named-source provenance, human review state, and Markdown/CSV/JSON
reports. Matching article metadata never proves truth or causal relationships.
"""

from vessell.global_collection.sources import THEATERS, SourceConfig, load_catalog
from vessell.global_collection.store import EvidenceStore

__all__ = ["THEATERS", "EvidenceStore", "SourceConfig", "load_catalog"]
