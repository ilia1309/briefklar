"use client";

import Image from "next/image";
import { SAMPLES, type Sample } from "@/demo/samples";

export function SampleLetters({ onPick }: { onPick: (sample: Sample) => void }) {
  return (
    <div>
      <p className="mb-2 text-sm font-medium">No letter at hand? Try a sample (synthetic, fake data):</p>
      <div className="grid grid-cols-3 gap-2">
        {SAMPLES.map((s) => (
          <button key={s.id} type="button" onClick={() => onPick(s)}
            className="overflow-hidden rounded-lg border border-slate-200 bg-white text-left text-xs hover:border-blue-600">
            <Image src={s.image} alt="" width={300} height={420} className="h-24 w-full object-cover object-top" />
            <span className="block p-2">{s.title}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
