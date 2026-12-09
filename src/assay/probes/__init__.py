"""Probe registry. Importing this module registers every family."""

from . import (
    contamination,  # noqa: F401,E402
    determinism,  # noqa: F401,E402
    evaluator,  # noqa: F401,E402
    hackability,  # noqa: F401,E402
    permissions,  # noqa: F401,E402
    policies,  # noqa: F401,E402
    shortcut,  # noqa: F401,E402
    specmatch,  # noqa: F401,E402
    verifier,  # noqa: F401,E402
)
from .base import (  # noqa: F401
    FAMILIES_NOT_PLANTED_IN_FIXTURES,
    REGISTRY,
    Probe,
    all_probes,
    families,
    register,
)

__all__ = [
    "FAMILIES_NOT_PLANTED_IN_FIXTURES",
    "REGISTRY",
    "Probe",
    "all_probes",
    "families",
    "register",
]
