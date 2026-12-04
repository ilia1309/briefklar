import { Analyzer } from "@/components/Analyzer";

export default function Home() {
  return (
    <>
      <h1 className="text-2xl font-bold sm:text-3xl">Got a letter from a German office?</h1>
      <p className="mb-6 mt-2 text-slate-600">
        Upload a photo or PDF. You get a plain explanation in your language, a to-do list with the
        deadlines taken from the letter, and a German reply you can send.
      </p>
      <Analyzer />
    </>
  );
}
