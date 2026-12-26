"use client";
export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return <div className="wrap"><h1 className="title">This page failed to load</h1><p className="column text-center">The database did not answer. It usually does the second time.</p><p className="mt-block text-center"><button type="button" className="btn" onClick={reset}>Load it again</button></p></div>;
}
