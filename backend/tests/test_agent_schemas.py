
from app.agents.fundamental_agent import generate_fundamental_analysis
from app.agents.technical_agent import generate_technical_analysis
from app.agents.news_agent import analyze_news
from app.agents.risk_agent import generate_risk_analysis

from app.schemas.fundamental_schema import FundamentalAnalysisOutput
from app.schemas.technical_schema import TechnicalAnalysisOutput
from app.schemas.news_schema import NewsAnalysisOutput
from app.schemas.risk_schema import RiskAnalysisOutput


def test_fundamental_output_schema():
    result = generate_fundamental_analysis("RELIANCE.NS")
    validated = FundamentalAnalysisOutput.model_validate(result)
    assert validated.status == "completed"


def test_technical_output_schema():
    result = generate_technical_analysis("RELIANCE.NS")
    validated = TechnicalAnalysisOutput.model_validate(result)
    assert validated.status == "completed"


def test_news_output_schema():
    result = analyze_news("RELIANCE.NS")
    validated = NewsAnalysisOutput.model_validate(result)
    assert validated.status == "completed"


def test_risk_output_schema():
    result = generate_risk_analysis("RELIANCE.NS")
    validated = RiskAnalysisOutput.model_validate(result)
    assert validated.status == "completed"
