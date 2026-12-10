import { createClient } from "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.49.4/+esm";

let _clientPromise = null;

export async function getSupabase() {
  if (!_clientPromise) {
    _clientPromise = (async () => {
      const res = await fetch("/api/config");
      if (!res.ok) {
        throw new Error("Could not load Supabase configuration from /api/config.");
      }
      const { supabaseUrl, supabasePublishableKey } = await res.json();
      if (!supabaseUrl || !supabasePublishableKey) {
        throw new Error("Supabase URL or publishable key is missing.");
      }
      return createClient(supabaseUrl, supabasePublishableKey, {
        auth: {
          persistSession: true,
          autoRefreshToken: true,
          detectSessionInUrl: true,
        },
      });
    })();
  }
  return _clientPromise;
}

export async function getSessionUser() {
  const supabase = await getSupabase();
  const { data: sessionData } = await supabase.auth.getSession();
  if (!sessionData?.session) return null;
  const { data: userData, error } = await supabase.auth.getUser();
  if (error) return null;
  return userData?.user ?? null;
}

export async function saveAnalysisHistory(result) {
  const supabase = await getSupabase();
  const user = await getSessionUser();
  if (!user) return { saved: false, reason: "Not signed in" };

  const preview = (result.cleaned_text || "").trim().slice(0, 280);
  if (!preview) return { saved: false, reason: "Empty input" };

  const row = {
    user_id: user.id,
    input_preview: preview,
    domain: result.domain,
    label: result.label,
    polarity: result.polarity,
    confidence: result.confidence,
    subjectivity: result.subjectivity,
    objectivity_label: result.objectivity_label,
    sarcasm_detected: Boolean(result.sarcasm_detected),
    is_mixed: Boolean(result.is_mixed),
    word_count: result.word_count || 0,
    chunk_count: result.chunk_count || 1,
    aspects: result.aspects || {},
    languages: result.languages || ["en"],
  };

  const { data, error } = await supabase
    .from("sentiment_analyses")
    .insert(row)
    .select()
    .single();

  if (error) throw error;
  return { saved: true, data };
}

export async function fetchAnalysisHistory(limit = 30) {
  const supabase = await getSupabase();
  const user = await getSessionUser();
  if (!user) return [];

  const { data, error } = await supabase
    .from("sentiment_analyses")
    .select("*")
    .order("created_at", { ascending: false })
    .limit(limit);

  if (error) throw error;
  return data || [];
}

export async function deleteAnalysisHistory(id) {
  const supabase = await getSupabase();
  const { error } = await supabase
    .from("sentiment_analyses")
    .delete()
    .eq("id", id);

  if (error) throw error;
}
