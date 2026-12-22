"use client";

import { useEffect, useRef, useState } from "react";
import type { Sample } from "@/demo/samples";
import { analyzeLetter, type ApiError, type LetterAnalysis, type Mode, type Origin } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { DEMO_MODE, REPO_URL } from "@/lib/config";
import { AnalysisView } from "./AnalysisView";
import { LanguagePicker, ModePicker, OriginPicker } from "./LanguagePicker";
import { SampleLetters } from "./SampleLetters";
import { buttonClass, ErrorBox, secondaryButtonClass } from "./ui";

const MAX_FILES = 5;
const STEPS = [
  [0, "step0"],
  [8, "step1"],
  [25, "step2"],
  [45, "step3"],
] as const;

export function Analyzer() {
  const [files, setFiles] = useState<File[]>([]);
  const { lang, t, errorText } = useI18n();
  const [mode, setMode] = useState<Mode>("quality");
  const [origin, setOrigin] = useState<Origin>("de");
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<LetterAnalysis | null>(null);
  const [demoSample, setDemoSample] = useState<Sample | null>(null);
  const [dragging, setDragging] = useState(false);
  const resultRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!busy) return;
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [busy]);

  function addFiles(list: FileList | null) {
    if (!list) return;
    const added = Array.from(list);
    setError(null);
    setResult(null);
    // A PDF replaces everything; photos add up (one per page).
    if (added.some((f) => f.type === "application/pdf")) setFiles(added.slice(0, 1));
    else setFiles((old) => [...old.filter((f) => f.type !== "application/pdf"), ...added].slice(0, MAX_FILES));
  }

  function scrollToResult() {
    setTimeout(() => resultRef.current?.scrollIntoView({ behavior: "smooth" }), 50);
  }

  async function pickSample(sample: Sample) {
    setError(null);
    if (DEMO_MODE) {
      setDemoSample(sample);
      return scrollToResult();
    }
    const blob = await (await fetch(sample.image)).blob();
    setResult(null);
    setOrigin(sample.id.startsWith("w_") ? "world" : "de");
    setFiles([new File([blob], `${sample.id}.jpg`, { type: "image/jpeg" })]);
  }

  async function submit() {
    setBusy(true);
    setElapsed(0);
    setError(null);
    setResult(null);
    try {
      setResult(await analyzeLetter(files, lang, mode, origin));
      scrollToResult();
    } catch (e) {
      setError(errorText(e as ApiError));
    } finally {
      setBusy(false);
    }
  }

  const step = [...STEPS].reverse().find(([after]) => elapsed >= after)![1];

  if (DEMO_MODE) {
    return (
      <div className="space-y-6">
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
          <p className="rounded-lg bg-blue-50 p-3 text-sm text-blue-900">
            {t("demoNote")} <a className="underline" href={REPO_URL}>{t("demoLink")}</a>
          </p>
          <SampleLetters onPick={pickSample} />
        </div>
        <div ref={resultRef}>
          {demoSample && <AnalysisView key={`${demoSample.id}-${lang}`} result={demoSample.analyses[lang]} />}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            addFiles(e.dataTransfer.files);
          }}
          className={`rounded-xl border-2 border-dashed p-6 text-center ${dragging ? "border-blue-600 bg-blue-50" : "border-slate-300"}`}
        >
          <p className="font-medium">{t("dropHere")}</p>
          <p className="mt-1 text-sm text-slate-500">{t("dropHint", { n: MAX_FILES })}</p>
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            <label className={`${secondaryButtonClass} cursor-pointer`}>
              {t("chooseFile")}
              <input type="file" className="sr-only" multiple accept="application/pdf,image/jpeg,image/png,image/heic"
                onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
            </label>
            <label className={`${secondaryButtonClass} cursor-pointer sm:hidden`}>
              {t("takePhoto")}
              <input type="file" className="sr-only" accept="image/*" capture="environment"
                onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
            </label>
          </div>
        </div>

        {files.length > 0 && (
          <ul className="space-y-1 text-sm">
            {files.map((file, i) => (
              <li key={`${file.name}-${i}`} className="flex items-center justify-between rounded bg-slate-50 px-3 py-1.5">
                <span className="truncate">{files.length > 1 ? `${t("page", { n: i + 1 })}: ` : ""}{file.name}</span>
                <button type="button" className="text-slate-500 hover:text-red-700" aria-label={t("remove", { name: file.name })}
                  onClick={() => setFiles((old) => old.filter((_, j) => j !== i))}>
                  ✕
                </button>
              </li>
            ))}
          </ul>
        )}

        <SampleLetters onPick={pickSample} />

        <OriginPicker value={origin} onChange={setOrigin} />

        <div className="grid gap-4 sm:grid-cols-2">
          <LanguagePicker label={t("explainIn")} />
          <ModePicker value={mode} onChange={setMode} />
        </div>

        <button type="button" className={`${buttonClass} w-full`} disabled={!files.length || busy} onClick={submit}>
          {busy ? t("analysing") : t("submit")}
        </button>

        {busy && (
          <div aria-live="polite" className="space-y-2">
            <div className="h-1.5 overflow-hidden rounded bg-slate-200">
              <div className="h-full bg-blue-600 transition-all duration-1000" style={{ width: `${Math.min(95, elapsed * 2)}%` }} />
            </div>
            <p className="text-sm text-slate-600">{t(step)} ({elapsed}s)</p>
          </div>
        )}
        {error && <ErrorBox message={error} />}
        <p className="text-xs text-slate-500">
          {t("privacy")}
        </p>
      </div>

      <div ref={resultRef}>{result && <AnalysisView result={result} />}</div>
    </div>
  );
}
