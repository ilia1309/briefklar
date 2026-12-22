import type { Metadata } from "next";
import { T } from "@/lib/i18n";
import { TemplateDrafter } from "@/components/TemplateDrafter";

export const metadata: Metadata = { title: "Write a letter" };

export default function TemplatesPage() {
  return (
    <>
      <h1 className="text-2xl font-bold"><T k="writeTitle" /></h1>
      <p className="mb-6 mt-2 text-slate-600">
        <T k="writeIntro" />
      </p>
      <TemplateDrafter />
    </>
  );
}
