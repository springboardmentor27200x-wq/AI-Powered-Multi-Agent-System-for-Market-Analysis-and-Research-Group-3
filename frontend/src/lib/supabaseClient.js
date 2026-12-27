import { createClient } from '@supabase/supabase-js'

// Supports new and legacy variable names
const supabaseUrl =
  import.meta.env.VITE_SUPABASE_URL ||
  import.meta.env.VITE_SUPABASE_PROJECT_URL ||
  ''

const supabaseKey =
  import.meta.env.VITE_SUPABASE_ANON_KEY ||
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ||
  import.meta.env.VITE_SUPABASE_KEY ||
  ''

export const supabase = supabaseUrl && supabaseKey
  ? createClient(supabaseUrl, supabaseKey)
  : null

export async function getActiveAccessToken() {
  if (supabase) {
    try {
      const { data } = await supabase.auth.getSession()
      const freshToken = data?.session?.access_token
      if (freshToken) {
        localStorage.setItem('stocksage_token', freshToken)
        return freshToken
      }
    } catch {
      // Fallback to stored token below
    }
  }
  return localStorage.getItem('stocksage_token') || null
}
