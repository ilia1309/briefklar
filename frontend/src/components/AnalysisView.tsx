"use client";

import type { LetterAnalysis } from "@/lib/api";
import { deadlineIcs, download } from "@/lib/ics";
import { CopyButton } from "./CopyButton";
import { ReplyEditor } from "./ReplyEditor";
import { Section, secondaryButtonClass } from "./ui";

const URGENCY_STYLE = {
  high: "bg-red-100 text-red-800",
  medium: "bg-amber-100 text-amber-900",
  low: "bg-emerald-100 text-emerald-800",
} as const;

const KIND_LABELS: Record<string, string> = {
  letter_date: "Letter date",
  due_date: "Deadline",
  appointment: "Appointment",
  other: "Date",
};

const formatDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("de-DE", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });

export function AnalysisView({ result }: { result: LetterAnalysis }) {
  const { sender, urgency, meta } = result;
  return (
    <div className="space-y-4">
      {meta.injection_warning && (
        <p role="alert" className="rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-900">
          <strong>Warning:</strong> this letter contains text addressed to AI tools. Real
          authorities never do this, so it may be a scam. That text was ignored. Check the sender
          independently before you pay or reply.
        </p>
      )}

      <Section title="What is this letter?">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="text-lg font-semibold">{sender.name}</span>
          <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${URGENCY_STYLE[urgency.level]}`}>
            {urgency.level} urgency
          </span>
        </div>
        <p className="text-sm text-slate-600">
          {sender.letter_type}
          {sender.reference_number && (
            <>
              {" · ref. "}
              <code>{sender.reference_number}</code>{" "}
              <CopyButton text={sender.reference_number} />
            </>
          )}
        </p>
        <p className="mt-3 leading-relaxed">{result.summary}</p>
        <p className="mt-2 text-sm text-slate-600">{urgency.reason}</p>
      </Section>

      {result.action_items.length > 0 && (
        <Section title="Your to-do list">
          <ul className="space-y-2">
            {result.action_items.map((item) => (
              <li key={item.text}>
                <label className="flex gap-2">
                  <input type="checkbox" className="mt-1" />
                  <span>{item.text}</span>
                </label>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {result.dates.length > 0 && (
        <Section title="Dates and deadlines">
          <ul className="divide-y divide-slate-100">
            {result.dates.map((d) => (
              <li key={`${d.kind}-${d.source_quote}`} className="py-3 first:pt-0 last:pb-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold">{d.date ? formatDate(d.date) : "No exact date"}</span>
                  <span>{d.label === d.kind ? KIND_LABELS[d.kind] : d.label}</span>
                  {d.is_estimate && (
                    <span className="rounded bg-amber-100 px-1.5 text-xs font-semibold text-amber-900">
                      estimate, verify
                    </span>
                  )}
                  {d.date && d.kind !== "letter_date" && (
                    <button
                      type="button"
                      className={`${secondaryButtonClass} ml-auto`}
                      onClick={() => download(deadlineIcs(d, sender.name), `deadline-${d.date}.ics`)}
                    >
                      Add to calendar
                    </button>
                  )}
                </div>
                {d.calculation && <p className="mt-1 text-xs text-slate-500">{d.calculation}</p>}
                <blockquote className="mt-1 border-l-2 border-slate-300 pl-2 text-sm italic text-slate-600">
                  {d.source_quote}
                </blockquote>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {result.money.length > 0 && (
        <Section title="Money">
          <ul className="space-y-3">
            {result.money.map((m) => (
              <li key={`${m.amount}-${m.purpose}`}>
                <p>
                  <span className="font-semibold">
                    {Number(m.amount).toLocaleString("de-DE", { minimumFractionDigits: 2 })} {m.currency}
                  </span>{" "}
                  {m.purpose}
                </p>
                {m.iban && (
                  <p className="text-sm">
                    IBAN <code>{m.iban}</code> <CopyButton text={m.iban.replaceAll(" ", "")} />
                  </p>
                )}
                {m.payment_reference && (
                  <p className="text-sm">
                    Reference <code>{m.payment_reference}</code> <CopyButton text={m.payment_reference} />
                  </p>
                )}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-500">
            Compare IBAN and amount with the original letter before you pay.
          </p>
        </Section>
      )}

      {result.reply && (
        <Section title="Draft reply (German)">
          <ReplyEditor
            germanText={result.reply.german_text}
            translation={result.reply.translation}
            placeholders={result.placeholders}
          />
        </Section>
      )}

      {result.glossary.length > 0 && (
        <Section title="Words from the letter">
          <dl className="grid gap-x-4 gap-y-2 sm:grid-cols-[max-content_1fr]">
            {result.glossary.map((g) => (
              <div key={g.term} className="contents">
                <dt className="font-semibold">{g.term}</dt>
                <dd className="text-slate-700">{g.explanation}</dd>
              </div>
            ))}
          </dl>
        </Section>
      )}

      <p className="rounded-xl bg-slate-100 p-4 text-sm text-slate-700">{result.disclaimer}</p>
      <p className="text-xs text-slate-400">
        {meta.model} · {meta.prompt_version} · {meta.latency_s}s · {meta.page_count} page(s)
        {meta.dropped_dates + (meta.dropped_amounts ?? 0) > 0 &&
          ` · ${meta.dropped_dates} date(s) and ${meta.dropped_amounts} amount(s) not shown because they could not be verified`}
      </p>
    </div>
  );
}
