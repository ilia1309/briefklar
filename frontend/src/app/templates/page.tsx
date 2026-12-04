import type { Metadata } from "next";
import { TemplateDrafter } from "@/components/TemplateDrafter";

export const metadata: Metadata = { title: "Write a letter" };

export default function TemplatesPage() {
  return (
    <>
      <h1 className="text-2xl font-bold">Write a formal letter</h1>
      <p className="mb-6 mt-2 text-slate-600">
        Pick a situation, answer a few questions in any language and get a polite German letter.
      </p>
      <TemplateDrafter />
    </>
  );
}
