"""Agent lifecycle management.

Manages the state transitions of trading agents through their lifecycle:
INITIALIZING -> RESEARCHING -> ACTIVE -> PAUSED -> TERMINATED
"""

from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog

from .types import AgentState

logger = structlog.get_logger()


# Type alias for lifecycle hooks
LifecycleHook = Callable[["AgentLifecycleManager", AgentState, AgentState], Coroutine[Any, Any, None]]


# Valid state transitions
VALID_TRANSITIONS: dict[AgentState, set[AgentState]] = {
    AgentState.INITIALIZING: {AgentState.RESEARCHING, AgentState.ERROR, AgentState.TERMINATED},
    AgentState.RESEARCHING: {AgentState.ACTIVE, AgentState.ERROR, AgentState.TERMINATED},
    AgentState.ACTIVE: {AgentState.PAUSED, AgentState.ERROR, AgentState.TERMINATED},
    AgentState.PAUSED: {AgentState.ACTIVE, AgentState.ERROR, AgentState.TERMINATED},
    AgentState.TERMINATED: set(),  # Terminal state
    AgentState.ERROR: {AgentState.INITIALIZING, AgentState.TERMINATED},  # Can retry or terminate
}


@dataclass
class StateTransition:
    """Record of a state transition."""

    from_state: AgentState
    to_state: AgentState
    timestamp: datetime
    reason: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class InvalidStateTransitionError(Exception):
    """Raised when an invalid state transition is attempted."""

    def __init__(self, from_state: AgentState, to_state: AgentState) -> None:
        self.from_state = from_state
        self.to_state = to_state
        super().__init__(
            f"Invalid state transition from {from_state.value} to {to_state.value}"
        )


