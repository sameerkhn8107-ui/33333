import Constants from "expo-constants";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Linking, Platform, ScrollView, Switch, Text, View } from "react-native";
import { useQueryClient } from "@tanstack/react-query";

import { api, clearSession, post, put, useM, useQ, signOut } from "@/src/api";
import { loadThemePref, saveThemePref, ThemePref } from "@/src/prefs";
import { enablePush, pushPermission, PushState } from "@/src/push";
import { makeStyles, useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Field, Header, Options, Pill, Sheet, useBottomSpace, useText } from "@/src/ui";

function AccountSection() {
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const qc = useQueryClient();
  const me = useQ<any>("/auth/me");
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const remove = async () => {
    setBusy(true);
    try {
      await api("/auth/account", { method: "DELETE", body: { confirm: typed.trim() } });
      await clearSession();
      qc.clear();
      setOpen(false);
      router.replace("/login");
    } catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); }
  };
  const u = me.data?.user;
  return (
    <>
      <Text style={t.label}>Account</Text>
      <Card style={{ gap: 10 }} testID="settings-account">
        <Text style={t.h3}>{u?.name ?? "…"}</Text>
        <Text style={t.small}>{u?.email}{u?.google_sub ? " · Google" : ""}</Text>
        <Btn small variant="light" icon="shield" label="Security Center: devices & sessions" onPress={() => router.push("/security")} testID="settings-security" />
        <Btn small variant="light" icon="log-out" label="Sign out" testID="settings-signout" onPress={async () => { await signOut(); qc.clear(); router.replace("/login"); }} />
        <Btn small variant="danger" icon="user-x" label="Delete account" testID="settings-delete-account" onPress={() => { setTyped(""); setOpen(true); }} />
      </Card>
      <Sheet visible={open} onClose={() => setOpen(false)} title="Delete your account?">
        <Text style={t.muted}>This permanently deletes your TEAMLO AI account and all associated personal data: agents, chats, tasks, documents, files, finance records, habits, goals, companies, memories, Cloud Computer files, built apps, knowledge graph and connected-account tokens (your Google access is revoked). This cannot be undone.</Text>
        <Field label="Type DELETE to confirm" value={typed} onChangeText={setTyped} testID="settings-delete-input" />
        <Btn variant="danger" label="Permanently delete my account" loading={busy} disabled={typed.trim() !== "DELETE"} onPress={remove} testID="settings-delete-confirm" />
      </Sheet>
    </>
  );
}

function NotificationsSection({ enabled, onToggle }: { enabled: boolean; onToggle: (v: boolean) => void }) {
  const t = useText();
  const toast = useToast();
  const { colors } = useTheme();
  const [p, setP] = useState<PushState | null>(null);
  useEffect(() => { pushPermission().then(setP).catch(() => setP({ status: "unavailable", canAskAgain: false })); }, []);
  const turnOn = async () => {
    try { const r = await enablePush(); setP(r); toast.show(r.status === "granted" ? "Notifications on" : "Notifications not allowed", r.status === "granted" ? "success" : "error"); }
    catch (e: any) { toast.show(e.message, "error"); }
  };
  return (
    <>
      <Text style={t.label}>Phone notifications</Text>
      <Card style={{ gap: 10 }} testID="settings-push">
        <Text style={t.small}>Get alerted when an agent needs your approval, a run finishes or a budget is exceeded, even when TEAMLO AI is closed.</Text>
        {p?.status === "unavailable" && <Text style={t.small}>Available in the installed iPhone and Android app (not in the web preview or Expo Go).</Text>}
        {p?.status === "undetermined" && <Btn small icon="bell" label="Turn on notifications" onPress={turnOn} testID="settings-push-enable" />}
        {p?.status === "denied" && (p.canAskAgain
          ? <Btn small icon="bell" label="Allow notifications" onPress={turnOn} testID="settings-push-enable" />
          : <><Text style={t.small}>Notifications are blocked for TEAMLO AI in your phone settings.</Text><Btn small variant="light" icon="settings" label="Open Settings" onPress={() => Linking.openSettings()} testID="settings-push-open-settings" /></>)}
        {p?.status === "granted" && <Pill label="Allowed on this phone" t="success" />}
        <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
          <Text style={[t.h3, { flex: 1 }]}>Send me notifications</Text>
          <Switch testID="settings-push-switch" value={enabled} onValueChange={onToggle} trackColor={{ true: colors.brandPrimary, false: colors.borderStrong }} thumbColor={colors.surfaceSecondary} />
        </View>
        {Platform.OS !== "web" && p?.status === "granted" && <Btn small variant="light" label="Send test notification" onPress={() => post("/push/test").then(() => toast.show("Sent", "success")).catch((e) => toast.show(e.message, "error"))} />}
      </Card>
    </>
  );
}

