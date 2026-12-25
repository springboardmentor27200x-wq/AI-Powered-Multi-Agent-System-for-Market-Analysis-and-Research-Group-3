# Technical analysis

After migrating and seeding the database, run the agent from `backend/` with
`uv run python -m app.cli technical AAPL --exchange NASDAQ --period 1Y`.
Signed-in clients can request `GET /api/instruments/{id}/indicators?period=1Y`.
Both entry points use the validated price cache and support 1Y, 2Y and 5Y.

Each point uses the daily adjusted close. SMA and EMA use 20 observations.
EMA starts at the arithmetic mean and uses a smoothing factor of 2/(N+1).
RSI uses Wilder smoothing over 14 changes, with 50 for a flat series.
MACD subtracts EMA(26) from EMA(12). Its signal is EMA(9) of MACD, and its
histogram is MACD minus the signal.

Warm-up starts at the beginning of the requested window. Unavailable values
are null. An absent or invalid adjusted close restarts the warm-up. The
first RSI, moving averages, MACD and signal appear on observations 15, 20,
26 and 34 respectively. Chart overlays should use the same adjusted basis.

The agent describes an upward trend when adjusted close exceeds SMA(20) and MACD is
positive. Both conditions reversed give a downward trend. Other combinations are mixed
or flat. Annualized volatility uses the same daily-return calculation as the risk agent.
