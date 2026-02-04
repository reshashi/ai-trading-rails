"""LLM integration for the agent framework.

Provides a Claude client wrapper for research, analysis, and reflection.
"""

import json
from dataclasses import dataclass, field
from typing import Any

import structlog

from src.config import get_settings

from .types import (
    Improvement,
    Learning,
    MarketContext,
    PerformanceSummary,
    Position,
    ReflectionReport,
    TradeDecision,
)

logger = structlog.get_logger()


@dataclass
class TokenUsage:
    """Track token usage for cost monitoring."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0

    def add(self, input_tokens: int, output_tokens: int) -> None:
        """Add token usage from a request."""
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.total_tokens = self.input_tokens + self.output_tokens
        # Claude 3.5 Haiku pricing (approximate)
        self.estimated_cost_usd += (input_tokens * 0.001 + output_tokens * 0.005) / 1000


@dataclass
class LLMResponse:
    """Response from an LLM call."""

    content: str
    model: str
    input_tokens: int
    output_tokens: int
    finish_reason: str
    raw_response: dict = field(default_factory=dict)


# Prompt templates
RESEARCH_PROMPT = """You are a trading research assistant. Your task is to research the following topic and provide actionable insights.

Topic: {topic}

Context: {context}

Please provide:
1. Key findings from your research
2. Relevant data points and statistics
3. Potential trading implications
4. Risk factors to consider
5. Recommended next steps

Be specific and actionable. Focus on information that could inform trading decisions."""

TRADE_ANALYSIS_PROMPT = """You are a trading analyst. Analyze the following position and market context to recommend an action.

Current Position:
- Symbol: {symbol}
- Quantity: {quantity}
- Average Cost: {avg_cost}
- Current P&L: {pnl}
- Is Option: {is_option}

Market Context:
- Current Price: {current_price}
- Bid: {bid}
- Ask: {ask}
- Daily Range: {daily_low} - {daily_high}
- Volume: {volume}

Additional Context:
{additional_context}

Provide your analysis in the following JSON format:
{{
    "action": "hold" | "buy" | "sell" | "close",
    "rationale": "Detailed explanation of your reasoning",
    "confidence": 0.0 to 1.0,
    "risk_assessment": "Assessment of risks"
}}"""

REFLECTION_PROMPT = """You are a trading performance analyst. Review the following performance data and provide reflections.

Performance Summary:
- Period: {period_start} to {period_end}
- Starting Capital: ${starting_capital}
- Ending Capital: ${ending_capital}
- Total Return: {total_return_pct}%
- Trades: {trades_count}
- Win Rate: {win_rate}%
- Max Drawdown: {max_drawdown_pct}%

Recent Trades:
{trades_summary}

Strategy Context:
{strategy_context}

