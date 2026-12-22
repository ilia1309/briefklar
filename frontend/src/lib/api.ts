import type { components } from "./api-types";

type Schemas = components["schemas"];
export type LetterAnalysis = Schemas["LetterAnalysis"];
export type CheckedDate = Schemas["CheckedDate"];
export type Template = Schemas["Template"];
export type DraftResult = Schemas["DraftResult"];
export type ReplyExport = Schemas["ReplyExport"];
export type Language = Schemas["LanguageOut"];
export type Mode = "quality" | "fast";
export type Origin = "de" | "world";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError("offline", "The server is not reachable. Is the backend running?");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(
      body?.error?.code ?? "http_error",
      body?.error?.message ?? `Request failed (${response.status}).`,
    );
  }
  return response.json() as Promise<T>;
}

export const getLanguages = () => request<Language[]>("/languages");
export const getTemplates = () => request<Template[]>("/templates");

export function analyzeLetter(files: File[], lang: string, mode: Mode, origin: Origin): Promise<LetterAnalysis> {
  const form = new FormData();
  files.forEach((file) => form.append("files", file));
  form.append("lang", lang);
  form.append("mode", mode);
  form.append("origin", origin);
  return request("/analyze", { method: "POST", body: form });
}

export function draftFromTemplate(
  id: string,
  values: Record<string, string>,
  lang: string,
  mode: Mode,
): Promise<DraftResult> {
  return request(`/templates/${encodeURIComponent(id)}/draft`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ values, lang, mode }),
  });
}

export async function exportReply(reply: ReplyExport, format: "docx" | "pdf"): Promise<Blob> {
  const response = await fetch(`${API_URL}/reply/export?format=${format}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(reply),
  }).catch(() => null);
  if (!response?.ok) throw new ApiError("export_failed", "Could not create the file.");
  return response.blob();
}
