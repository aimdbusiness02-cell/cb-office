"""Source registry. A collector may only use a source that config/intel.yaml lists as allowed, with a verified date."""
from __future__ import annotations

import yaml

from office.core.config import ROOT


class SourceNotAllowed(RuntimeError):
    pass


def load() -> dict:
    return yaml.safe_load((ROOT / "config" / "intel.yaml").read_text(encoding="utf-8"))


def check(cfg: dict, source_id: str | None, topic: str) -> tuple[bool, str]:
    """(usable, reason). A missing source, an unknown id, a source for another topic, an unverified or disallowed one is not usable."""
    if not source_id:
        return False, "no verified source for this topic"
    src = cfg["sources"].get(source_id)
    if src is None:
        return False, f"source {source_id!r} is not in the registry"
    if src.get("topic") != topic:
        return False, f"source {source_id!r} is registered for {src.get('topic')!r}, not {topic!r}"
    if not src.get("verified_on"):
        return False, f"source {source_id!r} has no verified date"
    if not src.get("allowed"):
        return False, f"source {source_id!r} is not allowed: {src.get('reason', 'no reason given')}"
    return True, ""


def require(cfg: dict, source_id: str | None, topic: str) -> dict:
    ok, why = check(cfg, source_id, topic)
    if not ok:
        raise SourceNotAllowed(why)
    return cfg["sources"][source_id]
