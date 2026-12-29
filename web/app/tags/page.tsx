"use client";

import { type FormEvent, useState } from "react";

import Loading from "@/components/Loading";
import Page from "@/components/Page";
import { api, type TagSummary } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";

export default function TagsPage() {
  const tags = useLoad(api.tags);
  const action = useAction();
  const [notice, setNotice] = useState<string | null>(null);
  const [editing, setEditing] = useState<number | null>(null);

  async function done(message: string) {
    setNotice(message);
    setEditing(null);
    await tags.reload();
  }

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const name = String(data.get("name") ?? "").trim();
    const description = String(data.get("description") ?? "").trim() || null;
    if (await action.run(() => api.createTag(name, description))) {
      form.reset();
      await done(`タグ「${name}」を作りました。`);
    }
  }

  const list = tags.data ?? [];
  return (
    <Page kicker="TAGS" title="主観タグ" lead="あなたが感じた特徴です。客観的な音響特徴ではありません。">
      <form className="panel inline-form" onSubmit={create}>
        <label className="field grow">
          新しいタグ
          <input name="name" required maxLength={100} />
        </label>
        <label className="field grow">
          説明（任意）
          <input name="description" maxLength={1000} />
        </label>
        <button type="submit" className="primary" disabled={action.busy}>
          作る
        </button>
      </form>
      {notice && <p className="notice">{notice}</p>}
      {(action.error ?? tags.error) && <p className="form-error" role="alert">{action.error ?? tags.error}</p>}
      {!tags.data && !tags.error && <Loading />}
      {tags.data && list.length === 0 && <p className="meta">タグはまだありません。</p>}
      <ul className="tag-list">
        {list.map((tag) => (
          <li key={tag.id}>
            {editing === tag.id ? (
              <TagEditor tag={tag} others={list.filter((t) => t.id !== tag.id)} busy={action.busy} run={action.run} onDone={done} onCancel={() => setEditing(null)} />
            ) : (
              <div className="row static">
                <span className="name">
                  {tag.name}
                  {tag.description && <span className="meta small"> {tag.description}</span>}
                </span>
                <span className="value">{tag.track_count}曲</span>
                <button type="button" className="secondary" onClick={() => setEditing(tag.id)}>
                  編集
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </Page>
  );
}

function TagEditor({
  tag,
  others,
  busy,
  run,
  onDone,
  onCancel,
}: {
  tag: TagSummary;
  others: TagSummary[];
  busy: boolean;
  run: (action: () => Promise<unknown>) => Promise<boolean>;
  onDone: (message: string) => Promise<void>;
  onCancel: () => void;
}) {
  const [name, setName] = useState(tag.name);
  const [description, setDescription] = useState(tag.description ?? "");
  const [target, setTarget] = useState<number | null>(others[0]?.id ?? null);

  async function rename(event: FormEvent) {
    event.preventDefault();
    if (await run(() => api.updateTag(tag.id, name.trim(), description.trim() || null))) await onDone(`タグ「${name.trim()}」を保存しました。`);
  }

  async function merge() {
    const into = others.find((t) => t.id === target);
    if (!into || !window.confirm(`「${tag.name}」の曲をすべて「${into.name}」に移し、「${tag.name}」を削除しますか？`)) return;
    if (await run(() => api.mergeTag(tag.id, into.id))) await onDone(`「${tag.name}」を「${into.name}」に統合しました。`);
  }

  async function remove() {
    if (!window.confirm(`タグ「${tag.name}」を削除しますか？${tag.track_count}曲からこのタグが外れます。`)) return;
    if (await run(() => api.deleteTag(tag.id))) await onDone(`タグ「${tag.name}」を削除しました。`);
  }

  return (
    <div className="panel">
      <form className="inline-form" onSubmit={rename}>
        <label className="field grow">
          名前
          <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={100} />
        </label>
        <label className="field grow">
          説明
          <input value={description} onChange={(e) => setDescription(e.target.value)} maxLength={1000} />
        </label>
        <button type="submit" className="primary" disabled={busy}>
          保存
        </button>
      </form>
      {others.length > 0 && (
        <div className="inline-form">
          <label className="field grow">
            別のタグに統合
            <select value={target ?? ""} onChange={(e) => setTarget(Number(e.target.value))}>
              {others.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className="secondary" onClick={merge} disabled={busy}>
            統合する
          </button>
        </div>
      )}
      <div className="actions">
        <button type="button" className="danger" onClick={remove} disabled={busy}>
          削除
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          やめる
        </button>
      </div>
    </div>
  );
}
