# Historical risk analysis

After migrating and seeding the database, run from `backend/`:

```sh
uv run python -m app.cli risk AAPL --exchange NASDAQ --period 1Y
uv run python -m app.cli risk RELIANCE --exchange NSE --period 2Y
```

Volatility is the sample standard deviation of consecutive daily simple returns
on adjusted closes, multiplied by the square root of 252. Maximum drawdown
is the lowest observed close divided by its preceding running peak, minus one,
evaluated across the requested window. Both metrics are fractions. A missing
adjusted close breaks the return sequence. Drawdown still compares observed
prices across gaps, so an unobserved trough can make the decline look smaller.

Use repeated `--evidence FILE` arguments to include JSON outputs from the
fundamental, technical, or news CLI commands for the same listing. Align the
fundamental and news cutoff dates with the final price bar for historical runs.
The comparison flags opposing directions in annual revenue growth, latest MACD,
and the balance of positive and negative headlines. Those signals cover
different horizons. Missing price inputs, input quality warnings and limitations
in supplied evidence appear in the result. Evidence dated after the price cutoff
is skipped.

The stress scenario applies the observed maximum drawdown once to the latest valid
ending close. It carries no probability. When supplied with financial evidence, the
agent flags losses, debt above book equity, and a margin below a comparable industry
peer.
