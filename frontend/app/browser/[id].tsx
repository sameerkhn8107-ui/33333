import { Image } from "expo-image";
import { useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { ScrollView, Text, View } from "react-native";

import { api, BASE, post, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Header, Loading, MD, StatusPill, timeAgo, useBottomSpace, useText } from "@/src/ui";

function Shot({ fid }: { fid: string }) {
  const [uri, setUri] = useState<string | null>(null);
  useEffect(() => { api<{ path: string }>(`/files/${fid}/link`).then((l) => setUri(`${BASE}${l.path}`)).catch(() => {}); }, [fid]);
  return uri ? <Image source={{ uri }} style={{ width: "100%", aspectRatio: 1280 / 900, borderRadius: 8 }} contentFit="contain" /> : null;
}

export default function BrowserSession() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const s = useStyles();
  const t = useText();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const q = useQ<any>(`/browser/sessions/${id}`, 2500);
  const appr = useQ<any[]>("/approvals", 3000);
  const b = q.data;
  if (!b) return <View style={s.root}><Header title="Browser session" /><Loading /></View>;
  const pending = (appr.data ?? []).find((a) => a.run_id === b.id && a.status === "pending");
  const live = ["queued", "running", "waiting_approval"].includes(b.status);
  const decide = (d: string) => post(`/approvals/${pending.id}/decide`, { decision: d }).then(() => appr.refetch()).catch((e) => toast.show(e.message, "error"));
  return (
    <View style={s.root}>
      <Header title="Browser session" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]}>
        <Card style={{ gap: 8 }}>
          <View style={s.row}><Text style={[t.h3, { flex: 1 }]}>{b.goal}</Text><StatusPill status={b.status === "queued" ? "pending" : b.status} testID="browser-status" /></View>
          <Text style={t.small}>{b.url}</Text>
          {live && <Btn small variant="danger" icon="square" label="Stop" testID="browser-stop" onPress={() => post(`/browser/sessions/${b.id}/stop`).catch((e) => toast.show(e.message, "error"))} />}
          {!!b.error && <Text style={t.small}>{b.error}</Text>}
        </Card>
        {pending && <Card style={{ gap: 8 }} testID="browser-approval"><Text style={t.h3}>Approval needed</Text><Text style={t.body}>{pending.summary}</Text>
          <View style={s.row}><Btn small label="Approve" icon="check" onPress={() => decide("approved")} testID="browser-approve" /><Btn small variant="light" label="Reject" icon="x" onPress={() => decide("rejected")} testID="browser-reject" /></View></Card>}
        {!!b.result && <Card style={{ gap: 6 }} testID="browser-result"><Text style={t.label}>Result</Text><MD text={b.result} /></Card>}
        <Text style={t.label}>Execution log & screenshots</Text>
        {(b.steps ?? []).map((st: any, i: number) => (
          <Card key={i} style={{ gap: 6 }}>
            <Text style={t.body}>{st.kind}: {st.message}</Text><Text style={t.small}>{timeAgo(st.at)}</Text>
            {st.screenshot_file_id && <Shot fid={st.screenshot_file_id} />}
          </Card>
        ))}
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 10, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
}));
