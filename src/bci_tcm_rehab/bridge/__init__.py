"""Local, simulation-only clinical workstation bridge."""

from .patient_store import PatientStore
from .service import BridgeService

__all__ = ["BridgeService", "PatientStore"]
