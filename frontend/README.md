# React + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend using TypeScript with type-aware lint rules enabled. Check out the [TS template](https://github.com/vitejs/vite/tree/main/packages/create-vite/template-react-ts) for information on how to integrate TypeScript and [`typescript-eslint`](https://typescript-eslint.io) in your project.

# Multi-Agent Stock Research Analyst

## Project Overview
Multi-Agent Stock Research Analyst is a stock research platform designed to retrieve, validate, visualize, and store historical stock market data.

The project uses React for the frontend, FastAPI for the backend, and SQLite for database storage.

## Features
- Search stocks using stock symbols.
- Retrieve historical stock market data.
- Validate missing values, duplicate dates, and invalid prices.
- Visualize stock closing prices using line charts.
- Save stock data in an SQLite database.
- View previously saved stock records.

## Technologies Used
- Python
- FastAPI
- React.js
- JavaScript
- SQLite
- SQLAlchemy
- Yahoo Finance (yfinance)
- Recharts

## Project Structure

    MultiAgentStockResearch/
    ├── backend/
    │   └── main.py
    ├── frontend/
    │   └── src/
    │       ├── App.jsx
    │       └── App.css
    ├── database/
    │   ├── db.py
    │   ├── models.py
    │   └── stock_research.db
    ├── requirements.txt
    └── README.md

## Installation and Setup

### 1. Clone the repository
    git clone <your-repository-url>

### 2. Install backend dependencies
    python -m pip install -r requirements.txt

### 3. Start the backend
    uvicorn backend.main:app --reload

Backend URL:
http://127.0.0.1:8000

API Documentation:
http://127.0.0.1:8000/docs

### 4. Start the frontend

Open another terminal:

    cd frontend
    npm install
    npm run dev

Frontend URL:
http://localhost:5173

## Database
SQLite is used for storing stock market information.

The database includes tables for:
- Users
- Research Tasks
- Agent Results
- Source Documents
- Research Reports
- Saved Stocks
- Stock Prices

## API Endpoints

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | / | Welcome message |
| GET | /health | Backend health check |
| GET | /stock/{ticker} | Retrieve stock data |
| POST | /save-stock/{ticker} | Save stock data |
| GET | /saved-stock/{ticker} | View saved stock data |

## Current Development Status
The initial platform, stock data retrieval, validation, visualization, and database integration are implemented.

Advanced multi-agent research functionality is planned for future development.

## Note
Stock data is retrieved through the yfinance library. Data availability depends on Yahoo Finance services.