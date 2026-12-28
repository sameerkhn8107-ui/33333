import { usePathname } from "expo-router";
import { useEffect } from "react";

import { post } from "@/src/api";
import { syncPushIfGranted } from "@/src/push";

/** TEAMLO AI opens straight into the app (private workspace per installation, no sign-in).
 *  Records screen views (first-party analytics) and refreshes the push token. */
export function useAuthGate() {
  const path = usePathname();
  useEffect(() => { post("/analytics/events", { name: "screen_view", screen: path }).catch(() => {}); }, [path]);
  useEffect(() => { syncPushIfGranted(); }, []);
  return null;
}
