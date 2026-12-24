import { useState } from "react";
import { ScrollView, Text, View } from "react-native";

import { del, post, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Empty, Field, Header, MD, Pill, SearchBar, Sheet, useBottomSpace, useText } from "@/src/ui";

export default function Knowledge() {
  const s = useStyles();
  const t = useText();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const [q, setQ] = useState("");
  const kg = useQ<any>(`/kg${q ? `?q=${encodeURIComponent(q)}` : ""}`);
  const [sel, setSel] = useState<string | null>(null);
  const node = useQ<any>(sel ? `/kg/nodes/${sel}` : null);
  const [facts, setFacts] = useState("");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<string | null>(null);
  const [busy, setBusy] = useState("");
  const go = async (k: string, fn: () => Promise<any>) => { setBusy(k); try { return await fn(); } catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(""); kg.refetch(); } };
  const nodes = kg.data?.nodes ?? [];
  return (
    <View style={s.root}>
      <Header title="Knowledge Graph" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]} keyboardShouldPersistTaps="handled">
        <Card style={{ gap: 8 }}>
          <Text style={t.h3}>{nodes.length} entities · {kg.data?.edge_count ?? 0} connections</Text>
          <View style={s.row}>{Object.entries(kg.data?.types ?? {}).map(([k, v]) => <Pill key={k} label={`${k} ${v}`} t="neutral" />)}</View>
          <Btn icon="refresh-cw" label="Build from my workspace" loading={busy === "build"} testID="kg-build-button"
            onPress={async () => { const r = await go("build", () => post("/kg/build")); if (r) toast.show(`${r.new_entities} new entities, ${r.new_relations} new connections`, "success"); }} />
          <Text style={t.small}>Reads your memories, documents, goals, projects, companies, tasks and chats, and maps who and what is connected.</Text>
        </Card>
        <Card style={{ gap: 8 }}>
          <Field label="Add facts in your own words" value={facts} onChangeText={setFacts} multiline placeholder="e.g. Priya is my accountant. She handles GST filing for Bizora Ltd." testID="kg-facts-input" />
          <Btn small icon="plus" label="Add to graph" loading={busy === "facts"} disabled={facts.trim().length < 3} testID="kg-facts-button"
            onPress={async () => { const r = await go("facts", () => post("/kg/facts", { text: facts })); if (r) { setFacts(""); toast.show(`Added ${r.new_entities} entities`, "success"); } }} />
        </Card>
        <Card style={{ gap: 8 }}>
          <Field label="Ask your graph" value={question} onChangeText={setQuestion} placeholder="e.g. Who is involved in the snack launch?" testID="kg-ask-input" />
          <Btn small icon="message-circle" label="Ask" loading={busy === "ask"} disabled={question.trim().length < 3} testID="kg-ask-button"
            onPress={async () => { const r = await go("ask", () => post("/kg/ask", { question })); if (r) setAnswer(r.answer); }} />
          {answer && <MD text={answer} />}
        </Card>
        <SearchBar value={q} onChangeText={setQ} placeholder="Search entities" testID="kg-search" />
        {nodes.length === 0 && !kg.isLoading && <Empty icon="share-2" title="Your graph is empty" body="Build it from your workspace or add facts." testID="kg-empty" />}
        {nodes.map((n: any) => (
          <Card key={n.id} onPress={() => setSel(n.id)} style={s.row} testID={`kg-node-${n.id}`}>
            <View style={{ flex: 1 }}><Text style={t.h3}>{n.name}</Text>{!!n.summary && <Text style={t.small} numberOfLines={2}>{n.summary}</Text>}</View>
            <Pill label={n.type} t="info" /><Pill label={`${n.connections} links`} t="neutral" />
          </Card>
        ))}
      </ScrollView>
      <Sheet visible={!!sel} onClose={() => setSel(null)} title={node.data?.name ?? "Entity"}>
        {node.data && <View style={{ gap: 8 }}>
          <Pill label={node.data.type} t="info" />
          {!!node.data.summary && <Text style={t.body}>{node.data.summary}</Text>}
          {node.data.links.length === 0 && <Text style={t.muted}>No connections yet.</Text>}
          {node.data.links.map((l: any) => (
            <Text key={l.edge_id} style={t.body} onPress={() => l.other.id && setSel(l.other.id)}>
              {l.direction === "out" ? `${node.data.name} → ${l.relation} → ${l.other.name}` : `${l.other.name} → ${l.relation} → ${node.data.name}`}
            </Text>
          ))}
          <Btn small variant="danger" icon="trash-2" label="Remove entity" testID="kg-node-delete"
            onPress={async () => { await go("del", () => del(`/kg/nodes/${sel}`)); setSel(null); }} />
        </View>}
      </Sheet>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 12, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 8, flexWrap: "wrap" },
}));
