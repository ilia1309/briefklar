import { T } from "@/lib/i18n";
import { Analyzer } from "@/components/Analyzer";

export default function Home() {
  return (
    <>
      <h1 className="text-2xl font-bold sm:text-3xl"><T k="homeTitle" /></h1>
      <p className="mb-6 mt-2 text-slate-600">
        <T k="homeIntro" />
      </p>
      <Analyzer />
    </>
  );
}
