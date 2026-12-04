# Deploying the free demo (Vercel Hobby)

The public demo is the frontend alone in demo mode: precomputed analyses of the synthetic sample
letters, no backend and no model. This costs €0. Real analysis needs Ollama, which runs locally
(see the README).

These steps need your Vercel account, so they are left for you:

1. Sign in at https://vercel.com with GitHub (Hobby plan, free).
2. **Add New → Project**, import `ilia1309/briefklar`.
3. **Root Directory:** `frontend`. The framework (Next.js) and pnpm are detected automatically.
4. **Environment Variables:** `NEXT_PUBLIC_DEMO_MODE` = `true`.
5. **Deploy.** Every push to `main` redeploys.
6. Put the URL in the README and on the GitHub repo page ("About" → website).

Before sharing the link publicly, fill in the Impressum and Datenschutz placeholder pages
(`frontend/src/app/impressum`, `frontend/src/app/datenschutz`).

## Refreshing the demo data

After a prompt or model change, regenerate the sample analyses (needs Ollama, about 2 minutes):

```bash
uv run --project backend python evals/make_demo.py
```

Then commit `frontend/src/demo/` and `frontend/public/demo/`.
