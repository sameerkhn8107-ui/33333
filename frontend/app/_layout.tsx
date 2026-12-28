import { QueryClientProvider } from "@tanstack/react-query";
import * as Notifications from "expo-notifications";
import { useFonts } from "expo-font";
import { Stack, useRouter } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { Image, Linking, LogBox, Platform, StyleSheet, Text, View } from "react-native";
import { GestureHandlerRootView } from "react-native-gesture-handler";
import { KeyboardProvider } from "react-native-keyboard-controller";

import { onOffline } from "@/src/api";
import { ErrorBoundary } from "@/src/components/error-boundary";
import { loadThemePref } from "@/src/prefs";
import { queryClient } from "@/src/query-client";
import { F, useTheme } from "@/src/theme";
import { ToastProvider } from "@/src/toast";

LogBox.ignoreAllLogs(true);

if (Platform.OS !== "web") {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldShowAlert: true, shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false }),
  });
}
if (Platform.OS === "android") {
  // eslint-disable-next-line import/namespace
  Notifications.setNotificationChannelAsync("default", { name: "Default", importance: Notifications.AndroidImportance.MAX, sound: "default" });
}

function usePushTaps() {
  const router = useRouter();
  useEffect(() => {
    if (Platform.OS === "web") return;
    const open = (data: Record<string, any>) => {
      const url = data?.deeplink || data?.action_url;
      if (!url) return;
      if (String(url).startsWith("http")) Linking.openURL(url);
      else router.push(url);
    };
    const sub = Notifications.addNotificationResponseReceivedListener((r) => open(r.notification.request.content.data || {}));
    Notifications.getLastNotificationResponseAsync().then((r) => { if (r) open(r.notification.request.content.data || {}); });
    return () => sub.remove();
  }, [router]);
}

function OfflineBanner() {
  const [off, setOff] = useState(false);
  const { colors } = useTheme();
  useEffect(() => onOffline(setOff), []);
  if (!off) return null;
  return (
    <View testID="offline-banner" style={[styles.banner, { backgroundColor: colors.warningTint }]}>
      <Text style={{ color: colors.onWarningTint, fontFamily: F.medium, fontSize: 12 }}>Offline · showing saved data</Text>
    </View>
  );
}

export default function RootLayout() {
  const { scheme, colors } = useTheme();
  usePushTaps();
  const [loaded] = useFonts({
    "Outfit-200": require("../assets/fonts/Outfit-200.ttf"),
    "Outfit-300": require("../assets/fonts/Outfit-300.ttf"),
    "Outfit-400": require("../assets/fonts/Outfit-400.ttf"),
    "Outfit-500": require("../assets/fonts/Outfit-500.ttf"),
    "Outfit-600": require("../assets/fonts/Outfit-600.ttf"),
    Feather: require("@react-native-vector-icons/feather/fonts/Feather.ttf"),
  });
  useEffect(() => {
    loadThemePref();
  }, []);
  return (
    <GestureHandlerRootView style={[styles.root, { backgroundColor: colors.surface }]}>
      <ErrorBoundary>
        <QueryClientProvider client={queryClient}>
          <KeyboardProvider>
            <ToastProvider>
              <StatusBar style={scheme === "dark" ? "light" : "dark"} />
              {loaded ? (
                <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.surface }, animation: "slide_from_right" }} />
              ) : (
                <View style={styles.boot} testID="boot-logo"><Image source={require("../assets/images/icon.png")} style={styles.bootLogo} /></View>
              )}
              <OfflineBanner />
            </ToastProvider>
          </KeyboardProvider>
        </QueryClientProvider>
      </ErrorBoundary>
    </GestureHandlerRootView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  boot: { flex: 1, alignItems: "center", justifyContent: "center" },
  bootLogo: { width: 96, height: 96, borderRadius: 22 },
  banner: { position: "absolute", bottom: 0, left: 0, right: 0, alignItems: "center", paddingVertical: 6 },
});
