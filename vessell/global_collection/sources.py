"""Source catalog loading and validation for global collection."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode, urlsplit

THEATERS: tuple[str, ...] = (
    "arctic",
    "homeland",
    "indo_pacific",
    "middle_east",
    "africa",
    "south_america",
    "space",
)

KINDS: tuple[str, ...] = ("gdelt_doc", "usgs_fdsn", "rss", "cdx", "reliefweb_api")

GDELT_MAX_RECORDS = 75


class CatalogError(ValueError):
    """Raised when the source catalog is missing, malformed, or unsafe."""


def _compact(stamp: str) -> str:
    """Convert ``YYYYMMDDHHMMSS`` to ISO ``YYYY-MM-DDTHH:MM:SS``."""
    return f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}T{stamp[8:10]}:{stamp[10:12]}:{stamp[12:14]}"


@dataclass(frozen=True)
class SourceConfig:
    """One named public metadata source bound to a theater."""

    source_id: str
    kind: str
    theater: str
    enabled: bool
    base_url: str
    query: str = ""
    attribution: str = ""
    notes: str = ""
    robots_exempt: bool = False
    params: dict[str, str] = field(default_factory=dict)

    def incremental_url(self, timespan: str = "1d") -> str:
        """URL for an incremental collection request."""
        if self.kind == "gdelt_doc":
            return self._gdelt_url({"timespan": timespan})
        if self.kind == "usgs_fdsn":
            return self._usgs_url({})
        if self.kind == "reliefweb_api":
            return self._reliefweb_url(self._reliefweb_country_filter())
        if self.params:
            return f"{self.base_url}?{urlencode(self.params)}"
        return self.base_url

    def window_url(self, start_utc: str, end_utc: str) -> str:
        """URL for one bounded backfill window (UTC ``YYYYMMDDHHMMSS``)."""
        if self.kind == "gdelt_doc":
            return self._gdelt_url({"startdatetime": start_utc, "enddatetime": end_utc})
        if self.kind == "usgs_fdsn":
            return self._usgs_url({"starttime": _compact(start_utc), "endtime": _compact(end_utc)})
        if self.kind == "reliefweb_api":
            frm = f"{_compact(start_utc)}+00:00"
            to = f"{_compact(end_utc)}+00:00"
            iso3 = self.params.get("primary_country_iso3", "")
            if iso3:
                extra = [
                    ("filter[operator]", "AND"),
                    ("filter[conditions][0][field]", "primary_country.iso3"),
                    ("filter[conditions][0][value]", iso3),
                    ("filter[conditions][1][field]", "date.created"),
                    ("filter[conditions][1][value][from]", frm),
                    ("filter[conditions][1][value][to]", to),
                ]
            else:
                extra = [
                    ("filter[field]", "date.created"),
                    ("filter[value][from]", frm),
                    ("filter[value][to]", to),
                ]
            return self._reliefweb_url(extra)
        return self.base_url

    def _reliefweb_country_filter(self) -> list[tuple[str, str]]:
        extra: list[tuple[str, str]] = [("sort[]", "date.created:desc")]
        iso3 = self.params.get("primary_country_iso3", "")
        if iso3:
            extra += [("filter[field]", "primary_country.iso3"), ("filter[value]", iso3)]
        return extra

    def _reliefweb_url(self, extra: list[tuple[str, str]]) -> str:
        """Official ReliefWeb API (v2, GET bracket syntax per apidoc.reliefweb.int).

        Every request requires a pre-approved ``appname`` issued by ReliefWeb;
        the catalog keeps the source disabled until the owner supplies one.
        """
        pairs: list[tuple[str, str]] = [
            ("appname", self.params.get("appname", "NOT_SUPPLIED")),
            ("profile", "list"),
            ("limit", self.params.get("limit", "75")),
        ]
        if self.query:
            pairs.append(("query[value]", self.query))
        pairs += extra
        return f"{self.base_url}?{urlencode(pairs)}"

    def _gdelt_url(self, extra: dict[str, str]) -> str:
        params = {
            "query": self.query,
            "mode": "ArtList",
            "format": "json",
            "maxrecords": str(GDELT_MAX_RECORDS),
        }
        params.update(self.params)
        params.update(extra)
        return f"{self.base_url}?{urlencode(params)}"

    def _usgs_url(self, extra: dict[str, str]) -> str:
        params = {"format": "geojson", "orderby": "time"}
        params.update(self.params)
        params.update(extra)
        return f"{self.base_url}?{urlencode(params)}"


def _require_str(entry: dict[str, object], key: str, *, default: str | None = None) -> str:
    value = entry.get(key, default)
    if not isinstance(value, str) or (default is None and not value.strip()):
        raise CatalogError(f"Source entry field {key!r} must be a non-empty string.")
    return value


def load_catalog(path: str | Path) -> list[SourceConfig]:
    """Load and validate the source catalog; reject unknown kinds and non-HTTPS URLs."""
    raw = Path(path).read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise CatalogError("Catalog must be an object with a 'sources' list.")
    sources: list[SourceConfig] = []
    seen: set[str] = set()
    for item in data["sources"]:
        if not isinstance(item, dict):
            raise CatalogError("Each source entry must be an object.")
        source_id = _require_str(item, "id")
        if source_id in seen:
            raise CatalogError(f"Duplicate source id: {source_id}")
        seen.add(source_id)
        kind = _require_str(item, "kind")
        if kind not in KINDS:
            raise CatalogError(f"Unknown source kind {kind!r} for {source_id}.")
        theater = _require_str(item, "theater")
        if theater not in THEATERS:
            raise CatalogError(f"Unknown theater {theater!r} for {source_id}.")
        base_url = _require_str(item, "base_url")
        if urlsplit(base_url).scheme != "https":
            raise CatalogError(f"Source {source_id} must use an https base_url.")
        enabled = item.get("enabled", False)
        if not isinstance(enabled, bool):
            raise CatalogError(f"Source {source_id} 'enabled' must be a boolean.")
        robots_exempt = item.get("robots_exempt", False)
        if not isinstance(robots_exempt, bool):
            raise CatalogError(f"Source {source_id} 'robots_exempt' must be a boolean.")
        raw_params = item.get("params", {})
        if not isinstance(raw_params, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in raw_params.items()
        ):
            raise CatalogError(f"Source {source_id} 'params' must map strings to strings.")
        if kind == "reliefweb_api" and enabled:
            appname = str(raw_params.get("appname", ""))
            if not appname.strip() or appname == "NOT_SUPPLIED":
                raise CatalogError(
                    f"Source {source_id} cannot be enabled without an approved ReliefWeb"
                    " appname (placeholder NOT_SUPPLIED must never be transmitted)."
                )
        sources.append(
            SourceConfig(
                source_id=source_id,
                kind=kind,
                theater=theater,
                enabled=enabled,
                base_url=base_url,
                query=_require_str(item, "query", default=""),
                attribution=_require_str(item, "attribution", default=""),
                notes=_require_str(item, "notes", default=""),
                robots_exempt=robots_exempt,
                params={str(k): str(v) for k, v in raw_params.items()},
            )
        )
    return sources
