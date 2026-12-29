"use client";

import { useState } from "react";

import { api, type PicksReport, type TagSummary } from "@/lib/api";
import { useAction } from "@/lib/useLoad";
import SpotifyPlayer from "./SpotifyPlayer";
import TrackEditor, { TrackHeader } from "./TrackEditor";

// Unrated library tracks the app picked from the hypotheses. Opening one plays it and
// lets the user rate it, which in turn settles the hypotheses.
export default function PickList({
  report,
  tags,
  onRated,
}: {
  report: PicksReport;
  tags: TagSummary[];
  onRated: (title: string) => Promise<void>;
}) {
  const [open, setOpen] = useState<number | null>(null);
  const action = useAction();

  if (report.picks.length === 0) {
    return (
      <div className="meta">
        {report.notes.map((note) => (
          <p key={note}>{note}</p>
        ))}
      </div>
    );
  }
  return (
    <ol className="picks">
      {report.picks.map((pick, i) => {
        const { track } = pick;
        const isOpen = open === track.id;
        return (
          <li key={track.id} className={isOpen ? "open" : undefined}>
            <button type="button" className="pick" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : track.id)}>
              <span className="no">{i + 1}</span>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              {track.image_url ? <img src={track.image_url} alt="" width={64} height={64} /> : <span className="cover" />}
              <span className="pick-text">
                <span className="pick-title">{track.title}</span>
                <span className="meta small">{track.artists.join(", ")}</span>
                <span className="pick-reason">{pick.reason}</span>
              </span>
              <span className={`stamp ${pick.basis}`}>{pick.basis === "supported" ? "好みに合いそう" : "聴いて確かめる"}</span>
            </button>
            {isOpen && (
              <div className="panel">
                <p className="meta small">仮説: {pick.hypothesis}</p>
                <TrackHeader track={track} />
                <SpotifyPlayer url={track.spotify_url} title={track.title} />
                <TrackEditor
                  track={track}
                  tags={tags}
                  submitLabel="保存して選び直す"
                  forceReviewed
                  busy={action.busy}
                  onSubmit={async (values) => {
                    if (await action.run(() => api.submitQueue(track.id, values.rating, values.tagIds))) {
                      setOpen(null);
                      await onRated(track.title);
                    }
                  }}
                />
                {action.error && <p className="form-error" role="alert">{action.error}</p>}
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
