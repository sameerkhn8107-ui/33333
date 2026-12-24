import { Redirect, usePathname } from "expo-router";
import { useEffect } from "react";
import { ActivityIndicator, View } from "react-native";

import { post, useQ } from "@/src/api";
import { syncPushIfGranted } from "@/src/push";
import { useTheme } from "@/src/theme";

/** Persistent session gate: a saved, unexpired session opens straight into the app; otherwise /login.
 *  Also records screen views (first-party analytics) and refreshes the push token. */
export function useAuthGate() {
  const me = useQ<any>("/auth/me");
  const path = usePathname();
  const { colors } = useTheme();
  const signedIn = !!me.data?.signed_in;
  useEffect(() => { if (signedIn) post("/analytics/events", { name: "screen_view", screen: path }).catch(() => {}); }, [path, signedIn]);
  useEffect(() => { if (signedIn) syncPushIfGranted(); }, [signedIn]);
  if (me.isLoading) return <View testID="auth-loading" style={{ flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.surface }}><ActivityIndicator color={colors.onSurface} /></View>;
  if (me.data && !signedIn) return <Redirect href="/login" />;
  return null;
}
