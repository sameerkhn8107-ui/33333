import Feather from "@react-native-vector-icons/feather";
import { Linking, Pressable, Text, View } from "react-native";

import { api, BASE } from "@/src/api";
import { F, makeStyles, useTheme } from "@/src/theme";
import { Card, IconName, Pill } from "@/src/ui";

export type HubAgent = {
  id: string; name: string; role: string; category: string; focus: string; icon: IconName; color_hue: number; monogram: string;
  tagline: string; showcase?: { likes: number; rating: number; label: string }; likes: number; ratings_count: number; avg_rating: number | null; uses: number; source?: string; match?: number;
};

export function AgentAvatar({ a, size = 44 }: { a: Pick<HubAgent, "color_hue" | "monogram" | "icon">; size?: number }) {
  const bg = `hsl(${a.color_hue}, 52%, 44%)`;
  return (
    <View style={{ width: size, height: size, borderRadius: size * 0.32, backgroundColor: bg, alignItems: "center", justifyContent: "center" }}>
      <Text style={{ color: "#fff", fontFamily: F.semibold, fontSize: size * 0.34, letterSpacing: 0.5 }}>{a.monogram}</Text>
      <View style={{ position: "absolute", right: -3, bottom: -3, width: size * 0.42, height: size * 0.42, borderRadius: size, backgroundColor: "#fff", alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: "#E6E6EE" }}>
        <Feather name={a.icon} size={size * 0.22} color={bg} />
      </View>
    </View>
  );
}

export function Stars({ value, size = 13, onRate, testIDPrefix }: { value: number | null; size?: number; onRate?: (n: number) => void; testIDPrefix?: string }) {
  const { colors } = useTheme();
  return (
    <View style={{ flexDirection: "row", gap: onRate ? 6 : 2 }}>
      {[1, 2, 3, 4, 5].map((n) => (
        <Pressable key={n} disabled={!onRate} onPress={() => onRate?.(n)} hitSlop={6} testID={testIDPrefix ? `${testIDPrefix}-${n}` : undefined}>
          <Feather name="star" size={size} color={value && n <= Math.round(value) ? "#E8A317" : colors.border} />
        </Pressable>
      ))}
    </View>
  );
}

export function AgentCard({ a, onPress, testID }: { a: HubAgent; onPress: () => void; testID?: string }) {
  const s = useStyles();
  const { colors } = useTheme();
  return (
    <Card style={s.card} onPress={onPress} testID={testID}>
      <AgentAvatar a={a} />
      <View style={{ flex: 1, gap: 2 }}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
          <Text style={s.name} numberOfLines={1}>{a.name}</Text>
          {a.source && a.source !== "catalog" && <Pill label="New" t="lime" />}
          {!!a.showcase && <Pill label={`Showcase ${(a.showcase.likes / 1000).toFixed(1)}K · ${a.showcase.rating}★`} t="premium" />}
        </View>
        <Text style={s.role} numberOfLines={1}>{a.role} · {a.category}</Text>
        <Text style={s.tag} numberOfLines={1}>{a.tagline}</Text>
        <View style={s.meta}>
          <Feather name="heart" size={11} color={colors.muted} /><Text style={s.metaT}>{a.likes}</Text>
          <Feather name="star" size={11} color={colors.muted} /><Text style={s.metaT}>{a.avg_rating ? `${a.avg_rating} (${a.ratings_count})` : "No ratings yet"}</Text>
          <Feather name="activity" size={11} color={colors.muted} /><Text style={s.metaT}>{a.uses} uses (real)</Text>
        </View>
      </View>
      <Feather name="chevron-right" size={18} color={colors.muted} />
    </Card>
  );
}

export async function openFile(fileId: string) {
  const l = await api<{ path: string }>(`/files/${fileId}/link`);
  await Linking.openURL(`${BASE}${l.path}`);
}

export async function openDoc(docId: string, share = false) {
  const l = await api<{ path: string }>(`/documents/${docId}/link${share ? "?share=true" : ""}`);
  const url = `${BASE}${l.path}`;
  if (!share) await Linking.openURL(url);
  return url;
}

const useStyles = makeStyles((c) => ({
  card: { flexDirection: "row", alignItems: "center", gap: 12, padding: 14 },
  name: { fontFamily: F.medium, fontSize: 16, color: c.onSurface },
  role: { fontFamily: F.regular, fontSize: 12, color: c.muted },
  tag: { fontFamily: F.regular, fontSize: 13, color: c.onSurface },
  meta: { flexDirection: "row", alignItems: "center", gap: 4, marginTop: 4 },
  metaT: { fontFamily: F.regular, fontSize: 11, color: c.muted, marginRight: 8 },
}));
