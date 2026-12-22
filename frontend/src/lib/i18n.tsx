"use client";

import { createContext, useContext, useEffect, useSyncExternalStore, type ReactNode } from "react";
import type { ApiError } from "./api";
import { LANGUAGES, MESSAGES, type Lang, type MessageKey } from "./messages";
import { TEMPLATE_TEXTS } from "./template-texts";

const STORAGE_KEY = "briefklar-language"; // the only thing kept in the browser
const listeners = new Set<() => void>();
let chosen: Lang | null = null;

const isLang = (value: string | null): value is Lang => value !== null && value in MESSAGES;

function read(): Lang {
  if (chosen) return chosen;
  let saved: string | null = null;
  try {
    saved = localStorage.getItem(STORAGE_KEY);
  } catch {
    // storage can be blocked: fall back to the browser language
  }
  const browser = navigator.language.slice(0, 2);
  const guess = browser === "de" ? "de-simple" : browser;
  chosen = isLang(saved) ? saved : isLang(guess) ? guess : "en";
  return chosen;
}

function setLang(lang: Lang) {
  chosen = lang;
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    // not saved, still works until the page is reloaded
  }
  listeners.forEach((notify) => notify());
}

function subscribe(notify: () => void) {
  listeners.add(notify);
  return () => listeners.delete(notify);
}

export const htmlLang = (lang: Lang) => LANGUAGES.find((l) => l.code === lang)!.html;

const LangContext = createContext<Lang>("en");

export function LangProvider({ children }: { children: ReactNode }) {
  const lang = useSyncExternalStore(subscribe, read, () => "en" as Lang);
  useEffect(() => {
    document.documentElement.lang = htmlLang(lang);
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);
  return <LangContext value={lang}>{children}</LangContext>;
}

/** The chosen language, a setter, and `t(key, values)` for interface texts. */
export function useI18n() {
  const lang = useContext(LangContext);
  const t = (key: MessageKey, values: Record<string, string | number> = {}) =>
    MESSAGES[lang][key].replace(/\{(\w+)\}/g, (_, name) => String(values[name] ?? ""));
  return {
    lang,
    setLang,
    t,
    /** Template titles and field labels come from the API in English. */
    tt: (english: string) => (lang === "en" ? english : (TEMPLATE_TEXTS[english]?.[lang] ?? english)),
    errorText: (error: ApiError) => {
      const key = `error_${error.code}`;
      return key in MESSAGES.en ? t(key as MessageKey) : error.message;
    },
  };
}

/** A translated text inside a server component. */
export function T({ k }: { k: MessageKey }) {
  return <>{useI18n().t(k)}</>;
}
