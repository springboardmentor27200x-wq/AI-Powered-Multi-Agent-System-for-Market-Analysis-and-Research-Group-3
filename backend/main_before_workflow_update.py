
import yfinance as yf
import pandas as pd
import json

from backend.supervisor import create_research_workflow

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional

from database.db import SessionLocal, engine, Base
from database.models import (
    StockPrice,
    ResearchTask,
    AgentResult,
    SourceDocument,
    ResearchReport
)

from backend.financial_ratio import calculate_financial_ratios
from backend.technical_indicators import calculate_technical_indicators
from backend.fundamental_agent import analyze_fundamentals
from backend.technical_agent import analyze_technical_indicators
from backend.news_agent import get_stock_news
from backend.risk_agent import analyze_stock_risk
from backend.recommendation_agent import generate_recommendation


# Create database tables
Base.metadata.create_all(bind=engine)


# FastAPI application
app = FastAPI(
    title="Multi-Agent Stock Research Analyst",
    description="AI-powered stock research platform",
    version="1.0.0"
)


# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Home API
@app.get("/")
def home():
    return {
        "message": "Welcome to Multi-Agent Stock Research Analyst"
    }


# Health Check API
@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "message": "Backend is running successfully"
    }


# Fetch Stock Data
@app.get("/stock/{ticker}")
def get_stock_data(ticker: str):

    stock = yf.Ticker(ticker)
    data = stock.history(period="1y")

    if data.empty:
        raise HTTPException(
            status_code=404,
            detail="Stock data not found"
        )

    missing_values = int(data.isnull().sum().sum())
    duplicate_dates = int(data.index.duplicated().sum())

    price_columns = ["Open", "High", "Low", "Close"]

    invalid_prices = int(
        (data[price_columns] <= 0).any(axis=1).sum()
    )

    data = data.reset_index()
    data["Date"] = data["Date"].astype(str)
    data = data.astype(object).where(pd.notna(data), None)

    return {
        "ticker": ticker,
        "total_records": len(data),
        "validation": {
            "missing_values": missing_values,
            "duplicate_dates": duplicate_dates,
            "invalid_prices": invalid_prices
        },
        "data": data.to_dict(orient="records")
    }


