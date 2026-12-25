import json

import pandas as pd
import pytest
from sqlalchemy import select

from app import cli
from app.models import Instrument


def test_seed_is_idempotent(app_settings, db_session, capsys):
    assert cli.main(["seed"]) == 0
    first = capsys.readouterr().out.strip()
    assert first == "50 inserted, 0 updated, 0 unchanged"

    assert cli.main(["seed"]) == 0
    second = capsys.readouterr().out.strip()
    assert second == "0 inserted, 0 updated, 50 unchanged"
    assert db_session.scalar(select(Instrument).limit(1)) is not None


def test_validate_returns_json_and_zero_exit(seeded, capsys):
    assert cli.main(["validate", "RELIANCE", "--exchange", "NSE", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["instrument"]["symbol"] == "RELIANCE"
    assert payload["instrument"]["market"] == "IN"
    assert payload["quality"]["status"] == "ok"
    assert payload["quality"]["rows_stored"] > 0
    assert payload["provider_meta"]["currency"] == "INR"


def test_validate_human_output(seeded, capsys):
    assert cli.main(["validate", "AAPL", "--exchange", "NASDAQ"]) == 0
    out = capsys.readouterr().out
    assert "AAPL (NASDAQ)" in out
    assert "status          : ok" in out


def test_validate_unknown_instrument_exits_nonzero(seeded, capsys):
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["validate", "NOSUCHTICKER"])
    assert "not found" in str(excinfo.value)


def test_validate_missing_fixture_exits_two(seeded, monkeypatch, app_settings, tmp_path, capsys):
    monkeypatch.setattr(app_settings, "fixtures_dir", tmp_path)
    assert cli.main(["validate", "RELIANCE", "--exchange", "NSE"]) == 2
    assert "Cannot fetch" in capsys.readouterr().err


def test_validate_failed_status_exits_two(seeded, monkeypatch, app_settings, tmp_path, capsys):
    frame = pd.DataFrame(
        {
            "date": ["2025-06-02", "2025-06-03"],
            "open": [10.0, 10.0],
            "high": [1.0, 1.0],  # high < low -> every row quarantined
            "low": [5.0, 5.0],
            "close": [10.0, 10.0],
            "adj_close": [10.0, 10.0],
            "volume": [100, 100],
        }
    )
    frame.to_csv(tmp_path / "RELIANCE.NS.csv", index=False)
    (tmp_path / "_meta.json").write_text(
        json.dumps(
            {
                "RELIANCE.NS": {
                    "currency": "INR",
                    "exchange": "NSE",
                    "timezone": "Asia/Kolkata",
                }
            }
        )
    )
    monkeypatch.setattr(app_settings, "fixtures_dir", tmp_path)

    assert cli.main(["validate", "RELIANCE", "--exchange", "NSE", "--json"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["quality"]["status"] == "failed"
    assert payload["quality"]["rows_quarantined"] == 2


def test_provider_symbol_mapping():
    from app.models import Exchange

    assert cli.provider_symbol_for("RELIANCE", Exchange.NSE) == "RELIANCE.NS"
    assert cli.provider_symbol_for("TCS", Exchange.BSE) == "TCS.BO"
    assert cli.provider_symbol_for("AAPL", Exchange.NASDAQ) == "AAPL"
    assert cli.provider_symbol_for("JPM", Exchange.NYSE) == "JPM"
