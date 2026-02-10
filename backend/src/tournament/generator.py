"""Strategy diversity generator for evolutionary tournaments.

Takes a user's trading thesis and creates diverse agent configurations
with deliberately varied strategies across multiple dimensions:
time horizon, entry/exit signals, risk profiles, position sizing,
and contrarian approaches.
"""

import hashlib
import random
from copy import deepcopy
from decimal import Decimal
from typing import Any

import structlog

from ..agents.types import AgentConfig, PerformanceSummary
from .models import KnowledgeEntry, TournamentConfig

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Strategy building blocks
# ---------------------------------------------------------------------------

STRATEGY_TYPES = [
    "momentum",
    "mean_reversion",
    "spread",
    "fibonacci",
    "contrarian",
    "breakout",
    "trend_following",
]

TIME_HORIZONS = ["scalp", "intraday", "swing", "position"]

ENTRY_SIGNAL_TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "momentum": [
        {"type": "ma_crossover", "fast_period": 10, "slow_period": 30, "direction": "bullish"},
        {"type": "macd_crossover", "fast": 12, "slow": 26, "signal": 9, "direction": "bullish"},
        {"type": "adx_strength", "period": 14, "threshold": 25},
    ],
    "mean_reversion": [
        {"type": "rsi_oversold", "period": 14, "threshold": 30},
        {"type": "bollinger_touch", "period": 20, "std_dev": 2.0, "band": "lower"},
        {"type": "stochastic_oversold", "k_period": 14, "d_period": 3, "threshold": 20},
    ],
    "breakout": [
        {"type": "price_breakout", "lookback": 20, "direction": "above"},
        {"type": "volume_breakout", "lookback": 20, "multiplier": 2.0},
        {"type": "atr_breakout", "period": 14, "multiplier": 1.5},
    ],
    "fibonacci": [
        {"type": "fib_retracement", "level": 0.618, "tolerance": 0.02},
        {"type": "fib_retracement", "level": 0.382, "tolerance": 0.02},
        {"type": "fib_extension", "level": 1.618, "tolerance": 0.02},
    ],
    "contrarian": [
        {"type": "rsi_overbought", "period": 14, "threshold": 70},
        {"type": "bollinger_touch", "period": 20, "std_dev": 2.0, "band": "upper"},
        {"type": "ma_crossover", "fast_period": 10, "slow_period": 30, "direction": "bearish"},
    ],
    "spread": [
        {"type": "spread_divergence", "z_score_threshold": 2.0, "lookback": 50},
        {"type": "correlation_breakdown", "threshold": 0.5, "lookback": 30},
    ],
    "trend_following": [
        {"type": "ma_crossover", "fast_period": 20, "slow_period": 50, "direction": "bullish"},
        {"type": "ichimoku_cloud", "above_cloud": True},
        {"type": "adx_strength", "period": 14, "threshold": 20},
    ],
}

EXIT_SIGNAL_TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "momentum": [
        {"type": "ma_crossover", "fast_period": 10, "slow_period": 30, "direction": "bearish"},
        {"type": "macd_crossover", "fast": 12, "slow": 26, "signal": 9, "direction": "bearish"},
    ],
    "mean_reversion": [
        {"type": "rsi_overbought", "period": 14, "threshold": 70},
        {"type": "bollinger_touch", "period": 20, "std_dev": 2.0, "band": "upper"},
        {"type": "mean_reached", "period": 20},
    ],
    "breakout": [
        {"type": "trailing_stop", "atr_multiplier": 2.0, "atr_period": 14},
        {"type": "price_breakdown", "lookback": 10, "direction": "below"},
    ],
    "fibonacci": [
        {"type": "fib_extension", "level": 1.618, "tolerance": 0.02},
        {"type": "fib_retracement", "level": 0.236, "tolerance": 0.02},
    ],
    "contrarian": [
        {"type": "rsi_oversold", "period": 14, "threshold": 30},
        {"type": "bollinger_touch", "period": 20, "std_dev": 2.0, "band": "lower"},
    ],
    "spread": [
        {"type": "spread_convergence", "z_score_threshold": 0.5, "lookback": 50},
        {"type": "time_stop", "bars": 20},
    ],
    "trend_following": [
        {"type": "ma_crossover", "fast_period": 20, "slow_period": 50, "direction": "bearish"},
        {"type": "trailing_stop", "atr_multiplier": 3.0, "atr_period": 14},
    ],
}

# ---------------------------------------------------------------------------
# Options strategy building blocks
# ---------------------------------------------------------------------------

