-- Admin session table and SECURITY DEFINER RPCs for the Admin dashboard

CREATE TABLE IF NOT EXISTS public.admin_sessions (
    token TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);

ALTER TABLE public.admin_sessions ENABLE ROW LEVEL SECURITY;

CREATE OR REPLACE FUNCTION public._require_admin_session(p_token TEXT)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, extensions
AS $$
BEGIN
    DELETE FROM public.admin_sessions WHERE expires_at <= NOW();

    IF p_token IS NULL OR NOT EXISTS (
        SELECT 1 FROM public.admin_sessions
        WHERE token = p_token AND expires_at > NOW()
    ) THEN
        RAISE EXCEPTION 'Invalid or expired admin session' USING ERRCODE = '42501';
    END IF;
END;
$$;

REVOKE ALL ON FUNCTION public._require_admin_session(TEXT) FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.admin_create_session(candidate TEXT)
RETURNS TEXT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, extensions
AS $$
DECLARE
    new_token TEXT;
BEGIN
    DELETE FROM public.admin_sessions WHERE expires_at <= NOW();

    IF NOT public.verify_admin_password(candidate) THEN
        RETURN NULL;
    END IF;

    new_token := encode(extensions.gen_random_bytes(32), 'hex');
    INSERT INTO public.admin_sessions (token, expires_at)
    VALUES (new_token, NOW() + INTERVAL '8 hours');

    RETURN new_token;
END;
$$;

CREATE OR REPLACE FUNCTION public.admin_delete_session(p_token TEXT)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, extensions
AS $$
BEGIN
    DELETE FROM public.admin_sessions WHERE token = p_token;
    RETURN TRUE;
END;
$$;

CREATE OR REPLACE FUNCTION public.admin_get_overview(p_token TEXT)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth, extensions
AS $$
DECLARE
    result JSONB;
BEGIN
    PERFORM public._require_admin_session(p_token);

    SELECT jsonb_build_object(
        'total_users', (SELECT COUNT(*) FROM auth.users),
        'total_tasks', (SELECT COUNT(*) FROM public.research_tasks),
        'completed_tasks', (SELECT COUNT(*) FROM public.research_tasks WHERE status = 'completed'),
        'failed_tasks', (SELECT COUNT(*) FROM public.research_tasks WHERE status = 'failed'),
        'total_reports', (SELECT COUNT(*) FROM public.research_reports),
        'total_saved_stocks', (SELECT COUNT(*) FROM public.saved_stocks),
        'total_sources', (SELECT COUNT(*) FROM public.source_documents),
        'avg_run_ms', COALESCE(
            (
                SELECT ROUND(AVG(execution_time_ms))::INT
                FROM public.agent_results
                WHERE agent_name = 'supervisor' AND execution_time_ms > 0
            ),
            0
        ),
        'top_tickers', COALESCE(
            (
                SELECT jsonb_agg(row_to_json(t))
                FROM (
                    SELECT ticker_symbol, COUNT(*)::INT AS count
                    FROM public.research_tasks
                    GROUP BY ticker_symbol
                    ORDER BY count DESC, ticker_symbol ASC
                    LIMIT 6
                ) t
            ),
            '[]'::jsonb
        ),
        'recommendations', COALESCE(
            (
                SELECT jsonb_object_agg(recommendation, cnt)
                FROM (
                    SELECT recommendation, COUNT(*)::INT AS cnt
                    FROM public.research_reports
                    WHERE recommendation IS NOT NULL
                    GROUP BY recommendation
                ) r
            ),
            '{}'::jsonb
        ),
        'users', COALESCE(
            (
                SELECT jsonb_agg(row_to_json(usr) ORDER BY usr.last_active_at DESC NULLS LAST, usr.created_at DESC)
                FROM (
                    SELECT
                        u.id,
                        COALESCE(
                            NULLIF(BTRIM(p.display_name), ''),
                            NULLIF(BTRIM(u.raw_user_meta_data->>'full_name'), ''),
                            NULLIF(BTRIM(u.raw_user_meta_data->>'name'), ''),
                            split_part(u.email, '@', 1)
                        ) AS name,
                        u.email,
                        u.created_at,
                        u.last_sign_in_at,
                        (SELECT COUNT(*)::INT FROM public.research_tasks rt WHERE rt.user_id = u.id) AS task_count,
                        (SELECT COUNT(*)::INT FROM public.saved_stocks ss WHERE ss.user_id = u.id) AS saved_count,
                        GREATEST(
                            u.last_sign_in_at,
                            (SELECT MAX(rt.created_at) FROM public.research_tasks rt WHERE rt.user_id = u.id),
                            (SELECT MAX(ss.created_at) FROM public.saved_stocks ss WHERE ss.user_id = u.id)
                        ) AS last_active_at
                    FROM auth.users u
                    LEFT JOIN public.profiles p ON p.id = u.id
                ) usr
            ),
            '[]'::jsonb
        )
    ) INTO result;

    RETURN result;
