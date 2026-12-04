"use client";

import { useEffect, useState } from "react";
import { draftFromTemplate, getTemplates, type ApiError, type DraftResult, type Mode, type Template } from "@/lib/api";
import { DEMO_TEMPLATES } from "@/demo/samples";
import { DEMO_MODE } from "@/lib/config";
import { LanguagePicker } from "./LanguagePicker";
import { ReplyEditor } from "./ReplyEditor";
import { buttonClass, ErrorBox, inputClass, Section } from "./ui";

export function TemplateDrafter() {
  const [templates, setTemplates] = useState<Template[]>(DEMO_MODE ? DEMO_TEMPLATES : []);
  const [selected, setSelected] = useState<Template | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [lang, setLang] = useState("en");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<DraftResult | null>(null);
  const mode: Mode = "quality";

  useEffect(() => {
    if (!DEMO_MODE) getTemplates().then(setTemplates).catch((e: ApiError) => setError(e.message));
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
      setError((err as ApiError).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        {templates.map((t) => (
          <button key={t.id} type="button" onClick={() => choose(t)}
            className={`rounded-xl border p-4 text-left shadow-sm ${selected?.id === t.id ? "border-blue-600 bg-blue-50" : "border-slate-200 bg-white hover:border-slate-400"}`}>
            <p className="font-semibold">{t.title}</p>
            <p className="mt-1 text-sm text-slate-600">{t.description}</p>
          </button>
        ))}
      </div>

      {selected && (
        <Section title={selected.title}>
          <form onSubmit={submit} className="space-y-3">
            {selected.fields.map((f) => (
              <label key={f.name} className="block text-sm font-medium">
                {f.label}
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
            <LanguagePicker value={lang} onChange={setLang} />
            {DEMO_MODE && (
              <p className="text-sm text-slate-600">Writing letters needs the local AI model, so it is off in this demo.</p>
            )}
            <button type="submit" className={buttonClass} disabled={busy || DEMO_MODE}>
              {busy ? "Writing the letter…" : "Write my letter"}
            </button>
          </form>
        </Section>
      )}

      {error && <ErrorBox message={error} />}
      {draft && (
        <Section title="Your letter (German)">
          <ReplyEditor key={draft.reply.german_text} germanText={draft.reply.german_text}
            translation={draft.reply.translation} placeholders={draft.placeholders} />
          <p className="mt-3 text-xs text-slate-500">
            This is a draft, not legal advice. Check it, and for important matters ask a counselling
            service (e.g. your university, Verbraucherzentrale or a migration counselling office).
          </p>
        </Section>
      )}
    </div>
  );
}
