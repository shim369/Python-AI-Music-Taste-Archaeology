"use client";

import { api } from "@/lib/api";
import { monthLabel } from "@/lib/labels";
import { useAction, useLoad } from "@/lib/useLoad";

// The layer of taste that a month belongs to, beside the title of the jukebox. The names are
// made by Gemini, only when the button is pressed.
export default function StratumNote({ month }: { month: string }) {
  const { data, setData } = useLoad(api.strata);
  const action = useAction();
  if (!data || (!data.gemini_enabled && data.strata.length === 0)) return null;

  const layer = data.strata.find((s) => s.start <= month && month <= s.end);
  const name = () => action.run(async () => setData(await api.nameStrata()));
  const label = data.strata.length === 0 ? "好みの地層に名前を付ける" : "名前を付け直す";
  return (
    <aside className="stratum" aria-label="好みの地層">
      <div key={layer?.start ?? "none"} className="stratum-text" aria-live="polite">
        {layer ? (
          <>
            <p className="meta small">{layer.start === layer.end ? monthLabel(layer.start) : `${monthLabel(layer.start)}〜${monthLabel(layer.end)}`}の地層</p>
            <h2>{layer.name}</h2>
            <p>{layer.description}</p>
            {layer.tags.length > 0 && <p className="meta small">{layer.tags.map((t) => `#${t}`).join(" ")}</p>}
          </>
        ) : data.strata.length > 0 ? (
          <p className="meta small">この月の地層には、まだ名前がありません。</p>
        ) : (
          !data.ready && <p className="meta small">評価とタグ付けをした曲が3曲以上ある月が2か月たまると、好みの地層に名前を付けられます。</p>
        )}
      </div>
      {data.gemini_enabled && data.ready && (
        <>
          <button
            type="button"
            className="text-button"
            disabled={action.busy}
            onClick={name}
            title="月ごとの評価の数と、自分のタグの名前を Gemini に送ります。無料枠では、送った内容が Google の製品の改善に使われます。"
          >
            {action.busy ? "掘っています…" : label}
          </button>
          {data.strata.length === 0 && <p className="meta small">月ごとの評価の数とタグの名前だけを Gemini に送ります。無料枠では、送った内容が Google の製品の改善に使われます。</p>}
        </>
      )}
      {action.error && <p className="form-error" role="alert">{action.error}</p>}
    </aside>
  );
}