END;
$$;

CREATE OR REPLACE FUNCTION public.admin_get_user_detail(p_token TEXT, p_user_id UUID)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth, extensions
AS $$
DECLARE
    result JSONB;
BEGIN
    PERFORM public._require_admin_session(p_token);

    IF NOT EXISTS (SELECT 1 FROM auth.users WHERE id = p_user_id) THEN
        RETURN NULL;
    END IF;

    SELECT jsonb_build_object(
        'user', (
            SELECT jsonb_build_object(
                'id', u.id,
                'name', COALESCE(
                    NULLIF(BTRIM(p.display_name), ''),
                    NULLIF(BTRIM(u.raw_user_meta_data->>'full_name'), ''),
                    NULLIF(BTRIM(u.raw_user_meta_data->>'name'), ''),
                    split_part(u.email, '@', 1)
                ),
                'email', u.email,
                'preferred_market', COALESCE(p.preferred_market, 'NSE'),
                'created_at', u.created_at,
                'last_sign_in_at', u.last_sign_in_at
            )
            FROM auth.users u
            LEFT JOIN public.profiles p ON p.id = u.id
            WHERE u.id = p_user_id
        ),
        'saved_stocks', COALESCE(
            (
                SELECT jsonb_agg(row_to_json(ss) ORDER BY ss.created_at DESC)
                FROM (
                    SELECT ticker_symbol, company_name, created_at
                    FROM public.saved_stocks
                    WHERE user_id = p_user_id
                ) ss
            ),
            '[]'::jsonb
        ),
        'tasks', COALESCE(
            (
                SELECT jsonb_agg(row_to_json(t) ORDER BY t.created_at DESC)
                FROM (
                    SELECT
                        rt.id,
                        rt.ticker_symbol,
                        rt.yfinance_symbol,
                        rt.requested_period,
                        rt.status,
                        rt.created_at,
                        rt.completed_at,
                        rr.recommendation,
                        rr.confidence_score,
                        rr.summary,
                        (SELECT COUNT(*)::INT FROM public.source_documents sd WHERE sd.task_id = rt.id) AS source_count,
                        COALESCE(
                            (
                                SELECT jsonb_agg(
                                    jsonb_build_object(
                                        'agent_name', ar.agent_name,
                                        'status', ar.status,
                                        'execution_time_ms', ar.execution_time_ms
                                    ) ORDER BY ar.agent_name
                                )
                                FROM public.agent_results ar
                                WHERE ar.task_id = rt.id
                            ),
                            '[]'::jsonb
                        ) AS agents
                    FROM public.research_tasks rt
                    LEFT JOIN public.research_reports rr ON rr.task_id = rt.id
                    WHERE rt.user_id = p_user_id
                    ORDER BY rt.created_at DESC
                    LIMIT 50
                ) t
            ),
            '[]'::jsonb
        )
    ) INTO result;

    RETURN result;
END;
$$;

GRANT EXECUTE ON FUNCTION public.admin_create_session(TEXT) TO anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.admin_delete_session(TEXT) TO anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.admin_get_overview(TEXT) TO anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.admin_get_user_detail(TEXT, UUID) TO anon, authenticated, service_role;
