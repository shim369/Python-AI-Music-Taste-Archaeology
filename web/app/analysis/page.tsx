"use client";

import Page from "@/components/Page";
import { api } from "@/lib/api";
import { fmtDiff, fmtFinding, fmtRate, SPOTIFY_ATTRIBUTION, VERDICT_LABELS } from "@/lib/labels";
import { monthLabel, pct } from "@/lib/tracklist";
import { useLoad } from "@/lib/useLoad";

export default function AnalysisPage() {
  const { data: r, error } = useLoad(api.analysis);
  if (error) return <Page kicker="ANALYSIS" title="好みの分析"><p className="form-error" role="alert">{error}</p></Page>;
  if (!r) return <Page kicker="ANALYSIS" title="好みの分析"><p className="status">読み込み中…</p></Page>;

  const level = r.thresholds.confidence_level;
  const dq = r.data_quality;
  return (
    <Page
      kicker="ANALYSIS"
      title="好みの分析"
      lead={`評価した曲だけで計算します。差は${Math.round(level * 100)}%区間が0をまたがないときだけ「傾向」と呼び、${r.thresholds.min_group_size}曲未満のグループはデータ不足として扱います。`}
      footer={r.artists.length > 0 ? SPOTIFY_ATTRIBUTION : undefined}
    >
      <section className="figures">
        <Figure label="登録した曲" value={`${dq.n_tracks}曲`} />
        <Figure label="評価した曲" value={`${dq.n_rated}曲`} />
        <Figure label="評価待ち" value={`${dq.n_unrated}曲`} />
        <Figure label="好き率" value={pct(r.distribution.like_rate.rate)} />
      </section>
      {dq.notes && dq.notes.length > 0 && (
        <ul className="notes">
          {dq.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}

      <h2 className="section-title">評価の内訳</h2>
      <p className="meta">好き率: {fmtRate(r.distribution.like_rate, level)}</p>
      {r.distribution.counts && (
        <div className="bars">
          {r.distribution.counts
            .filter((c) => c.verdict !== "unrated")
            .map((c) => (
              <div key={c.verdict} className="bar-row">
                <span>{VERDICT_LABELS[c.verdict]}</span>
                <span className="bar" style={{ width: `${Math.round((c.share_of_rated ?? 0) * 100)}%` }} />
                <span className="value">
                  {c.count}曲（{pct(c.share_of_rated)}）
                </span>
              </div>
            ))}
        </div>
      )}

      <h2 className="section-title">月ごとの好き率</h2>
      {r.monthly.length === 0 ? (
        <p className="meta">まだありません。</p>
      ) : (
        <div className="bars">
          {r.monthly.map((m) => (
            <div key={m.month} className="bar-row">
              <span>{monthLabel(m.month)}</span>
              <span className="bar" style={{ width: `${Math.round((m.like_rate.rate ?? 0) * 100)}%` }} />
              <span className="value">{m.like_rate.n ? `${pct(m.like_rate.rate)}（n=${m.like_rate.n}）` : "—"}</span>
            </div>
          ))}
        </div>
      )}

      <h2 className="section-title">タグと好き率</h2>
      {r.tags.length === 0 ? (
        <p className="meta">タグがまだありません。</p>
      ) : (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>タグ</th>
                <th>タグあり</th>
                <th>タグなし</th>
                <th>差</th>
                <th>判定</th>
              </tr>
            </thead>
            <tbody>
              {r.tags.map((t) => (
                <tr key={t.tag_id}>
                  <td className="name">{t.tag_name}</td>
                  <td>{fmtRate(t.with_tag, level)}</td>
                  <td>{fmtRate(t.without_tag, level)}</td>
                  <td>{fmtDiff(t.like_rate_comparison)}</td>
                  <td>{fmtFinding(t.like_rate_comparison)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="meta small">タグ付けを完了した曲だけで比べます。</p>

      <h2 className="section-title">アーティスト別</h2>
      {r.artists.length === 0 ? (
        <p className="meta">まだありません。</p>
      ) : (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>アーティスト</th>
                <th>評価した曲</th>
                <th>好き率</th>
              </tr>
            </thead>
            <tbody>
              {r.artists.slice(0, 30).map((g) => (
                <tr key={g.key}>
                  <td className="name">{g.label}</td>
                  <td>{g.n_rated}曲</td>
                  <td>{g.sufficient ? fmtRate(g.like_rate, level) : `データ不足（あと${g.needed ?? "?"}曲）`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h2 className="section-title">好みの変化</h2>
      {r.drift.first_vs_last ? (
        <p className="meta">
          最初の{r.drift.window_size}曲と最近の{r.drift.first_vs_last.n_a}曲の好き率の差: {fmtDiff(r.drift.first_vs_last)}・{fmtFinding(r.drift.first_vs_last)}
        </p>
      ) : (
        <p className="meta">評価が{r.drift.window_size * 2}曲を超えると比べられます。</p>
      )}
    </Page>
  );
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div className="figure">
      <p className="figure-value">{value}</p>
      <p className="meta">{label}</p>
    </div>
  );
}
