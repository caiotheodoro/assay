"""Module-attribute rebinding compatibility for split implementation packages.

The pre-split implementation modules had one module-global namespace. A test or
caller that rebound ``assay.sandbox.docker_available`` (or an equivalent sweep
or auditor helper) therefore changed what implementation code resolved at call
time. After the split those implementations live in child modules, so assigning
only the package attribute would no longer have that effect.

This installer gives the three compatibility packages one narrow piece of the
old semantics: when an existing package attribute is rebound, the same binding
is written in every implementation module that already owns or imports that
name. It deliberately does not synthesize new implementation globals and does
not intercept reads, imports, or dunder assignments.
"""

from __future__ import annotations

from types import ModuleType

_IMPLEMENTATION_MODULES: dict[ModuleType, tuple[ModuleType, ...]] = {}


class _RebindingCompatibilityModule(ModuleType):
    """A module whose public writes propagate to owned implementation globals."""

    def __setattr__(self, name: str, value: object) -> None:
        super().__setattr__(name, value)
        if name.startswith("__"):
            return
        for implementation in _IMPLEMENTATION_MODULES.get(self, ()):
            if hasattr(implementation, name):
                setattr(implementation, name, value)


def install_rebinding_compatibility(module: ModuleType, implementations: tuple[ModuleType, ...]) -> None:
    """Install the compatibility write hook on one already-imported package."""

    module.__class__ = _RebindingCompatibilityModule
    _IMPLEMENTATION_MODULES[module] = implementations