OPTIONS_STRATEGY_TYPES = [
    "covered_call",
    "cash_secured_put",
    "long_call",
    "long_put",
    "bull_call_spread",
    "bear_put_spread",
    "iron_condor",
    "straddle",
    "strangle",
]

OPTIONS_PARAMS: dict[str, dict[str, Any]] = {
    "covered_call": {
        "legs": 1, "delta_target": 0.30, "dte_range": (14, 45),
    },
    "cash_secured_put": {
        "legs": 1, "delta_target": -0.25, "dte_range": (14, 45),
    },
    "long_call": {
        "legs": 1, "delta_target": 0.50, "dte_range": (21, 60),
    },
    "long_put": {
        "legs": 1, "delta_target": -0.50, "dte_range": (21, 60),
    },
    "bull_call_spread": {
        "legs": 2, "long_delta": 0.50, "short_delta": 0.30, "dte_range": (21, 45),
    },
    "bear_put_spread": {
        "legs": 2, "long_delta": -0.50, "short_delta": -0.30, "dte_range": (21, 45),
    },
    "iron_condor": {
        "legs": 4,
        "put_short_delta": -0.20, "call_short_delta": 0.20,
        "wing_width": 0.05,
        "dte_range": (21, 45),
    },
    "straddle": {
        "legs": 2, "delta_target": 0.50, "dte_range": (14, 30),
    },
    "strangle": {
        "legs": 2, "call_delta": 0.25, "put_delta": -0.25, "dte_range": (21, 45),
    },
}

# Entry signals for options strategies use the same underlying signal types
OPTIONS_ENTRY_SIGNAL_TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "covered_call": [
        {"type": "rsi_overbought", "period": 14, "threshold": 60},
        {"type": "bollinger_touch", "period": 20, "std_dev": 1.5, "band": "upper"},
    ],
    "cash_secured_put": [
        {"type": "rsi_oversold", "period": 14, "threshold": 35},
        {"type": "bollinger_touch", "period": 20, "std_dev": 1.5, "band": "lower"},
    ],
    "long_call": [
        {"type": "ma_crossover", "fast_period": 10, "slow_period": 30, "direction": "bullish"},
        {"type": "macd_crossover", "fast": 12, "slow": 26, "signal": 9, "direction": "bullish"},
    ],
    "long_put": [
        {"type": "ma_crossover", "fast_period": 10, "slow_period": 30, "direction": "bearish"},
        {"type": "macd_crossover", "fast": 12, "slow": 26, "signal": 9, "direction": "bearish"},
    ],
    "bull_call_spread": [
        {"type": "rsi_oversold", "period": 14, "threshold": 40},
        {"type": "adx_strength", "period": 14, "threshold": 20},
    ],
    "bear_put_spread": [
        {"type": "rsi_overbought", "period": 14, "threshold": 60},
        {"type": "adx_strength", "period": 14, "threshold": 20},
    ],
    "iron_condor": [
        {"type": "bollinger_touch", "period": 20, "std_dev": 1.0, "band": "lower"},
        {"type": "stochastic_oversold", "k_period": 14, "d_period": 3, "threshold": 40},
    ],
    "straddle": [
        {"type": "atr_breakout", "period": 14, "multiplier": 1.0},
        {"type": "volume_breakout", "lookback": 20, "multiplier": 1.5},
    ],
    "strangle": [
        {"type": "bollinger_touch", "period": 20, "std_dev": 2.0, "band": "lower"},
        {"type": "rsi_oversold", "period": 14, "threshold": 30},
    ],
}

POSITION_SIZING_METHODS = [
    {"method": "fixed_fraction", "fraction": 0.02},
    {"method": "fixed_fraction", "fraction": 0.05},
    {"method": "fixed_fraction", "fraction": 0.10},
    {"method": "kelly_criterion", "kelly_fraction": 0.25, "max_bet": 0.10},
    {"method": "kelly_criterion", "kelly_fraction": 0.50, "max_bet": 0.15},
    {"method": "volatility_scaled", "target_volatility": 0.01, "atr_period": 14},
    {"method": "volatility_scaled", "target_volatility": 0.02, "atr_period": 14},
    {"method": "equal_weight", "max_positions": 5},
    {"method": "equal_weight", "max_positions": 3},
]

