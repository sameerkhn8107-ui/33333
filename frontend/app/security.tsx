import { ScrollView, Text, View } from "react-native";

import { del, post, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Empty, ErrorView, Header, Loading, Pill, timeAgo, useBottomSpace, useText } from "@/src/ui";

export default function Security() {
  const s = useStyles();
  const t = useText();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const d = useQ<any>("/security/overview");
  const act = async (fn: () => Promise<any>, ok: string) => { try { await fn(); toast.show(ok, "success"); d.refetch(); } catch (e: any) { toast.show(e.message, "error"); } };
  return (
    <View style={s.root}>
      <Header title="Security Center" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]}>
        {d.isLoading && <Loading />}
        {d.error && <ErrorView message={(d.error as any).message} onRetry={d.refetch} />}
        {d.data && <>
          <Text style={t.label}>Signed-in devices</Text>
          <Text style={t.small}>Sessions last {d.data.session_days} days and renew while you use the app. Sign out any device you don&apos;t recognise.</Text>
          {d.data.sessions.map((x: any) => (
            <Card key={x.id} style={s.row} testID={`sec-session-${x.id}`}>
              <View style={{ flex: 1 }}><Text style={t.h3}>{x.device}</Text><Text style={t.small}>Signed in {timeAgo(x.created_at)} · active {timeAgo(x.last_used_at)}</Text></View>
              {x.current ? <Pill label="This device" t="success" /> : <Btn small variant="danger" label="Sign out" testID={`sec-session-signout-${x.id}`} onPress={() => act(() => del(`/security/sessions/${x.id}`), "Device signed out")} />}
            </Card>
          ))}
          {d.data.sessions.length > 1 && <Btn variant="light" icon="log-out" label="Sign out all other devices" testID="sec-signout-others" onPress={() => act(() => post("/security/signout-others"), "Other devices signed out")} />}
          <Text style={t.label}>Connected accounts</Text>
          {d.data.connections.length === 0 && <Text style={t.muted}>No connected accounts.</Text>}
          {d.data.connections.map((c: any) => (
            <Card key={c.key} style={s.row}><Text style={[t.h3, { flex: 1 }]}>{c.key}{c.account ? ` · ${c.account}` : ""}</Text><Pill label={c.status ?? "saved"} t={c.status === "connected" ? "success" : c.status === "error" ? "error" : "neutral"} /></Card>
          ))}
          <Text style={t.label}>Security alerts</Text>
          {d.data.events.length === 0 && <Empty icon="shield" title="No alerts" body="Failed sign-ins and revoked connections appear here." testID="sec-events-empty" />}
          {d.data.events.map((e: any) => (
            <Card key={e.id} style={s.row}><Text style={[t.body, { flex: 1 }]}>{e.type === "failed_login" ? "Failed sign-in attempt" : e.type === "token_refresh_failed" ? `${e.provider} access was revoked or expired` : e.type}</Text><Text style={t.small}>{timeAgo(e.created_at)}</Text></Card>
          ))}
        </>}
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 10, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
}));
