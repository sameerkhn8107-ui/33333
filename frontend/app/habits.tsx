import { useState } from "react";
import { ScrollView, Text, View } from "react-native";

import { del, post, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Empty, Field, Header, Options, Pill, RoundBtn, Sheet, useBottomSpace, useText } from "@/src/ui";

export default function Habits() {
  const s = useStyles();
  const t = useText();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const q = useQ<any[]>("/habits");
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ name: "", schedule: "daily", routine: "none" });
  const [cmd, setCmd] = useState("");
  const [reply, setReply] = useState("");
  const go = async (fn: () => Promise<any>, ok?: string) => { try { const r = await fn(); if (ok) toast.show(ok, "success"); q.refetch(); return r; } catch (e: any) { toast.show(e.message, "error"); } };
  const groups = ["morning", "evening", "none"];
  return (
    <View style={s.root}>
      <Header title="Habit Tracker" right={<RoundBtn icon="plus" dark testID="habit-new-button" onPress={() => setOpen(true)} />} />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]} keyboardShouldPersistTaps="handled">
        <Card style={{ gap: 8 }}>
          <Field value={cmd} onChangeText={setCmd} placeholder='e.g. "Add a daily 2-hour study habit" or "Show my 30-day habit report"' testID="habit-command-input" />
          <Btn small icon="zap" label="Ask habit agent" testID="habit-command-button" onPress={() => go(async () => { const r = await post("/habits/command", { text: cmd }); setReply(r.message); setCmd(""); })} />
          {!!reply && <Text style={t.body} testID="habit-command-reply">{reply}</Text>}
        </Card>
        {(q.data ?? []).length === 0 && <Empty icon="check-circle" title="No habits yet" action="Add habit" onAction={() => setOpen(true)} testID="habit-empty" />}
        {groups.map((g) => {
          const hs = (q.data ?? []).filter((h) => h.routine === g);
          if (!hs.length) return null;
          return (
            <View key={g} style={{ gap: 10 }}>
              <Text style={t.label}>{g === "none" ? "Anytime" : `${g[0].toUpperCase()}${g.slice(1)} routine`}</Text>
              {hs.map((h) => (
                <Card key={h.id} style={{ gap: 8 }} testID={`habit-${h.id}`}>
                  <View style={s.row}>
                    <Text style={[t.h3, { flex: 1 }]}>{h.name}</Text>
                    <Pill label={h.schedule} />
                    <RoundBtn icon="trash-2" onPress={() => go(() => del(`/habits/${h.id}`), "Habit removed")} testID={`habit-delete-${h.id}`} />
                  </View>
                  <Text style={t.small} testID={`habit-stats-${h.id}`}>Streak {h.stats.current_streak} · Best {h.stats.longest_streak} · 30-day {h.stats.completion_30d}% · Skipped {h.stats.skipped_30d}</Text>
                  <View style={s.dots}>{Array.from({ length: 14 }).map((_, i) => {
                    const d = new Date(Date.now() - (13 - i) * 86400000).toISOString().slice(0, 10);
                    return <View key={i} style={[s.dot, h.stats.calendar.includes(d) && s.dotOn]} />;
                  })}</View>
                  <View style={s.row}>
                    {h.stats.done_today ? <Btn small variant="light" icon="rotate-ccw" label="Undo" onPress={() => go(() => post(`/habits/${h.id}/checkin`, { status: "undo" }))} testID={`habit-undo-${h.id}`} />
                      : <Btn small icon="check" label="Done" onPress={() => go(() => post(`/habits/${h.id}/checkin`, { status: "done" }), "Nice work!")} testID={`habit-done-${h.id}`} />}
                    <Btn small variant="light" icon="skip-forward" label="Skip" onPress={() => go(() => post(`/habits/${h.id}/checkin`, { status: "skipped", reason: "" }), "Skipped")} testID={`habit-skip-${h.id}`} />
                  </View>
                </Card>
              ))}
            </View>
          );
        })}
      </ScrollView>
      <Sheet visible={open} onClose={() => setOpen(false)} title="New habit">
        <Field label="Habit" value={f.name} onChangeText={(v) => setF({ ...f, name: v })} placeholder="e.g. Study 2 hours" testID="habit-name-input" />
        <Options testIDPrefix="habit-schedule" items={["daily", "weekly", "monthly"].map((k) => ({ key: k, label: k }))} selected={[f.schedule]} onToggle={(k) => setF({ ...f, schedule: k })} />
        <Options testIDPrefix="habit-routine" items={[{ key: "none", label: "Anytime" }, { key: "morning", label: "Morning" }, { key: "evening", label: "Evening" }]} selected={[f.routine]} onToggle={(k) => setF({ ...f, routine: k })} />
        <Btn label="Create habit" testID="habit-save-button" onPress={() => go(async () => { await post("/habits", f); setOpen(false); setF({ name: "", schedule: "daily", routine: "none" }); }, "Habit created")} />
      </Sheet>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 12, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 8, flexWrap: "wrap" },
  dots: { flexDirection: "row", gap: 4 },
  dot: { width: 14, height: 14, borderRadius: 4, backgroundColor: c.surfaceTertiary },
  dotOn: { backgroundColor: c.brandPrimary },
}));
