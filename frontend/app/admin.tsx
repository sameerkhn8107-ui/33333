import { useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, Text, View } from "react-native";

import { post, put, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Empty, Field, Header, Pill, TextTabs, timeAgo, useBottomSpace, useText } from "@/src/ui";

export default function Admin() {
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const [tab, setTab] = useState("overview");
  const o = useQ<any>("/admin/overview", 30000);
  const pa = useQ<any>(o.data ? "/admin/product-analytics" : null);
  const dm = useQ<any>(tab === "demand" ? "/admin/demand" : null);
  const pr = useQ<any[]>(tab === "demand" ? "/admin/proposals" : null);
  const [topic, setTopic] = useState("");
  const [ren, setRen] = useState({ id: "", name: "" });
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<any>, ok: string) => { setBusy(true); try { await fn(); toast.show(ok, "success"); o.refetch(); dm.refetch?.(); pr.refetch?.(); } catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); } };
  if ((o.error as any)?.status === 403) return (
    <View style={s.root}><Header title="Admin Dashboard" />
      <ScrollView contentContainerStyle={s.content}><Card style={{ gap: 10 }}>
        <Text style={t.h3}>Admin access</Text><Text style={t.body}>TEAMLO AI opens without login. Admin analytics are protected by the owner key.</Text>
        <Field label="Owner key" value={key} onChangeText={setKey} secure placeholder="TEAMLO-XXXXXXXX" testID="admin-key-input" />
        <Btn label="Unlock admin" icon="unlock" loading={busy} testID="admin-unlock-button" onPress={() => run(() => post("/workspace/unlock", { owner_key: key }), "Admin unlocked")} />
      </Card></ScrollView></View>
  );
  const d = o.data;
  const list = (title: string, xs: any[], f: (a: any) => string) => (
    <Card style={{ gap: 4 }}><Text style={t.label}>{title}</Text>{xs?.length ? xs.map((a) => <Text key={a.id} style={t.body} onPress={() => router.push(`/hub/${a.id}`)}>{a.name} · {f(a)}</Text>) : <Text style={t.small}>No data yet</Text>}</Card>
  );
  return (
    <View style={s.root}>
      <Header title="Admin Dashboard" />
      <TextTabs items={[{ key: "overview", label: "Overview" }, { key: "demand", label: "Demand & new agents" }, { key: "feedback", label: "Feedback" }]} value={tab} onChange={setTab} testIDPrefix="admin-tab" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]}>
        {tab === "overview" && d && <>
          <View style={s.grid}>
            {[["Devices / workspaces", d.devices], ["Active (7d)", d.active_7d], ["Catalog agents", d.agents.catalog], ["Evolved agents", d.agents.evolved], ["Custom agents", d.agents.custom],
              ["Tasks completed", d.tasks.completed], ["Tasks failed", d.tasks.failed], ["Completion rate", d.tasks.completion_rate == null ? "–" : `${d.tasks.completion_rate}%`], ["Pending proposals", d.proposals_pending], ["Names flagged", d.agents.flagged_names]]
              .map(([l, v]) => <Card key={l as string} style={s.stat} testID={`admin-stat-${l}`}><Text style={t.h2}>{v as any}</Text><Text style={t.small}>{l as string}</Text></Card>)}
          </View>
          {pa.data && <Card style={{ gap: 4 }} testID="admin-product-analytics"><Text style={t.label}>Active users & screen views</Text>
            <Text style={t.body}>DAU {pa.data.dau} · WAU {pa.data.wau} · MAU {pa.data.mau} · Registered {pa.data.registered_users} · New (7d) {pa.data.new_users_7d}</Text>
            {pa.data.top_screens.map((x: any) => <Text key={x.screen} style={t.small}>{x.screen}: {x.views} views</Text>)}
            <Text style={t.small}>{pa.data.source}</Text></Card>}
          {list("Most liked", d.most_liked, (a) => `${a.likes} likes`)}
          {list("Least liked (used)", d.least_liked, (a) => `${a.likes} likes, ${a.uses} uses`)}
          {list("Highest rated", d.highest_rated, (a) => `${a.avg_rating}★ (${a.ratings_count})`)}
          {list("Most used", d.most_used, (a) => `${a.uses} uses`)}
          <Card style={{ gap: 4 }}><Text style={t.label}>Categories by usage</Text>{d.categories.length ? d.categories.map((c: any) => <Text key={c.category} style={t.body}>{c.category}: {c.uses}</Text>) : <Text style={t.small}>No usage yet</Text>}</Card>
          <Card style={{ gap: 4 }}><Text style={t.label}>Model usage & cost (estimated)</Text>{d.model_usage.map((m: any) => <Text key={m._id} style={t.body}>{m._id}: {m.calls} calls, {m.tokens.toLocaleString()} tokens, ~${m.cost.toFixed(4)}, {m.errors} errors</Text>)}</Card>
          <Card style={{ gap: 4 }}><Text style={t.label}>Integration health</Text>{d.integration_health.length ? d.integration_health.map((i: any) => <Text key={i.key + i.status} style={t.body}>{i.key}: {i.count} {i.status}</Text>) : <Text style={t.small}>No user connectors yet</Text>}</Card>
          <Card style={{ gap: 4 }}><Text style={t.label}>Weekly engagement</Text>{d.weekly_engagement.length ? d.weekly_engagement.map((w: any) => <Text key={w.week} style={t.body}>Week of {w.week}: {w.like ?? 0} likes · {w.rate ?? 0} ratings · {w.use ?? 0} uses</Text>) : <Text style={t.small}>No engagement yet</Text>}</Card>
          <Card style={{ gap: 8 }}>
            <Text style={t.label}>Rename an agent</Text>
            <Field label="Agent id (e.g. ag-bizora)" value={ren.id} onChangeText={(v) => setRen({ ...ren, id: v.trim() })} testID="admin-rename-id" />
            <Field label="New name" value={ren.name} onChangeText={(v) => setRen({ ...ren, name: v })} testID="admin-rename-name" />
            <Btn small label="Rename" loading={busy} testID="admin-rename-button" onPress={() => run(() => put(`/admin/agents/${ren.id}`, { name: ren.name }), "Renamed")} />
          </Card>
          {d.flags.length > 0 && <Card style={{ gap: 4 }}><Text style={t.label}>Suspicious engagement flags</Text>{d.flags.map((f: any) => <Text key={f.id} style={t.small}>{f.reason} · {timeAgo(f.created_at)}</Text>)}</Card>}
        </>}
        {tab === "demand" && <>
          <Card style={{ gap: 8 }}>
            <Text style={t.label}>Create a specialist for a demand gap</Text>
            <Field value={topic} onChangeText={setTopic} placeholder="e.g. Solar panel installation advisor" testID="admin-proposal-topic" />
            <Btn small icon="zap" label="Generate proposal" loading={busy} testID="admin-proposal-generate" onPress={() => run(() => post("/admin/proposals/generate", { topic }), "Proposal created for review")} />
          </Card>
          <Text style={t.label}>Proposals</Text>
          {(pr.data ?? []).length === 0 && <Empty icon="inbox" title="No proposals" />}
          {(pr.data ?? []).map((p) => (
            <Card key={p.id} style={{ gap: 6 }} testID={`admin-proposal-${p.id}`}>
              <View style={s.row}><Text style={[t.h3, { flex: 1 }]}>{p.name} · {p.role}</Text><Pill label={p.status} t={p.status === "approved" ? "success" : p.status === "rejected" ? "error" : "warning"} /></View>
              <Text style={t.small}>{p.category} · {p.focus} · source: {p.source}</Text>
              {p.overlap?.length > 0 && <Text style={t.small}>Overlaps: {p.overlap.map((x: any) => `${x.name} (${x.role})`).join(", ")}</Text>}
              {p.trademark_flag && <Text style={t.small}>⚠ {p.trademark_flag}</Text>}
              {p.status === "pending" && <View style={s.row}>
                <Btn small label="Approve & activate" icon="check" testID={`admin-approve-${p.id}`} onPress={() => run(() => post(`/admin/proposals/${p.id}/decide`, { decision: "approved" }), "Agent created and active")} />
                <Btn small variant="light" label="Reject" icon="x" onPress={() => run(() => post(`/admin/proposals/${p.id}/decide`, { decision: "rejected" }), "Rejected")} />
              </View>}
            </Card>
          ))}
          <Text style={t.label}>Unmet requests (real searches with weak matches)</Text>
          {(dm.data?.unmet_requests ?? []).map((r: any) => <Text key={r.query} style={t.body} onPress={() => setTopic(r.query)}>“{r.query}” ×{r.count}{r.closest_agent ? ` · closest: ${r.closest_agent}` : ""}</Text>)}
          <Text style={t.label}>Agent failure rates (multi-agent runs)</Text>
          {(dm.data?.agent_failure_rates ?? []).map((r: any) => <Text key={r._id} style={t.body}>{r._id}: {r.failed}/{r.total} failed</Text>)}
        </>}
        {tab === "feedback" && d && (d.feedback.length ? d.feedback.map((f: any) => (
          <Card key={f.id} style={{ gap: 4 }}><Text style={t.body}>{f.agent_id} · {f.helpful ? "👍 helpful" : "👎 not helpful"}{f.reported ? " · reported" : ""}</Text>{!!f.liked && <Text style={t.small}>Liked: {f.liked}</Text>}{!!f.improve && <Text style={t.small}>Improve: {f.improve}</Text>}<Text style={t.small}>{timeAgo(f.created_at)}</Text></Card>
        )) : <Empty icon="message-square" title="No feedback yet" />)}
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 10, maxWidth: 900, width: "100%", alignSelf: "center" },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  stat: { minWidth: 140, flexGrow: 1, gap: 2, padding: 14 },
  row: { flexDirection: "row", alignItems: "center", gap: 8, flexWrap: "wrap" },
}));
