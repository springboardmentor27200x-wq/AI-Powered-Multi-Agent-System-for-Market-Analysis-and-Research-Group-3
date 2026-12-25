PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS research_tasks (
    task_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    ticker TEXT NOT NULL,
    market TEXT NOT NULL,
    requested_period TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS agent_results (
    result_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    agent_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    output_json TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES research_tasks(task_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS source_documents (
    source_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    source_type TEXT NOT NULL,
    title TEXT,
    source_url TEXT,
    published_at TEXT,
    retrieved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    content_hash TEXT,
    FOREIGN KEY (task_id) REFERENCES research_tasks(task_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS research_reports (
    report_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    report_content TEXT NOT NULL,
    summary TEXT,
    limitations TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES research_tasks(task_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS saved_stocks (
    user_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, symbol),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    session_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS anomaly_events (
    anomaly_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
    symbol TEXT NOT NULL,
    event_date TEXT NOT NULL,
    anomaly_type TEXT NOT NULL CHECK (anomaly_type IN ('price_movement', 'volume', 'volatility')),
    severity TEXT NOT NULL CHECK (severity IN ('low', 'moderate', 'high')),
    observed_value REAL NOT NULL,
    expected_value REAL NOT NULL,
    z_score REAL NOT NULL,
    explanation TEXT NOT NULL,
    context_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (task_id, symbol, event_date, anomaly_type)
);

CREATE TABLE IF NOT EXISTS simulation_scenarios (
    scenario_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    task_id INTEGER REFERENCES research_tasks(task_id) ON DELETE SET NULL,
    symbol TEXT NOT NULL,
    scenario_name TEXT NOT NULL,
    baseline_json TEXT NOT NULL,
    inputs_json TEXT NOT NULL,
    output_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS company_relationships (
    relationship_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
    source_symbol TEXT NOT NULL,
    target TEXT NOT NULL,
    relationship_type TEXT NOT NULL CHECK (relationship_type IN ('same_industry', 'same_sector', 'shared_news')),
    confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    evidence_json TEXT NOT NULL DEFAULT '[]',
    explanation TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (task_id, source_symbol, target, relationship_type)
);

CREATE TABLE IF NOT EXISTS evidence_records (
    evidence_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
    subject_type TEXT NOT NULL CHECK (subject_type IN ('fact', 'calculation', 'interpretation', 'hypothesis')),
    subject TEXT NOT NULL,
    statement TEXT NOT NULL,
    source_json TEXT,
    retrieved_at TEXT NOT NULL,
    supporting_json TEXT NOT NULL DEFAULT '[]',
    contradictory_json TEXT NOT NULL DEFAULT '[]',
    confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    freshness TEXT NOT NULL CHECK (freshness IN ('current', 'stale', 'unknown')),
    verification_status TEXT NOT NULL CHECK (verification_status IN ('source_linked', 'calculated', 'interpretation', 'unverified')),
    content_hash TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (task_id, subject_type, subject)
);

CREATE TABLE IF NOT EXISTS prediction_history (
    prediction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    symbol TEXT NOT NULL,
    signal TEXT NOT NULL CHECK (signal IN ('Bullish', 'Bearish', 'Neutral', 'Insufficient data')),
    signal_date TEXT NOT NULL,
    baseline_price REAL NOT NULL CHECK (baseline_price >= 0),
    horizon_sessions INTEGER NOT NULL CHECK (horizon_sessions > 0),
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (task_id, symbol)
);

CREATE TABLE IF NOT EXISTS prediction_evaluations (
    evaluation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    prediction_id INTEGER NOT NULL UNIQUE REFERENCES prediction_history(prediction_id) ON DELETE CASCADE,
    actual_date TEXT NOT NULL,
    actual_price REAL NOT NULL CHECK (actual_price >= 0),
    actual_return REAL NOT NULL,
    direction_correct INTEGER CHECK (direction_correct IN (0, 1)),
    evaluated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS company_timeline_events (
    timeline_event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
    symbol TEXT NOT NULL,
    event_date TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('price', 'financial_result', 'news', 'anomaly', 'risk')),
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    evidence_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (task_id, event_type, event_date, title)
);

CREATE TABLE IF NOT EXISTS user_research_preferences (
    user_id INTEGER PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    investment_horizon TEXT NOT NULL DEFAULT 'medium' CHECK (investment_horizon IN ('short', 'medium', 'long')),
    risk_tolerance TEXT NOT NULL DEFAULT 'moderate' CHECK (risk_tolerance IN ('low', 'moderate', 'high')),
    preferred_sectors_json TEXT NOT NULL DEFAULT '[]',
    saved_stocks_json TEXT NOT NULL DEFAULT '[]',
    research_preferences_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_anomaly_events_symbol_date ON anomaly_events(symbol, event_date DESC);
CREATE INDEX IF NOT EXISTS idx_scenarios_user_created ON simulation_scenarios(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_relationships_symbol ON company_relationships(source_symbol, target);
CREATE INDEX IF NOT EXISTS idx_evidence_task_freshness ON evidence_records(task_id, freshness, retrieved_at DESC);
CREATE INDEX IF NOT EXISTS idx_predictions_user_symbol ON prediction_history(user_id, symbol, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_timeline_symbol_date ON company_timeline_events(symbol, event_date DESC);