import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Text, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";

import { post, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Empty, Field, Header, Options, StatusPill, timeAgo, useBottomSpace, useText } from "@/src/ui";

const FORMATS = ["auto", "none", "pdf", "docx", "xlsx", "pptx", "md", "csv"].map((k) => ({ key: k, label: k === "auto" ? "Auto" : k === "none" ? "Chat answer only" : k.toUpperCase() }));
const EXAMPLES = ["Research 10 AI startups in healthcare and prepare a comparison report", "Plan a 5-day Japan trip on a mid budget and create a PDF itinerary", "Create a launch plan and social media calendar for my bakery as a spreadsheet"];

export default function Command() {
  const p = useLocalSearchParams<{ text?: string }>();
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const runs = useQ<any[]>("/runs", 5000);
  const [text, setText] = useState(p.text ?? "");
  const [fmt, setFmt] = useState("auto");
  const [busy, setBusy] = useState(false);
  const go = async () => {
    if (text.trim().length < 3) return toast.show("Describe what you need", "error");
    setBusy(true);
    try { const r = await post("/orchestrate", { command: text.trim(), output_format: fmt }); router.push(`/run/${r.id}`); setText(""); }
    catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); }
  };
  const orch = (runs.data ?? []).filter((r) => r.kind === "orchestrated");
  return (
    <View style={s.root}>
      <Header title="Multi-Agent Workspace" />
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={[s.content, { paddingBottom: bottom }]}>
        <Text style={t.muted}>Give one command. The Chief Orchestrator plans subtasks, picks specialist agents, runs them with your connected tools, verifies the results and returns one answer.</Text>
        <Card style={{ gap: 10 }}>
          <Field value={text} onChangeText={setText} multiline placeholder="What should your agents do?" testID="command-input" />
          <Text style={t.label}>Deliverable</Text>
          <Options testIDPrefix="command-format" items={FORMATS} selected={[fmt]} onToggle={setFmt} />
          <Btn label="Run with agents" icon="play" loading={busy} onPress={go} testID="command-run-button" />
          <Text style={t.small}>Sensitive actions (sending, publishing, booking) always stop for your approval.</Text>
        </Card>
        {!text && EXAMPLES.map((e, i) => <Card key={i} onPress={() => setText(e)} testID={`command-example-${i}`}><Text style={t.body}>{e}</Text></Card>)}
        <Text style={t.label}>Recent multi-agent runs</Text>
        {orch.length === 0 && <Empty icon="users" title="No multi-agent runs yet" testID="command-empty" />}
        {orch.map((r) => (
          <Card key={r.id} style={s.row} onPress={() => router.push(`/run/${r.id}`)} testID={`command-run-${r.id}`}>
            <View style={{ flex: 1 }}><Text style={t.body} numberOfLines={2}>{r.title}</Text><Text style={t.small}>{timeAgo(r.created_at)}</Text></View>
            <StatusPill status={r.status} />
          </Card>
        ))}
      </KeyboardAwareScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 12, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 10, padding: 14 },
}));
