import { useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, Text, View } from "react-native";

import { post, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Empty, Field, Header, Pill, timeAgo, useBottomSpace, useText } from "@/src/ui";

export default function AppBuilder() {
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const apps = useQ<any[]>("/built-apps");
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const build = async () => {
    setBusy(true);
    try { const a = await post("/built-apps", { prompt }); setPrompt(""); apps.refetch(); router.push(`/built-app/${a.id}`); }
    catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); }
  };
  return (
    <View style={s.root}>
      <Header title="AI App Builder" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]} keyboardShouldPersistTaps="handled">
        <Card style={{ gap: 8 }}>
          <Field label="Describe the app you want" value={prompt} onChangeText={setPrompt} multiline placeholder="e.g. A gym workout logger with exercises, sets, reps and a weekly total" testID="appb-prompt-input" />
          <Btn icon="zap" label={busy ? "Building your app…" : "Build app"} loading={busy} disabled={prompt.trim().length < 5} onPress={build} testID="appb-build-button" />
          <Text style={t.small}>TEAMLO AI writes a complete, working mobile web app. Open it, refine it with plain instructions, undo changes and share a link.</Text>
        </Card>
        {(apps.data ?? []).length === 0 && !apps.isLoading && <Empty icon="layout" title="No apps yet" body="Describe your first app above." testID="appb-empty" />}
        {(apps.data ?? []).map((a) => (
          <Card key={a.id} onPress={() => router.push(`/built-app/${a.id}`)} style={{ gap: 4 }} testID={`appb-app-${a.id}`}>
            <View style={s.row}><Text style={[t.h3, { flex: 1 }]}>{a.name}</Text><Pill label={`v${a.versions}`} t="info" /></View>
            <Text style={t.body} numberOfLines={2}>{a.description}</Text>
            <Text style={t.small}>Updated {timeAgo(a.updated_at)}</Text>
          </Card>
        ))}
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 12, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
}));
