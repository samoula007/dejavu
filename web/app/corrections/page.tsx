import type { Metadata } from "next";
import { CORRECTIONS } from "@/lib/corrections";
import { date } from "@/lib/words";
import { site } from "@/site.config";
export const metadata: Metadata = { title: "Corrections and removal", description: "How to report an error, reply to a plate or ask for an image to be removed, and what has been changed." };
const address = site.contact.replace("mailto:", "");
export default function Corrections() {
  return (
    <div className="wrap">
      <h1 className="title">Corrections and removal</h1>
      <div className="prose">
        <p>Write to <a className="link" href={site.contact}>{address}</a> if something here is wrong, if you are named and want to reply, or if an image should not be shown. Authors, editors, publishers, patients and their families can all write.</p>
        <h2>What to send</h2>
        <p>Give the plate number or the PMCIDs of the two articles, and say what is wrong or what you are asking for. A page, figure or reference number helps. Please do not send medical records or other information about a patient.</p>
        <h2>Errors</h2>
        <p>Examples are a credit we missed, two articles that describe the same patient, or images that are not the same. A person looks at every report. If it is right, the plate is corrected or taken down and the change is listed below.</p>
        <h2>Right of reply</h2>
        <p>An author or editor of an article can ask for a short factual statement to be printed on its plate.</p>
        <h2>Images and privacy</h2>
        <p>If you own an image, or if a patient could be recognised in one, say so. The image is taken down while the request is looked at.</p>
        <h2>Changes made</h2>
        <dl>{CORRECTIONS.map((c) => <div key={c.what} className="py-1.5"><dt>{date(c.on)}</dt><dd>{c.what}</dd></div>)}</dl>
      </div>
    </div>
  );
}
