"use client";

import { useState } from "react";

import { api, type Hypothesis } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";

const isRefuted = (h: Hypothesis) => h.judgement.verdict === "not_supported";

// Hypotheses that the ratings refute, to be replaced, and the ones that replaced another.
export default function HypothesisReview() {
  const { data, reload } = useLoad(api.hypotheses);
  const action = useAction();
  const [working, setWorking] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const refuted = data?.hypotheses.filter(isRefuted) ?? [];
  const revised = data?.hypotheses.filter((h) => !isRefuted(h) && h.revised_from) ?? [];
  if (!data || (refuted.length === 0 && revised.length === 0 && !notice)) return null;

  async function revise(id: number) {
    setNotice(null);
    setWorking(id);
    await action.run(async () => {
      const { created } = await api.reviseHypothesis(id);
      await reload();
      setNotice(created > 0 ? "仮説を立て直しました。" : "いまの評価に合う新しい案はありませんでした。評価が増えたら、もう一度試してください。");
    });
    setWorking(null);
  }

  async function dismiss(id: number) {
    setNotice(null);
    await action.run(async () => {
      await api.dismissHypothesis(id);
      await reload();
    });
  }

  return (
    <section aria-label="仮説の見直し">
      <h2 className="section-title">仮説の見直し</h2>
      {refuted.map((h) => (
        <article key={h.id} className="panel hypothesis">
          <h3>
            <s>{h.title}</s>
          </h3>
          <p>{h.judgement.comparison?.finding === "no_practical_difference" ? "評価してみると、ほかの曲と差がありませんでした。" : "評価してみると、逆でした。"}</p>
          <div className="actions">
            {data.gemini_enabled && (
              <button type="button" className="primary" disabled={action.busy} onClick={() => revise(h.id)}>
                {working === h.id ? "考えています…" : "立て直す"}
              </button>
            )}
            <button type="button" className="secondary" disabled={action.busy} onClick={() => dismiss(h.id)}>
              外す
            </button>
          </div>
        </article>
      ))}
      {refuted.length > 0 && data.gemini_enabled && (
        <p className="meta small">「立て直す」を押すと、自分のタグの名前、評価の集計、これまでの仮説の結果を Gemini に送ります。無料枠では、送った内容が Google の製品の改善に使われます。</p>
      )}
      {action.error && <p className="form-error" role="alert">{action.error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}
      {revised.map((h) => (
        <article key={h.id} className="panel hypothesis">
          <p className="meta small">
            <s>{h.revised_from}</s> から立て直し
          </p>
          <h3>{h.title}</h3>
          <p>{h.description}</p>
          <p className="meta small">{h.judgement.verdict === "supported" ? "いまの評価と合っています。" : "まだ確かめている途中です。評価が増えると、はっきりします。"}</p>
        </article>
      ))}
    </section>
  );
}
