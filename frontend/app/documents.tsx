import { useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, Text, View } from "react-native";

import { post, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Empty, Field, Header, Options, Pill, RoundBtn, Sheet, StatusPill, timeAgo, useBottomSpace, useText } from "@/src/ui";

export const DOC_FORMATS = ["pdf", "docx", "xlsx", "pptx", "csv", "txt", "md", "png", "jpg", "zip"];

export default function Documents() {
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const [folder, setFolder] = useState("");
  const q = useQ<any>(`/documents?folder=${encodeURIComponent(folder)}`, 4000);
  const files = useQ<any[]>("/files");
  const [open, setOpen] = useState(false);
  const [imp, setImp] = useState(false);
  const [f, setF] = useState({ prompt: "", format: "pdf", title: "" });
  const [busy, setBusy] = useState(false);
  const gen = async () => {
    if (f.prompt.trim().length < 3) return toast.show("Describe the document", "error");
    setBusy(true);
    try { const d = await post("/documents/generate", { prompt: f.prompt, format: f.format, title: f.title || undefined }); setOpen(false); setF({ prompt: "", format: "pdf", title: "" }); router.push(`/document/${d.id}`); }
    catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); }
  };
  const items = q.data?.items ?? [];
  return (
    <View style={s.root}>
      <Header title="Documents" right={<><RoundBtn icon="upload" testID="docs-import-button" onPress={() => setImp(true)} /><RoundBtn icon="plus" dark testID="docs-new-button" onPress={() => setOpen(true)} /></>} />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]}>
        <Options testIDPrefix="docs-folder" items={[{ key: "", label: "All" }, ...(q.data?.folders ?? []).map((x: string) => ({ key: x, label: x }))]} selected={[folder]} onToggle={setFolder} />
        {items.length === 0 && <Empty icon="file-text" title="No documents yet" body="Generate reports, spreadsheets and decks with your agents, or import a file to analyse it." action="Generate document" onAction={() => setOpen(true)} testID="docs-empty" />}
        {items.map((d: any) => (
          <Card key={d.id} style={s.row} onPress={() => router.push(`/document/${d.id}`)} testID={`doc-${d.id}`}>
            <Pill label={d.format.toUpperCase()} t="info" />
            <View style={{ flex: 1 }}><Text style={t.body} numberOfLines={1}>{d.title}</Text><Text style={t.small}>{d.folder} · v{d.versions.length || 0} · {timeAgo(d.updated_at)}</Text></View>
            <StatusPill status={d.status === "ready" ? "completed" : d.status === "generating" ? "running" : "failed"} />
          </Card>
        ))}
      </ScrollView>
      <Sheet visible={open} onClose={() => setOpen(false)} title="Generate document">
        <Field label="What should it contain?" value={f.prompt} onChangeText={(v) => setF({ ...f, prompt: v })} multiline placeholder="e.g. A business plan for a cloud kitchen with a 12-month cost table" testID="docs-prompt-input" />
        <Field label="Title (optional)" value={f.title} onChangeText={(v) => setF({ ...f, title: v })} testID="docs-title-input" />
        <Options testIDPrefix="docs-format" items={DOC_FORMATS.map((k) => ({ key: k, label: k.toUpperCase() }))} selected={[f.format]} onToggle={(k) => setF({ ...f, format: k })} />
        <Btn label="Generate" icon="zap" loading={busy} onPress={gen} testID="docs-generate-button" />
      </Sheet>
      <Sheet visible={imp} onClose={() => setImp(false)} title="Import & analyse a file">
        {(files.data ?? []).length === 0 ? <Empty icon="file" title="Upload a file first" action="Open Files" onAction={() => { setImp(false); router.push("/files"); }} /> :
          files.data!.map((x) => (
            <Card key={x.id} style={s.row} testID={`docs-import-${x.id}`} onPress={async () => {
              try { toast.show("Analysing…"); const d = await post("/documents/import", { file_id: x.id, analyze: true }); setImp(false); router.push(`/document/${d.id}`); } catch (e: any) { toast.show(e.message, "error"); }
            }}><Text style={[t.body, { flex: 1 }]} numberOfLines={1}>{x.original_filename}</Text></Card>
          ))}
      </Sheet>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 10, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 10, padding: 14 },
}));
