"use client";

import { useState } from "react";

import Loading from "@/components/Loading";
import { api } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";

// Asks Gemini for hypotheses about the user's tags. Each one that may hold becomes a
// station. What is sent is shown first, and nothing is sent before the button is pressed.
export default function AskGemini({ onAdded }: { onAdded: () => Promise<void> }) {
  const { data, error, reload } = useLoad(api.hypotheses);
  const action = useAction();
  const [created, setCreated] = useState<number | null>(null);
  if (!data) return error ? <p className="ask form-error">{error}</p> : <div className="ask"><Loading /></div>;

  const { needed, built } = data.preview;
  const missing = needed > 0 ? `評価とタグ付けの済んだ曲が、あと${needed}曲で使えます。` : built.payload.tags.length === 0 ? "評価した曲にタグが1つでも付くと使えます。" : null;
  return (
    <div className="ask">
      <p>{missing ?? "Gemini に、タグからチャンネルを考えてもらいます。送るのは、自分のタグの名前と評価の集計だけです。"}</p>
      {!missing && (
        <>
          <button
            type="button"
            className="primary"
            disabled={action.busy}
            onClick={() =>
              action.run(async () => {
                setCreated(null);
                const result = await api.generateHypotheses();
                await onAdded();
                await reload();
                setCreated(result.created);
              })
            }
          >
            {action.busy ? "考えています…" : "送る"}
          </button>
          <details>
            <summary>送る内容</summary>
            <p>
              無料枠では、送った内容が Google の製品の改善に使われます。
              {built.withheld_tags.length > 0 && `アーティスト名と同じタグ（${built.withheld_tags.join("、")}）は送りません。`}
            </p>
            <pre>{JSON.stringify(built.payload, null, 2)}</pre>
          </details>
        </>
      )}
      {created !== null && <p role="status">{created > 0 ? "チャンネルを更新しました。" : "新しい案はありませんでした。"}</p>}
      {action.error && (
        <p className="form-error" role="alert">
          {action.error}
        </p>
      )}
    </div>
  );
}
