"use client";

import { useState } from "react";
import { exportReply, type ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { download } from "@/lib/ics";
import { CopyButton } from "./CopyButton";
import { ErrorBox, inputClass, secondaryButtonClass } from "./ui";

type Props = { germanText: string; translation: string; placeholders: string[]; german?: boolean };

export function ReplyEditor({ germanText, translation, placeholders, german = true }: Props) {
  const { t, errorText } = useI18n();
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
      setError(errorText(e as ApiError));
    }
  }

  return (
    <div className="space-y-3">
      {open.length > 0 && (
        <p className="rounded-lg bg-amber-50 p-2 text-sm text-amber-900">
          {t("replaceFirst")} {open.map((p) => <code key={p} className="mx-0.5">{p}</code>)}
        </p>
      )}
      <textarea
        aria-label={t(german ? "replyLabel" : "replyWorld")}
        dir="auto"
        className={`${inputClass} min-h-72 font-mono`}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <details className="rounded-lg bg-slate-50 p-3 text-sm">
        <summary className="cursor-pointer font-medium">{t("translation")}</summary>
        <p className="mt-2 whitespace-pre-wrap">{translation}</p>
      </details>
      {/* The file has the layout of German letters (DIN 5008), so it is only offered for those. */}
      {german && <details className="rounded-lg bg-slate-50 p-3 text-sm">
        <summary className="cursor-pointer font-medium">{t("header")}</summary>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          <textarea className={inputClass} rows={3} placeholder={t("yourAddress")}
            value={sender} onChange={(e) => setSender(e.target.value)} aria-label={t("yourAddress")} />
          <textarea className={inputClass} rows={3} placeholder={t("recipientAddress")}
            value={recipient} onChange={(e) => setRecipient(e.target.value)} aria-label={t("recipientAddress")} />
          <input className={inputClass} placeholder={t("city")} value={place}
            onChange={(e) => setPlace(e.target.value)} aria-label={t("city")} />
        </div>
        <p className="mt-2 text-xs text-slate-500">{t("headerNote")}</p>
      </details>}
      <div className="flex flex-wrap gap-2">
        <CopyButton text={text} label={t("copyText")} />
        {german && (["docx", "pdf"] as const).map((format) => (
          <button key={format} type="button" className={secondaryButtonClass} onClick={() => save(format)}>
            Download {format === "pdf" ? "PDF" : ".docx"}
          </button>
        ))}
      </div>
      {error && <ErrorBox message={error} />}
    </div>
  );
}
