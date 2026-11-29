"""Canonical Aemulus M1 intelligence contracts."""

from dataclasses import dataclass, field
from typing import Any

SCHEMA = "dio.aemulus.finding.v1"
HANDOFF_SCHEMA = "dio.aemulus.handoff.v1"

ORGANS = frozenset({
    "hivenance", "sensorium", "market_command",
    "legalis", "atlas", "evidex", "metamorphosis"
})

@dataclass(frozen=True)
class Evidence:
    source_id: str
    source_type: str
    locator: str
    observed_at: str
    supports: bool
    verified: bool = False

@dataclass(frozen=True)
class CapabilityFinding:
    finding_id: str
    subject: str
    capability: str
    claim: str
    implementation_state: str
    evidence: tuple[Evidence, ...] = ()
    required_organs: tuple[str, ...] = ()
    integration_verified: bool = False
    authority_granted: bool = False

@dataclass(frozen=True)
class Handoff:
    destination: str
    finding_id: str
    purpose: str
    payload: dict[str, Any] = field(default_factory=dict)
    schema: str = HANDOFF_SCHEMA
    external_effects: bool = False
    authorization: str = "NONE"
