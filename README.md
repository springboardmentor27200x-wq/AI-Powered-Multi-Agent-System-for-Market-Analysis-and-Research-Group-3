\# Multi-Agent Stock Research Analyst



An AI-powered stock research platform that combines financial fundamentals, technical indicators, financial news, and risk analysis to generate structured research reports for NSE-listed companies.



\## Project Overview



The Multi-Agent Stock Research Analyst uses specialized AI agents to analyze different aspects of a stock and combine their findings into a unified research report.



The platform includes a React frontend and a FastAPI backend, with SQLite for data storage.



\## Key Features



\- User registration, login, and authentication.

\- Stock research for selected NSE-listed companies.

\- Historical stock price data and interactive charts.

\- Fundamental analysis using financial ratios.

\- Technical analysis using market indicators.

\- Financial news collection and analysis.

\- Risk assessment and risk classification.

\- Multi-agent research orchestration.

\- Research history and saved reports.

\- Support for multiple analysis periods.



\## Technology Stack



\### Frontend

\- React

\- Vite

\- JavaScript

\- Recharts

\- CSS



\### Backend

\- Python

\- FastAPI

\- SQLAlchemy

\- Pydantic

\- SQLite

\- LangGraph



\### Data Sources

\- Yahoo Finance through yfinance

\- Finnhub Financial News API



\## Supported Stocks



The initial NSE stock universe includes:



| Company | Ticker |

|---|---|

| Reliance Industries | RELIANCE.NS |

| Tata Consultancy Services | TCS.NS |

| HDFC Bank | HDFCBANK.NS |

| ICICI Bank | ICICIBANK.NS |

| Infosys | INFY.NS |

| State Bank of India | SBIN.NS |

| ITC | ITC.NS |

| Larsen \& Toubro | LT.NS |

| Bharti Airtel | BHARTIARTL.NS |

| Axis Bank | AXISBANK.NS |



Supported analysis periods: 1 month, 3 months, 6 months, 1 year, 2 years, and 5 years.



\## Project Structure



```text

Multi-Agent-Stock-Research-Analyst/

│

├── backend/

│   ├── app/

│   │   ├── agents/

│   │   ├── analysis/

│   │   ├── api/

│   │   ├── core/

│   │   ├── db/

│   │   ├── models/

│   │   ├── schemas/

│   │   ├── services/

│   │   ├── workflows/

│   │   ├── main.py

│   │   └── security.py

│   ├── tests/

│   ├── requirements.txt

│   └── .env.example

│

├── frontend/

│   ├── public/

│   ├── src/

│   ├── package.json

│   └── README.md

│

├── docs/

│   └── data\_sources.md

│

└── README.md

```



\## Installation and Setup



\### 1. Clone the repository



```bash

git clone YOUR\_GITHUB\_REPOSITORY\_URL

cd Multi-Agent-Stock-Research-Analyst

```



\### 2. Backend setup



```powershell

cd backend

python -m venv venv

.\\venv\\Scripts\\Activate.ps1

pip install -r requirements.txt

```



Configure the backend environment variables using a local `.env` file. Refer to `.env.example` for the required variable names. Do not commit API keys or secrets.



Start the backend:



```powershell

python -m uvicorn app.main:app --reload

```



Backend: http://localhost:8000



API documentation: http://localhost:8000/docs



\### 3. Frontend setup



Open another terminal:



```powershell

cd frontend

npm install

npm run dev

```



Frontend: http://localhost:5173



\## Testing



\### Backend tests



```powershell

cd backend

.\\venv\\Scripts\\Activate.ps1

python -m pytest -q

```



\### Frontend lint



```powershell

cd frontend

npm run lint

```



\### Frontend production build



```powershell

npm run build

```



\## Database



The application uses SQLite with SQLAlchemy ORM.



The database stores user accounts, research tasks, agent results, research reports, source documents, and saved stocks.



\## Important Notes



\- This project is developed for academic and educational purposes.

\- Stock research outputs are informational and should not be treated as investment recommendations.

\- Market data availability depends on the external data providers.

\- Keep API credentials in environment variables and never publish `.env` files.



\## Author



Developed as part of the Infosys Springboard Virtual Internship Program.



