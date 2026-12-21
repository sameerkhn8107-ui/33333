import { useEffect, useState } from "react";
import { ScrollView, Text, View } from "react-native";

import { put, useQ } from "@/src/api";
import { makeStyles } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Header, Options, Pill, useBottomSpace, useText } from "@/src/ui";
import { tog } from "@/src/util";

export default function Models() {
  const s = useStyles();
  const t = useText();
  const toast = useToast();
  const bottom = useBottomSpace(false);
  const m = useQ<any>("/ai/models");
  const u = useQ<any>("/ai/usage");
  const [cfg, setCfg] = useState<any>(null);
  useEffect(() => { if (m.data && !cfg) setCfg(m.data.settings); }, [m.data, cfg]);
  const avail = (m.data?.models ?? []).filter((x: any) => x.available);
  return (
    <View style={s.root}>
      <Header title="AI Models" />
      <ScrollView contentContainerStyle={[s.content, { paddingBottom: bottom }]}>
        {cfg && <Card style={{ gap: 10 }}>
          <Text style={t.label}>Primary model (all 515 agents share it)</Text>
          <Options testIDPrefix="model-primary" items={avail.map((x: any) => ({ key: x.id, label: x.label }))} selected={[cfg.primary]} onToggle={(k) => setCfg({ ...cfg, primary: k })} />
          <Text style={t.label}>Fallback models (tried in order if the primary fails or is rate-limited)</Text>
          <Options testIDPrefix="model-fallback" items={avail.filter((x: any) => x.id !== cfg.primary).map((x: any) => ({ key: x.id, label: x.label }))} selected={cfg.fallbacks} onToggle={(k) => setCfg({ ...cfg, fallbacks: tog(cfg.fallbacks, k) })} />
          <Options testIDPrefix="model-auto-fallback" items={[{ key: "on", label: "Auto-fallback to built-in models" }, { key: "off", label: "No automatic fallback" }]} selected={[cfg.fallback_enabled ? "on" : "off"]} onToggle={(k) => setCfg({ ...cfg, fallback_enabled: k === "on" })} />
          <Btn label="Save" icon="check" testID="model-save" onPress={async () => { try { await put("/ai/settings", cfg); toast.show("Saved", "success"); } catch (e: any) { toast.show(e.message, "error"); } }} />
        </Card>}
        <Text style={t.label}>All models</Text>
        {(m.data?.models ?? []).map((x: any) => (
          <Card key={x.id} style={{ gap: 4 }} testID={`model-${x.id}`}>
            <View style={s.row}><Text style={[t.body, { flex: 1 }]}>{x.label}</Text><Pill label={x.available ? "Available" : "Needs key"} t={x.available ? "success" : "neutral"} /></View>
            <Text style={t.small}>{x.via === "emergent" ? "Emergent Universal Key" : `Your ${x.via} key`} · {x.caps.join(", ")}{x.price ? ` · ~$${x.price[0]}/$${x.price[1]} per 1M tokens (est.)` : ""}</Text>
            {x.needs && <Text style={t.small}>{x.needs}</Text>}
          </Card>
        ))}
        <Text style={t.label}>Usage (last 30 days)</Text>
        <Card style={{ gap: 6 }} testID="model-usage">
          {u.data && <Text style={t.body}>{u.data.totals.calls} calls · {u.data.totals.tokens.toLocaleString()} tokens · ~${u.data.totals.cost_usd_est} · {u.data.totals.errors} errors</Text>}
          {(u.data?.by_model ?? []).map((b: any) => <Text key={b._id} style={t.small}>{b._id}: {b.calls} calls, {(b.prompt + b.completion).toLocaleString()} tokens{b.est ? " (est.)" : ""}, ~${b.cost.toFixed(4)}, {b.errors} errors</Text>)}
          {u.data && <Text style={t.small}>{u.data.note}</Text>}
        </Card>
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { padding: 20, gap: 10, maxWidth: 800, width: "100%", alignSelf: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
}));
