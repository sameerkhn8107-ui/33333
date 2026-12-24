import Feather from "@react-native-vector-icons/feather";
import { useRouter } from "expo-router";
import { ScrollView, Text, useWindowDimensions, View } from "react-native";
import Animated, { FadeInDown } from "react-native-reanimated";

import { F, makeStyles, useTheme } from "@/src/theme";
import { Card, IconName, TopBar, useBottomSpace } from "@/src/ui";

const ITEMS: { icon: IconName; label: string; desc: string; to: string; id: string }[] = [
  { icon: "monitor", label: "Cloud Computer", desc: "Persistent files, run code, AI operator", to: "/cloud", id: "cloud" },
  { icon: "layout", label: "AI App Builder", desc: "Describe an app, get a working one", to: "/app-builder", id: "app-builder" },
  { icon: "share-2", label: "Knowledge Graph", desc: "People, projects & how they connect", to: "/knowledge", id: "knowledge" },
  { icon: "shield", label: "Security Center", desc: "Devices, sessions, alerts", to: "/security", id: "security" },
  { icon: "users", label: "Multi-Agent Workspace", desc: "One command, many specialists", to: "/command", id: "command" },
  { icon: "compass", label: "Discover Agents", desc: "515 specialist agents", to: "/discover", id: "discover" },
  { icon: "file-text", label: "Documents", desc: "Generate PDF, DOCX, XLSX, PPTX", to: "/documents", id: "documents" },
  { icon: "globe", label: "Browser Automation", desc: "Sessions, screenshots, logs", to: "/browser", id: "browser" },
  { icon: "check-square", label: "Tasks", desc: "Your task board", to: "/tasks", id: "tasks" },
  { icon: "cpu", label: "AI Models", desc: "Providers, fallback, usage", to: "/models", id: "models" },
  { icon: "archive", label: "History", desc: "Runs, documents, approvals", to: "/history", id: "history" },
  { icon: "bar-chart-2", label: "Admin Dashboard", desc: "Analytics & agent approvals", to: "/admin", id: "admin" },
  { icon: "lock", label: "Privacy & Data", desc: "Export, delete, terms", to: "/privacy", id: "privacy" },
  { icon: "dollar-sign", label: "Finance Manager", desc: "Income, budgets, savings, EMI", to: "/finance", id: "finance" },
  { icon: "check-circle", label: "Habit Tracker", desc: "Streaks and routines", to: "/habits", id: "habits" },
  { icon: "target", label: "Goals & AI Company", desc: "Milestones, departments, AI CEO", to: "/company", id: "company" },
  { icon: "message-circle", label: "AI Assistant", desc: "Chat, plan, attach files", to: "/assistant", id: "assistant" },
  { icon: "activity", label: "Active Agents", desc: "Live execution monitor", to: "/active", id: "active" },
  { icon: "cpu", label: "My Agents", desc: "Your installed & custom agents", to: "/agents?view=mine", id: "my-agents" },
  { icon: "tool", label: "Agent Builder", desc: "Create a custom agent", to: "/builder", id: "builder" },
  { icon: "users", label: "Agent Teams", desc: "Multi-agent collaboration", to: "/teams", id: "teams" },
  { icon: "folder", label: "Projects", desc: "Goals, tasks & files", to: "/projects", id: "projects" },
  { icon: "zap", label: "Workflows", desc: "Automations & schedules", to: "/workflows", id: "workflows" },
  { icon: "file", label: "Files", desc: "Uploads & knowledge", to: "/files", id: "files" },
  { icon: "database", label: "Memory", desc: "What agents remember", to: "/memory", id: "memory" },
  { icon: "clock", label: "Activity History", desc: "Audit log of events", to: "/activity", id: "activity" },
  { icon: "bell", label: "Notifications", desc: "Alerts & approvals", to: "/notifications", id: "notifications" },
  { icon: "settings", label: "Settings", desc: "Theme, AI, data", to: "/settings", id: "settings" },
];

export default function More() {
  const s = useStyles();
  const router = useRouter();
  const { colors } = useTheme();
  const bottom = useBottomSpace();
  const { width } = useWindowDimensions();
  const cols = width > 700 ? 3 : 2;
  const w = (Math.min(width, 1000) - 40 - 12 * (cols - 1)) / cols;
  return (
    <View style={s.root}>
      <TopBar title="Workspace" />
      <ScrollView contentContainerStyle={[s.grid, { paddingBottom: bottom }]}>
        {ITEMS.map((i, idx) => (
          <Animated.View key={i.id} entering={FadeInDown.delay(idx * 25).duration(260)} style={{ width: w }}>
            <Card style={s.card} onPress={() => router.push(i.to as any)} testID={`more-${i.id}`}>
              <View style={s.icon}><Feather name={i.icon} size={18} color={colors.onSurface} /></View>
              <Text style={s.label}>{i.label}</Text>
              <Text style={s.desc} numberOfLines={2}>{i.desc}</Text>
            </Card>
          </Animated.View>
        ))}
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 12, paddingHorizontal: 20, paddingTop: 12, maxWidth: 1000, width: "100%", alignSelf: "center" },
  card: { gap: 6, padding: 14, minHeight: 120 },
  icon: { width: 40, height: 40, borderRadius: 20, backgroundColor: c.surface, alignItems: "center", justifyContent: "center", marginBottom: 6, borderWidth: 1, borderColor: c.border },
  label: { fontFamily: F.regular, fontSize: 15, color: c.onSurface },
  desc: { fontFamily: F.regular, fontSize: 12, color: c.muted },
}));
