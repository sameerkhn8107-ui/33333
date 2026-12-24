import * as Clipboard from "expo-clipboard";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Linking, Platform, ScrollView, Text, View } from "react-native";
import { WebView } from "react-native-webview";

import { BASE, del, post, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, ErrorView, Field, Header, Loading, Pill, Sheet, useBottomSpace, useText } from "@/src/ui";

export default function BuiltApp() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const app = useQ<any>(`/built-apps/${id}`);
  const [ins, setIns] = useState("");
  const [busy, setBusy] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [nonce, setNonce] = useState(0);
  if (app.isLoading) return <View style={s.root}><Header title="App" /><Loading /></View>;
  if (app.error || !app.data) return <View style={s.root}><Header title="App" /><ErrorView message={(app.error as any)?.message ?? "Not found"} onRetry={app.refetch} /></View>;
  const a = app.data;
  const url = `${BASE}/api/built-apps/${a.id}/view?k=${a.share_key}`;
  const act = async (k: string, fn: () => Promise<any>, ok: string) => {
    setBusy(k);
    try { await fn(); await app.refetch(); setNonce((n) => n + 1); toast.show(ok, "success"); } catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(""); }
  };
  return (
    <View style={s.root}>
      <Header title={a.name} right={<Pill label={`v${a.versions}`} t="info" />} />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]} keyboardShouldPersistTaps="handled">
        <Text style={t.body}>{a.description}</Text>
        {Platform.OS === "web" ? (
          <Card style={{ gap: 8 }}>
            <Text style={t.small}>Opens in a new tab in a secure sandbox.</Text>
            <Btn icon="external-link" label="Open app" onPress={() => Linking.openURL(url)} testID="built-open" />
          </Card>
        ) : (
          <View style={s.frame} testID="built-webview"><WebView key={nonce} source={{ uri: url }} originWhitelist={["*"]} style={{ flex: 1 }} /></View>
        )}
        <Card style={{ gap: 8 }}>
          <Field label="Change something" value={ins} onChangeText={setIns} multiline placeholder="e.g. Add a dark mode toggle and a reset button" testID="built-instruction-input" />
          <Btn icon="edit-3" label="Apply change" loading={busy === "edit"} disabled={ins.trim().length < 3} testID="built-apply"
            onPress={() => act("edit", async () => { await post(`/built-apps/${a.id}/edit`, { instruction: ins }); setIns(""); }, "App updated")} />
          <View style={s.row}>
            <Btn small variant="light" icon="rotate-ccw" label="Undo last change" disabled={a.versions < 2} loading={busy === "undo"} onPress={() => act("undo", () => post(`/built-apps/${a.id}/undo`), "Reverted")} testID="built-undo" />
            <Btn small variant="light" icon="link" label="Copy share link" onPress={async () => { await Clipboard.setStringAsync(url); toast.show("Link copied", "success"); }} testID="built-share" />
            <Btn small variant="danger" icon="trash-2" label="Delete" onPress={() => setConfirm(true)} testID="built-delete" />
          </View>
          <Text style={t.small}>Anyone with the share link can use this app. It runs isolated and cannot read your TEAMLO AI data.</Text>
        </Card>
      </ScrollView>
      <Sheet visible={confirm} onClose={() => setConfirm(false)} title="Delete this app?">
        <Text style={t.muted}>The app and its share link stop working permanently.</Text>
        <Btn variant="danger" label="Delete app" testID="built-delete-confirm" onPress={async () => { await del(`/built-apps/${a.id}`); setConfirm(false); router.back(); }} />
      </Sheet>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 12, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 8, flexWrap: "wrap" },
  frame: { height: 520, borderRadius: 16, overflow: "hidden", borderWidth: 1, borderColor: c.border, backgroundColor: c.surfaceSecondary },
}));
