"""Options Analysis Module.

Implements options analysis using Black-Scholes model:
- Greeks calculation (Delta, Gamma, Theta, Vega, Rho)
- Implied Volatility calculation
- IV Rank and IV Percentile
- Probability of Profit
"""

import math
from datetime import datetime
from typing import Optional

import numpy as np
from scipy import stats

from .models import Greeks, IVAnalysis, OptionAnalysis


class OptionsAnalyzer:
    """Options analysis using Black-Scholes model.

    Calculates option prices, Greeks, and probability metrics.
    """

    # Risk-free rate (can be updated based on current rates)
    DEFAULT_RISK_FREE_RATE = 0.05  # 5%

    def __init__(self, risk_free_rate: Optional[float] = None):
        """Initialize the options analyzer.

        Args:
            risk_free_rate: Annual risk-free interest rate (default 5%)
        """
        self.risk_free_rate = risk_free_rate or self.DEFAULT_RISK_FREE_RATE

    def black_scholes_price(
        self,
        spot: float,
        strike: float,
        time_to_expiry: float,
        volatility: float,
        is_call: bool,
        risk_free_rate: Optional[float] = None,
    ) -> float:
        """Calculate Black-Scholes option price.

        Args:
            spot: Current underlying price
            strike: Option strike price
            time_to_expiry: Time to expiration in years
            volatility: Implied volatility (annualized, e.g., 0.20 for 20%)
            is_call: True for call, False for put
            risk_free_rate: Risk-free interest rate

        Returns:
            Theoretical option price
        """
        r = risk_free_rate if risk_free_rate is not None else self.risk_free_rate

        if time_to_expiry <= 0:
            # At or past expiry - return intrinsic value
            if is_call:
                return max(0, spot - strike)
            return max(0, strike - spot)

        d1 = self._d1(spot, strike, time_to_expiry, volatility, r)
        d2 = self._d2(d1, volatility, time_to_expiry)

        if is_call:
            price = spot * self._norm_cdf(d1) - strike * math.exp(
                -r * time_to_expiry
            ) * self._norm_cdf(d2)
        else:
            price = strike * math.exp(-r * time_to_expiry) * self._norm_cdf(
                -d2
            ) - spot * self._norm_cdf(-d1)

        return max(0, price)

    def calculate_greeks(
        self,
        spot: float,
        strike: float,
        time_to_expiry: float,
        volatility: float,
        is_call: bool,
        risk_free_rate: Optional[float] = None,
    ) -> Greeks:
        """Calculate option Greeks.

        Args:
            spot: Current underlying price
            strike: Option strike price
            time_to_expiry: Time to expiration in years
            volatility: Implied volatility
            is_call: True for call, False for put
            risk_free_rate: Risk-free interest rate

        Returns:
            Greeks object with delta, gamma, theta, vega, rho
        """
        r = risk_free_rate if risk_free_rate is not None else self.risk_free_rate

        if time_to_expiry <= 0:
            # At expiry - Greeks are edge cases
            if is_call:
                delta = 1.0 if spot > strike else 0.0
            else:
                delta = -1.0 if spot < strike else 0.0
            return Greeks(delta=delta, gamma=0.0, theta=0.0, vega=0.0, rho=0.0)

        d1 = self._d1(spot, strike, time_to_expiry, volatility, r)
        d2 = self._d2(d1, volatility, time_to_expiry)

        # Delta
        if is_call:
            delta = self._norm_cdf(d1)
        else:
            delta = self._norm_cdf(d1) - 1

        # Gamma (same for calls and puts)
        gamma = self._norm_pdf(d1) / (spot * volatility * math.sqrt(time_to_expiry))

        # Theta (per day)
        # First component is common
        theta_common = -(
            spot * self._norm_pdf(d1) * volatility / (2 * math.sqrt(time_to_expiry))
        )

        if is_call:
            theta = theta_common - r * strike * math.exp(
                -r * time_to_expiry
            ) * self._norm_cdf(d2)
        else:
            theta = theta_common + r * strike * math.exp(
                -r * time_to_expiry
            ) * self._norm_cdf(-d2)

        # Convert theta to per-day
        theta = theta / 365

        # Vega (per 1% change in volatility)
        vega = spot * self._norm_pdf(d1) * math.sqrt(time_to_expiry) / 100

        # Rho (per 1% change in interest rate)
        if is_call:
            rho = (
                strike
                * time_to_expiry
                * math.exp(-r * time_to_expiry)
                * self._norm_cdf(d2)
                / 100
            )
        else:
            rho = (
                -strike
                * time_to_expiry
                * math.exp(-r * time_to_expiry)
                * self._norm_cdf(-d2)
                / 100
            )

        return Greeks(delta=delta, gamma=gamma, theta=theta, vega=vega, rho=rho)

    def implied_volatility(
        self,
        option_price: float,
        spot: float,
        strike: float,
        time_to_expiry: float,
        is_call: bool,
        risk_free_rate: Optional[float] = None,
        precision: float = 0.0001,
        max_iterations: int = 100,
    ) -> float:
        """Calculate implied volatility using Newton-Raphson method.

        Args:
            option_price: Market price of the option
            spot: Current underlying price
            strike: Option strike price
            time_to_expiry: Time to expiration in years
            is_call: True for call, False for put
            risk_free_rate: Risk-free interest rate
            precision: Convergence threshold
            max_iterations: Maximum iterations

        Returns:
            Implied volatility (annualized)
        """
        r = risk_free_rate if risk_free_rate is not None else self.risk_free_rate

        # Initial guess using Brenner-Subrahmanyam approximation
        iv = math.sqrt(2 * math.pi / time_to_expiry) * option_price / spot

        # Ensure reasonable starting point
        iv = max(0.01, min(iv, 5.0))

        for _ in range(max_iterations):
            # Calculate price and vega at current IV
            price = self.black_scholes_price(
                spot, strike, time_to_expiry, iv, is_call, r
            )
            greeks = self.calculate_greeks(
                spot, strike, time_to_expiry, iv, is_call, r
            )

            # Vega in terms of actual volatility (not percentage)
            vega = greeks.vega * 100

            if abs(vega) < 1e-10:
                break

            # Newton-Raphson step
            price_diff = option_price - price
            if abs(price_diff) < precision:
                break

            iv = iv + price_diff / vega

            # Clamp IV to reasonable range
            iv = max(0.001, min(iv, 10.0))

        return iv

    def iv_rank(
        self,
        current_iv: float,
        iv_history: list[float],
    ) -> float:
        """Calculate IV Rank.

        IV Rank = (Current IV - 52-week Low IV) / (52-week High IV - 52-week Low IV) * 100

        Args:
            current_iv: Current implied volatility
            iv_history: Historical IV values (e.g., last 252 trading days)

        Returns:
            IV Rank (0-100)
        """
        if not iv_history:
            return 50.0

        iv_low = min(iv_history)
        iv_high = max(iv_history)

        if iv_high == iv_low:
            return 50.0

        rank = (current_iv - iv_low) / (iv_high - iv_low) * 100
        return max(0, min(100, rank))

    def iv_percentile(
        self,
        current_iv: float,
        iv_history: list[float],
    ) -> float:
        """Calculate IV Percentile.

        IV Percentile = percentage of days IV was lower than current IV

        Args:
            current_iv: Current implied volatility
            iv_history: Historical IV values

        Returns:
            IV Percentile (0-100)
        """
        if not iv_history:
            return 50.0

        days_lower = sum(1 for iv in iv_history if iv < current_iv)
        percentile = days_lower / len(iv_history) * 100

        return percentile

    def probability_itm(
        self,
        spot: float,
        strike: float,
        time_to_expiry: float,
        volatility: float,
        is_call: bool,
        risk_free_rate: Optional[float] = None,
    ) -> float:
        """Calculate probability of finishing in-the-money at expiration.

        For calls: P(S_T > K)
        For puts: P(S_T < K)

        Args:
            spot: Current underlying price
            strike: Option strike price
            time_to_expiry: Time to expiration in years
            volatility: Implied volatility
            is_call: True for call, False for put
            risk_free_rate: Risk-free interest rate

        Returns:
            Probability (0-1)
        """
        r = risk_free_rate if risk_free_rate is not None else self.risk_free_rate

        if time_to_expiry <= 0:
            if is_call:
                return 1.0 if spot > strike else 0.0
            return 1.0 if spot < strike else 0.0

        d2 = self._d2(
            self._d1(spot, strike, time_to_expiry, volatility, r),
            volatility,
            time_to_expiry,
        )

        if is_call:
            return self._norm_cdf(d2)
        return self._norm_cdf(-d2)

    def probability_of_profit(
        self,
        spot: float,
        strike: float,
        time_to_expiry: float,
        volatility: float,
        is_call: bool,
        premium_paid: float,
        risk_free_rate: Optional[float] = None,
    ) -> float:
        """Calculate probability of profit at expiration.

        For long calls: P(S_T > Strike + Premium)
        For long puts: P(S_T < Strike - Premium)

        Args:
            spot: Current underlying price
            strike: Option strike price
            time_to_expiry: Time to expiration in years
            volatility: Implied volatility
            is_call: True for call, False for put
            premium_paid: Premium paid for the option
            risk_free_rate: Risk-free interest rate

        Returns:
            Probability of profit (0-1)
        """
        r = risk_free_rate if risk_free_rate is not None else self.risk_free_rate

        if time_to_expiry <= 0:
            if is_call:
                return 1.0 if spot > (strike + premium_paid) else 0.0
            return 1.0 if spot < (strike - premium_paid) else 0.0

        # Break-even point
        if is_call:
            break_even = strike + premium_paid
        else:
            break_even = strike - premium_paid

        d2 = self._d2(
            self._d1(spot, break_even, time_to_expiry, volatility, r),
            volatility,
            time_to_expiry,
        )

        if is_call:
            return self._norm_cdf(d2)
        return self._norm_cdf(-d2)

    def analyze_option(
        self,
        spot: float,
        strike: float,
        expiry: datetime,
        volatility: float,
        is_call: bool,
        current_date: Optional[datetime] = None,
        market_price: Optional[float] = None,
        iv_history: Optional[list[float]] = None,
        risk_free_rate: Optional[float] = None,
    ) -> OptionAnalysis:
        """Perform complete option analysis.

        Args:
            spot: Current underlying price
            strike: Option strike price
            expiry: Expiration date
            volatility: Implied volatility
            is_call: True for call, False for put
            current_date: Current date (defaults to now)
            market_price: Market price for POP calculation
            iv_history: Historical IV for IV rank/percentile
            risk_free_rate: Risk-free interest rate

        Returns:
            OptionAnalysis with all metrics
        """
        r = risk_free_rate if risk_free_rate is not None else self.risk_free_rate

        if current_date is None:
            current_date = datetime.now()

        # Calculate time to expiry in years
        days_to_expiry = max(0, (expiry - current_date).days)
        time_to_expiry = days_to_expiry / 365

        # Theoretical price
        theoretical_price = self.black_scholes_price(
            spot, strike, time_to_expiry, volatility, is_call, r
        )

        # Greeks
        greeks = self.calculate_greeks(
            spot, strike, time_to_expiry, volatility, is_call, r
        )

        # Intrinsic and extrinsic value
        if is_call:
            intrinsic_value = max(0, spot - strike)
        else:
            intrinsic_value = max(0, strike - spot)
        extrinsic_value = max(0, theoretical_price - intrinsic_value)

        # Probability ITM
        prob_itm = self.probability_itm(
            spot, strike, time_to_expiry, volatility, is_call, r
        )

        # IV Rank and Percentile
        iv_rank_val = None
        iv_percentile_val = None
        if iv_history:
            iv_rank_val = self.iv_rank(volatility, iv_history)
            iv_percentile_val = self.iv_percentile(volatility, iv_history)

        # Probability of profit (if market price provided)
        prob_profit = None
        break_even = None
        if market_price is not None:
            prob_profit = self.probability_of_profit(
                spot, strike, time_to_expiry, volatility, is_call, market_price, r
            )
            if is_call:
                break_even = strike + market_price
            else:
                break_even = strike - market_price

        return OptionAnalysis(
            theoretical_price=theoretical_price,
            greeks=greeks,
            intrinsic_value=intrinsic_value,
            extrinsic_value=extrinsic_value,
            iv=volatility,
            iv_rank=iv_rank_val,
            iv_percentile=iv_percentile_val,
            probability_itm=prob_itm,
            probability_profit=prob_profit,
            days_to_expiry=days_to_expiry,
            break_even=break_even,
        )

    def analyze_iv(
        self,
        current_iv: float,
        iv_history: list[float],
        hv_20: Optional[float] = None,
        hv_30: Optional[float] = None,
    ) -> IVAnalysis:
        """Analyze implied volatility metrics.

        Args:
            current_iv: Current implied volatility
            iv_history: Historical IV values (ideally 252 trading days)
            hv_20: 20-day historical volatility
            hv_30: 30-day historical volatility

        Returns:
            IVAnalysis with comprehensive IV metrics
        """
        iv_high = max(iv_history) if iv_history else current_iv
        iv_low = min(iv_history) if iv_history else current_iv

        iv_hv_ratio = None
        if hv_30 and hv_30 > 0:
            iv_hv_ratio = current_iv / hv_30
        elif hv_20 and hv_20 > 0:
            iv_hv_ratio = current_iv / hv_20

        return IVAnalysis(
            current_iv=current_iv,
            iv_rank=self.iv_rank(current_iv, iv_history),
            iv_percentile=self.iv_percentile(current_iv, iv_history),
            iv_high_52w=iv_high,
            iv_low_52w=iv_low,
            hv_20=hv_20,
            hv_30=hv_30,
            iv_hv_ratio=iv_hv_ratio,
        )

    def historical_volatility(
        self,
        prices: list[float],
        period: int = 20,
        annualization_factor: int = 252,
    ) -> float:
        """Calculate historical (realized) volatility.

        Args:
            prices: Historical close prices
            period: Number of periods for calculation
            annualization_factor: Trading days per year (252)

        Returns:
            Annualized historical volatility
        """
        if len(prices) < period + 1:
            raise ValueError(f"Need at least {period + 1} prices")

        # Calculate log returns
        prices_arr = np.array(prices[-period - 1 :])
        log_returns = np.log(prices_arr[1:] / prices_arr[:-1])

        # Standard deviation of returns
        std_dev = np.std(log_returns, ddof=1)

        # Annualize
        return std_dev * math.sqrt(annualization_factor)

    # ==========================================================================
    # Helper methods
    # ==========================================================================

    def _d1(
        self,
        spot: float,
        strike: float,
        time: float,
        volatility: float,
        rate: float,
    ) -> float:
        """Calculate d1 for Black-Scholes."""
        return (
            math.log(spot / strike) + (rate + 0.5 * volatility**2) * time
        ) / (volatility * math.sqrt(time))

    def _d2(self, d1: float, volatility: float, time: float) -> float:
        """Calculate d2 for Black-Scholes."""
        return d1 - volatility * math.sqrt(time)

    @staticmethod
    def _norm_cdf(x: float) -> float:
        """Standard normal cumulative distribution function."""
        return stats.norm.cdf(x)

    @staticmethod
    def _norm_pdf(x: float) -> float:
        """Standard normal probability density function."""
        return stats.norm.pdf(x)
