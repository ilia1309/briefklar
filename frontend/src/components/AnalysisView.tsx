"use client";

import type { LetterAnalysis } from "@/lib/api";
import { htmlLang, useI18n } from "@/lib/i18n";
import { deadlineIcs, download } from "@/lib/ics";
import { CopyButton } from "./CopyButton";
import { ReplyEditor } from "./ReplyEditor";
import { Section, secondaryButtonClass } from "./ui";

const URGENCY_STYLE = {
  high: "bg-red-100 text-red-800",
  medium: "bg-amber-100 text-amber-900",
  low: "bg-emerald-100 text-emerald-800",
} as const;

// The month as a word: 04/03/2027 means different days in different countries.
const formatDate = (iso: string, locale: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString(locale, { day: "numeric", month: "long", year: "numeric" });

export function AnalysisView({ result }: { result: LetterAnalysis }) {
  const { sender, urgency, meta } = result;
  const { t, lang } = useI18n();
  const locale = lang === "en" ? "en-GB" : htmlLang(lang);
  const german = (meta.letter_language ?? "German") === "German";
  const droppedAmounts = meta.dropped_amounts ?? 0;
  return (
    <div className="space-y-4">
      {meta.injection_warning && (
        <p role="alert" className="rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-900">
          <strong>{t("scamTitle")}</strong> {t("scam")}
        </p>
      )}

      <Section title={t("whatIsIt")}>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="text-lg font-semibold">{sender.name}</span>
          <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${URGENCY_STYLE[urgency.level]}`}>
            {t(`urgency_${urgency.level}`)}
          </span>
        </div>
        <p className="text-sm text-slate-600">
          {sender.letter_type}
          {sender.reference_number && (
            <>
              {` · ${t("ref")} `}
              <code>{sender.reference_number}</code>{" "}
              <CopyButton text={sender.reference_number} />
            </>
          )}
        </p>
        <p className="mt-3 leading-relaxed">{result.summary}</p>
        <p className="mt-2 text-sm text-slate-600">{urgency.reason}</p>
      </Section>

      {result.action_items.length > 0 && (
        <Section title={t("todo")}>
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
        <Section title={t("dates")}>
          <ul className="divide-y divide-slate-100">
            {result.dates.map((d) => (
              <li key={`${d.kind}-${d.source_quote}`} className="py-3 first:pt-0 last:pb-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold">{d.date ? formatDate(d.date, locale) : t("noDate")}</span>
                  <span>{d.label === d.kind ? t(`kind_${d.kind}`) : d.label}</span>
                  {d.is_estimate && (
                    <span className="rounded bg-amber-100 px-1.5 text-xs font-semibold text-amber-900">
                      {t("estimate")}
                    </span>
                  )}
                  {d.date && d.kind !== "letter_date" && (
                    <button
                      type="button"
                      className={`${secondaryButtonClass} ms-auto`}
                      onClick={() => download(deadlineIcs(d, sender.name), `deadline-${d.date}.ics`)}
                    >
                      {t("addCalendar")}
                    </button>
                  )}
                </div>
                {d.calculation && <p className="mt-1 text-xs text-slate-500">{d.calculation}</p>}
                <blockquote className="mt-1 border-s-2 border-slate-300 ps-2 text-sm italic text-slate-600">
                  {d.source_quote}
                </blockquote>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {meta.dropped_dates + droppedAmounts > 0 && (
        <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          {t("dropped", { d: meta.dropped_dates, a: droppedAmounts })}
        </p>
      )}

      {result.money.length > 0 && (
        <Section title={t("money")}>
          <ul className="space-y-3">
            {result.money.map((m) => (
              <li key={`${m.amount}-${m.purpose}`}>
                <p>
                  <span className="font-semibold">
                    {Number(m.amount).toLocaleString(german ? "de-DE" : locale, { minimumFractionDigits: 2 })} {m.currency}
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
                    {t("payRef")} <code>{m.payment_reference}</code> <CopyButton text={m.payment_reference} />
                  </p>
                )}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-500">
            {t("payCheck")}
          </p>
        </Section>
      )}

      {result.reply && (
        <Section title={t(german ? "reply" : "replyWorld")}>
          <ReplyEditor
            germanText={result.reply.german_text}
            translation={result.reply.translation}
            placeholders={result.placeholders}
            german={german}
          />
        </Section>
      )}

      {result.glossary.length > 0 && (
        <Section title={t("glossary")}>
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
        {meta.model} · {meta.prompt_version} · {meta.latency_s}s · {t("pages", { n: meta.page_count })}
      </p>
    </div>
  );
}
