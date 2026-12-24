import { useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, Text, View } from "react-native";

import { post, put, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Empty, Field, Header, Pill, TextTabs, useBottomSpace, useText } from "@/src/ui";

export default function Company() {
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const [tab, setTab] = useState("goals");
  const goals = useQ<any[]>("/goals", 15000);
  const cos = useQ<any[]>("/companies");
  const [g, setG] = useState({ title: "", deadline: "" });
  const [c, setC] = useState({ name: "", industry: "" });
  const [cmd, setCmd] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const go = async (fn: () => Promise<any>, ok: string) => { setBusy(true); try { const r = await fn(); toast.show(ok, "success"); goals.refetch(); cos.refetch(); return r; } catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); } };
  return (
    <View style={s.root}>
      <Header title="Goals & AI Company" />
      <TextTabs items={[{ key: "goals", label: "Goal planner" }, { key: "company", label: "AI Company" }]} value={tab} onChange={setTab} testIDPrefix="co-tab" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]} keyboardShouldPersistTaps="handled">
        {tab === "goals" && <>
          <Card style={{ gap: 8 }}>
            <Field label="Long-term goal" value={g.title} onChangeText={(v) => setG({ ...g, title: v })} placeholder="e.g. Learn machine learning and get an ML job" testID="goal-title-input" />
            <Field label="Deadline (YYYY-MM-DD, optional)" value={g.deadline} onChangeText={(v) => setG({ ...g, deadline: v })} testID="goal-deadline-input" />
            <Btn small icon="target" label="Plan milestones & tasks" loading={busy} testID="goal-create-button" onPress={() => go(() => post("/goals", { title: g.title, deadline: g.deadline || null }), "Goal planned; tasks added to My Tasks")} />
          </Card>
          {(goals.data ?? []).length === 0 && <Empty icon="target" title="No goals yet" testID="goal-empty" />}
          {(goals.data ?? []).map((x) => (
            <Card key={x.id} style={{ gap: 6 }} testID={`goal-${x.id}`}>
              <View style={s.row}><Text style={[t.h3, { flex: 1 }]}>{x.title}</Text><Pill label={`${x.progress}%`} t="info" />{x.delayed > 0 && <Pill label={`${x.delayed} overdue`} t="error" />}</View>
              {x.milestones.map((m: any, i: number) => <Text key={i} style={t.body}>{m.done}/{m.task_ids.length} · {m.title}{m.due ? ` · by ${m.due}` : ""}{m.agent_name ? ` · ${m.agent_name}` : ""}</Text>)}
              <Btn small variant="light" label="Open tasks" onPress={() => router.push("/tasks")} />
            </Card>
          ))}
        </>}
        {tab === "company" && <>
          <Card style={{ gap: 8 }}>
            <Field label="Company name" value={c.name} onChangeText={(v) => setC({ ...c, name: v })} testID="company-name-input" />
            <Field label="Industry" value={c.industry} onChangeText={(v) => setC({ ...c, industry: v })} testID="company-industry-input" />
            <Btn small icon="briefcase" label="Create company with 9 AI departments" loading={busy} testID="company-create-button" onPress={() => go(() => post("/companies", c), "Company created")} />
          </Card>
          {(cos.data ?? []).map((co) => (
            <Card key={co.id} style={{ gap: 8 }} testID={`company-${co.id}`}>
              <Text style={t.h3}>{co.name}{co.industry ? ` · ${co.industry}` : ""}</Text>
              {co.departments.map((d: any) => (
                <View key={d.name} style={s.row}>
                  <Text style={[t.body, { flex: 1 }]} onPress={() => d.agent_id && router.push(`/hub/${d.agent_id}`)}>{d.name}: {d.head_title} → {d.agent_name}{d.target ? ` · target: ${d.target}` : ""}</Text>
                  <Btn small variant="light" label="Set target" onPress={() => { const v = cmd[`${co.id}:${d.name}`]; if (v) go(() => put(`/companies/${co.id}/departments/${encodeURIComponent(d.name)}`, { target: v, responsibilities: d.responsibilities }), "Target saved"); else toast.show("Type the target in the box below first", "error"); }} />
                </View>
              ))}
              <Field value={cmd[co.id] ?? ""} onChangeText={(v) => setCmd({ ...cmd, [co.id]: v, ...Object.fromEntries(co.departments.map((d: any) => [`${co.id}:${d.name}`, v])) })} placeholder="CEO instruction or department target" testID={`company-cmd-${co.id}`} />
              <Btn small icon="play" label="Run as AI CEO" testID={`company-run-${co.id}`} onPress={async () => { const r = await go(() => post(`/companies/${co.id}/command`, { text: cmd[co.id] || "Prepare an executive status report" }), "AI CEO started"); if (r?.id) router.push(`/run/${r.id}`); }} />
            </Card>
          ))}
        </>}
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 12, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 8, flexWrap: "wrap" },
}));
