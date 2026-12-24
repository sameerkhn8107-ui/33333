import * as Notifications from "expo-notifications";
import { Platform } from "react-native";

import { post } from "@/src/api";

export type PushState = { status: "granted" | "denied" | "undetermined" | "unavailable"; canAskAgain: boolean };

export async function pushPermission(): Promise<PushState> {
  if (Platform.OS === "web") return { status: "unavailable", canAskAgain: false };
  const p = await Notifications.getPermissionsAsync();
  return { status: p.status as PushState["status"], canAskAgain: p.canAskAgain };
}

async function sendToken() {
  const t = await Notifications.getDevicePushTokenAsync();
  await post("/register-push", { platform: Platform.OS, device_token: String(t.data) });
}

/** On every app open: if the user already allowed notifications, refresh the device token with the relay. */
export async function syncPushIfGranted() {
  if (Platform.OS === "web") return;
  try {
    if ((await Notifications.getPermissionsAsync()).status === "granted") await sendToken();
  } catch {}
}

/** Called only after the user taps "Turn on notifications". */
export async function enablePush(): Promise<PushState> {
  if (Platform.OS === "web") return { status: "unavailable", canAskAgain: false };
  const p = await Notifications.requestPermissionsAsync();
  if (p.status === "granted") await sendToken();
  return { status: p.status as PushState["status"], canAskAgain: p.canAskAgain };
}
