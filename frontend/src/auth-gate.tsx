import { Redirect, usePathname } from "expo-router";
import { useEffect } from "react";

import { post, useQ } from "@/src/api";

/** Redirects signed-out users to /login and records screen views (first-party analytics). */
export function useAuthGate() {
  const me = useQ<any>("/auth/me");
  const path = usePathname();
  useEffect(() => { if (me.data?.signed_in) post("/analytics/events", { name: "screen_view", screen: path }).catch(() => {}); }, [path, me.data?.signed_in]);
  if (me.data && !me.data.signed_in) return <Redirect href="/login" />;
  return null;
}