RISK_RULE_PROFILES = {
    "conservative": {
        "stop_loss_pct": 0.02,
        "take_profit_pct": 0.04,
        "max_position_pct": 0.10,
        "max_daily_loss_pct": 0.02,
        "max_correlated_positions": 2,
        "use_trailing_stop": True,
        "trailing_stop_pct": 0.015,
    },
    "moderate": {
        "stop_loss_pct": 0.03,
        "take_profit_pct": 0.06,
        "max_position_pct": 0.15,
        "max_daily_loss_pct": 0.03,
        "max_correlated_positions": 3,
        "use_trailing_stop": True,
        "trailing_stop_pct": 0.025,
    },
    "aggressive": {
        "stop_loss_pct": 0.05,
        "take_profit_pct": 0.10,
        "max_position_pct": 0.25,
        "max_daily_loss_pct": 0.05,
        "max_correlated_positions": 4,
        "use_trailing_stop": False,
        "trailing_stop_pct": 0.0,
    },
    "ultra_aggressive": {
        "stop_loss_pct": 0.08,
        "take_profit_pct": 0.20,
        "max_position_pct": 0.25,
        "max_daily_loss_pct": 0.05,
        "max_correlated_positions": 5,
        "use_trailing_stop": False,
        "trailing_stop_pct": 0.0,
    },
}


def _deterministic_seed(hypothesis: str, index: int, extra: str = "") -> int:
    """Create a deterministic seed from hypothesis text, agent index, and optional extra salt."""
    raw = f"{hypothesis}|{index}|{extra}"
    return int(hashlib.sha256(raw.encode()).hexdigest()[:8], 16)


