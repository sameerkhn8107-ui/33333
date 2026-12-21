import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, Share, Text, View } from "react-native";

import { del, post, put, useQ } from "@/src/api";
import { openDoc } from "@/src/hub";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, ErrorView, Field, Header, Loading, MD, Options, Pill, Sheet, timeAgo, useBottomSpace, useText } from "@/src/ui";
import { DOC_FORMATS } from "../documents";

export default function DocumentScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const q = useQ<any>(`/documents/${id}`, 3000);
  const [edit, setEdit] = useState(false);
  const [title, setTitle] = useState("");
  const [folder, setFolder] = useState("");
  const [regen, setRegen] = useState("");
  const d = q.data;
  const run = async (fn: () => Promise<any>, ok: string) => { try { await fn(); toast.show(ok, "success"); q.refetch(); } catch (e: any) { toast.show(e.message, "error"); } };
  if (q.isLoading) return <View style={s.root}><Header title="Document" /><Loading /></View>;
  if (q.error || !d) return <View style={s.root}><Header title="Document" /><ErrorView message={(q.error as Error)?.message ?? "Not found"} /></View>;
  const ready = d.status === "ready" && d.current_file_id;
  return (
    <View style={s.root}>
      <Header title="Document" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]}>
        <Card style={{ gap: 8 }}>
          <Text style={t.h2} testID="doc-title">{d.title}</Text>
          <View style={s.wrap}><Pill label={d.format.toUpperCase()} t="info" /><Pill label={d.status} t={d.status === "ready" ? "success" : d.status === "failed" ? "error" : "warning"} testID="doc-status" /><Pill label={d.folder} /></View>
          {d.status === "generating" && <Text style={t.small}>Your agents are writing this document. It appears here when the file is validated.</Text>}
          {!!d.error && <Text style={[t.small, { color: "#C33" }]}>{d.error}</Text>}
          <View style={s.wrap}>
            <Btn small icon="download" label="Open / download" disabled={!ready} testID="doc-download" onPress={() => openDoc(d.id).catch((e) => toast.show(e.message, "error"))} />
            <Btn small variant="light" icon="share" label="Share link" disabled={!ready} testID="doc-share" onPress={async () => { try { const url = await openDoc(d.id, true); await Share.share({ message: url }); } catch (e: any) { toast.show(e.message, "error"); } }} />
            <Btn small variant="light" icon="edit-2" label="Rename" testID="doc-rename" onPress={() => { setTitle(d.title); setFolder(d.folder); setEdit(true); }} />
            <Btn small variant="danger" icon="trash-2" label="Delete" testID="doc-delete" onPress={() => run(async () => { await del(`/documents/${d.id}`); router.back(); }, "Deleted")} />
          </View>
        </Card>
        {d.analysis && <Card style={{ gap: 6 }}><Text style={t.label}>AI analysis</Text><MD text={d.analysis} /></Card>}
        {d.content_md && d.source !== "uploaded" && (
          <Card style={{ gap: 10 }}>
            <Text style={t.label}>Convert to another format</Text>
            <Options testIDPrefix="doc-convert" items={DOC_FORMATS.filter((f) => f !== d.format).map((k) => ({ key: k, label: k.toUpperCase() }))} selected={[]} onToggle={(k) => run(() => post(`/documents/${d.id}/convert`, { format: k }), `Converted to ${k.toUpperCase()}`)} />
            <Field label="Regenerate with changes" value={regen} onChangeText={setRegen} placeholder="e.g. Add a risks section and shorten the intro" testID="doc-regen-input" />
            <Btn small icon="refresh-cw" label="Regenerate" disabled={d.status === "generating"} testID="doc-regen-button" onPress={() => run(() => post(`/documents/${d.id}/regenerate`, { instructions: regen || "Improve and update this document" }), "Regenerating…")} />
          </Card>
        )}
        <Card style={{ gap: 8 }} testID="doc-versions">
          <Text style={t.label}>Version history</Text>
          {d.versions.map((v: any) => <Text key={v.version} style={t.body}>v{v.version} · {v.format.toUpperCase()} · {Math.round(v.size / 1024)} KB · {v.note} · {timeAgo(v.created_at)}</Text>)}
        </Card>
        {d.preview ? <Card style={{ gap: 6 }}><Text style={t.label}>Preview</Text><MD text={d.preview} /></Card> : null}
      </ScrollView>
      <Sheet visible={edit} onClose={() => setEdit(false)} title="Rename & organise">
        <Field label="Title" value={title} onChangeText={setTitle} testID="doc-title-input" />
        <Field label="Folder" value={folder} onChangeText={setFolder} testID="doc-folder-input" />
        <Btn label="Save" testID="doc-save" onPress={() => run(async () => { await put(`/documents/${d.id}`, { title, folder }); setEdit(false); }, "Saved")} />
      </Sheet>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 12, maxWidth: 800, width: "100%", alignSelf: "center" },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
}));
