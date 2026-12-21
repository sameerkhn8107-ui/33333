import { useState } from "react";
import { ScrollView, Share, Text, View } from "react-native";

import { api, post, put, useQ } from "@/src/api";
import { storage } from "@/src/utils/storage";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Field, Header, Options, useBottomSpace, useText } from "@/src/ui";

export default function Privacy() {
  const s = useStyles();
  const t = useText();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const ws = useQ<any>("/workspace");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const st = ws.data?.settings ?? {};
  return (
    <View style={s.root}>
      <Header title="Privacy & Data" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]}>
        <Card style={{ gap: 8 }}>
          <Text style={t.h3}>How your data is handled</Text>
          <Text style={t.body}>TEAMLO AI opens without an account. Everything you create lives in a private workspace tied to this device. Other people and other workspaces can never see your chats, files, documents or credentials. Likes and ratings count only in totals.</Text>
          <Text style={t.body}>API keys are encrypted on the server and never sent back to the app. Agents only receive the memory and files needed for their task.</Text>
        </Card>
        <Card style={{ gap: 8 }}>
          <Text style={t.label}>Share memory between agents</Text>
          <Options testIDPrefix="privacy-share" items={[{ key: "off", label: "Only per agent (default)" }, { key: "on", label: "Allow sharing" }]} selected={[st.share_memory_between_agents ? "on" : "off"]}
            onToggle={async (k) => { try { await put("/settings", { ...st, share_memory_between_agents: k === "on" }); ws.refetch(); toast.show("Saved", "success"); } catch (e: any) { toast.show(e.message, "error"); } }} />
        </Card>
        <Card style={{ gap: 8 }}>
          <Text style={t.label}>Export my data</Text>
          <Text style={t.small}>All your workspace data as JSON (credentials stay masked).</Text>
          <Btn small icon="download" label="Export" loading={busy} testID="privacy-export" onPress={async () => {
            setBusy(true);
            try { const d = await api("/privacy/export"); await Share.share({ message: JSON.stringify(d).slice(0, 900000), title: "TEAMLO AI export" }); } catch (e: any) { toast.show(e.message, "error"); } finally { setBusy(false); }
          }} />
        </Card>
        <Card style={{ gap: 8 }}>
          <Text style={t.label}>Delete all my data</Text>
          <Text style={t.small}>Permanently erases this workspace: agents, chats, documents, files, credentials, likes and ratings. Type DELETE to confirm.</Text>
          <Field value={confirm} onChangeText={setConfirm} placeholder="DELETE" testID="privacy-delete-confirm" />
          <Btn small variant="danger" icon="trash-2" label="Delete everything" disabled={confirm !== "DELETE"} testID="privacy-delete" onPress={async () => {
            try { await post("/privacy/delete-all", { confirm: "DELETE" }); await storage.secureRemove("velix_ws_token"); toast.show("All data deleted. Restart the app for a fresh workspace.", "success"); } catch (e: any) { toast.show(e.message, "error"); }
          }} />
        </Card>
        <Card style={{ gap: 6 }} testID="privacy-terms">
          <Text style={t.h3}>Terms of use</Text>
          <Text style={t.body}>1. Agents give general information, not professional medical, legal, financial or mental-health advice. 2. You are responsible for actions you approve (messages, bookings, purchases, publishing). 3. Connected services are used only with credentials you provide and within their own terms; TEAMLO AI never bypasses CAPTCHAs, logins or access controls. 4. AI output can be wrong; verify important facts. 5. Agent names are original brands that have not been legally cleared as trademarks. 6. Usage is rate-limited to protect the service.</Text>
        </Card>
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 12, maxWidth: 800, width: "100%", alignSelf: "center" },
}));
