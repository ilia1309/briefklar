"use client";

import Image from "next/image";
import { useI18n } from "@/lib/i18n";
import { SAMPLES, type Sample } from "@/demo/samples";

export function SampleLetters({ onPick }: { onPick: (sample: Sample) => void }) {
  const { t } = useI18n();
  return (
    <div>
      <p className="mb-2 text-sm font-medium">{t("samples")}</p>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
        {SAMPLES.map((s) => (
          <button key={s.id} type="button" onClick={() => onPick(s)}
            className="overflow-hidden rounded-lg border border-slate-200 bg-white text-start text-xs hover:border-blue-600">
            <Image src={s.image} alt="" width={300} height={420} className="h-24 w-full object-cover object-top" />
            <span className="block p-2">{t(`sample_${s.id}`)}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
