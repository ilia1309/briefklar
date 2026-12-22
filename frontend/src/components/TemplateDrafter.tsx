"use client";

import { useEffect, useState } from "react";
import { draftFromTemplate, getTemplates, type ApiError, type DraftResult, type Mode, type Template } from "@/lib/api";
import { DEMO_TEMPLATES } from "@/demo/samples";
import { useI18n } from "@/lib/i18n";
import { DEMO_MODE } from "@/lib/config";
import { LanguagePicker } from "./LanguagePicker";
import { ReplyEditor } from "./ReplyEditor";
import { buttonClass, ErrorBox, inputClass, Section } from "./ui";

export function TemplateDrafter() {
  const [templates, setTemplates] = useState<Template[]>(DEMO_MODE ? DEMO_TEMPLATES : []);
  const [selected, setSelected] = useState<Template | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const { lang, t: text, tt, errorText } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<ApiError | null>(null);
  const [draft, setDraft] = useState<DraftResult | null>(null);
  const mode: Mode = "quality";

  useEffect(() => {
    if (!DEMO_MODE) getTemplates().then(setTemplates).catch(setLoadError);
  }, []);

  function choose(template: Template) {
    setSelected(template);
    setValues({});
    setDraft(null);
    setError(null);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      setDraft(await draftFromTemplate(selected.id, values, lang, mode));
    } catch (err) {
      setError(errorText(err as ApiError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        {templates.map((t) => (
          <button key={t.id} type="button" onClick={() => choose(t)}
            className={`rounded-xl border p-4 text-start shadow-sm ${selected?.id === t.id ? "border-blue-600 bg-blue-50" : "border-slate-200 bg-white hover:border-slate-400"}`}>
            <p className="font-semibold">{tt(t.title)}</p>
            <p className="mt-1 text-sm text-slate-600">{tt(t.description)}</p>
          </button>
        ))}
      </div>

      {selected && (
        <Section title={tt(selected.title)}>
          <form onSubmit={submit} className="space-y-3">
            {selected.fields.map((f) => (
              <label key={f.name} className="block text-sm font-medium">
                {tt(f.label)}
                {f.required && <span className="text-red-700"> *</span>}
                {f.multiline ? (
                  <textarea className={`${inputClass} mt-1`} rows={4} required={f.required} maxLength={1000}
                    value={values[f.name] ?? ""} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })} />
                ) : (
                  <input className={`${inputClass} mt-1`} required={f.required} maxLength={1000}
                    value={values[f.name] ?? ""} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })} />
                )}
              </label>
            ))}
            <LanguagePicker label={text("explainIn")} />
            {DEMO_MODE && (
              <p className="text-sm text-slate-600">{text("demoWriteOff")}</p>
            )}
            <button type="submit" className={buttonClass} disabled={busy || DEMO_MODE}>
              {busy ? text("writing") : text("writeButton")}
            </button>
          </form>
        </Section>
      )}

      {(error || loadError) && <ErrorBox message={error ?? errorText(loadError!)} />}
      {draft && (
        <Section title={text("yourLetter")}>
          <ReplyEditor key={draft.reply.german_text} germanText={draft.reply.german_text}
            translation={draft.reply.translation} placeholders={draft.placeholders} />
          <p className="mt-3 text-xs text-slate-500">
            {text("draftNote")}
          </p>
        </Section>
      )}
    </div>
  );
}
