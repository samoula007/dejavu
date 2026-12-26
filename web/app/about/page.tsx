import type { Metadata } from "next";
import Link from "next/link";
import { site } from "@/site.config";
export const metadata: Metadata = { title: "Colophon", description: "Who is behind the project and how to reach us." };
export default function Colophon() {
  const { lead, collaborator, tech } = site.team;
  return (
    <div className="wrap text-center">
      <h1 className="title">Colophon</h1>
      <div className="column space-y-block text-large text-balance">
        <p>{site.name} is made by <a className="link" href={lead.link} rel="noopener">{lead.name}</a>, <a className="link" href={collaborator.link} rel="noopener">{collaborator.name}</a> and <a className="link" href={tech.link} rel="noopener">{tech.name}</a>.</p>
        <p>It is an independent project, neither run nor endorsed by any university, hospital, journal or publisher. All articles come from PubMed Central, and the images belong to their authors or publishers, under the licence given on each plate.</p>
        <p>Images are shown for research, criticism and review, with their source and authors. The site is non-commercial: it sells nothing and carries no advertising. Images are left out where a patient could be recognised or where we could not confirm that the licence allows them.</p>
        <p>The site shows where the same image has been printed in two articles. There are many legitimate reasons for that, and nothing here is a finding or an allegation of misconduct, plagiarism or fraud. Categories, notes and statistics are made in part by AI, can contain errors and are not professional advice.</p>
        <p><a className="link" href={site.contact} rel="noopener">Contact us</a> or read about <Link className="link" href="/corrections">corrections and removal</Link>.</p>
        <p><a className="link" href={site.repo} rel="noopener">Code and data on GitHub</a></p>
        {site.protocol && <p><a className="link" href={site.protocol}>Read the protocol</a></p>}
      </div>
      {site.citation && <p className="column mt-section text-mute text-balance">{site.citation}</p>}
    </div>
  );
}
