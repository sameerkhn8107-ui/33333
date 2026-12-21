export const tog = (arr: string[], k: string) => (arr.includes(k) ? arr.filter((x) => x !== k) : [...arr, k]);
export const splitList = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);
export const INTEGRATIONS = [
  { key: "gmail", label: "Gmail" },
  { key: "googlecalendar", label: "Google Calendar" },
  { key: "notion", label: "Notion" },
  ...["browser", "github", "slack", "telegram", "tavily", "google_maps", "amadeus", "whatsapp", "zoom", "intercom", "sarvam", "supabase", "make", "flipkart_affiliate"]
    .map((k) => ({ key: k, label: k.replace("_", " ").replace(/^\w/, (c) => c.toUpperCase()) })),
];
export const LEVELS = [
  { key: "read_only", label: "Read-only" }, { key: "draft_only", label: "Draft-only" },
  { key: "approve", label: "Execute with approval" }, { key: "autonomous", label: "Limited autonomous" },
];
export const isDate = (s: string) => /^\d{4}-\d{2}-\d{2}$/.test(s) && !isNaN(new Date(s).getTime());