export default function Settings() {
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const { colors } = useTheme();
  const bottom = useBottomSpace(false);
  const ws = useQ<any>("/workspace");
  const meta = useQ<any>("/meta");
  const [theme, setTheme] = useState<ThemePref>("system");
  const [confirm, setConfirm] = useState(false);
  const [st, setSt] = useState<any>(null);
  useEffect(() => { loadThemePref().then(setTheme); }, []);
  useEffect(() => { if (ws.data?.settings && !st) setSt(ws.data.settings); }, [ws.data, st]);
  const saveSt = useM((b: any) => put("/settings", b));
  const reset = useM(() => post("/workspace/reset"));
  const update = (patch: any) => {
    const next = { ...st, ...patch };
    setSt(next);
    saveSt.mutate(next, { onSuccess: () => toast.show("Settings saved"), onError: (e) => toast.show(e.message, "error") });
  };
  const sw = (v: boolean, on: (v: boolean) => void, id: string) => (
    <Switch testID={id} value={v} onValueChange={on} trackColor={{ true: colors.brandPrimary, false: colors.borderStrong }} thumbColor={colors.surfaceSecondary} />
  );

  return (
    <View style={s.root}>
      <Header title="Settings" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]}>
        <AccountSection />
        {st && <NotificationsSection enabled={st.push_enabled !== false} onToggle={(v) => update({ push_enabled: v })} />}
        <Text style={t.label}>Appearance</Text>
        <Card style={{ gap: 10 }}>
          <Text style={t.h3}>TEAMLO AI controls</Text>
          <Btn small variant="light" icon="cpu" label="AI models, fallback & usage" onPress={() => router.push("/models")} testID="settings-models" />
          <Btn small variant="light" icon="bar-chart-2" label="Admin dashboard" onPress={() => router.push("/admin")} testID="settings-admin" />
          <Btn small variant="light" icon="lock" label="Privacy, data export & terms" onPress={() => router.push("/privacy")} testID="settings-privacy" />
        </Card>
        <Card style={{ gap: 10 }}>
          <Text style={t.h3}>Theme</Text>
          <Options testIDPrefix="settings-theme" items={[{ key: "system", label: "System" }, { key: "light", label: "Light" }, { key: "dark", label: "Dark" }]} selected={[theme]}
            onToggle={(k) => { setTheme(k as ThemePref); saveThemePref(k as ThemePref); }} />
        </Card>

        <Text style={t.label}>AI model</Text>
        <Card style={s.between}>
          <View style={{ flex: 1 }}><Text style={t.h3}>{meta.data?.model ?? "Claude Sonnet 5.5"}</Text><Text style={t.small}>Used for planning, chat and every agent. Keys stay on the server.</Text></View>
          <Pill label="Active" t="success" />
        </Card>

        {st && <>
          <Text style={t.label}>Default agent settings</Text>
          <Card style={{ gap: 12 }}>
            <Text style={t.h3}>Default execution limit</Text>
            <Options testIDPrefix="settings-max-steps" items={[3, 5, 8, 12, 20].map((n) => ({ key: String(n), label: `${n} steps` }))} selected={[String(st.default_max_steps)]} onToggle={(k) => update({ default_max_steps: Number(k) })} />
            <View style={s.between}><View style={{ flex: 1 }}><Text style={t.h3}>Approve email drafts too</Text><Text style={t.small}>Ask before any agent creates a Gmail draft</Text></View>{sw(st.approve_drafts, (v) => update({ approve_drafts: v }), "settings-approve-drafts")}</View>
          </Card>
          <Text style={t.label}>Memory</Text>
          <Card style={s.between}>
            <View style={{ flex: 1 }}><Text style={t.h3}>Workspace memory</Text><Text style={t.small}>Let agents read saved memories as context</Text></View>
            {sw(st.memory_enabled, (v) => update({ memory_enabled: v }), "settings-memory-switch")}
          </Card>
        </>}

        <Text style={t.label}>Permissions & integrations</Text>
        <Card style={{ gap: 10 }}>
          <Text style={t.small}>Permissions are set per agent in the Agent Builder. Sending emails, creating events and writing Notion pages always require your approval.</Text>
          <View style={s.wrap}>{Object.values(meta.data?.permissions ?? {}).map((p: any) => <Pill key={p} label={p} t="neutral" />)}</View>
          <View style={s.wrap}>
            <Btn small variant="light" label="Integrations" icon="share-2" onPress={() => router.push("/apps")} testID="settings-integrations-link" />
            <Btn small variant="light" label="Approvals" icon="shield" onPress={() => router.push({ pathname: "/notifications", params: { tab: "approvals" } })} testID="settings-approvals-link" />
            <Btn small variant="light" label="Audit log" icon="clock" onPress={() => router.push("/activity")} testID="settings-audit-link" />
          </View>
        </Card>

        <Text style={t.label}>Usage</Text>
        <Card style={s.between} testID="settings-usage">
          <View style={{ flex: 1 }}><Text style={t.h3}>{ws.data?.usage?.runs ?? 0} runs · {ws.data?.usage?.llm_calls ?? 0} AI calls</Text><Text style={t.small}>AI usage is billed to the owner’s TEAMLO AI cloud balance.</Text></View>
        </Card>

        <Text style={t.label}>Data management</Text>
        <Card style={{ gap: 10 }}>
          <Text style={t.small}>Your data is private to your account. Resetting keeps your account but erases its workspace content.</Text>
          <Btn variant="danger" label="Reset workspace data" icon="trash-2" onPress={() => setConfirm(true)} testID="settings-reset-button" />
        </Card>

        <Text style={t.label}>Application</Text>
        <Card style={{ gap: 6 }} testID="settings-app-info">
          <Text style={t.h3}>TEAMLO AI · Global Agent Ecosystem</Text>
          <Text style={t.small}>Version {Constants.expoConfig?.version ?? "1.0.0"}</Text>
          <Text style={t.small}>Workspace {ws.data?.id?.slice(0, 8) ?? "…"} · {ws.data?.is_owner ? "owner integrations unlocked" : "integrations locked"}</Text>
          <Text style={t.small}>515 specialist agents · Cloud Computer · App Builder · Knowledge Graph · Google Workspace</Text>
        </Card>
      </ScrollView>
      <Sheet visible={confirm} onClose={() => setConfirm(false)} title="Reset workspace?">
        <Text style={t.muted}>Deletes all agents, teams, tasks, projects, workflows, memory, chats and history in this workspace. This cannot be undone.</Text>
        <Btn variant="danger" label="Delete everything" loading={reset.isPending} testID="settings-reset-confirm"
          onPress={() => reset.mutate(undefined, { onSuccess: () => { setConfirm(false); toast.show("Workspace reset"); router.replace("/home"); }, onError: (e) => toast.show(e.message, "error") })} />
      </Sheet>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 10, maxWidth: 800, width: "100%", alignSelf: "center" },
  between: { flexDirection: "row", alignItems: "center", gap: 12 },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
}));
