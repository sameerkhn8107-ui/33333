import Feather from "@react-native-vector-icons/feather";
import { useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { FlatList, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import { KeyboardAvoidingView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import * as ImagePicker from "expo-image-picker";

import { api, BASE, getToken, post, put, useQ } from "@/src/api";
import { uploadForm } from "@/src/utils/upload";
import { AgentAvatar, AgentCard, Stars } from "@/src/hub";
import { streamPost } from "@/src/sse";
import { F, makeStyles, useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Btn, Card, Empty, ErrorView, Field, Header, Loading, MD, Options, Pill, RoundBtn, Sheet, TextTabs, timeAgo, useText } from "@/src/ui";
import { LEVELS, tog } from "@/src/util";

type Msg = { id: string; role: "user" | "assistant"; content: string; display?: string; mid?: string; fb?: boolean };

export default function AgentWorkspace() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const s = useStyles();
  const t = useText();
  const router = useRouter();
  const toast = useToast();
  const qc = useQueryClient();
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const q = useQ<any>(`/hub/agents/${id}`);
  const convs = useQ<any[]>(`/hub/agents/${id}/conversations`);
  const files = useQ<any[]>("/files");
  const [tab, setTab] = useState("chat");
  const [cid, setCid] = useState<string | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [attach, setAttach] = useState<string[]>([]);
  const [attachOpen, setAttachOpen] = useState(false);
  const [fbFor, setFbFor] = useState<Msg | null>(null);
  const [fb, setFb] = useState({ helpful: true, liked: "", improve: "" });
  const [st, setSt] = useState<any>(null);
  const listRef = useRef<FlatList>(null);
  const skip = useRef<string | null>(null);
  const a = q.data;
  useEffect(() => { if (a && !st) setSt(a.settings_mine); }, [a, st]);
  useEffect(() => {
    if (cid && skip.current === cid) return;
    if (cid) api<Msg[]>(`/conversations/${cid}/messages`).then((m) => setMsgs(m.map((x: any) => ({ ...x, mid: x.id })))).catch(() => {});
    else setMsgs([]);
  }, [cid]);
  const refresh = () => qc.invalidateQueries({ queryKey: [`/hub/agents/${id}`] });

  const send = async (preset?: string) => {
    const body = (preset ?? text).trim();
    if (!body || busy) return;
    setBusy(true);
    setTab("chat");
    let c = cid;
    try {
      if (!c) { const n = await post(`/hub/agents/${id}/conversations`); c = n.id; skip.current = n.id; setCid(n.id); }
    } catch (e: any) { setBusy(false); return toast.show(e.message, "error"); }
    setMsgs((m) => [...m, { id: `u${Date.now()}`, role: "user", content: body, display: body }, { id: `a${Date.now()}`, role: "assistant", content: "" }]);
    setText("");
    const ids = attach;
    setAttach([]);
    streamPost(`/hub/conversations/${c}/messages`, { text: body, file_ids: ids }, {
      delta: (d) => setMsgs((m) => { const x = [...m]; x[x.length - 1] = { ...x[x.length - 1], content: x[x.length - 1].content + d }; return x; }),
      meta: (mt) => setMsgs((m) => { const x = [...m]; x[x.length - 1] = { ...x[x.length - 1], mid: mt.message_id }; return x; }),
      error: (e) => { toast.show(e, "error"); setMsgs((m) => { const x = [...m]; if (!x[x.length - 1].content) x[x.length - 1] = { ...x[x.length - 1], content: `⚠ ${e}` }; return x; }); },
      done: () => { setBusy(false); qc.invalidateQueries({ queryKey: [`/hub/agents/${id}/conversations`] }); },
    });
  };
  const act = async (path: string, body?: any) => {
    try { await post(`/hub/agents/${id}/${path}`, body); refresh(); qc.invalidateQueries({ queryKey: ["/hub/me"] }); } catch (e: any) { toast.show(e.message, "error"); }
  };
  const pickImage = async () => {
    const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) return toast.show("Photo access is needed to attach images", "error");
    const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["images"], quality: 0.7 });
    if (res.canceled || !res.assets?.[0]) return;
    const im = res.assets[0];
    try {
      toast.show("Uploading image…");
      const token = await getToken();
      const r = await uploadForm(`${BASE}/api/files/upload`, { headers: { Authorization: `Bearer ${token}` }, fields: { folder_id: "", project_id: "" },
        files: { file: { uri: im.uri, name: im.fileName ?? `photo-${Date.now()}.jpg`, mimeType: im.mimeType ?? "image/jpeg" } } });
      const j = await r.json().catch(() => null);
      if (!r.ok) throw new Error(j?.detail ?? `Upload failed (${r.status})`);
      setAttach((x) => [...x, j.id]);
      toast.show("Image attached. Ask a question about it.", "success");
    } catch (e: any) { toast.show(e.message ?? "Upload failed", "error"); }
  };
  const runTask = async (input: string) => {
    try { const r = await post(`/hub/agents/${id}/run`, { input }); router.push(`/run/${r.id}`); } catch (e: any) { toast.show(e.message, "error"); }
  };

  if (q.isLoading) return <View style={s.root}><Header title="Agent" /><Loading /></View>;
  if (q.error || !a) return <View style={s.root}><Header title="Agent" /><ErrorView message={(q.error as Error)?.message ?? "Not found"} onRetry={q.refetch} /></View>;
  const stt = a.stats;

  return (
    <View style={s.root}>
      <Header title={a.name} right={<>
        <RoundBtn icon="plus" testID="agent-new-chat" onPress={() => { skip.current = null; setCid(null); setMsgs([]); setTab("chat"); }} />
      </>} />
      <View style={s.hero}>
        <AgentAvatar a={a} size={52} />
        <View style={{ flex: 1, gap: 2 }}>
          <Text style={t.h3} testID="agent-name">{a.name} · <Text style={t.muted}>{a.role}</Text></Text>
          <Text style={t.small} numberOfLines={1}>{a.tagline}</Text>
          <View style={s.row}>
            <Pressable testID="agent-like-button" onPress={() => act("like")} style={s.chip}><Feather name="heart" size={14} color={a.me.liked ? "#E5484D" : colors.onSurface} /><Text style={s.chipT} testID="agent-like-count">{stt.likes}</Text></Pressable>
            <Pressable testID="agent-favorite-button" onPress={() => act("favorite")} style={s.chip}><Feather name="bookmark" size={14} color={a.me.favorite ? colors.onInfoTint : colors.onSurface} /><Text style={s.chipT}>{a.me.favorite ? "Saved" : "Save"}</Text></Pressable>
            <View style={s.chip}><Stars value={stt.avg_rating} /><Text style={s.chipT}>{stt.avg_rating ?? "–"} ({stt.ratings})</Text></View>
          </View>
        </View>
      </View>
      <TextTabs items={[{ key: "chat", label: "Chat" }, { key: "profile", label: "Profile" }, { key: "history", label: "History" }, { key: "settings", label: "Settings" }]} value={tab} onChange={setTab} testIDPrefix="agent-tab" />
      {tab === "chat" && (
        <KeyboardAvoidingView behavior="padding" style={{ flex: 1 }}>
          <FlatList ref={listRef} data={msgs} keyExtractor={(m) => m.id} contentContainerStyle={s.list} keyboardShouldPersistTaps="handled"
            onContentSizeChange={() => listRef.current?.scrollToEnd({ animated: true })}
            ListEmptyComponent={
              <View style={{ gap: 10 }} testID="agent-suggestions">
                <Text style={t.body}>{a.description}</Text>
                {a.suggested_questions.map((x: string, i: number) => (
                  <Card key={i} style={s.sugg} onPress={() => send(x)} testID={`agent-suggestion-${i}`}><Feather name="message-circle" size={14} color={colors.muted} /><Text style={[t.body, { flex: 1 }]}>{x}</Text></Card>
                ))}
              </View>
            }
            renderItem={({ item, index }) => item.role === "user" ? (
              <View style={s.user}><Text style={s.userT}>{item.display ?? item.content}</Text></View>
            ) : (
              <View style={{ alignSelf: "flex-start", maxWidth: "94%", gap: 6 }} testID={`agent-msg-bot-${index}`}>
                <Card style={{ padding: 14, borderBottomLeftRadius: 6 }}><MD text={item.content || "…"} /></Card>
                {!!item.content && !(busy && index === msgs.length - 1) && (
                  <View style={s.row}>
                    <Pressable style={s.chip} onPress={() => { setFbFor(item); setFb({ helpful: true, liked: "", improve: "" }); }} testID={`agent-feedback-${index}`}><Feather name="thumbs-up" size={13} color={colors.onSurface} /><Text style={s.chipT}>{item.fb ? "Thanks!" : "Helpful?"}</Text></Pressable>
                    {index > 0 && <Pressable style={s.chip} onPress={() => runTask(msgs[index - 1].display ?? msgs[index - 1].content)} testID={`agent-run-task-${index}`}><Feather name="play-circle" size={13} color={colors.onSurface} /><Text style={s.chipT}>Run as task</Text></Pressable>}
                  </View>
                )}
              </View>
            )} />
          <View style={[s.bar, { paddingBottom: insets.bottom + 10 }]}>
            {attach.length > 0 && <Text style={t.small}><Feather name="paperclip" size={11} /> {attach.length} file(s) attached</Text>}
            <View style={s.inputRow}>
              <RoundBtn icon="paperclip" testID="agent-attach-button" onPress={() => setAttachOpen(true)} />
              <RoundBtn icon="image" testID="agent-image-button" onPress={pickImage} />
              <TextInput testID="agent-chat-input" value={text} onChangeText={setText} placeholder={`Message ${a.name}…`} placeholderTextColor={colors.muted} style={s.input} multiline />
              <Pressable testID="agent-send-button" onPress={() => send()} disabled={busy || !text.trim()} style={[s.send, (busy || !text.trim()) && { opacity: 0.4 }]}>
                <Feather name={busy ? "loader" : "arrow-up"} size={18} color={colors.onBrandPrimary} />
              </Pressable>
            </View>
          </View>
        </KeyboardAvoidingView>
      )}
      {tab === "profile" && (
        <ScrollView contentContainerStyle={s.pad}>
          <Card style={{ gap: 8 }}>
            <Text style={t.label}>Personality</Text><Text style={t.body}>{a.personality}</Text>
            <Text style={t.label}>Expertise</Text><Text style={t.body}>{a.focus}</Text>
            <Text style={t.label}>Capabilities</Text>{a.capabilities.map((c: string) => <Text key={c} style={t.body}>• {c}</Text>)}
            <Text style={t.label}>Languages</Text><Text style={t.body}>{a.languages.join(", ")}</Text>
            <Text style={t.label}>Available tools</Text><Text style={t.body}>{a.tools.join(", ") || "Reasoning only"}</Text>
            <Text style={t.label}>Required integrations</Text>
            {a.integration_status.length ? a.integration_status.map((i: any) => <Pill key={i.key} label={`${i.name}: ${i.connected ? "connected" : "not connected"}`} t={i.connected ? "success" : "warning"} />) : <Text style={t.small}>None required</Text>}
            {!!a.trademark_flag && <Text style={t.small}>⚠ {a.trademark_flag}</Text>}
          </Card>
          <Card style={{ gap: 4 }} testID="agent-showcase"><Pill label={`Showcase · ${a.showcase.likes.toLocaleString()} likes · ${a.showcase.rating}★`} t="premium" /><Text style={t.small}>{a.showcase.label}. Genuine engagement is shown below.</Text></Card>
          <Card style={{ gap: 8 }} testID="agent-stats">
            <Text style={t.label}>Real usage statistics</Text>
            <Text style={t.body}>{stt.uses} uses · {stt.users} users · {stt.tasks_completed} completed tasks · {stt.likes} likes</Text>
            <Text style={t.body}>Satisfaction: {stt.satisfaction == null ? "no feedback yet" : `${stt.satisfaction}% helpful (${stt.feedback} responses)`}</Text>
            {[5, 4, 3, 2, 1].map((n) => {
              const v = stt.distribution?.[n] ?? 0; const pct = stt.ratings ? (100 * v) / stt.ratings : 0;
              return <View key={n} style={s.row}><Text style={[t.small, { width: 18 }]}>{n}★</Text><View style={s.track}><View style={[s.fill, { width: `${pct}%` }]} /></View><Text style={[t.small, { width: 24 }]}>{v}</Text></View>;
            })}
            <Text style={t.label}>Your rating</Text>
            <Stars value={a.me.rating} size={26} onRate={(n) => act("rate", { stars: n })} testIDPrefix="agent-rate" />
          </Card>
          <Btn label="Run a task with this agent" icon="play" onPress={() => { setTab("chat"); toast.show("Type your task, then tap 'Run as task' under the reply"); }} testID="agent-run-hint" />
          {a.similar.length > 0 && <Text style={t.label}>Similar agents</Text>}
          {a.similar.map((x: any) => <AgentCard key={x.id} a={x} onPress={() => router.push(`/hub/${x.id}`)} testID={`agent-similar-${x.id}`} />)}
        </ScrollView>
      )}
      {tab === "history" && (
        <ScrollView contentContainerStyle={s.pad}>
          {(convs.data ?? []).length === 0 && <Empty icon="message-square" title="No conversations yet" testID="agent-history-empty" />}
          {(convs.data ?? []).map((c) => (
            <Card key={c.id} style={s.rowCard} onPress={() => { skip.current = null; setCid(c.id); setTab("chat"); }} testID={`agent-conv-${c.id}`}>
              <View style={{ flex: 1 }}><Text style={t.body} numberOfLines={1}>{c.title}</Text><Text style={t.small}>{timeAgo(c.updated_at)}</Text></View>
              <Feather name="chevron-right" size={16} color={colors.muted} />
            </Card>
          ))}
        </ScrollView>
      )}
      {tab === "settings" && st && (
        <ScrollView contentContainerStyle={s.pad}>
          <Card style={{ gap: 10 }}>
            <Text style={t.label}>Tone</Text>
            <Options testIDPrefix="agent-tone" items={["friendly", "balanced", "formal"].map((k) => ({ key: k, label: k }))} selected={[st.tone]} onToggle={(k) => setSt({ ...st, tone: k })} />
            <Text style={t.label}>Answer length</Text>
            <Options testIDPrefix="agent-length" items={["short", "medium", "detailed"].map((k) => ({ key: k, label: k }))} selected={[st.length]} onToggle={(k) => setSt({ ...st, length: k })} />
            <Text style={t.label}>Permission level for tasks</Text>
            <Options testIDPrefix="agent-level" items={LEVELS} selected={[st.permission_level]} onToggle={(k) => setSt({ ...st, permission_level: k })} />
            <Text style={t.label}>Live web search</Text>
            <Options testIDPrefix="agent-web" items={[{ key: "default", label: "Agent default" }, { key: "on", label: "On" }, { key: "off", label: "Off" }]}
              selected={[st.web_search == null ? "default" : st.web_search ? "on" : "off"]} onToggle={(k) => setSt({ ...st, web_search: k === "default" ? null : k === "on" })} />
            <Btn label="Save settings" icon="check" testID="agent-settings-save" onPress={async () => {
              try { await put(`/hub/agents/${id}/settings`, { tone: st.tone, length: st.length, permission_level: st.permission_level, web_search: st.web_search, model: st.model }); toast.show("Saved", "success"); refresh(); } catch (e: any) { toast.show(e.message, "error"); }
            }} />
          </Card>
        </ScrollView>
      )}

      <Sheet visible={attachOpen} onClose={() => setAttachOpen(false)} title="Attach files">
        {(files.data ?? []).length === 0 ? <Empty icon="file" title="No files yet" action="Open Files" onAction={() => { setAttachOpen(false); router.push("/files"); }} /> : <>
          <Options testIDPrefix="agent-attach" items={files.data!.map((f) => ({ key: f.id, label: f.original_filename }))} selected={attach} onToggle={(k) => setAttach(tog(attach, k))} />
          <Text style={t.small}>PDF, DOCX, XLSX, PPTX and text files are read by the agent.</Text>
          <Btn label="Done" onPress={() => setAttachOpen(false)} testID="agent-attach-done" />
        </>}
      </Sheet>
      <Sheet visible={!!fbFor} onClose={() => setFbFor(null)} title="Was this agent helpful?">
        <Options testIDPrefix="agent-fb-helpful" items={[{ key: "yes", label: "Yes, helpful" }, { key: "no", label: "Not really" }]} selected={[fb.helpful ? "yes" : "no"]} onToggle={(k) => setFb({ ...fb, helpful: k === "yes" })} />
        <Field label="What did you like?" value={fb.liked} onChangeText={(v) => setFb({ ...fb, liked: v })} testID="agent-fb-liked" />
        <Field label="What should be improved?" value={fb.improve} onChangeText={(v) => setFb({ ...fb, improve: v })} testID="agent-fb-improve" />
        <Btn label="Send feedback" testID="agent-fb-submit" onPress={async () => {
          await act("feedback", { ...fb, ref: fbFor?.mid });
          setMsgs((m) => m.map((x) => (x.id === fbFor?.id ? { ...x, fb: true } : x)));
          setFbFor(null); toast.show("Thanks for the feedback", "success");
        }} />
      </Sheet>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  hero: { flexDirection: "row", gap: 12, paddingHorizontal: 20, paddingBottom: 6, alignItems: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 8, flexWrap: "wrap" },
  chip: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 34, paddingHorizontal: 12, borderRadius: 999, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.border },
  chipT: { fontFamily: F.medium, fontSize: 12, color: c.onSurface },
  list: { padding: 20, gap: 12, flexGrow: 1 },
  pad: { padding: 20, gap: 12, maxWidth: 800, width: "100%", alignSelf: "center" },
  sugg: { flexDirection: "row", alignItems: "center", gap: 10, padding: 14 },
  user: { alignSelf: "flex-end", maxWidth: "85%", backgroundColor: c.brandPrimary, borderRadius: 18, borderBottomRightRadius: 6, paddingHorizontal: 14, paddingVertical: 10 },
  userT: { fontFamily: F.regular, fontSize: 14, color: c.onBrandPrimary, lineHeight: 20 },
  bar: { paddingHorizontal: 16, paddingTop: 10, borderTopWidth: 1, borderTopColor: c.divider, backgroundColor: c.surface, gap: 6 },
  inputRow: { flexDirection: "row", alignItems: "flex-end", gap: 8 },
  input: { flex: 1, minHeight: 44, maxHeight: 120, borderRadius: 22, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.border, paddingHorizontal: 16, paddingTop: 12, paddingBottom: 10, fontFamily: F.regular, fontSize: 15, color: c.onSurface },
  send: { width: 44, height: 44, borderRadius: 22, backgroundColor: c.brandPrimary, alignItems: "center", justifyContent: "center" },
  track: { flex: 1, height: 6, borderRadius: 3, backgroundColor: c.surfaceTertiary, overflow: "hidden" },
  fill: { height: 6, backgroundColor: "#E8A317" },
  rowCard: { flexDirection: "row", alignItems: "center", gap: 10, padding: 14 },
}));
