"""Interfaces for external verification services PRISM does not (yet) have access to.

PRISM must never fabricate the response of an external system. Each service is
an abstract interface with a single ``NotConfigured`` implementation that
returns an explicit ``NOT_CONFIGURED`` result. A real adapter (e.g. an EPFO
UAN verification partner, a CKYC/KRA or sanctions-screening vendor, an RBI
Account Aggregator FIU integration, a credit bureau) can be added by
implementing the interface and registering it in ``REGISTRY`` once the
commercial/legal access exists.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class VerificationResult:
    service: str
    status: str  # NOT_CONFIGURED | VERIFIED | NOT_VERIFIED | ERROR
    detail: str
    data: dict = field(default_factory=dict)

    def to_dict(self):
        return {"service": self.service, "status": self.status, "detail": self.detail, "data": self.data}


class ExternalVerifier:
    service = "abstract"
    requirement = ""

    def configured(self) -> bool:
        return False

    def verify(self, subject: dict) -> VerificationResult:  # pragma: no cover - interface
        raise NotImplementedError


class NotConfigured(ExternalVerifier):
    def __init__(self, service: str, requirement: str):
        self.service, self.requirement = service, requirement

    def verify(self, subject: dict) -> VerificationResult:
        return VerificationResult(self.service, "NOT_CONFIGURED",
                                  f"No {self.service} provider is configured. Requires: {self.requirement}")


REGISTRY: dict[str, ExternalVerifier] = {
    "epfo_employment": NotConfigured("EPFO employment verification",
        "an authorised EPFO/UAN verification partner and borrower consent for employment data"),
    "kyc": NotConfigured("KYC (CKYC/Aadhaar/PAN)",
        "a regulated KYC provider (CKYCR/KRA or licensed eKYC user agency) and RBI KYC Master Direction compliance"),
    "aml_screening": NotConfigured("AML / sanctions screening",
        "a sanctions/PEP screening data provider"),
    "credit_bureau": NotConfigured("Credit bureau report",
        "membership of a credit information company (CIBIL/Experian/Equifax/CRIF) and borrower consent"),
    "account_aggregator": NotConfigured("RBI Account Aggregator",
        "registration as a Financial Information User with an AA and a consent-artefact flow"),
    "sentiment_corpus": NotConfigured("Portfolio sentiment model",
        "a licensed, labelled loan-description corpus with documented provenance and an independent evaluation"),
}


def integration_status() -> list[dict]:
    return [{"key": key, "service": v.service, "configured": v.configured(),
             "status": "CONFIGURED" if v.configured() else "NOT_CONFIGURED", "requirement": v.requirement}
            for key, v in REGISTRY.items()]
