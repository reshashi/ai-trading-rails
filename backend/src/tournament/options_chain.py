"""Options chain simulator for tournament option trading.

Generates synthetic options chains at each bar using the existing
OptionsAnalyzer (Black-Scholes, Greeks). Uses realized vol from
recent closes to set base IV, adds vol skew for OTM puts.
"""

import math
from dataclasses import dataclass, field
from decimal import Decimal

from ..analysis.options import OptionsAnalyzer


@dataclass
class SimulatedOptionQuote:
    """A single simulated option quote."""

    option_type: str  # "CALL" or "PUT"
    strike: float
    price: float
    delta: float
    gamma: float
    theta: float
    vega: float
    iv: float
    dte_bars: int  # Bars until expiry


@dataclass
class SimulatedOptionsChain:
    """A full simulated options chain for one underlying at one bar."""

    underlying_price: float
    quotes: list[SimulatedOptionQuote] = field(default_factory=list)

    def get_by_delta(
        self,
        target_delta: float,
        option_type: str = "CALL",
        tolerance: float = 0.15,
    ) -> SimulatedOptionQuote | None:
        """Find the quote closest to a target delta."""
        best: SimulatedOptionQuote | None = None
        best_diff = float("inf")
        for q in self.quotes:
            if q.option_type != option_type:
                continue
            diff = abs(abs(q.delta) - abs(target_delta))
            if diff < best_diff and diff <= tolerance:
                best_diff = diff
                best = q
        return best

    def get_by_strike(
        self, strike: float, option_type: str = "CALL"
    ) -> SimulatedOptionQuote | None:
        """Find a quote by exact strike."""
        for q in self.quotes:
            if q.option_type == option_type and abs(q.strike - strike) < 0.01:
                return q
        return None


