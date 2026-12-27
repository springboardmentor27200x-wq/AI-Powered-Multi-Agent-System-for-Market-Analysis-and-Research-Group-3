-- Store hashed admin password in PostgreSQL and expose SECURITY DEFINER RPC check
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;

CREATE TABLE IF NOT EXISTS public.admin_settings (
    key TEXT PRIMARY KEY,
    value_hash TEXT NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE public.admin_settings ENABLE ROW LEVEL SECURITY;

-- Seed default project admin password ('stocksage-admin') using bcrypt in extensions schema
INSERT INTO public.admin_settings (key, value_hash)
VALUES ('admin_password_hash', extensions.crypt('stocksage-admin', extensions.gen_salt('bf')))
ON CONFLICT (key) DO NOTHING;

CREATE OR REPLACE FUNCTION public.verify_admin_password(candidate TEXT)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, extensions
AS $$
DECLARE
    stored_hash TEXT;
BEGIN
    SELECT value_hash INTO stored_hash
    FROM public.admin_settings
    WHERE key = 'admin_password_hash';

    IF stored_hash IS NULL OR candidate IS NULL THEN
        RETURN FALSE;
    END IF;

    RETURN extensions.crypt(candidate, stored_hash) = stored_hash;
END;
$$;

GRANT EXECUTE ON FUNCTION public.verify_admin_password(TEXT) TO anon, authenticated, service_role;
