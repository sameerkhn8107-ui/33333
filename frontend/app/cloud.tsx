import { useState } from "react";
import { ScrollView, Text, TextInput, View } from "react-native";

import { api, del, post, put, useQ } from "@/src/api";
import { F, makeStyles, useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Empty, Field, Header, Pill, TextTabs, timeAgo, useBottomSpace, useText } from "@/src/ui";

function RunOut({ r }: { r: any }) {
  const s = useStyles();
  const t = useText();
  return (
    <View style={{ gap: 6 }}>
      <View style={s.row}>
        <Pill label={r.exit_code === 0 ? "Success" : r.timed_out ? "Timed out" : "Failed"} t={r.exit_code === 0 ? "success" : "error"} />
        <Text style={t.small}>{r.duration_ms} ms{r.files_changed?.length ? ` · saved ${r.files_changed.join(", ")}` : ""}</Text>
      </View>
      {!!r.stdout && <Text style={s.mono} selectable>{r.stdout}</Text>}
      {!!r.stderr && <Text style={[s.mono, s.err]} selectable>{r.stderr}</Text>}
    </View>
  );
}

export default function Cloud() {
  const s = useStyles();
  const t = useText();
  const toast = useToast();
  const { colors } = useTheme();
  const bottom = useBottomSpace(false);
  const [tab, setTab] = useState("operator");
  const files = useQ<any>("/cloud/files");
  const runs = useQ<any[]>("/cloud/runs");
  const [goal, setGoal] = useState("");
  const [op, setOp] = useState<any>(null);
  const [code, setCode] = useState('print("Hello from my TEAMLO AI Cloud Computer")');
  const [last, setLast] = useState<any>(null);
  const [edit, setEdit] = useState<{ path: string; content: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const go = async (fn: () => Promise<any>) => { setBusy(true); try { return await fn(); } catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); files.refetch(); runs.refetch(); } };

  return (
    <View style={s.root}>
      <Header title="Cloud Computer" />
      <TextTabs items={[{ key: "operator", label: "AI operator" }, { key: "code", label: "Run code" }, { key: "files", label: "Files" }, { key: "history", label: "History" }]} value={tab} onChange={setTab} testIDPrefix="cloud-tab" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]} keyboardShouldPersistTaps="handled">
        <Text style={t.small}>Your private cloud machine: files persist in your account, Python 3.11 runs in an isolated sandbox (no internet, 20 s CPU, 768 MB). For websites, use Browser Automation.</Text>
        {tab === "operator" && <>
          <Card style={{ gap: 8 }}>
            <Field label="What should your Cloud Computer do?" value={goal} onChangeText={setGoal} multiline placeholder="e.g. Read sales.csv, compute monthly growth and save report.md" testID="cloud-goal-input" />
            <Btn icon="cpu" label="Plan, write & run" loading={busy} disabled={goal.trim().length < 3} testID="cloud-operator-button"
              onPress={async () => { const r = await go(() => post("/cloud/operator", { goal })); if (r) { setOp(r); toast.show(r.ok ? "Done" : "Could not finish; see the errors", r.ok ? "success" : "error"); } }} />
          </Card>
          {op?.attempts?.map((a: any) => (
            <Card key={a.attempt} style={{ gap: 6 }} testID={`cloud-attempt-${a.attempt}`}>
              <Text style={t.h3}>Attempt {a.attempt}{a.attempt > 1 ? " (self-healed)" : ""}</Text>
              {!!a.plan && <Text style={t.body}>{a.plan}</Text>}
              <Text style={s.mono} numberOfLines={12}>{a.run.code}</Text>
              <RunOut r={a.run} />
            </Card>
          ))}
        </>}
        {tab === "code" && <>
          <Card style={{ gap: 8 }}>
            <TextInput value={code} onChangeText={setCode} multiline autoCapitalize="none" autoCorrect={false} style={[s.mono, s.editor]} placeholderTextColor={colors.muted} testID="cloud-code-input" />
            <Btn icon="play" label="Run" loading={busy} testID="cloud-run-button" onPress={async () => { const r = await go(() => post("/cloud/run", { code })); if (r) setLast(r); }} />
          </Card>
          {last && <Card testID="cloud-run-output"><RunOut r={last} /></Card>}
        </>}
        {tab === "files" && <>
          <Card style={{ gap: 8 }}>
            {edit ? <>
              <Field label="File name" value={edit.path} onChangeText={(v) => setEdit({ ...edit, path: v })} testID="cloud-file-path" />
              <TextInput value={edit.content} onChangeText={(v) => setEdit({ ...edit, content: v })} multiline autoCapitalize="none" autoCorrect={false} style={[s.mono, s.editor]} testID="cloud-file-content" />
              <View style={s.row}>
                <Btn small icon="save" label="Save" loading={busy} testID="cloud-file-save" onPress={() => go(async () => { await put("/cloud/file", edit); setEdit(null); toast.show("Saved", "success"); })} />
                {edit.path.endsWith(".py") && <Btn small variant="light" icon="play" label="Save & run" onPress={() => go(async () => { await put("/cloud/file", edit); setLast(await post(`/cloud/run-file?path=${encodeURIComponent(edit.path)}`)); setTab("code"); })} />}
                <Btn small variant="outline" label="Cancel" onPress={() => setEdit(null)} />
              </View>
            </> : <Btn small icon="file-plus" label="New file" testID="cloud-new-file" onPress={() => setEdit({ path: "notes.txt", content: "" })} />}
          </Card>
          <Text style={t.label}>{files.data?.files?.length ?? 0} / {files.data?.limit_files ?? 60} files · {Math.round((files.data?.used_bytes ?? 0) / 1024)} KB</Text>
          {(files.data?.files ?? []).length === 0 && <Empty icon="folder" title="No files yet" body="Create one, or ask the AI operator to make files for you." testID="cloud-files-empty" />}
          {(files.data?.files ?? []).map((f: any) => (
            <Card key={f.path} style={s.row} testID={`cloud-file-${f.path}`}>
              <View style={{ flex: 1 }}><Text style={t.h3}>{f.path}</Text><Text style={t.small}>{f.size} B · {timeAgo(f.updated_at)}</Text></View>
              <Btn small variant="light" label="Open" onPress={() => go(async () => { const x = await api(`/cloud/file?path=${encodeURIComponent(f.path)}`); setEdit({ path: x.path, content: x.content }); })} />
              <Btn small variant="danger" icon="trash-2" label="" onPress={() => go(async () => { await del(`/cloud/file?path=${encodeURIComponent(f.path)}`); toast.show("Deleted"); })} />
            </Card>
          ))}
        </>}
        {tab === "history" && <>
          {(runs.data ?? []).length > 0 && <Btn variant="light" icon="trash-2" label="Clear run history" testID="cloud-clear-history" onPress={() => go(async () => { await del("/cloud/runs"); toast.show("History cleared"); })} />}
          {(runs.data ?? []).length === 0 && <Empty icon="clock" title="No runs yet" testID="cloud-runs-empty" />}
          {(runs.data ?? []).map((r) => (
            <Card key={r.id} style={{ gap: 6 }}>
              <Text style={t.small}>{r.source === "operator" ? `AI operator · ${r.goal ?? ""}` : r.source} · {timeAgo(r.created_at)}</Text>
              <RunOut r={r} />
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
  mono: { fontFamily: F.regular, fontSize: 12, color: c.onSurface, backgroundColor: c.surface, borderRadius: 10, padding: 10, borderWidth: 1, borderColor: c.border },
  err: { color: c.onErrorTint, backgroundColor: c.errorTint },
  editor: { minHeight: 180, textAlignVertical: "top" },
}));