class StrategyGenerator:
    """Generates diverse trading agent configurations from a hypothesis.

    For generation 1, strategies are created deterministically from
    structured combinations of parameters. For subsequent generations,
    strategies are evolved from survivors using genetic-algorithm-style
    crossover, mutation, and knowledge-base injection.
    """

    def __init__(self, base_seed: int | None = None):
        self._base_seed = base_seed

    async def generate_initial_strategies(
        self,
        config: TournamentConfig,
        count: int,
    ) -> list[AgentConfig]:
        """Generate diverse initial strategies for generation 1.

        For equity:
        - 30% direct hypothesis followers (varied tactics)
        - 20% contrarian bets (against hypothesis)
        - 20% hedged / spread strategies
        - 15% fibonacci / technical analysis
        - 15% momentum / trend following

        For options/mixed: ~50% options strategies are added.
        """
        agents: list[AgentConfig] = []

        # Determine how many options vs equity agents
        use_options = config.asset_type in ("options", "mixed")
        if config.asset_type == "options":
            n_options = count
            n_equity = 0
        elif config.asset_type == "mixed":
            n_options = max(1, round(count * 0.50))
            n_equity = count - n_options
        else:
            n_options = 0
            n_equity = count

        agent_index = 0

        # Generate options agents
        if n_options > 0:
            agents.extend(
                self._generate_options_agents(config, n_options, agent_index)
            )
            agent_index += n_options

        # Generate equity agents
        if n_equity > 0:
            agents.extend(
                self._generate_equity_agents(config, n_equity, agent_index)
            )

        logger.info(
            "generated_initial_strategies",
            count=len(agents),
            types=[a.config.get("strategy_type") for a in agents],
            asset_type=config.asset_type,
        )
        return agents[:count]

    def _generate_equity_agents(
        self,
        config: TournamentConfig,
        count: int,
        start_index: int = 0,
    ) -> list[AgentConfig]:
        """Generate equity-only agents."""
        agents: list[AgentConfig] = []

        n_hypothesis = max(1, round(count * 0.30))
        n_contrarian = max(1, round(count * 0.20))
        n_spread = max(1, round(count * 0.20))
        n_fibonacci = max(1, round(count * 0.15))
        n_trend = count - n_hypothesis - n_contrarian - n_spread - n_fibonacci
        if n_trend < 1:
            n_trend = 1
            n_hypothesis = count - n_contrarian - n_spread - n_fibonacci - n_trend

        allocations = [
            ("momentum", n_hypothesis),
            ("contrarian", n_contrarian),
            ("spread", n_spread),
            ("fibonacci", n_fibonacci),
            ("trend_following", n_trend),
        ]

        agent_index = start_index
        for strategy_type, n in allocations:
            for _j in range(n):
                if agent_index >= start_index + count:
                    break
                local_rng = random.Random(
                    _deterministic_seed(config.hypothesis, agent_index, strategy_type)
                )
                time_horizon = self._pick_time_horizon(local_rng, strategy_type)
                risk_profile = self._pick_risk_profile(local_rng)
                position_sizing = local_rng.choice(POSITION_SIZING_METHODS)
                risk_rules = dict(RISK_RULE_PROFILES[risk_profile])
                risk_rules["max_position_pct"] = min(
                    risk_rules["max_position_pct"], config.max_position_pct
                )
                risk_rules["max_daily_loss_pct"] = min(
                    risk_rules["max_daily_loss_pct"], config.max_daily_loss_pct
                )

                entry_signals = self._pick_entry_signals(local_rng, strategy_type)
                exit_signals = self._pick_exit_signals(local_rng, strategy_type)

                strategy_config: dict[str, Any] = {
                    "strategy_type": strategy_type,
                    "time_horizon": time_horizon,
                    "entry_signals": entry_signals,
                    "exit_signals": exit_signals,
                    "position_sizing": deepcopy(position_sizing),
                    "risk_rules": risk_rules,
                    "symbols": config.symbols,
                    "generation": 1,
                    "is_options": False,
                }

                agent = AgentConfig(
                    name=f"gen1_{strategy_type}_{agent_index:03d}",
                    strategy_name=f"{strategy_type}_{time_horizon}",
                    initial_capital=config.initial_capital_per_agent,
                    paper_trading=True,
                    max_position_size=config.initial_capital_per_agent * Decimal(
                        str(risk_rules["max_position_pct"])
                    ),
                    daily_loss_limit=config.initial_capital_per_agent * Decimal(
                        str(risk_rules["max_daily_loss_pct"])
                    ),
                    max_drawdown_pct=Decimal(str(config.max_drawdown_pct * 100)),
                    description=(
                        f"Gen-1 {strategy_type} agent ({time_horizon}, {risk_profile} risk) "
                        f"for hypothesis: {config.hypothesis[:80]}"
                    ),
                    config=strategy_config,
                )
                agents.append(agent)
                agent_index += 1

        return agents

    def _generate_options_agents(
        self,
        config: TournamentConfig,
        count: int,
        start_index: int = 0,
    ) -> list[AgentConfig]:
        """Generate options strategy agents."""
        agents: list[AgentConfig] = []
        agent_index = start_index

        for i in range(count):
            if agent_index >= start_index + count:
                break
            local_rng = random.Random(
                _deterministic_seed(config.hypothesis, agent_index, "options")
            )

            strategy_type = local_rng.choice(OPTIONS_STRATEGY_TYPES)
            params = deepcopy(OPTIONS_PARAMS[strategy_type])
            risk_profile = self._pick_risk_profile(local_rng)
            risk_rules = dict(RISK_RULE_PROFILES[risk_profile])
            risk_rules["max_position_pct"] = min(
                risk_rules["max_position_pct"], config.max_position_pct
            )
            risk_rules["max_daily_loss_pct"] = min(
                risk_rules["max_daily_loss_pct"], config.max_daily_loss_pct
            )

            # Pick entry signals from options templates
            templates = OPTIONS_ENTRY_SIGNAL_TEMPLATES.get(
                strategy_type, OPTIONS_ENTRY_SIGNAL_TEMPLATES["long_call"]
            )
            n_signals = local_rng.randint(1, min(2, len(templates)))
            entry_signals = [
                self._vary_signal(deepcopy(s), local_rng)
                for s in local_rng.sample(templates, k=n_signals)
            ]

            # Vary the options params slightly
            dte_range = params.get("dte_range", (21, 45))
            params["dte_bars"] = local_rng.randint(dte_range[0], dte_range[1])
            for key in ["delta_target", "long_delta", "short_delta",
                        "put_short_delta", "call_short_delta", "call_delta", "put_delta"]:
                if key in params:
                    noise = local_rng.gauss(0, 0.05)
                    params[key] = round(params[key] * (1 + noise), 3)

            position_sizing = local_rng.choice(POSITION_SIZING_METHODS)

            strategy_config: dict[str, Any] = {
                "strategy_type": strategy_type,
                "time_horizon": "swing",
                "entry_signals": entry_signals,
                "exit_signals": [],  # Options exits are handled by expiry/targets
                "position_sizing": deepcopy(position_sizing),
                "risk_rules": risk_rules,
                "symbols": config.symbols,
                "generation": 1,
                "is_options": True,
                "options_params": params,
            }

            agent = AgentConfig(
                name=f"gen1_opt_{strategy_type}_{agent_index:03d}",
                strategy_name=f"opt_{strategy_type}",
                initial_capital=config.initial_capital_per_agent,
                paper_trading=True,
                max_position_size=config.initial_capital_per_agent * Decimal(
                    str(risk_rules["max_position_pct"])
                ),
                daily_loss_limit=config.initial_capital_per_agent * Decimal(
                    str(risk_rules["max_daily_loss_pct"])
                ),
                max_drawdown_pct=Decimal(str(config.max_drawdown_pct * 100)),
                description=(
                    f"Gen-1 options {strategy_type} agent ({risk_profile} risk) "
                    f"for hypothesis: {config.hypothesis[:80]}"
                ),
                config=strategy_config,
            )
            agents.append(agent)
            agent_index += 1

        return agents

    async def evolve_strategies(
        self,
        survivor_configs: list[AgentConfig],
        survivor_performance: list[PerformanceSummary],
        knowledge_base: list[KnowledgeEntry],
        config: TournamentConfig,
        target_count: int,
    ) -> list[AgentConfig]:
        """Create next generation by evolving survivor strategies.

        1. Keep survivors' core strategies (unchanged)
        2. Crossover: combine features of top 2 survivors
        3. Mutate: tweak numeric parameters with noise
        4. Wildcards: inject random fresh strategies for exploration
        5. Knowledge injection: apply insights from knowledge base
        """
        if not survivor_configs:
            logger.warning("evolve_strategies_no_survivors, falling back to fresh generation")
            return await self.generate_initial_strategies(config, target_count)

        rng = random.Random(
            config.seed + 1000 if config.seed is not None
            else _deterministic_seed(config.hypothesis, target_count, "evolve")
        )

        next_gen: list[AgentConfig] = []
        generation_num = (
            survivor_configs[0].config.get("generation", 1) + 1 if survivor_configs else 2
        )

        # 1. Keep survivors as-is (elite preservation)
        for i, survivor in enumerate(survivor_configs):
            elite = deepcopy(survivor)
            elite.name = f"gen{generation_num}_elite_{i:03d}"
            elite.config["generation"] = generation_num
            elite.config["origin"] = "elite"
            elite.initial_capital = config.initial_capital_per_agent
            next_gen.append(elite)

        remaining = target_count - len(next_gen)
        if remaining <= 0:
            return next_gen[:target_count]

        # Sort survivors by performance for crossover weighting
        perf_pairs = list(zip(survivor_configs, survivor_performance, strict=False))
        perf_pairs.sort(key=lambda x: float(x[1].total_return_pct), reverse=True)

        # 2. Crossover children (~40% of remaining)
        n_crossover = max(1, round(remaining * 0.40))
        for i in range(n_crossover):
            if len(perf_pairs) >= 2:
                parent_a = perf_pairs[i % len(perf_pairs)][0]
                parent_b = perf_pairs[(i + 1) % len(perf_pairs)][0]
            else:
                parent_a = parent_b = perf_pairs[0][0]

            child_config = self._crossover(parent_a.config, parent_b.config, rng)
            child_config["generation"] = generation_num
            child_config["origin"] = "crossover"
            child_config = self._apply_knowledge(child_config, knowledge_base, rng)

            risk_rules = child_config.get("risk_rules", {})
            child = AgentConfig(
                name=f"gen{generation_num}_cross_{i:03d}",
                strategy_name=f"{child_config.get('strategy_type', 'hybrid')}_{child_config.get('time_horizon', 'swing')}",
                initial_capital=config.initial_capital_per_agent,
                paper_trading=True,
                max_position_size=config.initial_capital_per_agent * Decimal(
                    str(risk_rules.get("max_position_pct", 0.15))
                ),
                daily_loss_limit=config.initial_capital_per_agent * Decimal(
                    str(risk_rules.get("max_daily_loss_pct", 0.03))
                ),
                max_drawdown_pct=Decimal(str(config.max_drawdown_pct * 100)),
                description=f"Gen-{generation_num} crossover child",
                config=child_config,
            )
            next_gen.append(child)

        # 3. Mutated copies (~35% of remaining)
        remaining_after_cross = target_count - len(next_gen)
        n_mutate = max(1, round(remaining * 0.35))
        n_mutate = min(n_mutate, remaining_after_cross)
        for i in range(n_mutate):
            parent = perf_pairs[i % len(perf_pairs)][0]
            mutated_config = self._mutate(deepcopy(parent.config), rng, intensity=0.2)
            mutated_config["generation"] = generation_num
            mutated_config["origin"] = "mutation"
            mutated_config = self._apply_knowledge(mutated_config, knowledge_base, rng)

            risk_rules = mutated_config.get("risk_rules", {})
            child = AgentConfig(
                name=f"gen{generation_num}_mutant_{i:03d}",
                strategy_name=f"{mutated_config.get('strategy_type', 'hybrid')}_{mutated_config.get('time_horizon', 'swing')}",
                initial_capital=config.initial_capital_per_agent,
                paper_trading=True,
                max_position_size=config.initial_capital_per_agent * Decimal(
                    str(risk_rules.get("max_position_pct", 0.15))
                ),
                daily_loss_limit=config.initial_capital_per_agent * Decimal(
                    str(risk_rules.get("max_daily_loss_pct", 0.03))
                ),
                max_drawdown_pct=Decimal(str(config.max_drawdown_pct * 100)),
                description=f"Gen-{generation_num} mutated from {parent.name}",
                config=mutated_config,
            )
            next_gen.append(child)

        # 4. Wildcards (fill the rest with fresh random strategies)
        remaining_after_mutate = target_count - len(next_gen)
        for i in range(remaining_after_mutate):
            wild_rng = random.Random(rng.randint(0, 2**31))
            strategy_type = wild_rng.choice(STRATEGY_TYPES)
            time_horizon = self._pick_time_horizon(wild_rng, strategy_type)
            risk_profile = self._pick_risk_profile(wild_rng)
            position_sizing = wild_rng.choice(POSITION_SIZING_METHODS)
            risk_rules = dict(RISK_RULE_PROFILES[risk_profile])
            risk_rules["max_position_pct"] = min(
                risk_rules["max_position_pct"], config.max_position_pct
            )
            risk_rules["max_daily_loss_pct"] = min(
                risk_rules["max_daily_loss_pct"], config.max_daily_loss_pct
            )
            entry_signals = self._pick_entry_signals(wild_rng, strategy_type)
            exit_signals = self._pick_exit_signals(wild_rng, strategy_type)

            wild_config: dict[str, Any] = {
                "strategy_type": strategy_type,
                "time_horizon": time_horizon,
                "entry_signals": entry_signals,
                "exit_signals": exit_signals,
                "position_sizing": deepcopy(position_sizing),
                "risk_rules": risk_rules,
                "symbols": config.symbols,
                "generation": generation_num,
                "origin": "wildcard",
            }
            wild_config = self._apply_knowledge(wild_config, knowledge_base, rng)

            child = AgentConfig(
                name=f"gen{generation_num}_wild_{i:03d}",
                strategy_name=f"{strategy_type}_{time_horizon}",
                initial_capital=config.initial_capital_per_agent,
                paper_trading=True,
                max_position_size=config.initial_capital_per_agent * Decimal(
                    str(risk_rules.get("max_position_pct", 0.15))
                ),
                daily_loss_limit=config.initial_capital_per_agent * Decimal(
                    str(risk_rules.get("max_daily_loss_pct", 0.03))
                ),
                max_drawdown_pct=Decimal(str(config.max_drawdown_pct * 100)),
                description=f"Gen-{generation_num} wildcard {strategy_type}",
                config=wild_config,
            )
            next_gen.append(child)

        logger.info(
            "evolved_strategies",
            generation=generation_num,
            count=len(next_gen),
            origins=[a.config.get("origin", "unknown") for a in next_gen],
        )
        return next_gen[:target_count]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_strategy_config(
        self,
        strategy_type: str,
        config: TournamentConfig,
        rng: random.Random,
        index: int,
    ) -> dict[str, Any]:
        """Build a base strategy config dict for a given type."""
        return {
            "strategy_type": strategy_type,
            "symbols": config.symbols,
        }

    def _pick_time_horizon(self, rng: random.Random, strategy_type: str) -> str:
        """Pick an appropriate time horizon for a given strategy type."""
        weights: dict[str, list[float]] = {
            "momentum": [0.1, 0.3, 0.4, 0.2],
            "mean_reversion": [0.2, 0.4, 0.3, 0.1],
            "breakout": [0.1, 0.3, 0.4, 0.2],
            "fibonacci": [0.05, 0.2, 0.4, 0.35],
            "contrarian": [0.1, 0.3, 0.4, 0.2],
            "spread": [0.05, 0.15, 0.4, 0.4],
            "trend_following": [0.0, 0.1, 0.4, 0.5],
        }
        w = weights.get(strategy_type, [0.25, 0.25, 0.25, 0.25])
        return rng.choices(TIME_HORIZONS, weights=w, k=1)[0]

    def _pick_risk_profile(self, rng: random.Random) -> str:
        """Pick a risk profile with weighted randomness."""
        profiles = list(RISK_RULE_PROFILES.keys())
        weights = [0.25, 0.35, 0.25, 0.15]
        return rng.choices(profiles, weights=weights, k=1)[0]

    def _pick_entry_signals(
        self, rng: random.Random, strategy_type: str
    ) -> list[dict[str, Any]]:
        """Select and slightly vary entry signals for a strategy type."""
        templates = ENTRY_SIGNAL_TEMPLATES.get(strategy_type, ENTRY_SIGNAL_TEMPLATES["momentum"])
        count = rng.randint(1, min(3, len(templates)))
        selected = rng.sample(templates, k=count)
        return [self._vary_signal(deepcopy(s), rng) for s in selected]

    def _pick_exit_signals(
        self, rng: random.Random, strategy_type: str
    ) -> list[dict[str, Any]]:
        """Select and slightly vary exit signals for a strategy type."""
        templates = EXIT_SIGNAL_TEMPLATES.get(strategy_type, EXIT_SIGNAL_TEMPLATES["momentum"])
        count = rng.randint(1, min(2, len(templates)))
        selected = rng.sample(templates, k=count)
        return [self._vary_signal(deepcopy(s), rng) for s in selected]

    def _vary_signal(self, signal: dict[str, Any], rng: random.Random) -> dict[str, Any]:
        """Add small variation to numeric parameters in a signal config."""
        for key, value in signal.items():
            if isinstance(value, int) and key not in ("type", "direction", "band"):
                noise = rng.gauss(0, 0.15)
                new_val = max(1, round(value * (1 + noise)))
                signal[key] = new_val
            elif isinstance(value, float) and key not in ("type", "direction", "band"):
                noise = rng.gauss(0, 0.10)
                new_val = max(0.001, value * (1 + noise))
                signal[key] = round(new_val, 4)
        return signal

    def _crossover(
        self,
        config_a: dict[str, Any],
        config_b: dict[str, Any],
        rng: random.Random,
    ) -> dict[str, Any]:
        """Combine two parent strategy configs into a child.

        For each top-level key, randomly pick from parent A or B.
        For nested dicts (risk_rules, position_sizing), do element-wise crossover.
        """
        child: dict[str, Any] = {}

        # Strategy type: pick from one parent
        child["strategy_type"] = rng.choice(
            [config_a.get("strategy_type", "momentum"), config_b.get("strategy_type", "momentum")]
        )
        child["time_horizon"] = rng.choice(
            [config_a.get("time_horizon", "swing"), config_b.get("time_horizon", "swing")]
        )
        child["symbols"] = config_a.get("symbols", config_b.get("symbols", []))

        # Entry signals: take from one parent, maybe add one from the other
        entries_a = config_a.get("entry_signals", [])
        entries_b = config_b.get("entry_signals", [])
        if rng.random() < 0.5:
            child["entry_signals"] = deepcopy(entries_a)
            if entries_b and rng.random() < 0.3:
                child["entry_signals"].append(deepcopy(rng.choice(entries_b)))
        else:
            child["entry_signals"] = deepcopy(entries_b)
            if entries_a and rng.random() < 0.3:
                child["entry_signals"].append(deepcopy(rng.choice(entries_a)))

        # Exit signals: similar approach
        exits_a = config_a.get("exit_signals", [])
        exits_b = config_b.get("exit_signals", [])
        if rng.random() < 0.5:
            child["exit_signals"] = deepcopy(exits_a)
            if exits_b and rng.random() < 0.3:
                child["exit_signals"].append(deepcopy(rng.choice(exits_b)))
        else:
            child["exit_signals"] = deepcopy(exits_b)
            if exits_a and rng.random() < 0.3:
                child["exit_signals"].append(deepcopy(rng.choice(exits_a)))

        # Position sizing: pick one parent's method
        child["position_sizing"] = deepcopy(
            rng.choice([
                config_a.get("position_sizing", {"method": "fixed_fraction", "fraction": 0.05}),
                config_b.get("position_sizing", {"method": "fixed_fraction", "fraction": 0.05}),
            ])
        )

        # Risk rules: element-wise crossover
        rules_a = config_a.get("risk_rules", {})
        rules_b = config_b.get("risk_rules", {})
        child_rules: dict[str, Any] = {}
        all_keys = set(list(rules_a.keys()) + list(rules_b.keys()))
        for key in all_keys:
            val_a = rules_a.get(key)
            val_b = rules_b.get(key)
            if val_a is not None and val_b is not None:
                if isinstance(val_a, (int, float)) and isinstance(val_b, (int, float)):
                    # Blend numeric values
                    alpha = rng.random()
                    blended = val_a * alpha + val_b * (1 - alpha)
                    if isinstance(val_a, int) and isinstance(val_b, int):
                        child_rules[key] = round(blended)
                    else:
                        child_rules[key] = round(blended, 4)
                else:
                    child_rules[key] = rng.choice([val_a, val_b])
            else:
                child_rules[key] = val_a if val_a is not None else val_b
        child["risk_rules"] = child_rules

        return child

    def _mutate(
        self,
        config: dict[str, Any],
        rng: random.Random,
        intensity: float = 0.2,
    ) -> dict[str, Any]:
        """Mutate a strategy config by adding noise to numeric parameters.

        `intensity` controls the standard deviation of the Gaussian noise
        applied to each numeric value (as a fraction of the original value).
        """
        # Possibly flip time horizon
        if rng.random() < 0.1:
            config["time_horizon"] = rng.choice(TIME_HORIZONS)

        # Mutate entry signals
        for signal in config.get("entry_signals", []):
            self._mutate_dict(signal, rng, intensity)

        # Mutate exit signals
        for signal in config.get("exit_signals", []):
            self._mutate_dict(signal, rng, intensity)

        # Mutate position sizing
        self._mutate_dict(config.get("position_sizing", {}), rng, intensity)

        # Mutate risk rules
        self._mutate_dict(config.get("risk_rules", {}), rng, intensity)

        return config

    def _mutate_dict(
        self,
        d: dict[str, Any],
        rng: random.Random,
        intensity: float,
    ) -> None:
        """Mutate numeric values in a dict in place."""
        for key, value in d.items():
            if key in ("type", "method", "direction", "band", "above_cloud"):
                continue
            if isinstance(value, float):
                noise = rng.gauss(0, intensity)
                new_val = value * (1 + noise)
                d[key] = round(max(0.001, new_val), 4)
            elif isinstance(value, int):
                noise = rng.gauss(0, intensity)
                new_val = value * (1 + noise)
                d[key] = max(1, round(new_val))

    def _apply_knowledge(
        self,
        config: dict[str, Any],
        knowledge_base: list[KnowledgeEntry],
        rng: random.Random,
    ) -> dict[str, Any]:
        """Apply high-confidence knowledge insights to a strategy config.

        For risk insights, tighten or loosen parameters.
        For anti-patterns, avoid matching configurations.
        """
        if not knowledge_base:
            return config

        risk_rules = config.get("risk_rules", {})

        for entry in knowledge_base:
            if entry.confidence < 0.6:
                continue

            evidence = entry.evidence

            if entry.category == "risk" and rng.random() < entry.confidence:
                # Apply risk parameter tweaks from evidence
                if "optimal_stop_loss_pct" in evidence:
                    risk_rules["stop_loss_pct"] = evidence["optimal_stop_loss_pct"]
                if "optimal_take_profit_pct" in evidence:
                    risk_rules["take_profit_pct"] = evidence["optimal_take_profit_pct"]
                if "recommended_max_position_pct" in evidence:
                    risk_rules["max_position_pct"] = min(
                        evidence["recommended_max_position_pct"],
                        risk_rules.get("max_position_pct", 0.25),
                    )

            elif entry.category == "anti_pattern" and rng.random() < entry.confidence:
                # If this config matches an anti-pattern, mutate away from it
                bad_type = evidence.get("strategy_type")
                if bad_type and config.get("strategy_type") == bad_type:
                    available = [t for t in STRATEGY_TYPES if t != bad_type]
                    if available:
                        config["strategy_type"] = rng.choice(available)
                        # Re-pick signals to match new type
                        config["entry_signals"] = self._pick_entry_signals(
                            rng, config["strategy_type"]
                        )
                        config["exit_signals"] = self._pick_exit_signals(
                            rng, config["strategy_type"]
                        )

            elif entry.category == "strategy" and rng.random() < entry.confidence * 0.5:
                # Incorporate proven strategy elements
                proven_signals = evidence.get("effective_entry_signals", [])
                if proven_signals and isinstance(proven_signals, list):
                    for sig in proven_signals:
                        if isinstance(sig, dict) and sig not in config.get("entry_signals", []):
                            config.setdefault("entry_signals", []).append(deepcopy(sig))

            elif entry.category == "timing" and rng.random() < entry.confidence * 0.5:
                proven_horizon = evidence.get("effective_time_horizon")
                if proven_horizon and proven_horizon in TIME_HORIZONS:
                    config["time_horizon"] = proven_horizon

        config["risk_rules"] = risk_rules
        return config
