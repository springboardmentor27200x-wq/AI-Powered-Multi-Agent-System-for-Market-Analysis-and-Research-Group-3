from unittest.mock import patch

from app.agents.news_agent import (
    analyze_news,
    classify_sentiment,
    is_relevant_company_article
)


def test_positive_sentiment():
    result = classify_sentiment("Strong profit growth")
    assert result["sentiment"] == "positive"


def test_negative_sentiment():
    result = classify_sentiment(
        "Major losses and weak performance"
    )
    assert result["sentiment"] == "negative"


def test_neutral_sentiment():
    result = classify_sentiment("Annual company meeting")
    assert result["sentiment"] == "neutral"


@patch("app.agents.news_agent.get_yahoo_company_news")
@patch("app.agents.news_agent.get_market_news")
def test_analyze_news(mock_market, mock_yahoo):

    mock_market.return_value = [
        {
            "headline": "Reliance reports strong profit growth",
            "summary": "The company achieved strong growth.",
            "source": "Test Source",
            "url": "https://example.com/news",
            "published_at": 1795957201,
            "related_symbols": ""
        },
        {
            "headline": "Global markets remain stable",
            "summary": "Markets show neutral movement.",
            "source": "Test Source",
            "url": "https://example.com/market",
            "published_at": 1795957201,
            "related_symbols": ""
        }
    ]

    mock_yahoo.return_value = []

    result = analyze_news(
        "RELIANCE.NS",
        "Reliance"
    )

    assert result["company_news_count"] == 1
    assert result["market_news_count"] == 1
    assert result["status"] == "completed"
    assert result["company_news"][0]["sentiment"] == "positive"


def test_relevant_yahoo_article():

    article = {
        "headline": "TCS reports strong quarterly profit",
        "summary": "Indian IT company results."
    }

    assert is_relevant_company_article(
        article,
        "TCS.NS",
        "Tata Consultancy Services"
    )


def test_unrelated_yahoo_article():

    article = {
        "headline": "Best Buy reports quarterly earnings",
        "summary": "Retail sales increased."
    }

    assert not is_relevant_company_article(
        article,
        "TCS.NS",
        "Tata Consultancy Services"
    )


@patch("app.agents.news_agent.get_yahoo_company_news")
@patch("app.agents.news_agent.get_market_news")
def test_yahoo_news_integration(mock_market, mock_yahoo):

    mock_market.return_value = []

    mock_yahoo.return_value = [
        {
            "headline": "TCS reports strong profit growth",
            "summary": "Positive quarterly results.",
            "source": "Yahoo Finance",
            "url": "https://example.com/tcs",
            "published_at": 1795957201
        },
        {
            "headline": "Best Buy reports earnings",
            "summary": "Retail sales increased.",
            "source": "Yahoo Finance",
            "url": "https://example.com/bby",
            "published_at": 1795957201
        }
    ]

    result = analyze_news(
        "TCS.NS",
        "Tata Consultancy Services"
    )

    assert result["company_news_count"] == 1
    assert result["company_news"][0]["source"] == "Yahoo Finance"


@patch("app.agents.news_agent.get_yahoo_company_news")
@patch("app.agents.news_agent.get_market_news")
def test_duplicate_news(mock_market, mock_yahoo):

    article = {
        "headline": "TCS reports strong profit",
        "summary": "Quarterly results.",
        "source": "Test Source",
        "url": "https://example.com/tcs",
        "published_at": 1795957201
    }

    mock_market.return_value = [
        {
            **article,
            "related_symbols": "TCS"
        }
    ]

    mock_yahoo.return_value = [article]

    result = analyze_news(
        "TCS.NS",
        "Tata Consultancy Services"
    )

    assert result["company_news_count"] == 1


@patch("app.agents.news_agent.get_yahoo_company_news")
@patch("app.agents.news_agent.get_market_news")
def test_yahoo_failure_fallback(mock_market, mock_yahoo):

    mock_market.return_value = []
    mock_yahoo.side_effect = RuntimeError(
        "Yahoo Finance unavailable"
    )

    result = analyze_news(
        "TCS.NS",
        "Tata Consultancy Services"
    )

    assert result["status"] == "completed"
    assert result["company_news_count"] == 0
    assert result["market_news_count"] == 0
def test_financial_dispute_sentiment():
    result = classify_sentiment(
        "Reliance settles gas dispute for 1.8 billion dollars"
    )

    assert result["sentiment"] == "negative"


def test_financial_growth_sentiment():
    result = classify_sentiment(
        "Reliance reports record profit and revenue growth"
    )

    assert result["sentiment"] == "positive"


def test_weak_earnings_sentiment():
    result = classify_sentiment(
        "TCS shares fall after weak earnings"
    )

    assert result["sentiment"] == "negative"


def test_strong_earnings_sentiment():
    result = classify_sentiment(
        "Infosys shares rise after strong earnings"
    )

    assert result["sentiment"] == "positive"