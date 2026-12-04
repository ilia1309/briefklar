import type { Metadata } from "next";

export const metadata: Metadata = { title: "Impressum" };

export default function Impressum() {
  return (
    <article className="space-y-3">
      <h1 className="text-2xl font-bold">Impressum</h1>
      <p>Angaben gemäß § 5 DDG. Placeholder: fill in before any public deployment.</p>
      <p>[Name]<br />[Anschrift]<br />[E-Mail]</p>
      <p>This is a non-commercial student portfolio project.</p>
    </article>
  );
}
