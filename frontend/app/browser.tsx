import { useRouter } from "expo-router";
import { useState } from "react";
import { Text, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";

import { post, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Empty, Field, Header, StatusPill, timeAgo, useBottomSpace, useText } from "@/src/ui";

export default function Browser() {
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const q = useQ<any[]>("/browser/sessions", 4000);
  const [url, setUrl] = useState("https://");
  const [goal, setGoal] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <View style={s.root}>
      <Header title="Browser Automation" />
      <KeyboardAwareScrollView bottomOffset={24} contentContainerStyle={[s.content, { paddingBottom: bottom }]} keyboardShouldPersistTaps="handled">
        <Card style={{ gap: 10 }}>
          <Field label="Start URL" value={url} onChangeText={setUrl} placeholder="https://example.com" testID="browser-url-input" />
          <Field label="Goal" value={goal} onChangeText={setGoal} multiline placeholder="e.g. Find the pricing plans and list them" testID="browser-goal-input" />
          <Btn label="Start session" icon="globe" loading={busy} testID="browser-start-button" onPress={async () => {
            setBusy(true);
            try { const r = await post("/browser/sessions", { url: url.trim(), goal: goal.trim() }); router.push(`/browser/${r.id}`); } catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); }
          }} />
          <Text style={t.small}>A real headless browser on the server. It respects CAPTCHAs and logins (never bypasses them) and asks your approval before submitting, buying or sending anything.</Text>
        </Card>
        <Text style={t.label}>Session history</Text>
        {(q.data ?? []).length === 0 && <Empty icon="globe" title="No sessions yet" testID="browser-empty" />}
        {(q.data ?? []).map((b) => (
          <Card key={b.id} style={s.row} onPress={() => router.push(`/browser/${b.id}`)} testID={`browser-session-${b.id}`}>
            <View style={{ flex: 1 }}><Text style={t.body} numberOfLines={1}>{b.goal}</Text><Text style={t.small} numberOfLines={1}>{b.url} · {timeAgo(b.created_at)}</Text></View>
            <StatusPill status={b.status === "queued" ? "pending" : b.status} />
          </Card>
        ))}
      </KeyboardAwareScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 10, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 10, padding: 14 },
}));
