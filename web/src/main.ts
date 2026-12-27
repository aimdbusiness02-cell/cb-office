import "./style.css";
import type { SupabaseClient } from "@supabase/supabase-js";
import { loginScreen, mfaEnrollScreen, mfaVerifyScreen } from "./auth";
import { liveSource } from "./data";
import { startDashboard } from "./dashboard";
import { clear, h } from "./h";
import { mockSource } from "./mock";
import { getClient } from "./supa";

const root = document.getElementById("app") as HTMLElement;

function tryClient(): SupabaseClient | null {
  try { return getClient(); } catch (e) {
    clear(root);
    root.append(h("p", { class: "err", style: "padding:16px" }, e instanceof Error ? e.message : "Config error."));
    return null;
  }
}

async function boot(): Promise<void> {
  if (new URLSearchParams(location.search).has("mock")) { startDashboard(root, mockSource, { mock: true }); return; }
  const client = tryClient();
  if (!client) return;
  const { data: { session } } = await client.auth.getSession();
  if (!session) { loginScreen(root, client, () => void boot()); return; }
  const { data: aal } = await client.auth.mfa.getAuthenticatorAssuranceLevel();
  if (aal && aal.nextLevel === "aal2" && aal.currentLevel !== "aal2") { await mfaVerifyScreen(root, client, () => void boot()); return; }
  const needs2fa = !aal || aal.nextLevel === "aal1";
  startDashboard(root, liveSource, {
    mock: false,
    onSignOut: () => void client.auth.signOut().then(() => void boot()),
    onSetup2fa: needs2fa ? () => void mfaEnrollScreen(root, client, () => void boot()) : undefined,
  });
}

void boot();
