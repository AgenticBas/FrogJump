// Multiplayer configuration. Leave empty until the Supabase project exists:
// then the "Mehrspieler" menu shows a "not set up yet" notice (tests can use ?mp=local).
// The anon key is meant to be public; access is limited to Realtime channels.
window.FJ_CONFIG = {
  supabaseUrl: "",       // e.g. "https://abcdefghijklmnop.supabase.co"
  supabaseAnonKey: "",   // the "Publishable key" (sb_publishable_...) or the legacy anon key
};
