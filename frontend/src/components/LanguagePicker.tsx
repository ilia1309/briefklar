"use client";

import type { Mode, Origin } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { LANGUAGES, type Lang } from "@/lib/messages";
import { inputClass } from "./ui";

/** One choice for the interface and the explanations. `label` is shown above the field. */
export function LanguagePicker({ label }: { label?: string }) {
  const { lang, setLang, t } = useI18n();
  const select = (
    <select
      aria-label={label ? undefined : t("uiLanguage")}
      className={label ? `${inputClass} mt-1` : "rounded border border-slate-300 bg-white px-2 py-1"}
      value={lang}
      onChange={(e) => setLang(e.target.value as Lang)}
    >
      {LANGUAGES.map((l) => (
        <option key={l.code} value={l.code}>
          {l.name}
        </option>
      ))}
    </select>
  );
  if (!label) return select;
  return (
    <label className="block text-sm font-medium">
      {label}
      {select}
    </label>
  );
}

export function OriginPicker({ value, onChange }: { value: Origin; onChange: (o: Origin) => void }) {
  const { t } = useI18n();
  return (
    <fieldset className="text-sm">
      <legend className="font-medium">{t("origin")}</legend>
      <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
        {(["de", "world"] as const).map((origin) => (
          <label key={origin} className="flex items-center gap-1.5">
            <input type="radio" name="origin" checked={value === origin} onChange={() => onChange(origin)} />
            {origin === "de" ? t("originDe") : t("originWorld")}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function ModePicker({ value, onChange }: { value: Mode; onChange: (m: Mode) => void }) {
  const { t } = useI18n();
  return (
    <fieldset className="text-sm">
      <legend className="font-medium">{t("mode")}</legend>
      <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
        {(["quality", "fast"] as const).map((mode) => (
          <label key={mode} className="flex items-center gap-1.5">
            <input type="radio" name="mode" checked={value === mode} onChange={() => onChange(mode)} />
            {mode === "quality" ? t("modeQuality") : t("modeFast")}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
