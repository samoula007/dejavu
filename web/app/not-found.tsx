import Link from "next/link";
export default function NotFound() {
  return <div className="wrap"><h1 className="title">There is nothing at this address</h1><p className="column text-center">The link may be mistyped, or the match may have been taken down since it was made. You can look for it by title, author or PMCID in <Link className="link" href="/findings">the full list</Link>.</p></div>;
}
