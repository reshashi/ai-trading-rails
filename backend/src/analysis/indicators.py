"""Technical Indicators Module.

Implements common technical analysis indicators:
- Moving Averages (SMA, EMA)
- RSI (Relative Strength Index)
- MACD (Moving Average Convergence Divergence)
- Bollinger Bands
- ATR (Average True Range)
"""

from typing import Optional

import numpy as np
import pandas as pd

from .models import (
    ATRResult,
    BollingerBandsResult,
    MACDResult,
    MovingAverageResult,
    OHLCV,
    RSIResult,
)


class TechnicalIndicators:
    """Technical analysis indicator calculator.

    Provides methods to calculate common technical indicators
    using pandas and numpy for efficient computation.
    """

    @staticmethod
    def sma(
        prices: list[float] | pd.Series | np.ndarray,
        period: int = 20,
    ) -> MovingAverageResult:
        """Calculate Simple Moving Average.

        SMA = Sum of prices over period / period

        Args:
            prices: Price data
            period: Number of periods to average

        Returns:
            MovingAverageResult with SMA values
        """
        if isinstance(prices, (list, np.ndarray)):
            prices = pd.Series(prices)

        sma_values = prices.rolling(window=period, min_periods=period).mean()

        return MovingAverageResult(
            values=sma_values.tolist(),
            period=period,
            ma_type="SMA",
        )

    @staticmethod
    def ema(
        prices: list[float] | pd.Series | np.ndarray,
        period: int = 20,
        smoothing: float = 2.0,
    ) -> MovingAverageResult:
        """Calculate Exponential Moving Average.

        EMA gives more weight to recent prices using an exponential smoothing factor.
        Multiplier = smoothing / (period + 1)
        EMA = (Price * Multiplier) + (Previous EMA * (1 - Multiplier))

        Args:
            prices: Price data
            period: Number of periods
            smoothing: Smoothing factor (typically 2.0)

        Returns:
            MovingAverageResult with EMA values
        """
        if isinstance(prices, (list, np.ndarray)):
            prices = pd.Series(prices)

        ema_values = prices.ewm(span=period, adjust=False).mean()

        return MovingAverageResult(
            values=ema_values.tolist(),
            period=period,
            ma_type="EMA",
        )

    @staticmethod
    def rsi(
        prices: list[float] | pd.Series | np.ndarray,
        period: int = 14,
        overbought: float = 70.0,
        oversold: float = 30.0,
    ) -> RSIResult:
        """Calculate Relative Strength Index.

        RSI measures the speed and magnitude of recent price changes.
        RSI = 100 - (100 / (1 + RS))
        RS = Average Gain / Average Loss over period

        Args:
            prices: Price data (typically close prices)
            period: Lookback period (default 14)
            overbought: Overbought threshold (default 70)
            oversold: Oversold threshold (default 30)

        Returns:
            RSIResult with RSI values
        """
        if isinstance(prices, (list, np.ndarray)):
            prices = pd.Series(prices)

        # Calculate price changes
        delta = prices.diff()

        # Separate gains and losses
        gains = delta.copy()
        losses = delta.copy()

        gains[gains < 0] = 0
        losses[losses > 0] = 0
        losses = abs(losses)

        # Calculate average gains and losses using EMA (Wilder's smoothing)
        avg_gain = gains.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
        avg_loss = losses.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

        # Calculate RS and RSI
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))

        # Handle division by zero
        rsi = rsi.fillna(50)  # Neutral RSI when no data
        rsi = rsi.replace([np.inf, -np.inf], 50)

        return RSIResult(
            values=rsi.tolist(),
            period=period,
            overbought=overbought,
            oversold=oversold,
        )

    @staticmethod
    def macd(
        prices: list[float] | pd.Series | np.ndarray,
        fast_period: int = 12,
        slow_period: int = 26,
        signal_period: int = 9,
    ) -> MACDResult:
        """Calculate MACD (Moving Average Convergence Divergence).

        MACD Line = Fast EMA - Slow EMA
        Signal Line = EMA of MACD Line
        Histogram = MACD Line - Signal Line

        Args:
            prices: Price data (typically close prices)
            fast_period: Fast EMA period (default 12)
            slow_period: Slow EMA period (default 26)
            signal_period: Signal line EMA period (default 9)

        Returns:
            MACDResult with MACD line, signal line, and histogram
        """
        if isinstance(prices, (list, np.ndarray)):
            prices = pd.Series(prices)

        # Calculate EMAs
        fast_ema = prices.ewm(span=fast_period, adjust=False).mean()
        slow_ema = prices.ewm(span=slow_period, adjust=False).mean()

        # MACD Line
        macd_line = fast_ema - slow_ema

        # Signal Line
        signal_line = macd_line.ewm(span=signal_period, adjust=False).mean()

        # Histogram
        histogram = macd_line - signal_line

        return MACDResult(
            macd_line=macd_line.tolist(),
            signal_line=signal_line.tolist(),
            histogram=histogram.tolist(),
            fast_period=fast_period,
            slow_period=slow_period,
            signal_period=signal_period,
        )

    @staticmethod
    def bollinger_bands(
        prices: list[float] | pd.Series | np.ndarray,
        period: int = 20,
        std_dev: float = 2.0,
    ) -> BollingerBandsResult:
        """Calculate Bollinger Bands.

        Middle Band = SMA of prices
        Upper Band = Middle Band + (std_dev * Standard Deviation)
        Lower Band = Middle Band - (std_dev * Standard Deviation)

        Args:
            prices: Price data (typically close prices)
            period: SMA period (default 20)
            std_dev: Number of standard deviations (default 2.0)

        Returns:
            BollingerBandsResult with upper, middle, and lower bands
        """
        if isinstance(prices, (list, np.ndarray)):
            prices = pd.Series(prices)

        # Middle band (SMA)
        middle = prices.rolling(window=period, min_periods=period).mean()

        # Standard deviation
        std = prices.rolling(window=period, min_periods=period).std()

        # Upper and lower bands
        upper = middle + (std * std_dev)
        lower = middle - (std * std_dev)

        return BollingerBandsResult(
            upper=upper.tolist(),
            middle=middle.tolist(),
            lower=lower.tolist(),
            period=period,
            std_dev=std_dev,
        )

    @staticmethod
    def atr(
        highs: list[float] | pd.Series | np.ndarray,
        lows: list[float] | pd.Series | np.ndarray,
        closes: list[float] | pd.Series | np.ndarray,
        period: int = 14,
    ) -> ATRResult:
        """Calculate Average True Range.

        True Range = max(High - Low, abs(High - Prev Close), abs(Low - Prev Close))
        ATR = Average of True Range over period

        Args:
            highs: High prices
            lows: Low prices
            closes: Close prices
            period: ATR period (default 14)

        Returns:
            ATRResult with ATR values
        """
        if isinstance(highs, (list, np.ndarray)):
            highs = pd.Series(highs)
        if isinstance(lows, (list, np.ndarray)):
            lows = pd.Series(lows)
        if isinstance(closes, (list, np.ndarray)):
            closes = pd.Series(closes)

        # Previous close
        prev_close = closes.shift(1)

        # True Range components
        tr1 = highs - lows
        tr2 = abs(highs - prev_close)
        tr3 = abs(lows - prev_close)

        # True Range = max of the three
        true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        # ATR = EMA of True Range (Wilder's smoothing)
        atr = true_range.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

        return ATRResult(
            values=atr.tolist(),
            period=period,
        )

    @staticmethod
    def atr_from_ohlcv(
        candles: list[OHLCV],
        period: int = 14,
    ) -> ATRResult:
        """Calculate ATR from OHLCV candlestick data.

        Args:
            candles: List of OHLCV candlesticks
            period: ATR period (default 14)

        Returns:
            ATRResult with ATR values
        """
        highs = [c.high for c in candles]
        lows = [c.low for c in candles]
        closes = [c.close for c in candles]

        return TechnicalIndicators.atr(highs, lows, closes, period)

    @staticmethod
    def vwap(
        highs: list[float] | pd.Series | np.ndarray,
        lows: list[float] | pd.Series | np.ndarray,
        closes: list[float] | pd.Series | np.ndarray,
        volumes: list[float] | pd.Series | np.ndarray,
    ) -> list[float]:
        """Calculate Volume Weighted Average Price.

        VWAP = Cumulative(Typical Price * Volume) / Cumulative(Volume)
        Typical Price = (High + Low + Close) / 3

        Args:
            highs: High prices
            lows: Low prices
            closes: Close prices
            volumes: Volume data

        Returns:
            List of VWAP values
        """
        if isinstance(highs, (list, np.ndarray)):
            highs = pd.Series(highs)
        if isinstance(lows, (list, np.ndarray)):
            lows = pd.Series(lows)
        if isinstance(closes, (list, np.ndarray)):
            closes = pd.Series(closes)
        if isinstance(volumes, (list, np.ndarray)):
            volumes = pd.Series(volumes)

        typical_price = (highs + lows + closes) / 3
        vwap = (typical_price * volumes).cumsum() / volumes.cumsum()

        return vwap.tolist()

    @staticmethod
    def stochastic(
        highs: list[float] | pd.Series | np.ndarray,
        lows: list[float] | pd.Series | np.ndarray,
        closes: list[float] | pd.Series | np.ndarray,
        k_period: int = 14,
        d_period: int = 3,
    ) -> tuple[list[float], list[float]]:
        """Calculate Stochastic Oscillator.

        %K = (Close - Lowest Low) / (Highest High - Lowest Low) * 100
        %D = SMA of %K

        Args:
            highs: High prices
            lows: Low prices
            closes: Close prices
            k_period: %K lookback period (default 14)
            d_period: %D smoothing period (default 3)

        Returns:
            Tuple of (%K values, %D values)
        """
        if isinstance(highs, (list, np.ndarray)):
            highs = pd.Series(highs)
        if isinstance(lows, (list, np.ndarray)):
            lows = pd.Series(lows)
        if isinstance(closes, (list, np.ndarray)):
            closes = pd.Series(closes)

        # Lowest low and highest high over k_period
        lowest_low = lows.rolling(window=k_period, min_periods=k_period).min()
        highest_high = highs.rolling(window=k_period, min_periods=k_period).max()

        # %K
        k = ((closes - lowest_low) / (highest_high - lowest_low)) * 100
        k = k.fillna(50)  # Handle division by zero

        # %D (SMA of %K)
        d = k.rolling(window=d_period, min_periods=d_period).mean()

        return k.tolist(), d.tolist()

    @staticmethod
    def adx(
        highs: list[float] | pd.Series | np.ndarray,
        lows: list[float] | pd.Series | np.ndarray,
        closes: list[float] | pd.Series | np.ndarray,
        period: int = 14,
    ) -> tuple[list[float], list[float], list[float]]:
        """Calculate Average Directional Index.

        ADX measures trend strength (not direction).
        +DI and -DI measure directional movement.

        Args:
            highs: High prices
            lows: Low prices
            closes: Close prices
            period: ADX period (default 14)

        Returns:
            Tuple of (ADX values, +DI values, -DI values)
        """
        if isinstance(highs, (list, np.ndarray)):
            highs = pd.Series(highs)
        if isinstance(lows, (list, np.ndarray)):
            lows = pd.Series(lows)
        if isinstance(closes, (list, np.ndarray)):
            closes = pd.Series(closes)

        # True Range
        prev_close = closes.shift(1)
        tr1 = highs - lows
        tr2 = abs(highs - prev_close)
        tr3 = abs(lows - prev_close)
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        # Directional Movement
        up_move = highs - highs.shift(1)
        down_move = lows.shift(1) - lows

        plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0)
        minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0)

        # Smooth with Wilder's EMA
        atr = tr.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
        plus_dm_smooth = plus_dm.ewm(
            alpha=1 / period, min_periods=period, adjust=False
        ).mean()
        minus_dm_smooth = minus_dm.ewm(
            alpha=1 / period, min_periods=period, adjust=False
        ).mean()

        # +DI and -DI
        plus_di = 100 * plus_dm_smooth / atr
        minus_di = 100 * minus_dm_smooth / atr

        # DX and ADX
        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
        dx = dx.fillna(0)
        adx = dx.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

        return adx.tolist(), plus_di.tolist(), minus_di.tolist()

    @staticmethod
    def williams_r(
        highs: list[float] | pd.Series | np.ndarray,
        lows: list[float] | pd.Series | np.ndarray,
        closes: list[float] | pd.Series | np.ndarray,
        period: int = 14,
    ) -> list[float]:
        """Calculate Williams %R.

        %R = (Highest High - Close) / (Highest High - Lowest Low) * -100

        Ranges from -100 to 0. Above -20 is overbought, below -80 is oversold.

        Args:
            highs: High prices
            lows: Low prices
            closes: Close prices
            period: Lookback period (default 14)

        Returns:
            List of Williams %R values
        """
        if isinstance(highs, (list, np.ndarray)):
            highs = pd.Series(highs)
        if isinstance(lows, (list, np.ndarray)):
            lows = pd.Series(lows)
        if isinstance(closes, (list, np.ndarray)):
            closes = pd.Series(closes)

        highest_high = highs.rolling(window=period, min_periods=period).max()
        lowest_low = lows.rolling(window=period, min_periods=period).min()

        wr = ((highest_high - closes) / (highest_high - lowest_low)) * -100
        wr = wr.fillna(-50)

        return wr.tolist()

    @staticmethod
    def cci(
        highs: list[float] | pd.Series | np.ndarray,
        lows: list[float] | pd.Series | np.ndarray,
        closes: list[float] | pd.Series | np.ndarray,
        period: int = 20,
    ) -> list[float]:
        """Calculate Commodity Channel Index.

        CCI = (Typical Price - SMA of TP) / (0.015 * Mean Deviation)

        Args:
            highs: High prices
            lows: Low prices
            closes: Close prices
            period: CCI period (default 20)

        Returns:
            List of CCI values
        """
        if isinstance(highs, (list, np.ndarray)):
            highs = pd.Series(highs)
        if isinstance(lows, (list, np.ndarray)):
            lows = pd.Series(lows)
        if isinstance(closes, (list, np.ndarray)):
            closes = pd.Series(closes)

        typical_price = (highs + lows + closes) / 3
        tp_sma = typical_price.rolling(window=period, min_periods=period).mean()

        # Mean deviation
        mean_dev = typical_price.rolling(window=period, min_periods=period).apply(
            lambda x: abs(x - x.mean()).mean(), raw=True
        )

        cci = (typical_price - tp_sma) / (0.015 * mean_dev)
        cci = cci.fillna(0)

        return cci.tolist()

    @staticmethod
    def obv(
        closes: list[float] | pd.Series | np.ndarray,
        volumes: list[float] | pd.Series | np.ndarray,
    ) -> list[float]:
        """Calculate On-Balance Volume.

        OBV adds volume on up days, subtracts on down days.

        Args:
            closes: Close prices
            volumes: Volume data

        Returns:
            List of OBV values
        """
        if isinstance(closes, (list, np.ndarray)):
            closes = pd.Series(closes)
        if isinstance(volumes, (list, np.ndarray)):
            volumes = pd.Series(volumes)

        # Direction based on close change
        direction = np.sign(closes.diff())
        direction.iloc[0] = 0

        # OBV = cumulative sum of signed volumes
        obv = (direction * volumes).cumsum()

        return obv.tolist()

    @staticmethod
    def pivot_points(
        high: float,
        low: float,
        close: float,
    ) -> dict[str, float]:
        """Calculate classic pivot points.

        Based on the previous period's high, low, close.

        Args:
            high: Previous period high
            low: Previous period low
            close: Previous period close

        Returns:
            Dictionary with pivot point levels
        """
        pivot = (high + low + close) / 3

        r1 = 2 * pivot - low
        s1 = 2 * pivot - high
        r2 = pivot + (high - low)
        s2 = pivot - (high - low)
        r3 = high + 2 * (pivot - low)
        s3 = low - 2 * (high - pivot)

        return {
            "pivot": pivot,
            "r1": r1,
            "r2": r2,
            "r3": r3,
            "s1": s1,
            "s2": s2,
            "s3": s3,
        }

    @staticmethod
    def ichimoku(
        highs: list[float] | pd.Series | np.ndarray,
        lows: list[float] | pd.Series | np.ndarray,
        closes: list[float] | pd.Series | np.ndarray,
        tenkan_period: int = 9,
        kijun_period: int = 26,
        senkou_b_period: int = 52,
    ) -> dict[str, list[float]]:
        """Calculate Ichimoku Cloud components.

        Args:
            highs: High prices
            lows: Low prices
            closes: Close prices
            tenkan_period: Tenkan-sen period (default 9)
            kijun_period: Kijun-sen period (default 26)
            senkou_b_period: Senkou Span B period (default 52)

        Returns:
            Dictionary with Ichimoku components
        """
        if isinstance(highs, (list, np.ndarray)):
            highs = pd.Series(highs)
        if isinstance(lows, (list, np.ndarray)):
            lows = pd.Series(lows)
        if isinstance(closes, (list, np.ndarray)):
            closes = pd.Series(closes)

        # Tenkan-sen (Conversion Line)
        tenkan_high = highs.rolling(window=tenkan_period).max()
        tenkan_low = lows.rolling(window=tenkan_period).min()
        tenkan = (tenkan_high + tenkan_low) / 2

        # Kijun-sen (Base Line)
        kijun_high = highs.rolling(window=kijun_period).max()
        kijun_low = lows.rolling(window=kijun_period).min()
        kijun = (kijun_high + kijun_low) / 2

        # Senkou Span A (Leading Span A) - shifted forward
        senkou_a = ((tenkan + kijun) / 2).shift(kijun_period)

        # Senkou Span B (Leading Span B) - shifted forward
        senkou_b_high = highs.rolling(window=senkou_b_period).max()
        senkou_b_low = lows.rolling(window=senkou_b_period).min()
        senkou_b = ((senkou_b_high + senkou_b_low) / 2).shift(kijun_period)

        # Chikou Span (Lagging Span) - shifted backward
        chikou = closes.shift(-kijun_period)

        return {
            "tenkan": tenkan.tolist(),
            "kijun": kijun.tolist(),
            "senkou_a": senkou_a.tolist(),
            "senkou_b": senkou_b.tolist(),
            "chikou": chikou.tolist(),
        }
