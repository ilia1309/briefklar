"use client";

import { useState } from "react";
import { exportReply, type ApiError } from "@/lib/api";
import { download } from "@/lib/ics";
import { CopyButton } from "./CopyButton";
import { ErrorBox, inputClass, secondaryButtonClass } from "./ui";

type Props = { germanText: string; translation: string; placeholders: string[] };

export function ReplyEditor({ germanText, translation, placeholders }: Props) {
  const [text, setText] = useState(germanText);
  const [sender, setSender] = useState("");
  const [recipient, setRecipient] = useState("");
  const [place, setPlace] = useState("");
  const [error, setError] = useState<string | null>(null);
  const open = placeholders.filter((p) => text.includes(p));

  async function save(format: "docx" | "pdf") {
    setError(null);
    try {
      const blob = await exportReply(
        {
          text,
          sender: sender || "[Ihr Name]\n[Ihre Adresse]",
          recipient: recipient || "[Empfänger]\n[Anschrift]",
          place: place || "[Ort]",
          date: null,
        },
        format,
      );
      download(blob, `antwort.${format}`);
    } catch (e) {
      setError((e as ApiError).message);
    }
  }

  return (
    <div className="space-y-3">
      {open.length > 0 && (
        <p className="rounded-lg bg-amber-50 p-2 text-sm text-amber-900">
          Replace before sending: {open.map((p) => <code key={p} className="mx-0.5">{p}</code>)}
        </p>
      )}
      <textarea
        aria-label="Reply in German"
        className={`${inputClass} min-h-72 font-mono`}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <details className="rounded-lg bg-slate-50 p-3 text-sm">
        <summary className="cursor-pointer font-medium">Translation (for you, do not send)</summary>
        <p className="mt-2 whitespace-pre-wrap">{translation}</p>
      </details>
      <details className="rounded-lg bg-slate-50 p-3 text-sm">
        <summary className="cursor-pointer font-medium">Letter header for the download</summary>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          <textarea className={inputClass} rows={3} placeholder={"Your name\nStreet 1\n12345 City"}
            value={sender} onChange={(e) => setSender(e.target.value)} aria-label="Your address" />
          <textarea className={inputClass} rows={3} placeholder={"Recipient\nStreet 1\n12345 City"}
            value={recipient} onChange={(e) => setRecipient(e.target.value)} aria-label="Recipient address" />
          <input className={inputClass} placeholder="Your city (for the date line)" value={place}
            onChange={(e) => setPlace(e.target.value)} aria-label="City" />
        </div>
        <p className="mt-2 text-xs text-slate-500">Used only to build the file, never stored.</p>
      </details>
      <div className="flex flex-wrap gap-2">
        <CopyButton text={text} label="Copy text" />
        <button type="button" className={secondaryButtonClass} onClick={() => save("docx")}>Download .docx</button>
        <button type="button" className={secondaryButtonClass} onClick={() => save("pdf")}>Download PDF</button>
      </div>
      {error && <ErrorBox message={error} />}
    </div>
  );
}
