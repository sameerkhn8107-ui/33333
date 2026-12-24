import * as Linking from "expo-linking";
import { Redirect, useRouter } from "expo-router";
import * as WebBrowser from "expo-web-browser";
import { useEffect, useState } from "react";
import { Platform, Text, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useQueryClient } from "@tanstack/react-query";

import { api, post, setToken, useQ } from "@/src/api";
import { F, makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Field, TextTabs, useText } from "@/src/ui";

WebBrowser.maybeCompleteAuthSession();

/** Per-user Google Workspace connection (Gmail, Drive, Sheets, Docs, Calendar) — separate from sign-in. */
export async function googleFlow(mode: "connect", wsToken = "") {
  const redirect = Platform.OS === "web" ? `${window.location.origin}/login` : Linking.createURL("/login");
  const r = await api<{ url: string }>(`/auth/google/start?mode=${mode}&redirect=${encodeURIComponent(redirect)}&ws_token=${encodeURIComponent(wsToken)}`);
  if (Platform.OS === "web") { window.location.href = r.url; return null; }
  const res = await WebBrowser.openAuthSessionAsync(r.url, redirect);
  if (res.type !== "success") return null;
  return Linking.parse(res.url).queryParams ?? null;
}

const sentSessions = new Set<string>();
const sessionIdFrom = (url?: string | null) => {
  const m = url?.match(/[?#&]session_id=([^&#]+)/);
  return m ? decodeURIComponent(m[1]) : null;
};

export default function Login() {
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const qc = useQueryClient();
  const me = useQ<any>("/auth/me");
  const [mode, setMode] = useState("login");
  const [f, setF] = useState({ email: "", password: "", name: "" });
  const [busy, setBusy] = useState(false);
  const [gBusy, setGBusy] = useState(false);

  const done = async (token: string) => { await setToken(token); await qc.invalidateQueries(); router.replace("/home"); };

  const exchange = async (sid: string) => {
    if (sentSessions.has(sid)) return;
    sentSessions.add(sid);
    setGBusy(true);
    try {
      const r = await post("/auth/session", { session_id: sid });
      if (Platform.OS === "web") {
        const u = new URL(window.location.href);
        u.searchParams.delete("session_id");
        u.hash = u.hash.replace(/session_id=[^&]*&?/, "").replace(/^#$/, "");
        window.history.replaceState(window.history.state, "", u.pathname + u.search + u.hash);
      }
      await done(r.token);
    } catch (e: any) { toast.show(e.message || "Google sign-in failed", "error"); } finally { setGBusy(false); }
  };

  useEffect(() => {
    if (Platform.OS === "web") {
      const sid = sessionIdFrom(window.location.hash) || sessionIdFrom(window.location.search);
      if (sid) { exchange(sid); return; }
      const q = new URLSearchParams(window.location.search);
      if (q.get("connected")) { window.history.replaceState(window.history.state, "", "/login"); router.replace("/apps"); }
      return;
    }
    Linking.getInitialURL().then((u) => { const sid = sessionIdFrom(u); if (sid) exchange(sid); });
    const sub = Linking.addEventListener("url", (e) => { const sid = sessionIdFrom(e.url); if (sid) exchange(sid); });
    return () => sub.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (me.data?.signed_in) return <Redirect href="/home" />;

  const submit = async () => {
    setBusy(true);
    try {
      const r = await post(mode === "login" ? "/auth/login" : "/auth/register", mode === "login" ? { email: f.email, password: f.password } : f);
      await done(r.token);
    } catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); }
  };

  const google = async () => {
    const redirect = Platform.OS === "web" ? `${window.location.origin}/login` : Linking.createURL("/login");
    const authUrl = `https://auth.emergentagent.com/?redirect=${encodeURIComponent(redirect)}`;
    if (Platform.OS === "web") { window.location.href = authUrl; return; }
    let captured: string | null = null;
    const sub = Linking.addEventListener("url", (e) => { captured = e.url; });
    try {
      const res = await WebBrowser.openAuthSessionAsync(authUrl, redirect);
      const url = (res.type === "success" ? res.url : null) || captured || (await Linking.getInitialURL());
      const sid = sessionIdFrom(url);
      if (sid) await exchange(sid);
    } catch (e: any) { toast.show(e.message, "error"); } finally { sub.remove(); }
  };

  return (
    <KeyboardAwareScrollView contentContainerStyle={s.root} keyboardShouldPersistTaps="handled">
      <View style={s.logo}><Text style={s.logoT}>T</Text></View>
      <Text style={[t.h1, { textAlign: "center" }]}>TEAMLO AI</Text>
      <Text style={[t.muted, { textAlign: "center" }]}>Your personal and business AI operating system</Text>
      <Card style={{ gap: 12, width: "100%", maxWidth: 420 }}>
        <TextTabs items={[{ key: "login", label: "Sign in" }, { key: "register", label: "Create account" }]} value={mode} onChange={setMode} testIDPrefix="auth-mode" />
        {mode === "register" && <Field label="Name" value={f.name} onChangeText={(v) => setF({ ...f, name: v })} testID="auth-name-input" />}
        <Field label="Email" value={f.email} onChangeText={(v) => setF({ ...f, email: v.trim() })} keyboardType="email-address" testID="auth-email-input" />
        <Field label="Password" value={f.password} onChangeText={(v) => setF({ ...f, password: v })} secure testID="auth-password-input" />
        {mode === "register" && <Text style={t.small}>At least 8 characters. Your existing data on this device moves into your new account.</Text>}
        <Btn label={mode === "login" ? "Sign in" : "Create account"} loading={busy} onPress={submit} testID="auth-submit-button" />
        <Btn variant="light" icon="user-check" label={mode === "login" ? "Sign in with Google" : "Sign up with Google"} loading={gBusy} onPress={google} testID="auth-google-button" />
        <Text style={t.small}>You stay signed in on this device for 30 days of inactivity, or until you sign out.</Text>
        <Text style={t.small} onPress={() => router.push("/privacy")}>By continuing you agree to the Terms and Privacy Policy.</Text>
      </Card>
    </KeyboardAwareScrollView>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flexGrow: 1, alignItems: "center", justifyContent: "center", padding: 24, gap: 14, backgroundColor: c.surface },
  logo: { width: 64, height: 64, borderRadius: 20, backgroundColor: c.brandPrimary, alignItems: "center", justifyContent: "center" },
  logoT: { fontFamily: F.semibold, fontSize: 32, color: c.onBrandPrimary },
}));
