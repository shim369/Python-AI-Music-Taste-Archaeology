"use client";

import HypothesisReview from "@/components/HypothesisReview";
import Loading from "@/components/Loading";
import Page from "@/components/Page";
import { api, type Finding, type TagRelationship } from "@/lib/api";
import { FINDING_LABELS, VERDICT_LABELS } from "@/lib/labels";
import { useLoad } from "@/lib/useLoad";

const FINDING_ORDER: Finding[] = ["higher", "lower", "no_practical_difference", "unclear", "insufficient_data"];
const order = (t: TagRelationship) => FINDING_ORDER.indexOf(t.like_rate_comparison.finding);

const LEAD = "評価した曲から、好みに合うタグを見つけます。";

export default function AnalysisPage() {
  const { data: r, error } = useLoad(api.analysis);
  if (error) return <Page kicker="ANALYSIS" title="好みの分析" lead={LEAD}><p className="form-error" role="alert">{error}</p></Page>;
  if (!r) return <Page kicker="ANALYSIS" title="好みの分析" lead={LEAD}><Loading /></Page>;

  const dq = r.data_quality;
  const counts = (r.distribution.counts ?? []).filter((c) => c.verdict !== "unrated");
  const most = Math.max(1, ...counts.map((c) => c.count));
  const tags = [...r.tags].sort((a, b) => order(a) - order(b));
  return (
    <Page kicker="ANALYSIS" title="好みの分析" lead={LEAD}>
      <section className="figures">
        <Figure label="登録した曲" value={`${dq.n_tracks}曲`} />
        <Figure label="評価した曲" value={`${dq.n_rated}曲`} />
        <Figure label="評価待ち" value={`${dq.n_unrated}曲`} />
      </section>
      {dq.notes && dq.notes.length > 0 && (
        <ul className="notes">
          {dq.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}

      <h2 className="section-title">評価の内訳</h2>
      <div className="bars">
        {counts.map((c) => (
          <div key={c.verdict} className="bar-row">
            <span>{VERDICT_LABELS[c.verdict]}</span>
            <span className="bar" style={{ width: `${Math.round((c.count / most) * 100)}%` }} />
            <span className="value">{c.count}曲</span>
          </div>
        ))}
      </div>

      <h2 className="section-title">タグと好み</h2>
      {tags.length === 0 ? (
        <p className="meta">タグがまだありません。</p>
      ) : (
        <ul className="findings">
          {tags.map((t) => (
            <li key={t.tag_id} className={t.like_rate_comparison.finding}>
              <span className="name">{t.tag_name}</span>
              <span className="value">{FINDING_LABELS[t.like_rate_comparison.finding]}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="meta small">タグ付けを完了した曲だけで比べます。</p>

      <HypothesisReview />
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
