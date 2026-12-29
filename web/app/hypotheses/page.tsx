"use client";

import Link from "next/link";
import { useState } from "react";

import "./hypotheses.css";

import GenreDiscovery from "@/components/GenreDiscovery";
import Page from "@/components/Page";
import PickList from "@/components/PickList";
import { api, type HypothesesState, type Hypothesis } from "@/lib/api";
import { CHECK_LABELS, genreSeeds, missingRatings, scoreText, scoreWidth } from "@/lib/hypotheses";
import { SPOTIFY_ATTRIBUTION } from "@/lib/labels";
import { useAction, useLoad } from "@/lib/useLoad";

export default function HypothesesPage() {
  const state = useLoad(api.hypotheses);
  const picks = useLoad(api.picks);
  const tags = useLoad(api.tags);
  const action = useAction();
  const [notice, setNotice] = useState<string | null>(null);

  async function reload() {
    await Promise.all([state.reload(), picks.reload()]);
  }

  async function generate() {
    setNotice(null);
    let created = 0;
    const ok = await action.run(async () => {
      created = (await api.generateHypotheses()).created;
    });
    if (!ok) return;
    setNotice(created > 0 ? `仮説を${created}つ立て、評価から判定しました。` : "新しい仮説はありませんでした。評価やタグが増えると、別の仮説が出やすくなります。");
    await reload();
  }

  async function dismiss(h: Hypothesis) {
    if (await action.run(() => api.dismissHypothesis(h.id))) {
      setNotice(`「${h.title}」を外しました。`);
      await reload();
    }
  }

  const error = state.error ?? picks.error ?? tags.error;
  const loaded = state.data && picks.data && tags.data;
  const seeds = state.data ? genreSeeds(state.data.hypotheses) : [];
  return (
    <Page kicker="HYPOTHESES" title="仮説と選曲" lead="好みの仮説を立てて、合いそうな曲を選びます。" footer={SPOTIFY_ATTRIBUTION}>
      {error && <p className="form-error" role="alert">{error}</p>}
      {!error && !loaded && <p className="status">読み込み中…</p>}
      {notice && <p className="notice" role="status">{notice}</p>}
      {state.data && picks.data && tags.data && (
        <>
          <h2 className="section-title">次に聴く曲</h2>
          {!picks.data.from_hypotheses && picks.data.picks.length > 0 && (
            <p className="meta small">仮説がまだないので、好きになりやすいタグから選んでいます。</p>
          )}
          <PickList
            report={picks.data}
            tags={tags.data}
            onRated={async (title) => {
              setNotice(`「${title}」の評価を仮説に反映しました。`);
              await reload();
            }}
          />

          {seeds.length > 0 && (
            <>
              <h2 className="section-title">新しい曲を探す</h2>
              <GenreDiscovery seeds={seeds} onAdded={picks.reload} />
            </>
          )}

          <h2 className="section-title">好みの仮説</h2>
          <Generate state={state.data} busy={action.busy} onGenerate={generate} />
          {action.error && <p className="form-error" role="alert">{action.error}</p>}
          <ol className="hypotheses">
            {state.data.hypotheses.map((h, i) => (
              <HypothesisCard key={h.id} no={`B${i + 1}`} hypothesis={h} busy={action.busy} onDismiss={() => dismiss(h)} />
            ))}
          </ol>
        </>
      )}
    </Page>
  );
}

function Generate({ state, busy, onGenerate }: { state: HypothesesState; busy: boolean; onGenerate: () => void }) {
  const { needed, built } = state.preview;
  if (!state.gemini_enabled) {
    return <p className="notice">Gemini の API キーを設定すると、仮説を立てられます。手順はリポジトリの docs/deploy-vercel.md にあります。</p>;
  }
  const noTags = needed === 0 && built.payload.tags.length === 0;
  return (
    <div className="generate">
      <button type="button" className="primary" disabled={busy || needed > 0 || noTags} onClick={onGenerate}>
        {busy ? "考えています…" : state.hypotheses.length > 0 ? "別の仮説を立てる" : "仮説を立てる"}
      </button>
      {needed > 0 && (
        <p className="meta">
          評価とタグ付けの済んだ曲が、あと{needed}曲必要です。<Link href="/queue">評価する</Link>
        </p>
      )}
      {noTags && (
        <p className="meta">
          評価した曲にタグがまだありません。<Link href="/library">タグを付ける</Link>
        </p>
      )}
      <details>
        <summary>Gemini に送る内容</summary>
        <p className="meta small">
          自分のタグの名前と評価の集計だけで、曲名やアーティスト名は入りません。無料枠では、送った内容が Google の製品の改善に使われます。
          {built.withheld_tags.length > 0 && `アーティスト名と同じタグ（${built.withheld_tags.join("、")}）は送りません。`}
        </p>
        <pre>{JSON.stringify(built.payload, null, 2)}</pre>
      </details>
    </div>
  );
}

function HypothesisCard({ no, hypothesis: h, busy, onDismiss }: { no: string; hypothesis: Hypothesis; busy: boolean; onDismiss: () => void }) {
  const { verdict, comparison, value_with, value_without } = h.judgement;
  const missing = missingRatings(h);
  const tags = h.tags.map((t) => `#${t}`).join(" ");
  return (
    <li className={`hypothesis ${verdict}`}>
      <div className="hypothesis-head">
        <span className="no">{no}</span>
        <h3>{h.title}</h3>
        <span className={`stamp ${verdict}`}>{CHECK_LABELS[verdict]}</span>
      </div>
      {comparison && h.metric === "like_rate" && (
        <p className="meta small">
          {tags} の{comparison.n_a}曲と、それ以外の{comparison.n_b}曲の評価から判定
        </p>
      )}
      {comparison && h.metric === "mean_score" && (
        <div className="bars" aria-label="平均点の比較">
          <Bar label={tags} width={scoreWidth(value_with)} value={`${scoreText(value_with)}（${comparison.n_a}曲）`} />
          <Bar label="それ以外" width={scoreWidth(value_without)} value={`${scoreText(value_without)}（${comparison.n_b}曲）`} muted />
        </div>
      )}
      {missing && <p className="meta small">判定まで {missing}</p>}
      {verdict === "not_evaluable" && <p className="meta small">使っていたタグが削除されたため、確かめられません。</p>}
      <details>
        <summary>Gemini の説明</summary>
        <p>{h.description}</p>
        {h.uncertainty && <p className="meta">{h.uncertainty}</p>}
        <button type="button" className="secondary" disabled={busy} onClick={onDismiss}>
          この仮説を外す
        </button>
      </details>
    </li>
  );
}

function Bar({ label, width, value, muted = false }: { label: string; width: number; value: string; muted?: boolean }) {
  return (
    <div className="bar-row">
      <span>{label}</span>
      <span className={muted ? "bar muted" : "bar"} style={{ width: `${width}%` }} />
      <span className="value">{value}</span>
    </div>
  );
}
