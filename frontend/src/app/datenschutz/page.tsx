import type { Metadata } from "next";
import { APP_NAME } from "@/lib/config";

export const metadata: Metadata = { title: "Datenschutz" };

export default function Datenschutz() {
  return (
    <article className="space-y-3">
      <h1 className="text-2xl font-bold">Datenschutz / Privacy</h1>
      <p>Placeholder: have this reviewed before any public deployment.</p>
      <ul className="list-disc space-y-1 ps-5">
        <li>{APP_NAME} processes uploaded letters in memory only. Letters and results are not stored.</li>
        <li>The AI model runs on the operator&apos;s own server (Ollama). No letter is sent to third-party AI services.</li>
        <li>Server logs contain only technical data (request ID, duration, model, error type), never letter content.</li>
        <li>Your IP address is held briefly in memory for rate limiting.</li>
        <li>No cookies, no tracking, no analytics. Your language choice is saved in your own browser only.</li>
      </ul>
    </article>
  );
}
