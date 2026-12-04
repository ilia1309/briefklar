"use client";

import { useEffect, useState } from "react";
import { getLanguages, type Language } from "@/lib/api";
import { DEMO_MODE } from "@/lib/config";
import { inputClass } from "./ui";

const FALLBACK: Language[] = [{ code: "en", name: "English" }];

export function LanguagePicker({ value, onChange }: { value: string; onChange: (code: string) => void }) {
  const [languages, setLanguages] = useState<Language[]>(FALLBACK);
  useEffect(() => {
    if (DEMO_MODE) return;
    getLanguages().then(setLanguages).catch(() => setLanguages(FALLBACK));
  }, []);
  return (
    <label className="block text-sm font-medium">
      Explain in
      <select className={`${inputClass} mt-1`} value={value} onChange={(e) => onChange(e.target.value)}>
        {languages.map((l) => (
          <option key={l.code} value={l.code}>
            {l.name}
          </option>
        ))}
      </select>
    </label>
  );
}

export function ModePicker({ value, onChange }: { value: "quality" | "fast"; onChange: (m: "quality" | "fast") => void }) {
  return (
    <fieldset className="text-sm">
      <legend className="font-medium">Mode</legend>
      <div className="mt-1 flex gap-4">
        {(["quality", "fast"] as const).map((mode) => (
          <label key={mode} className="flex items-center gap-1.5">
            <input type="radio" name="mode" checked={value === mode} onChange={() => onChange(mode)} />
            {mode === "quality" ? "Best quality" : "Fast (smaller model)"}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
