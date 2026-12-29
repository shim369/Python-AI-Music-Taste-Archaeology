// A small record that turns while a page waits for its data. It fades in a moment late
// (app/globals.css), so that a quick answer does not make it flash.
export default function Loading() {
  return (
    <div className="loading" role="status">
      <span className="loading-disc" aria-hidden="true" />
      読み込み中…
    </div>
  );
}
