"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { site } from "@/site.config";
const ITEMS = [["/findings", "Plates"], ["/journals", "Index"], ["/statistics", "Statistics"], ["/method", "Method"], ["/about", "Colophon"]] as const;
export function Nav() {
  const path = usePathname();
  return <nav aria-label="Main" className="-mx-2 flex text-small sm:-mx-3 sm:text-base">{ITEMS.map(([to, name]) => <Link key={to} href={to} aria-current={path === to ? "page" : undefined} className="flex min-h-11 items-center px-2 underline-offset-[.35em] sm:px-3 hover:underline aria-[current]:text-link">{name}</Link>)}</nav>;
}

export function Brand() {
  return <Link href="/" className="name flex min-h-11 items-center text-[1.35rem]"><Name /></Link>;
}

/** One word, as in the address, with its second half in red. */
export function Name() {
  const at = site.name.indexOf("project");
  return at < 1 ? <>{site.name}</> : <>{site.name.slice(0, at)}<span className="text-link">{site.name.slice(at)}</span></>;
}