Please provide your analysis in the following JSON format:
{{
    "analysis": "Comprehensive analysis of the trading period",
    "learnings": [
        {{
            "category": "entry_timing" | "risk_management" | "exit_strategy" | "market_reading" | "position_sizing",
            "insight": "What was learned",
            "evidence": "Specific evidence from the trades",
            "confidence": 0.0 to 1.0,
            "actionable": true | false
        }}
    ],
    "improvements": [
        {{
            "target": "entry_criteria" | "exit_criteria" | "risk_parameters",
            "current_value": "Current approach",
            "suggested_value": "Suggested improvement",
            "rationale": "Why this change",
            "expected_impact": "Expected improvement",
            "priority": "low" | "medium" | "high"
        }}
    ]
}}"""


class ClaudeClient:
    """Claude API client wrapper for trading agent operations."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "claude-3-5-haiku-20241022",
    ) -> None:
        """Initialize the Claude client.

        Args:
            api_key: Anthropic API key. If not provided, uses ANTHROPIC_API_KEY env var.
            model: Model to use. Defaults to Claude 3.5 Haiku.
        """
        settings = get_settings()
        self._api_key = api_key or settings.anthropic_api_key
        self._model = model
        self._client: Any = None
        self._token_usage = TokenUsage()

        if not self._api_key:
            logger.warning("No Anthropic API key provided")

    async def _ensure_client(self) -> None:
        """Ensure the Anthropic client is initialized."""
        if self._client is None:
            try:
                import anthropic

                self._client = anthropic.AsyncAnthropic(api_key=self._api_key)
            except ImportError as err:
                raise ImportError("anthropic package not installed") from err

    async def _call_api(
        self,
        prompt: str,
        system: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
    ) -> LLMResponse:
        """Make an API call to Claude.

        Args:
            prompt: The user prompt
            system: Optional system prompt
            max_tokens: Maximum tokens in response
            temperature: Sampling temperature

        Returns:
            LLMResponse with the response content and metadata
        """
        await self._ensure_client()

        messages = [{"role": "user", "content": prompt}]

        kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": max_tokens,
            "messages": messages,
            "temperature": temperature,
        }

        if system:
            kwargs["system"] = system

        try:
            response = await self._client.messages.create(**kwargs)

            input_tokens = response.usage.input_tokens
            output_tokens = response.usage.output_tokens
            self._token_usage.add(input_tokens, output_tokens)

            logger.info(
                "Claude API call completed",
                model=self._model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

            return LLMResponse(
                content=response.content[0].text,
                model=response.model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                finish_reason=response.stop_reason or "unknown",
                raw_response=response.model_dump(),
            )
        except Exception as e:
            logger.error("Claude API call failed", error=str(e))
            raise

    async def research(self, topic: str, context: str = "") -> str:
        """Research a trading topic.

        Args:
            topic: The topic to research
            context: Additional context for the research

        Returns:
            Research findings as a string
        """
        prompt = RESEARCH_PROMPT.format(topic=topic, context=context)

        system = (
            "You are an expert trading researcher with deep knowledge of "
            "financial markets, technical analysis, options trading, and "
            "quantitative strategies."
        )

        response = await self._call_api(prompt, system=system)
        return response.content

    async def analyze_trade(
        self,
        position: Position,
        market: MarketContext,
        additional_context: str = "",
    ) -> TradeDecision:
        """Analyze a position and market context to recommend an action.

        Args:
            position: Current position
            market: Market context
            additional_context: Additional context for analysis

        Returns:
            TradeDecision with recommended action
        """
        prompt = TRADE_ANALYSIS_PROMPT.format(
            symbol=position.symbol,
            quantity=position.quantity,
            avg_cost=position.average_cost,
            pnl=position.unrealized_pnl,
            is_option=position.is_option,
            current_price=market.current_price,
            bid=market.bid,
            ask=market.ask,
            daily_low=market.daily_low,
            daily_high=market.daily_high,
            volume=market.volume,
            additional_context=additional_context,
        )

        system = (
            "You are an expert trading analyst. Provide clear, actionable "
            "recommendations based on technical analysis and risk management "
            "principles. Always respond with valid JSON."
        )

        response = await self._call_api(prompt, system=system, temperature=0.5)

        try:
            # Parse JSON response
            data = json.loads(response.content)
            return TradeDecision(
                action=data.get("action", "hold"),
                rationale=data.get("rationale", ""),
                confidence=float(data.get("confidence", 0.5)),
                risk_assessment=data.get("risk_assessment", ""),
            )
        except json.JSONDecodeError:
            logger.warning("Failed to parse trade analysis response as JSON")
            return TradeDecision(
                action="hold",
                rationale="Failed to parse LLM response",
                confidence=0.0,
                risk_assessment="Unable to assess",
            )

    async def reflect(
        self,
        performance: PerformanceSummary,
        trades_summary: str = "",
        strategy_context: str = "",
    ) -> ReflectionReport:
        """Generate a reflection on trading performance.

        Args:
            performance: Performance summary for the period
            trades_summary: Summary of recent trades
            strategy_context: Context about the trading strategy

        Returns:
            ReflectionReport with analysis, learnings, and improvements
        """
        prompt = REFLECTION_PROMPT.format(
            period_start=performance.period_start.strftime("%Y-%m-%d"),
            period_end=performance.period_end.strftime("%Y-%m-%d"),
            starting_capital=performance.starting_capital,
            ending_capital=performance.ending_capital,
            total_return_pct=performance.total_return_pct,
            trades_count=performance.trades_count,
            win_rate=performance.win_rate,
            max_drawdown_pct=performance.max_drawdown_pct,
            trades_summary=trades_summary or "No trades in this period",
            strategy_context=strategy_context or "No strategy context provided",
        )

        system = (
            "You are an expert trading coach and performance analyst. "
            "Provide insightful, actionable feedback to improve trading "
            "performance. Always respond with valid JSON."
        )

        response = await self._call_api(prompt, system=system, temperature=0.7)

        try:
            data = json.loads(response.content)

            learnings = [
                Learning(
                    category=item.get("category", "general"),
                    insight=item.get("insight", ""),
                    evidence=item.get("evidence", ""),
                    confidence=float(item.get("confidence", 0.5)),
                    actionable=item.get("actionable", True),
                )
                for item in data.get("learnings", [])
            ]

            improvements = [
                Improvement(
                    target=item.get("target", "general"),
                    current_value=item.get("current_value", ""),
                    suggested_value=item.get("suggested_value", ""),
                    rationale=item.get("rationale", ""),
                    expected_impact=item.get("expected_impact", ""),
                    priority=item.get("priority", "medium"),
                )
                for item in data.get("improvements", [])
            ]

            return ReflectionReport(
                period_start=performance.period_start,
                period_end=performance.period_end,
                performance=performance,
                analysis=data.get("analysis", ""),
                learnings=learnings,
                improvements=improvements,
            )
        except json.JSONDecodeError:
            logger.warning("Failed to parse reflection response as JSON")
            return ReflectionReport(
                period_start=performance.period_start,
                period_end=performance.period_end,
                performance=performance,
                analysis="Failed to parse LLM response",
                learnings=[],
                improvements=[],
            )

    async def custom_prompt(
        self,
        prompt: str,
        system: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
    ) -> str:
        """Execute a custom prompt.

        Args:
            prompt: The prompt to execute
            system: Optional system prompt
            max_tokens: Maximum tokens in response
            temperature: Sampling temperature

        Returns:
            Response content as a string
        """
        response = await self._call_api(
            prompt, system=system, max_tokens=max_tokens, temperature=temperature
        )
        return response.content

    def get_token_usage(self) -> TokenUsage:
        """Get cumulative token usage.

        Returns:
            TokenUsage with total tokens used and estimated cost
        """
        return self._token_usage

    def reset_token_usage(self) -> None:
        """Reset token usage counters."""
        self._token_usage = TokenUsage()


class MockClaudeClient:
    """Mock Claude client for testing."""

    def __init__(self) -> None:
        self._token_usage = TokenUsage()

    async def research(self, topic: str, context: str = "") -> str:
        return f"Mock research on: {topic}"

    async def analyze_trade(
        self,
        position: Position,
        market: MarketContext,
        additional_context: str = "",
    ) -> TradeDecision:
        return TradeDecision(
            action="hold",
            rationale="Mock analysis - holding position",
            confidence=0.7,
            risk_assessment="Low risk",
        )

    async def reflect(
        self,
        performance: PerformanceSummary,
        trades_summary: str = "",
        strategy_context: str = "",
    ) -> ReflectionReport:
        return ReflectionReport(
            period_start=performance.period_start,
            period_end=performance.period_end,
            performance=performance,
            analysis="Mock reflection analysis",
            learnings=[
                Learning(
                    category="general",
                    insight="Mock learning",
                    evidence="Mock evidence",
                    confidence=0.8,
                    actionable=True,
                )
            ],
            improvements=[
                Improvement(
                    target="entry_criteria",
                    current_value="current",
                    suggested_value="suggested",
                    rationale="Mock rationale",
                    expected_impact="Improved performance",
                    priority="medium",
                )
            ],
        )

    async def custom_prompt(
        self,
        prompt: str,
        system: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
    ) -> str:
        return f"Mock response to: {prompt[:50]}..."

    def get_token_usage(self) -> TokenUsage:
        return self._token_usage

    def reset_token_usage(self) -> None:
        self._token_usage = TokenUsage()
