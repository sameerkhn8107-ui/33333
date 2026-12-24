import * as Linking from "expo-linking";
import { useRouter } from "expo-router";
import * as WebBrowser from "expo-web-browser";
import { useState } from "react";
import { Platform, Text, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useQueryClient } from "@tanstack/react-query";

import { api, post, setToken } from "@/src/api";
import { F, makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Field, TextTabs, useText } from "@/src/ui";

export async function googleFlow(mode: "signin" | "connect", wsToken = "") {
  const redirect = Platform.OS === "web" ? `${window.location.origin}/login` : Linking.createURL("/login");
  const r = await api<{ url: string }>(`/auth/google/start?mode=${mode}&redirect=${encodeURIComponent(redirect)}&ws_token=${encodeURIComponent(wsToken)}`);
  if (Platform.OS === "web") { window.location.href = r.url; return null; }
  const res = await WebBrowser.openAuthSessionAsync(r.url, redirect);
  if (res.type !== "success") return null;
  return Linking.parse(res.url).queryParams ?? null;
}

export default function Login() {
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const qc = useQueryClient();
  const [mode, setMode] = useState("login");
  const [f, setF] = useState({ email: "", password: "", name: "" });
  const [busy, setBusy] = useState(false);
  const done = async (token: string) => { await setToken(token); await qc.invalidateQueries(); router.replace("/home"); };
  if (Platform.OS === "web" && typeof window !== "undefined") {
    const q = new URLSearchParams(window.location.search);
    const tok = q.get("token");
    if (tok) { window.history.replaceState({}, "", "/login"); done(tok); }
    else if (q.get("connected")) { window.history.replaceState({}, "", "/login"); router.replace("/apps"); }
  }
  const submit = async () => {
    setBusy(true);
    try {
      const r = await post(mode === "login" ? "/auth/login" : "/auth/register", mode === "login" ? { email: f.email, password: f.password } : f);
      await done(r.token);
    } catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); }
  };
  const google = async () => {
    try { const p: any = await googleFlow("signin"); if (p?.token) await done(String(p.token)); else if (p?.error) toast.show(`Google sign-in failed: ${p.error}`, "error"); }
    catch (e: any) { toast.show(e.message, "error"); }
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
        <Btn variant="light" icon="user-check" label="Continue with Google" onPress={google} testID="auth-google-button" />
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
