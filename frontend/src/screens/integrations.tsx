import Feather from "@react-native-vector-icons/feather";
import { useState } from "react";
import { Linking, ScrollView, Text, View } from "react-native";

import { del, getToken, post, useQ } from "@/src/api";
import { googleFlow } from "../../app/login";
import { F, makeStyles, useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Field, Options, Pill, Sheet, timeAgo, TopBar, useBottomSpace, useText } from "@/src/ui";

const TONE: Record<string, any> = { connected: "success", configured: "info", error: "error", untested: "warning", locked: "warning", not_connected: "neutral", requires_partner: "premium", unavailable: "error" };
const LABEL: Record<string, string> = { connected: "Connected", configured: "Configured", error: "Error", untested: "Untested", locked: "Locked", not_connected: "Not connected", requires_partner: "Partner approval needed", unavailable: "Unavailable" };
const AUTH: Record<string, string> = { builtin: "Built in", api_key: "API key", oauth_owner: "OAuth (owner account)", oauth_user: "OAuth (your own account)", partner: "Partner programme" };

export default function Integrations() {
  const s = useStyles();
  const t = useText();
  const toast = useToast();
  const { colors } = useTheme();
  const bottom = useBottomSpace();
  const q = useQ<any[]>("/connectors");
  const [cat, setCat] = useState("");
  const [sel, setSel] = useState<any>(null);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [ownerKey, setOwnerKey] = useState("");
  const logs = useQ<any>(sel ? `/connectors/${sel.key}/logs` : null);
  const cats = [...new Set((q.data ?? []).map((c) => c.category))];
  const list = (q.data ?? []).filter((c) => !cat || c.category === cat);
  const act = async (fn: () => Promise<any>) => {
    setBusy(true);
    try { const r = await fn(); if (r?.status === "error") toast.show(`Connection test failed: ${r.error}`, "error"); else if (r?.status === "connected") toast.show(`Connected: ${r.account}`, "success"); await q.refetch(); setSel(null); }
    catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); }
  };
  const connected = (q.data ?? []).filter((c) => c.status === "connected").length;
  return (
    <View style={s.root}>
      <TopBar title="Integrations" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]}>
        <Text style={t.muted}>{connected} of {(q.data ?? []).length} connectors working. A connector shows Connected only after a real API test succeeds.</Text>
        <Options testIDPrefix="int-cat" items={[{ key: "", label: "All" }, ...cats.map((c) => ({ key: c, label: c }))]} selected={[cat]} onToggle={setCat} />
        {list.map((c) => (
          <Card key={c.key} style={s.row} onPress={() => { setSel(c); setVals({}); }} testID={`integration-${c.key}`}>
            <View style={s.icon}><Feather name={c.icon} size={18} color={colors.onSurface} /></View>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={s.name}>{c.name}</Text>
              <Text style={t.small} numberOfLines={2}>{c.desc}</Text>
              {c.account && <Text style={t.small}>{c.account}</Text>}
            </View>
            <Pill label={LABEL[c.status] ?? c.status} t={TONE[c.status] ?? "neutral"} testID={`integration-status-${c.key}`} />
          </Card>
        ))}
      </ScrollView>
      <Sheet visible={!!sel} onClose={() => setSel(null)} title={sel?.name ?? ""}>
        {sel && <>
          <View style={s.wrap}><Pill label={AUTH[sel.auth]} /><Pill label={LABEL[sel.status] ?? sel.status} t={TONE[sel.status]} />{sel.usage_count > 0 && <Pill label={`${sel.usage_count} calls`} />}</View>
          <Text style={t.body}>{sel.desc}</Text>
          {!!sel.note && <Text style={t.small}>{sel.note}</Text>}
          {!!sel.last_error && <Text style={[t.small, { color: colors.onErrorTint }]}>Last error: {sel.last_error}</Text>}
          {sel.masked && <Text style={t.small}>Saved: {Object.entries(sel.masked).map(([k, v]) => `${k} ${v}`).join(" · ")}</Text>}
          {(sel.auth === "api_key" || sel.auth === "partner") && <>
            {sel.fields.map((f: any) => <Field key={f.name} label={f.label} value={vals[f.name] ?? ""} onChangeText={(v) => setVals({ ...vals, [f.name]: v })} secure={f.secret} testID={`integration-field-${f.name}`} />)}
            <Text style={t.small}>Keys are encrypted on the server and never shown again in full.</Text>
            <Btn label={sel.masked ? "Replace & test credentials" : "Connect & test"} icon="link" loading={busy} testID="integration-connect-button" onPress={() => act(() => post(`/connectors/${sel.key}/connect`, { fields: vals }))} />
            {sel.masked && <View style={s.wrap}>
              <Btn small variant="light" icon="refresh-cw" label="Test again" testID="integration-test-button" onPress={() => act(() => post(`/connectors/${sel.key}/test`))} />
              <Btn small variant="danger" icon="x" label="Disconnect" testID="integration-disconnect-button" onPress={() => act(() => del(`/connectors/${sel.key}`))} />
            </View>}
            {!!sel.docs && <Btn small variant="outline" icon="external-link" label="Where do I get this?" onPress={() => Linking.openURL(sel.docs)} />}
          </>}
          {sel.auth === "oauth_user" && <>
            {sel.status === "connected" && <Text style={t.small}>Connected as {sel.account}. Scopes: Gmail, Sheets, Docs, Drive (app files), Calendar events.</Text>}
            <Btn label={sel.status === "connected" ? "Reconnect Google" : "Connect my Google account"} icon="user-check" loading={busy} testID="google-connect-button"
              onPress={() => act(async () => { const tok = await getToken(); await googleFlow("connect", tok); })} />
            {sel.masked && <Btn small variant="danger" icon="x" label="Disconnect Google" testID="google-disconnect-button" onPress={() => act(() => del("/connectors/google"))} />}
          </>}
          {sel.status === "locked" && <>
            <Field label="Owner key" value={ownerKey} onChangeText={setOwnerKey} secure placeholder="TEAMLO-XXXXXXXX" testID="owner-key-input" />
            <Btn label="Unlock owner accounts" icon="unlock" loading={busy} testID="owner-unlock-button" onPress={() => act(() => post("/workspace/unlock", { owner_key: ownerKey }))} />
          </>}
          {(logs.data?.calls ?? []).slice(0, 8).map((l: any) => <Text key={l.id} style={t.small}>{l.ok ? "✓" : "✗"} {l.action} · {timeAgo(l.created_at)}{l.ok ? "" : ` · ${l.message}`}</Text>)}
          {(logs.data?.audit ?? []).slice(0, 5).map((l: any) => <Text key={l.id} style={t.small}>🔒 credentials {l.action} · {timeAgo(l.created_at)}</Text>)}
        </>}
      </Sheet>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 10, maxWidth: 900, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 12, padding: 14 },
  icon: { width: 40, height: 40, borderRadius: 20, backgroundColor: c.surface, borderWidth: 1, borderColor: c.border, alignItems: "center", justifyContent: "center" },
  name: { fontFamily: F.medium, fontSize: 15, color: c.onSurface },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
}));
