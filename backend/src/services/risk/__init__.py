"""Risk management module.

This module provides risk limit enforcement, monitoring,
and kill switch functionality for trading agents.
"""

from .limits import (
    AGGRESSIVE_LIMITS,
    CONSERVATIVE_LIMITS,
    MODERATE_LIMITS,
    RiskCheckResult,
    RiskLimits,
    RiskReport,
    RiskState,
)
from .manager import (
    RiskManager,
    create_risk_manager,
)

__all__ = [
    # Limits
    "RiskLimits",
    "RiskState",
    "RiskCheckResult",
    "RiskReport",
    # Presets
    "CONSERVATIVE_LIMITS",
    "MODERATE_LIMITS",
    "AGGRESSIVE_LIMITS",
    # Manager
    "RiskManager",
    "create_risk_manager",
]
