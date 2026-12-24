import { useState } from "react";
import { Alert, ScrollView, Text, View } from "react-native";

import { del, post, put, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Field, Header, Options, Pill, Sheet, TextTabs, useBottomSpace, useText } from "@/src/ui";

const m0 = new Date().toISOString().slice(0, 7);

export default function Finance() {
  const s = useStyles();
  const t = useText();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const [month, setMonth] = useState(m0);
  const sum = useQ<any>(`/finance/summary?month=${month}`);
  const tx = useQ<any[]>(`/finance/transactions?month=${month}`);
  const [tab, setTab] = useState("overview");
  const [cmd, setCmd] = useState("");
  const [reply, setReply] = useState("");
  const [sheet, setSheet] = useState<string | null>(null);
  const [f, setF] = useState<any>({ type: "expense", amount: "", category: "Food", note: "", date: new Date().toISOString().slice(0, 10), recurring: false });
  const [busy, setBusy] = useState(false);
  const refresh = () => { sum.refetch(); tx.refetch(); };
  const go = async (fn: () => Promise<any>, ok?: string) => { setBusy(true); try { const r = await fn(); if (ok) toast.show(ok, "success"); refresh(); return r; } catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); } };
  const d = sum.data;
  const fmt = (n: number) => `₹${(n ?? 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
  const maxCat = Math.max(1, ...(d?.by_category ?? []).map((x: any) => x[1]));
  return (
    <View style={s.root}>
      <Header title="Finance Manager" />
      <TextTabs items={[{ key: "overview", label: "Overview" }, { key: "tx", label: "Transactions" }, { key: "plan", label: "Budgets & goals" }]} value={tab} onChange={setTab} testIDPrefix="fin-tab" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]} keyboardShouldPersistTaps="handled">
        <Card style={{ gap: 8 }}>
          <Field value={cmd} onChangeText={setCmd} placeholder='e.g. "Add ₹500 to today’s food expenses"' testID="fin-command-input" />
          <Btn small icon="zap" label="Ask finance agent" loading={busy} testID="fin-command-button" onPress={() => go(async () => { const r = await post("/finance/command", { text: cmd }); setReply(r.message); setCmd(""); })} />
          {!!reply && <Text style={t.body} testID="fin-command-reply">{reply}</Text>}
        </Card>
        <View style={s.row}><Btn small variant="light" icon="chevron-left" label="" onPress={() => { const x = new Date(month + "-01"); x.setMonth(x.getMonth() - 1); setMonth(x.toISOString().slice(0, 7)); }} /><Text style={[t.h3, { flex: 1, textAlign: "center" }]}>{month}</Text><Btn small variant="light" icon="chevron-right" label="" onPress={() => { const x = new Date(month + "-01"); x.setMonth(x.getMonth() + 1); setMonth(x.toISOString().slice(0, 7)); }} /></View>
        {tab === "overview" && d && <>
          <View style={s.grid}>{[["Income", d.income], ["Expenses", d.expense], ["Net savings", d.net]].map(([l, v]) => <Card key={l} style={s.stat} testID={`fin-stat-${l}`}><Text style={t.h2}>{fmt(v as number)}</Text><Text style={t.small}>{l}</Text></Card>)}</View>
          <Card style={{ gap: 6 }}><Text style={t.label}>Spending by category</Text>{d.by_category.length ? d.by_category.map(([c, v]: any) => (
            <View key={c} style={{ gap: 2 }}><Text style={t.small}>{c} · {fmt(v)}</Text><View style={s.track}><View style={[s.fill, { width: `${(100 * v) / maxCat}%` }]} /></View></View>)) : <Text style={t.small}>No expenses this month</Text>}</Card>
          <Card style={{ gap: 4 }}><Text style={t.label}>Last 6 months</Text>{d.trend.map(([k, v]: any) => <Text key={k} style={t.body}>{k}: +{fmt(v.income)} / −{fmt(v.expense)}</Text>)}</Card>
          {d.budgets.map((b: any) => <Card key={b.id} style={{ gap: 4 }}><View style={s.row}><Text style={[t.body, { flex: 1 }]}>{b.category ?? "Total"} budget</Text><Pill label={b.remaining < 0 ? "Over budget" : "On track"} t={b.remaining < 0 ? "error" : "success"} /></View><Text style={t.small}>{fmt(b.spent)} of {fmt(b.amount)} · remaining {fmt(b.remaining)}</Text></Card>)}
        </>}
        {tab === "tx" && <>
          <View style={s.row}><Btn small icon="plus" label="Add transaction" testID="fin-add-button" onPress={() => setSheet("tx")} /></View>
          {(tx.data ?? []).map((x) => (
            <Card key={x.id} style={s.row} testID={`fin-tx-${x.id}`} onPress={() => Alert.alert?.("Delete transaction?", `${x.category} ${fmt(x.amount)}`, [{ text: "Cancel" }, { text: "Delete", style: "destructive", onPress: () => go(() => del(`/finance/transactions/${x.id}`), "Deleted") }])}>
              <View style={{ flex: 1 }}><Text style={t.body}>{x.category}{x.note ? ` · ${x.note}` : ""}</Text><Text style={t.small}>{x.date}{x.recurring ? " · recurring" : ""}</Text></View>
              <Text style={[t.h3, { color: x.type === "income" ? "#1E8E4E" : undefined }]}>{x.type === "income" ? "+" : "−"}{fmt(x.amount)}</Text>
            </Card>
          ))}
          {(tx.data ?? []).length === 0 && <Text style={t.small}>No transactions in {month}</Text>}
        </>}
        {tab === "plan" && d && <>
          <View style={s.row}><Btn small icon="pie-chart" label="Set budget" onPress={() => setSheet("budget")} testID="fin-budget-button" /><Btn small variant="light" icon="target" label="Savings goal" onPress={() => setSheet("goal")} testID="fin-goal-button" /><Btn small variant="light" icon="credit-card" label="Loan / EMI" onPress={() => setSheet("loan")} testID="fin-loan-button" /></View>
          {d.savings.map((g: any) => <Card key={g.id} style={{ gap: 4 }}><Text style={t.body}>{g.name}: {fmt(g.saved)} of {fmt(g.target)}</Text><View style={s.track}><View style={[s.fill, { width: `${Math.min(100, (100 * g.saved) / g.target)}%` }]} /></View>
            <Btn small variant="light" label="+ Add ₹1,000" onPress={() => go(() => put(`/finance/savings/${g.id}`, { ...g, saved: g.saved + 1000 }), "Updated")} /></Card>)}
          {d.loans.map((l: any) => <Card key={l.id}><Text style={t.body}>{l.name}: outstanding {fmt(l.outstanding)} · EMI {fmt(l.emi)} on day {l.due_day}</Text></Card>)}
        </>}
      </ScrollView>
      <Sheet visible={!!sheet} onClose={() => setSheet(null)} title={sheet === "tx" ? "Add transaction" : sheet === "budget" ? "Monthly budget" : sheet === "goal" ? "Savings goal" : "Loan / EMI"}>
        {sheet === "tx" && <>
          <Options testIDPrefix="fin-type" items={[{ key: "expense", label: "Expense" }, { key: "income", label: "Income" }]} selected={[f.type]} onToggle={(k) => setF({ ...f, type: k })} />
          <Field label="Amount (₹)" value={f.amount} onChangeText={(v) => setF({ ...f, amount: v })} keyboardType="numeric" testID="fin-amount-input" />
          <Options testIDPrefix="fin-cat" items={(d?.categories ?? []).map((c: string) => ({ key: c, label: c }))} selected={[f.category]} onToggle={(k) => setF({ ...f, category: k })} />
          <Field label="Date (YYYY-MM-DD)" value={f.date} onChangeText={(v) => setF({ ...f, date: v })} testID="fin-date-input" />
          <Field label="Note" value={f.note} onChangeText={(v) => setF({ ...f, note: v })} testID="fin-note-input" />
          <Options testIDPrefix="fin-recurring" items={[{ key: "no", label: "One-time" }, { key: "yes", label: "Recurring" }]} selected={[f.recurring ? "yes" : "no"]} onToggle={(k) => setF({ ...f, recurring: k === "yes" })} />
          <Btn label="Save" loading={busy} testID="fin-save-button" onPress={() => go(async () => { await post("/finance/transactions", { ...f, amount: parseFloat(f.amount) }); setSheet(null); }, "Saved")} />
        </>}
        {sheet === "budget" && <>
          <Options testIDPrefix="fin-bcat" items={[{ key: "", label: "Total" }, ...(d?.categories ?? []).map((c: string) => ({ key: c, label: c }))]} selected={[f.bcat ?? ""]} onToggle={(k) => setF({ ...f, bcat: k })} />
          <Field label="Amount (₹)" value={f.bamount ?? ""} onChangeText={(v) => setF({ ...f, bamount: v })} keyboardType="numeric" testID="fin-bamount-input" />
          <Btn label="Save budget" testID="fin-bsave" onPress={() => go(async () => { await put("/finance/budgets", { month, category: f.bcat || null, amount: parseFloat(f.bamount) }); setSheet(null); }, "Budget saved")} />
        </>}
        {sheet === "goal" && <>
          <Field label="Goal name" value={f.gname ?? ""} onChangeText={(v) => setF({ ...f, gname: v })} testID="fin-gname-input" />
          <Field label="Target (₹)" value={f.gtarget ?? ""} onChangeText={(v) => setF({ ...f, gtarget: v })} keyboardType="numeric" testID="fin-gtarget-input" />
          <Btn label="Create goal" testID="fin-gsave" onPress={() => go(async () => { await post("/finance/savings", { name: f.gname, target: parseFloat(f.gtarget) }); setSheet(null); }, "Goal created")} />
        </>}
        {sheet === "loan" && <>
          <Field label="Loan name" value={f.lname ?? ""} onChangeText={(v) => setF({ ...f, lname: v })} />
          <Field label="Principal (₹)" value={f.lp ?? ""} onChangeText={(v) => setF({ ...f, lp: v })} keyboardType="numeric" />
          <Field label="Outstanding (₹)" value={f.lo ?? ""} onChangeText={(v) => setF({ ...f, lo: v })} keyboardType="numeric" />
          <Field label="EMI (₹)" value={f.le ?? ""} onChangeText={(v) => setF({ ...f, le: v })} keyboardType="numeric" />
          <Btn label="Save loan" onPress={() => go(async () => { await post("/finance/loans", { name: f.lname, principal: parseFloat(f.lp), outstanding: parseFloat(f.lo), emi: parseFloat(f.le), due_day: 5 }); setSheet(null); }, "Loan saved")} />
        </>}
        <Text style={t.small}>TEAMLO AI never asks for UPI PINs, OTPs or bank passwords and never makes payments.</Text>
      </Sheet>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 10, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 8, flexWrap: "wrap" },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  stat: { minWidth: 100, flexGrow: 1, padding: 14, gap: 2 },
  track: { height: 6, borderRadius: 3, backgroundColor: c.surfaceTertiary, overflow: "hidden" },
  fill: { height: 6, backgroundColor: c.brandPrimary },
}));
