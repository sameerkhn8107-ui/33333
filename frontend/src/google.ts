import * as Linking from "expo-linking";
import * as WebBrowser from "expo-web-browser";
import { Platform } from "react-native";

import { api } from "@/src/api";

WebBrowser.maybeCompleteAuthSession();

/** Per-installation Google Workspace connection (Gmail, Drive, Sheets, Docs, Calendar, YouTube, Classroom). */
export async function googleFlow(mode: "connect", wsToken = "") {
  const redirect = Platform.OS === "web" ? `${window.location.origin}/apps` : Linking.createURL("/apps");
  const r = await api<{ url: string }>(`/auth/google/start?mode=${mode}&redirect=${encodeURIComponent(redirect)}&ws_token=${encodeURIComponent(wsToken)}`);
  if (Platform.OS === "web") { window.location.href = r.url; return null; }
  const res = await WebBrowser.openAuthSessionAsync(r.url, redirect);
  if (res.type !== "success") return null;
  return Linking.parse(res.url).queryParams ?? null;
}
