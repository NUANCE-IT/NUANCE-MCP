# Copyright © 2026 by Northwestern University. All Rights Reserved.
# SPDX-License-Identifier: MIT
# Terms of use: See LICENSE and TERMS_OF_USE.md for permitted use, disclaimers, and limitations.

"""Vendor-neutral core for nuance-mcp.

Public API:
    MicroscopeAdapter, MicroscopeState, ImageReturn, SpectrumReturn,
    CapabilityUnavailable, Capability,
    JobRegistry, JobState,
    SimulatorAdapter,
    register_skills,
"""

from .adapter import (
    CapabilityUnavailable,
    ImageReturn,
    MicroscopeAdapter,
    MicroscopeState,
    SpectrumReturn,
)
from .capabilities import Capability
from .lifecycle import JobRecord, JobRegistry, JobState
from .simulator import SimulatorAdapter
from .skills import register_skills

__all__ = [
    "Capability",
    "CapabilityUnavailable",
    "ImageReturn",
    "JobRecord",
    "JobRegistry",
    "JobState",
    "MicroscopeAdapter",
    "MicroscopeState",
    "SimulatorAdapter",
    "SpectrumReturn",
    "register_skills",
]
