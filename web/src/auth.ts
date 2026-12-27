import type { SupabaseClient } from "@supabase/supabase-js";
import { clear, h } from "./h";

function card(root: HTMLElement, title: string, ...kids: Node[]): HTMLElement {
  clear(root);
  const c = h("div", { class: "login" }, h("h1", {}, title), ...kids);
  root.append(c);
  return c;
}

export function loginScreen(root: HTMLElement, client: SupabaseClient, done: () => void): void {
  const email = h("input", { type: "email", placeholder: "email", autocomplete: "username" });
  const pass = h("input", { type: "password", placeholder: "password", autocomplete: "current-password" });
  const err = h("div", { class: "err" });
  const go = h("button", {}, "Sign in");
  const submit = async (): Promise<void> => {
    go.disabled = true;
    err.textContent = "";
    const { error } = await client.auth.signInWithPassword({ email: email.value.trim(), password: pass.value });
    if (error) { err.textContent = "Sign-in failed."; go.disabled = false; return; }
    done();
  };
  go.addEventListener("click", () => void submit());
  pass.addEventListener("keydown", (e) => { if (e.key === "Enter") void submit(); });
  card(root, "CB Office", email, pass, go, err);
}

// Second step: the 6-digit code from the authenticator app.
export async function mfaVerifyScreen(root: HTMLElement, client: SupabaseClient, done: () => void): Promise<void> {
  const err = h("div", { class: "err" });
  const code = h("input", { inputmode: "numeric", placeholder: "6-digit code", autocomplete: "one-time-code", maxlength: "6" });
  const go = h("button", {}, "Verify");
  card(root, "Authenticator code", code, go, err);
  const { data: f, error: fe } = await client.auth.mfa.listFactors();
  const factor = f?.totp.find((x) => x.status === "verified");
  if (fe || !factor) { err.textContent = "No authenticator found on this account."; return; }
  const submit = async (): Promise<void> => {
    go.disabled = true;
    err.textContent = "";
    const ch = await client.auth.mfa.challenge({ factorId: factor.id });
    if (ch.error) { err.textContent = "Could not start the check."; go.disabled = false; return; }
    const v = await client.auth.mfa.verify({ factorId: factor.id, challengeId: ch.data.id, code: code.value.trim() });
    if (v.error) { err.textContent = "Wrong code."; go.disabled = false; return; }
    done();
  };
  go.addEventListener("click", () => void submit());
  code.addEventListener("keydown", (e) => { if (e.key === "Enter") void submit(); });
}

// One-time setup: scan the QR code with an authenticator app, then confirm with a code.
export async function mfaEnrollScreen(root: HTMLElement, client: SupabaseClient, done: () => void): Promise<void> {
  const err = h("div", { class: "err" });
  const holder = h("div", {}, "Preparing...");
  card(root, "Set up 2-step sign-in", holder, err);
  const { data, error } = await client.auth.mfa.enroll({ factorType: "totp", friendlyName: `cb-${Date.now()}` });
  if (error || !data) { err.textContent = "Could not start setup."; return; }
  const code = h("input", { inputmode: "numeric", placeholder: "6-digit code", maxlength: "6" });
  const go = h("button", {}, "Confirm");
  const skip = h("button", { class: "ghost" }, "Not now");
  const qr = h("img", { src: data.totp.qr_code, alt: "QR code", width: "200", height: "200" });
  clear(holder);
  holder.append(h("p", {}, "Scan with an authenticator app, then type the code it shows."), qr, h("small", {}, `Manual key: ${data.totp.secret}`), code, go, skip);
  skip.addEventListener("click", () => done());
  go.addEventListener("click", () => void (async () => {
    go.disabled = true;
    const ch = await client.auth.mfa.challenge({ factorId: data.id });
    if (ch.error) { err.textContent = "Could not start the check."; go.disabled = false; return; }
    const v = await client.auth.mfa.verify({ factorId: data.id, challengeId: ch.data.id, code: code.value.trim() });
    if (v.error) { err.textContent = "Wrong code."; go.disabled = false; return; }
    done();
  })());
}