class AgentLifecycleManager:
    """Manages the lifecycle of a trading agent.

    The lifecycle states are:
    - INITIALIZING: Agent is being set up, loading config, connecting to services
    - RESEARCHING: Agent is researching markets, strategies, gathering data
    - ACTIVE: Agent is actively trading
    - PAUSED: Agent is paused, not making new trades but monitoring positions
    - TERMINATED: Agent has been shut down
    - ERROR: Agent encountered an error
    """

    def __init__(
        self,
        agent_id: UUID,
        initial_state: AgentState = AgentState.INITIALIZING,
    ) -> None:
        """Initialize the lifecycle manager.

        Args:
            agent_id: The ID of the agent being managed
            initial_state: The initial state of the agent
        """
        self._agent_id = agent_id
        self._state = initial_state
        self._history: list[StateTransition] = []
        self._hooks: dict[str, list[LifecycleHook]] = {
            "pre_transition": [],
            "post_transition": [],
            "on_enter": {},
            "on_exit": {},
        }
        self._state_hooks: dict[AgentState, dict[str, list[LifecycleHook]]] = {
            state: {"on_enter": [], "on_exit": []} for state in AgentState
        }
        self._started_at: datetime | None = None
        self._terminated_at: datetime | None = None

        # Record initial state
        self._history.append(
            StateTransition(
                from_state=initial_state,
                to_state=initial_state,
                timestamp=datetime.utcnow(),
                reason="Initial state",
            )
        )

        logger.info(
            "Lifecycle manager initialized",
            agent_id=str(agent_id),
            state=initial_state.value,
        )

    @property
    def agent_id(self) -> UUID:
        """Get the agent ID."""
        return self._agent_id

    @property
    def state(self) -> AgentState:
        """Get the current state."""
        return self._state

    @property
    def history(self) -> list[StateTransition]:
        """Get the state transition history."""
        return self._history.copy()

    @property
    def started_at(self) -> datetime | None:
        """Get when the agent started (entered ACTIVE state)."""
        return self._started_at

    @property
    def terminated_at(self) -> datetime | None:
        """Get when the agent was terminated."""
        return self._terminated_at

    @property
    def is_active(self) -> bool:
        """Check if the agent is in an active trading state."""
        return self._state == AgentState.ACTIVE

    @property
    def is_running(self) -> bool:
        """Check if the agent is running (not terminated or errored)."""
        return self._state not in {AgentState.TERMINATED, AgentState.ERROR}

    @property
    def can_trade(self) -> bool:
        """Check if the agent can make trades."""
        return self._state == AgentState.ACTIVE

    def can_transition_to(self, to_state: AgentState) -> bool:
        """Check if a transition to the given state is valid.

        Args:
            to_state: The target state

        Returns:
            True if the transition is valid
        """
        return to_state in VALID_TRANSITIONS.get(self._state, set())

    def register_hook(
        self,
        event: str,
        hook: LifecycleHook,
        state: AgentState | None = None,
    ) -> None:
        """Register a lifecycle hook.

        Args:
            event: The event type ("pre_transition", "post_transition", "on_enter", "on_exit")
            hook: The async callback function
            state: Optional specific state for on_enter/on_exit hooks
        """
        if event in ("on_enter", "on_exit") and state:
            self._state_hooks[state][event].append(hook)
        elif event in ("pre_transition", "post_transition"):
            self._hooks[event].append(hook)
        else:
            raise ValueError(f"Invalid event type: {event}")

        logger.debug(
            "Lifecycle hook registered",
            hook_event=event,
            hook_state=state.value if state else "global",
        )

    async def transition_to(
        self,
        to_state: AgentState,
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        """Transition to a new state.

        Args:
            to_state: The target state
            reason: Optional reason for the transition
            metadata: Optional metadata to attach to the transition

        Returns:
            True if the transition was successful

        Raises:
            InvalidStateTransitionError: If the transition is not valid
        """
        if not self.can_transition_to(to_state):
            raise InvalidStateTransitionError(self._state, to_state)

        from_state = self._state
        now = datetime.utcnow()

        logger.info(
            "State transition starting",
            agent_id=str(self._agent_id),
            from_state=from_state.value,
            to_state=to_state.value,
            reason=reason,
        )

        # Run pre-transition hooks
        for hook in self._hooks["pre_transition"]:
            await hook(self, from_state, to_state)

        # Run on_exit hooks for current state
        for hook in self._state_hooks[from_state]["on_exit"]:
            await hook(self, from_state, to_state)

        # Update state
        self._state = to_state

        # Track special timestamps
        if to_state == AgentState.ACTIVE and self._started_at is None:
            self._started_at = now
        elif to_state == AgentState.TERMINATED:
            self._terminated_at = now

        # Record transition
        transition = StateTransition(
            from_state=from_state,
            to_state=to_state,
            timestamp=now,
            reason=reason,
            metadata=metadata or {},
        )
        self._history.append(transition)

        # Run on_enter hooks for new state
        for hook in self._state_hooks[to_state]["on_enter"]:
            await hook(self, from_state, to_state)

        # Run post-transition hooks
        for hook in self._hooks["post_transition"]:
            await hook(self, from_state, to_state)

        logger.info(
            "State transition completed",
            agent_id=str(self._agent_id),
            from_state=from_state.value,
            to_state=to_state.value,
        )

        return True

    async def start_research(self, reason: str = "Starting research phase") -> bool:
        """Transition to RESEARCHING state.

        Args:
            reason: Reason for starting research

        Returns:
            True if successful
        """
        return await self.transition_to(AgentState.RESEARCHING, reason=reason)

    async def activate(self, reason: str = "Activating for trading") -> bool:
        """Transition to ACTIVE state.

        Args:
            reason: Reason for activation

        Returns:
            True if successful
        """
        return await self.transition_to(AgentState.ACTIVE, reason=reason)

    async def pause(self, reason: str = "Pausing trading") -> bool:
        """Transition to PAUSED state.

        Args:
            reason: Reason for pausing

        Returns:
            True if successful
        """
        return await self.transition_to(AgentState.PAUSED, reason=reason)

    async def resume(self, reason: str = "Resuming trading") -> bool:
        """Transition from PAUSED to ACTIVE state.

        Args:
            reason: Reason for resuming

        Returns:
            True if successful
        """
        return await self.transition_to(AgentState.ACTIVE, reason=reason)

    async def terminate(
        self,
        reason: str = "Agent terminated",
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        """Transition to TERMINATED state.

        Args:
            reason: Reason for termination
            metadata: Optional metadata (e.g., final metrics)

        Returns:
            True if successful
        """
        return await self.transition_to(
            AgentState.TERMINATED, reason=reason, metadata=metadata
        )

    async def error(
        self,
        reason: str,
        error_details: dict[str, Any] | None = None,
    ) -> bool:
        """Transition to ERROR state.

        Args:
            reason: Error description
            error_details: Optional error details

        Returns:
            True if successful
        """
        metadata = {"error_details": error_details} if error_details else {}
        return await self.transition_to(AgentState.ERROR, reason=reason, metadata=metadata)

    async def recover(self, reason: str = "Recovering from error") -> bool:
        """Attempt to recover from ERROR state.

        Args:
            reason: Reason for recovery

        Returns:
            True if successful
        """
        return await self.transition_to(AgentState.INITIALIZING, reason=reason)

    def get_duration(self) -> float | None:
        """Get the duration the agent has been running in seconds.

        Returns:
            Duration in seconds, or None if not started
        """
        if self._started_at is None:
            return None

        end_time = self._terminated_at or datetime.utcnow()
        return (end_time - self._started_at).total_seconds()

    def get_state_duration(self, state: AgentState) -> float:
        """Get the total time spent in a specific state.

        Args:
            state: The state to measure

        Returns:
            Total seconds spent in the state
        """
        total = 0.0
        entered_at: datetime | None = None

        for transition in self._history:
            if transition.to_state == state:
                entered_at = transition.timestamp
            elif entered_at is not None and transition.from_state == state:
                total += (transition.timestamp - entered_at).total_seconds()
                entered_at = None

        # If still in the state
        if entered_at is not None and self._state == state:
            total += (datetime.utcnow() - entered_at).total_seconds()

        return total

    def to_dict(self) -> dict[str, Any]:
        """Serialize the lifecycle state to a dictionary.

        Returns:
            Dictionary representation
        """
        return {
            "agent_id": str(self._agent_id),
            "state": self._state.value,
            "started_at": self._started_at.isoformat() if self._started_at else None,
            "terminated_at": self._terminated_at.isoformat() if self._terminated_at else None,
            "duration_seconds": self.get_duration(),
            "history": [
                {
                    "from_state": t.from_state.value,
                    "to_state": t.to_state.value,
                    "timestamp": t.timestamp.isoformat(),
                    "reason": t.reason,
                    "metadata": t.metadata,
                }
                for t in self._history
            ],
        }
