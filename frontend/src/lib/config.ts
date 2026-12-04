// Frontend counterpart of backend/src/briefklar/config.py APP_NAME.
export const APP_NAME = "BriefKlar";

/** Static demo (e.g. on Vercel): precomputed sample analyses, no backend calls. */
export const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "true";
export const REPO_URL = "https://github.com/ilia1309/briefklar";
