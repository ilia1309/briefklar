import { APP_NAME } from "@/lib/config";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-xl flex-1 flex-col justify-center gap-4 px-6 py-16">
      <h1 className="text-4xl font-semibold tracking-tight">{APP_NAME}</h1>
      <p className="text-lg text-zinc-600 dark:text-zinc-400">
        Understand German official letters in your language, and get a draft reply in formal
        German.
      </p>
      <p className="text-sm text-zinc-500">Coming soon: upload a photo or PDF of your letter.</p>
    </main>
  );
}
