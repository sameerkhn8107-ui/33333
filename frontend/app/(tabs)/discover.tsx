import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, FlatList, ScrollView, Text, View } from "react-native";

import { api, useQ } from "@/src/api";
import { AgentAvatar, AgentCard, HubAgent } from "@/src/hub";
import { F, makeStyles } from "@/src/theme";
import { Card, Empty, Options, SearchBar, Section, TextTabs, TopBar, useBottomSpace, useText } from "@/src/ui";

const SORTS = [{ key: "default", label: "Featured" }, { key: "used", label: "Most used" }, { key: "liked", label: "Most liked" }, { key: "rated", label: "Top rated" }, { key: "new", label: "Recently added" }, { key: "name", label: "A–Z" }];
const RANKS: [string, string][] = [["trending", "Trending"], ["most_liked", "Most liked"], ["top_rated", "Top rated"], ["most_used", "Most used"], ["rising", "Rising"], ["recently_popular", "Recently popular"], ["recently_added", "Recently added"]];

export default function Discover() {
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const bottom = useBottomSpace();
  const cats = useQ<any[]>("/hub/categories");
  const ranks = useQ<any>("/hub/rankings", 30000);
  const me = useQ<any>("/hub/me");
  const rec = useQ<any>("/hub/recommended");
  const [q, setQ] = useState("");
  const [dq, setDq] = useState("");
  const [cat, setCat] = useState("");
  const [sort, setSort] = useState("default");
  const [items, setItems] = useState<HubAgent[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);

  useEffect(() => { const h = setTimeout(() => setDq(q.trim()), 350); return () => clearTimeout(h); }, [q]);
  useEffect(() => {
    let live = true;
    setLoading(true);
    api<any>(`/hub/agents?limit_=40&offset=0&sort=${sort}&category=${encodeURIComponent(cat)}&q=${encodeURIComponent(dq)}`)
      .then((r) => { if (live) { setItems(r.items); setTotal(r.total); } }).finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [dq, cat, sort]);
  const more = async () => {
    if (loading || dq || items.length >= total) return;
    setLoading(true);
    try { const r = await api<any>(`/hub/agents?limit_=40&offset=${items.length}&sort=${sort}&category=${encodeURIComponent(cat)}`); setItems((x) => [...x, ...r.items]); } finally { setLoading(false); }
  };
  const open = (a: HubAgent) => router.push(`/hub/${a.id}`);
  const browsing = !dq && !cat && sort === "default";
  const strip = (title: string, list: HubAgent[] | undefined, id: string) => !list?.length ? null : (
    <View key={id}>
      <Section title={title} />
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 10, paddingRight: 20 }}>
        {list.map((a) => (
          <Card key={a.id} style={s.mini} onPress={() => open(a)} testID={`discover-${id}-${a.id}`}>
            <AgentAvatar a={a} size={38} />
            <Text style={s.miniName} numberOfLines={1}>{a.name}</Text>
            <Text style={t.small} numberOfLines={2}>{a.role}</Text>
          </Card>
        ))}
      </ScrollView>
    </View>
  );
  const header = (
    <View style={{ gap: 14 }}>
      <Text style={t.h1}>Discover Agents</Text>
      <Text style={t.muted}>{cats.data ? `${cats.data.reduce((n, c) => n + c.count, 0)} specialist agents in ${cats.data.length} categories` : "Loading catalog…"}</Text>
      <SearchBar value={q} onChangeText={setQ} placeholder='Try "I need an AI business advisor"' testID="discover-search-input" />
      <Options testIDPrefix="discover-cat" items={[{ key: "", label: "All" }, ...(cats.data ?? []).map((c) => ({ key: c.name, label: `${c.name} · ${c.count}` }))]} selected={[cat]} onToggle={(k) => setCat(k === cat ? "" : k)} />
      {!dq && <TextTabs items={SORTS} value={sort} onChange={setSort} testIDPrefix="discover-sort" />}
      {browsing && (
        <>
          {strip("Recently used", me.data?.recent, "recent")}
          {strip("Your favorites", me.data?.favorites, "fav")}
          {rec.data && strip(`Recommended · ${rec.data.reason}`, rec.data.items, "rec")}
          {RANKS.map(([k, label]) => strip(label, ranks.data?.[k], k))}
          {ranks.data && RANKS.every(([k]) => !ranks.data[k]?.length) && <Text style={t.small}>Rankings appear here once people start liking, rating and using agents. Only real engagement is counted.</Text>}
        </>
      )}
      {!!dq && !!items[0] && <Text style={t.label} testID="discover-best-match">Best match for your task: {items[0].name} · {items[0].role}</Text>}
      <Section title={dq ? `Results (${items.length})` : cat || "All agents"} />
    </View>
  );
  return (
    <View style={s.root}>
      <TopBar title="Discover" />
      <FlatList
        data={items}
        keyExtractor={(a) => a.id}
        ListHeaderComponent={header}
        contentContainerStyle={[s.list, { paddingBottom: bottom }]}
        renderItem={({ item }) => <AgentCard a={item} onPress={() => open(item)} testID={`discover-agent-${item.id}`} />}
        onEndReached={more}
        onEndReachedThreshold={0.4}
        ListEmptyComponent={loading ? <ActivityIndicator /> : <Empty icon="search" title="No matching agent" body="Your request was recorded so admins can add a specialist for it." testID="discover-empty" />}
        ListFooterComponent={loading && items.length ? <ActivityIndicator style={{ margin: 16 }} /> : undefined}
      />
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  list: { paddingHorizontal: 20, paddingTop: 8, gap: 10, maxWidth: 900, width: "100%", alignSelf: "center" },
  mini: { width: 132, gap: 6, padding: 12 },
  miniName: { fontFamily: F.medium, fontSize: 14, color: c.onSurface },
}));