class OptionsChainSimulator:
    """Generates synthetic options chains from underlying price data.

    Uses OptionsAnalyzer for Black-Scholes pricing and Greeks.
    Computes realized vol from recent closes as the base IV,
    then applies vol skew for OTM puts.
    """

    def __init__(
        self,
        dte_bars: int = 168,  # ~7 days of hourly bars
        num_strikes: int = 11,
        strike_spacing_pct: float = 0.02,
        risk_free_rate: float = 0.05,
        bars_per_year: float = 8760.0,
    ):
        self._dte_bars = dte_bars
        self._num_strikes = num_strikes
        self._strike_spacing_pct = strike_spacing_pct
        self._analyzer = OptionsAnalyzer(risk_free_rate=risk_free_rate)
        self._bars_per_year = bars_per_year

    def generate_chain(
        self,
        underlying_price: float,
        close_history: list[float],
        dte_bars: int | None = None,
    ) -> SimulatedOptionsChain:
        """Generate a full options chain for the current bar.

        Args:
            underlying_price: Current underlying price.
            close_history: List of recent close prices (at least 20 needed).
            dte_bars: Override default DTE in bars.

        Returns:
            SimulatedOptionsChain with calls and puts at various strikes.
        """
        dte = dte_bars if dte_bars is not None else self._dte_bars
        time_to_expiry = dte / self._bars_per_year

        # Compute realized vol from close history
        base_iv = self._compute_realized_vol(close_history)

        # Generate strikes around ATM
        strikes = self._generate_strikes(underlying_price)

        chain = SimulatedOptionsChain(underlying_price=underlying_price)

        for strike in strikes:
            moneyness = strike / underlying_price if underlying_price > 0 else 1.0

            for is_call in [True, False]:
                # Apply vol skew: OTM puts get higher IV
                iv = self._apply_skew(base_iv, moneyness, is_call)

                if time_to_expiry <= 0 or iv <= 0:
                    continue

                try:
                    price = self._analyzer.black_scholes_price(
                        spot=underlying_price,
                        strike=strike,
                        time_to_expiry=time_to_expiry,
                        volatility=iv,
                        is_call=is_call,
                    )
                    greeks = self._analyzer.calculate_greeks(
                        spot=underlying_price,
                        strike=strike,
                        time_to_expiry=time_to_expiry,
                        volatility=iv,
                        is_call=is_call,
                    )
                except (ValueError, ZeroDivisionError):
                    continue

                if price < 0.01:
                    continue

                chain.quotes.append(
                    SimulatedOptionQuote(
                        option_type="CALL" if is_call else "PUT",
                        strike=strike,
                        price=price,
                        delta=greeks.delta,
                        gamma=greeks.gamma,
                        theta=greeks.theta,
                        vega=greeks.vega,
                        iv=iv,
                        dte_bars=dte,
                    )
                )

        return chain

    def price_existing_option(
        self,
        underlying_price: float,
        strike: float,
        is_call: bool,
        remaining_dte_bars: int,
        close_history: list[float],
    ) -> tuple[float, float, float, float, float, float]:
        """Re-price an existing option at a new bar.

        Returns: (price, delta, gamma, theta, vega, iv)
        """
        time_to_expiry = remaining_dte_bars / self._bars_per_year
        base_iv = self._compute_realized_vol(close_history)
        moneyness = strike / underlying_price if underlying_price > 0 else 1.0
        iv = self._apply_skew(base_iv, moneyness, is_call)

        if time_to_expiry <= 0:
            intrinsic = max(0, underlying_price - strike) if is_call else max(0, strike - underlying_price)
            delta = 1.0 if (is_call and underlying_price > strike) else (-1.0 if (not is_call and underlying_price < strike) else 0.0)
            return intrinsic, delta, 0.0, 0.0, 0.0, iv

        try:
            price = self._analyzer.black_scholes_price(
                spot=underlying_price,
                strike=strike,
                time_to_expiry=time_to_expiry,
                volatility=iv,
                is_call=is_call,
            )
            greeks = self._analyzer.calculate_greeks(
                spot=underlying_price,
                strike=strike,
                time_to_expiry=time_to_expiry,
                volatility=iv,
                is_call=is_call,
            )
            return price, greeks.delta, greeks.gamma, greeks.theta, greeks.vega, iv
        except (ValueError, ZeroDivisionError):
            return 0.0, 0.0, 0.0, 0.0, 0.0, iv

    def _compute_realized_vol(self, close_history: list[float], period: int = 20) -> float:
        """Compute annualized realized volatility from close prices."""
        if len(close_history) < period + 1:
            return 0.25  # Default 25% if insufficient data

        recent = close_history[-(period + 1):]
        log_returns = []
        for i in range(1, len(recent)):
            if recent[i - 1] > 0 and recent[i] > 0:
                log_returns.append(math.log(recent[i] / recent[i - 1]))

        if len(log_returns) < 2:
            return 0.25

        mean_r = sum(log_returns) / len(log_returns)
        variance = sum((r - mean_r) ** 2 for r in log_returns) / (len(log_returns) - 1)
        std = math.sqrt(variance)

        # Annualize
        annualized = std * math.sqrt(self._bars_per_year)
        return max(0.05, min(annualized, 3.0))  # Clamp 5%-300%

    def _generate_strikes(self, underlying_price: float) -> list[float]:
        """Generate strike prices centered around ATM."""
        half = self._num_strikes // 2
        strikes = []
        for i in range(-half, half + 1):
            strike = underlying_price * (1 + i * self._strike_spacing_pct)
            # Round to a nice number
            if underlying_price > 100:
                strike = round(strike)
            elif underlying_price > 10:
                strike = round(strike, 1)
            else:
                strike = round(strike, 2)
            if strike > 0:
                strikes.append(strike)
        return strikes

    def _apply_skew(self, base_iv: float, moneyness: float, is_call: bool) -> float:
        """Apply vol skew: OTM puts get higher IV, OTM calls slightly lower."""
        if is_call:
            if moneyness > 1.0:
                # OTM call: slightly reduce IV
                skew = 1.0 - 0.1 * (moneyness - 1.0)
            else:
                # ITM call: slightly increase IV
                skew = 1.0 + 0.05 * (1.0 - moneyness)
        else:
            if moneyness < 1.0:
                # OTM put: increase IV (put skew)
                skew = 1.0 + 0.3 * (1.0 - moneyness)
            else:
                # ITM put: slightly reduce IV
                skew = 1.0 - 0.05 * (moneyness - 1.0)

        return max(0.05, base_iv * skew)
