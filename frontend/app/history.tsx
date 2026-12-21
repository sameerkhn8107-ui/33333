import { useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, Text, View } from "react-native";

import { useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { Card, Empty, Header, Options, SearchBar, StatusPill, timeAgo, useBottomSpace, useText } from "@/src/ui";

const KINDS = [["", "All"], ["runs", "Tasks & agents"], ["workflows", "Workflows"], ["failed", "Failed"], ["documents", "Documents"], ["approvals", "Approvals"], ["integrations", "Integrations"], ["browser", "Browser"]];

export default function History() {
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const bottom = useBottomSpace(false);
  const [kind, setKind] = useState("");
  const [q, setQ] = useState("");
  const h = useQ<any>(`/history?kind=${kind}&q=${encodeURIComponent(q)}`, 10000);
  const d = h.data;
  const empty = d && !d.runs.length && !d.documents.length && !d.approvals.length && !d.integrations.length && !d.browser.length;
  return (
    <View style={s.root}>
      <Header title="History" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]}>
        <SearchBar value={q} onChangeText={setQ} placeholder="Search by title" testID="history-search" />
        <Options testIDPrefix="history-kind" items={KINDS.map(([k, l]) => ({ key: k, label: l }))} selected={[kind]} onToggle={setKind} />
        {empty && <Empty icon="archive" title="Nothing here yet" testID="history-empty" />}
        {d?.runs.map((r: any) => <Card key={r.id} style={s.row} onPress={() => router.push(`/run/${r.id}`)} testID={`history-run-${r.id}`}><View style={{ flex: 1 }}><Text style={t.body} numberOfLines={1}>{r.title}</Text><Text style={t.small}>{r.kind === "orchestrated" ? "Multi-agent" : r.workflow_id ? "Workflow" : r.executor} · {timeAgo(r.created_at)}</Text></View><StatusPill status={r.status} /></Card>)}
        {d?.documents.map((x: any) => <Card key={x.id} style={s.row} onPress={() => router.push(`/document/${x.id}`)}><View style={{ flex: 1 }}><Text style={t.body} numberOfLines={1}>📄 {x.title}.{x.format}</Text><Text style={t.small}>{x.status}{x.is_deleted ? " · deleted" : ""} · {timeAgo(x.created_at)}</Text></View></Card>)}
        {d?.approvals.map((x: any) => <Card key={x.id} style={s.row}><View style={{ flex: 1 }}><Text style={t.body} numberOfLines={1}>🛡 {x.summary}</Text><Text style={t.small}>{x.status} · {timeAgo(x.created_at)}</Text></View></Card>)}
        {d?.integrations.map((x: any) => <Card key={x.id} style={s.row}><View style={{ flex: 1 }}><Text style={t.body} numberOfLines={1}>{x.ok ? "✓" : "✗"} {x.action}</Text><Text style={t.small}>{x.integration} · {timeAgo(x.created_at)}</Text></View></Card>)}
        {d?.browser.map((x: any) => <Card key={x.id} style={s.row} onPress={() => router.push(`/browser/${x.id}`)}><View style={{ flex: 1 }}><Text style={t.body} numberOfLines={1}>🌐 {x.goal}</Text><Text style={t.small}>{x.status} · {timeAgo(x.created_at)}</Text></View></Card>)}
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 10, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 10, padding: 14 },
}));