# Save Stock Data in Database
@app.post("/save-stock/{ticker}")
def save_stock_data(ticker: str):

    stock = yf.Ticker(ticker)
    data = stock.history(period="1y")

    if data.empty:
        raise HTTPException(
            status_code=404,
            detail="Stock data not found"
        )

    db = SessionLocal()

    try:
        db.query(StockPrice).filter(
            StockPrice.ticker == ticker
        ).delete()

        for date, row in data.iterrows():

            record = StockPrice(
                ticker=ticker,
                date=str(date),
                open=float(row["Open"]) if pd.notna(row["Open"]) else None,
                high=float(row["High"]) if pd.notna(row["High"]) else None,
                low=float(row["Low"]) if pd.notna(row["Low"]) else None,
                close=float(row["Close"]) if pd.notna(row["Close"]) else None,
                volume=int(row["Volume"]) if pd.notna(row["Volume"]) else None
            )

            db.add(record)

        db.commit()

        return {
            "message": "Stock data saved successfully",
            "ticker": ticker,
            "saved_records": len(data)
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        db.close()


# Get Saved Stock Data
@app.get("/saved-stock/{ticker}")
def get_saved_stock(ticker: str):

    db = SessionLocal()

    try:
        records = db.query(StockPrice).filter(
            StockPrice.ticker == ticker
        ).all()

        return {
            "ticker": ticker,
            "total_records": len(records),
            "data": [
                {
                    "date": r.date,
                    "open": r.open,
                    "high": r.high,
                    "low": r.low,
                    "close": r.close,
                    "volume": r.volume
                }
                for r in records
            ]
        }

    finally:
        db.close()


# Fundamental Analysis Input
class FundamentalInput(BaseModel):

    current_assets: float
    current_liabilities: float
    total_debt: float
    total_equity: float
    net_income: float
    revenue: float
    shares_outstanding: Optional[float] = None


# Fundamental Analysis API
@app.post("/analyze/fundamental")
def fundamental_analysis(data: FundamentalInput):

    ratios = calculate_financial_ratios(
        current_assets=data.current_assets,
        current_liabilities=data.current_liabilities,
        total_debt=data.total_debt,
        total_equity=data.total_equity,
        net_income=data.net_income,
        revenue=data.revenue,
        shares_outstanding=data.shares_outstanding
    )

    result = analyze_fundamentals(ratios)

    return {
        "ticker": None,
        "ratios": ratios,
        "agent_result": result
    }


# Technical Analysis API
@app.get("/analyze/technical/{ticker}")
def technical_analysis(ticker: str):

    stock = yf.Ticker(ticker)
    data = stock.history(period="1y")

    if data.empty:
        raise HTTPException(
            status_code=404,
            detail="Stock data not found"
        )

    indicators = calculate_technical_indicators(data)
    result = analyze_technical_indicators(indicators)

    latest = indicators.iloc[-1]

    return {
        "ticker": ticker,
        "agent_result": result,
        "indicators": {
            "SMA_20": float(latest["SMA_20"]),
            "EMA_20": float(latest["EMA_20"]),
            "RSI": float(latest["RSI"]),
            "MACD": float(latest["MACD"]),
            "MACD_Signal": float(latest["MACD_Signal"]),
            "MACD_Histogram": float(latest["MACD_Histogram"])
        }
    }


# Risk Analysis API
@app.get("/analyze/risk/{ticker}")
def risk_analysis(ticker: str):

    stock = yf.Ticker(ticker)
    data = stock.history(period="1y")

    if data.empty:
        raise HTTPException(
            status_code=404,
            detail="Stock data not found"
        )

    result = analyze_stock_risk(data)

    return {
        "ticker": ticker,
        "agent_result": result
    }


# News Analysis API
@app.get("/analyze/news/{ticker}")
def news_analysis(ticker: str):

    result = get_stock_news(ticker)

    if result["status"] == "error":
        raise HTTPException(
            status_code=502,
            detail=result["message"]
        )

    return result


# Multi-Agent Orchestration API
@app.get("/analyze/all/{ticker}")
def analyze_all_agents(ticker: str):

    stock = yf.Ticker(ticker)
    data = stock.history(period="1y")

    if data.empty:
        raise HTTPException(
            status_code=404,
            detail="Stock data not found"
        )

    # Initialize results
    results = {}

    # 1. Technical Agent
    try:
        indicators = calculate_technical_indicators(data)
        results["technical"] = analyze_technical_indicators(indicators)

    except Exception as e:
        results["technical"] = {"error": str(e)}

    # 2. Risk Agent
    try:
        results["risk"] = analyze_stock_risk(data)

    except Exception as e:
        results["risk"] = {"error": str(e)}

    # 3. News Agent
    try:
        results["news"] = get_stock_news(ticker)

    except Exception as e:
        results["news"] = {"error": str(e)}

    # 4. Fundamental Agent
    try:
        info = stock.info

        current_assets = info.get("totalCurrentAssets")
        current_liabilities = info.get("totalCurrentLiabilities")
        total_debt = info.get("totalDebt")
        total_equity = info.get("stockholdersEquity")
        net_income = info.get("netIncomeToCommon")
        revenue = info.get("totalRevenue")
        shares = info.get("sharesOutstanding")

        required_values = [
            current_assets,
            current_liabilities,
            total_debt,
            total_equity,
            net_income,
            revenue
        ]

        if all(value is not None for value in required_values):

            ratios = calculate_financial_ratios(
                current_assets=float(current_assets),
                current_liabilities=float(current_liabilities),
                total_debt=float(total_debt),
                total_equity=float(total_equity),
                net_income=float(net_income),
                revenue=float(revenue),
                shares_outstanding=float(shares) if shares else None
            )

            results["fundamental"] = analyze_fundamentals(ratios)
            results["financial_ratios"] = ratios

        else:
            results["fundamental"] = {
                "message": "Required financial data is not available"
            }

    except Exception as e:
        results["fundamental"] = {"error": str(e)}

    # 5. Final Recommendation Agent
    recommendation = generate_recommendation(
        technical=results.get("technical", {}),
        fundamental=results.get("fundamental", {}),
        risk=results.get("risk", {}),
        news=results.get("news", {})
    )

    # Save all results in PostgreSQL
    db = SessionLocal()

    try:

        # Create Research Task
        task = ResearchTask(
            stock_symbol=ticker,
            status="Completed"
        )

        db.add(task)
        db.flush()

        # Save Agent Results
        for agent_name, agent_result in results.items():

            agent_record = AgentResult(
                task_id=task.id,
                agent_name=agent_name,
                result=json.dumps(agent_result, default=str)
            )

            db.add(agent_record)

        # Save News Sources
        news_items = results.get("news", {}).get("news", [])

        for item in news_items:

            source_record = SourceDocument(
                task_id=task.id,
                source_name=item.get("title", "Unknown Source"),
                source_url=item.get("source_link", "")
            )

            db.add(source_record)

        # Save Final Recommendation
        recommendation_record = AgentResult(
            task_id=task.id,
            agent_name="Final Recommendation",
            result=json.dumps(recommendation, default=str)
        )

        db.add(recommendation_record)

        # Save Research Report
        report_data = {
            "ticker": ticker,
            "agents": results,
            "final_recommendation": recommendation
        }

        report_record = ResearchReport(
            task_id=task.id,
            report_content=json.dumps(report_data, default=str)
        )

        db.add(report_record)

        # Commit all database records
        db.commit()

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        db.close()

    return {
        "ticker": ticker,
        "message": "Multi-Agent Analysis Completed",
        "agents": results,
        "final_recommendation": recommendation
    }


# Multi-Agent Workflow API
@app.get("/analyze/workflow/{ticker}")
def analyze_workflow(ticker: str):

    try:
        stock = yf.Ticker(ticker)

        stock_data = stock.history(period="1y")

        if stock_data.empty:
            raise HTTPException(
                status_code=404,
                detail="Stock data not found"
            )

        info = stock.info

        ratios = calculate_financial_ratios(
            current_assets=info.get("totalCurrentAssets") or 0,
            current_liabilities=info.get("currentLiabilities") or 0,
            total_debt=info.get("totalDebt") or 0,
            total_equity=info.get("totalStockholderEquity") or 0,
            net_income=info.get("netIncomeToCommon") or 0,
            revenue=info.get("totalRevenue") or 0
        )

        workflow = create_research_workflow()

        result = workflow.invoke({
            "symbol": ticker,
            "stock_data": stock_data,
            "ratios": ratios,
            "errors": []
        })

        return {
            "symbol": ticker,
            "fundamental": result.get("fundamental_result"),
            "technical": result.get("technical_result"),
            "news": result.get("news_result"),
            "risk": result.get("risk_result"),
            "recommendation": result.get("recommendation"),
            "errors": result.get("errors", [])
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
