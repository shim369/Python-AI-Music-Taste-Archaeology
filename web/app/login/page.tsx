"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { api, ApiError } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api.login(String(form.get("username") ?? ""), String(form.get("password") ?? ""));
      router.replace("/");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "ログインできませんでした。");
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <form onSubmit={submit} className="login-card">
        <p className="kicker">MUSIC TASTE ARCHAEOLOGY</p>
        <h1>ログイン</h1>
        <label>
          ユーザー名
          <input name="username" autoComplete="username" required />
        </label>
        <label>
          パスワード
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy}>
          {busy ? "確認中…" : "ログイン"}
        </button>
      </form>
    </main>
  );
}
