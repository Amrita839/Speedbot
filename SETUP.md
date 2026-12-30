# SpeedBot setup, step by step

You'll do 6 steps. The website works after step 1 and gets more powerful with each step.
**Never paste API keys into chat, GitHub or the code.** They only go into Vercel's settings and the agent's private `.env.local` file.

| Step | What it unlocks | Time |
|---|---|---|
| 1. GitHub + Vercel | Website live (browser call, sample shoppers) | 5 min |
| 2. Gemini key | AI brain on every reply + AI judge on every call | 3 min |
| 3. Supabase | One shared call log and dashboard for every visitor | 7 min |
| 4. LiveKit Cloud | The **Start voice call** button can open a voice room | 5 min |
| 5. Sarvam key | Hindi / Hinglish ears and voice for the live agent | 3 min |
| 6. Run the voice agent | Real-time AI voice calls work | 15 min |

---

## 1. GitHub + Vercel

1. Sign in to GitHub and open https://github.com/Amrita839/Speedbot.
2. If it isn't your repository, click **Fork** to make your own copy.
3. Check that the folders `api`, `lib`, `vendor`, `agent` and `supabase` are there.
4. On vercel.com: **Add New → Project** → import `Speedbot` → Framework Preset **Other** → **Deploy**.
5. Open your link (e.g. `https://speedbot.vercel.app`). At the top right you'll see **AI**, **Call log** and **Voice agent** with grey dots. That's expected for now.

Copy your Vercel link. You'll need it in step 6.

> Every time you change environment variables in Vercel, go to **Deployments → ⋯ on the latest → Redeploy** so they take effect.

## 2. Gemini key (the AI brain and judge)

1. Go to **aistudio.google.com** → sign in with Google → **Get API key** → **Create API key**. Copy it.
2. Vercel → your project → **Settings → Environment Variables** → add:
   - `GEMINI_API_KEY` = your key
   - `GEMINI_MODEL` = `gemini-3.5-flash-lite` (recommended: with the default `gemini-flash-latest`, replies timed out in testing)
3. **Redeploy**. Refresh the site: the **AI** dot turns green.
4. Test: next to **Sample call**, press **Run**. Under **Settings** it says *Understanding replies with Gemini*, and after the call the **AI review** box shows a score and one-line summary.

## 3. Supabase (shared call log)

1. **supabase.com** → **New project** → name `speedbot`, pick a region close to India (e.g. Mumbai), set a database password (save it somewhere safe) → **Create**.
   - Already have the project? Open it, restore it if it says paused, and skip step 2 if **Table Editor** shows a `calls` table.
2. Left menu **SQL Editor** → **New query** → paste everything from `supabase/schema.sql` → **Run**. You should see "Success".
3. Left menu **Project Settings → API** (or **API Keys**):
   - copy the **Project URL** (`https://<project-id>.supabase.co`, with nothing after `.co`)
   - copy the **service_role** key (or a **secret** key, `sb_secret_...`). This key is powerful: only ever paste it into Vercel.
4. Vercel → Environment Variables → add:
   - `SUPABASE_URL` = Project URL
   - `SUPABASE_SERVICE_ROLE_KEY` = the service_role / secret key
5. **Redeploy**. The **Call log** dot turns green. Make a browser call; it now appears on the **Dashboard** for everyone, labelled `live`. Sample calls are labelled `sample` and only count when **Include sample data** is ticked.

## 4. LiveKit Cloud (live voice rooms)

1. **cloud.livekit.io** → sign up → **Create project** (name `speedbot`).
2. **Settings → API Keys** (or **Project settings → Keys**). Copy:
   - **WebSocket URL**: looks like `wss://speedbot-xxxx.livekit.cloud`
   - **API Key** and **API Secret** (create a new key if needed; the secret is shown once)
3. Vercel → Environment Variables → add:
   - `LIVEKIT_URL` = the wss URL
   - `LIVEKIT_API_KEY` = API key
   - `LIVEKIT_API_SECRET` = API secret
4. **Redeploy**. The **Voice agent** dot turns green and **Start voice call** is enabled.
   It won't talk back yet: the agent itself starts in step 6.

## 5. Sarvam (Indian-language speech)

1. **dashboard.sarvam.ai** → sign up → **API Keys** → create a key. Copy it.
2. Keep it for step 6 (it goes to the agent, not to Vercel).

## 6. Run the voice agent

The agent is a Python program in the `agent` folder. Start by running it on your laptop to see it work; then deploy it so it runs 24/7.

### 6a. Run it on your Mac (fastest way to see it work)

Open **Terminal** and run:

```bash
cd ~/Downloads/Speedbot-main/agent   # GitHub → Code → Download ZIP, then unzip
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env.local
open -e .env.local                   # opens the file in TextEdit
```

In `.env.local`, fill in:

```
LIVEKIT_URL=wss://speedbot-xxxx.livekit.cloud
LIVEKIT_API_KEY=...
LIVEKIT_API_SECRET=...
GOOGLE_API_KEY=...            (your Gemini key)
SARVAM_API_KEY=...
SPEEDBOT_API_URL=https://speedbot-one.vercel.app   (your Vercel link, no slash at the end)
```

Save, then:

```bash
python agent.py download-files
python agent.py dev
```

Leave it running. On your website press **Start voice call**, allow the microphone, and say "haan ji, boliye". Asha should greet you and run the COD flow. Hang up: the report and AI review appear on the right, and the call shows on the Dashboard as `live voice`.

### 6b. Deploy it so it runs without your laptop

LiveKit Cloud can host the agent using the `Dockerfile` in the `agent` folder.

```bash
brew install livekit-cli              # installs the `lk` command
lk cloud auth                         # log in and pick your speedbot project
cd ~/Downloads/Speedbot-main/agent
lk agent create --secrets-file .env.local
```

- If the CLI asks different questions, follow its prompts: it needs the agent folder (this one), and the secrets from `.env.local` (`GOOGLE_API_KEY`, `SARVAM_API_KEY`, `SPEEDBOT_API_URL`; LiveKit's own keys are added automatically in the cloud).
- Check the agent in the LiveKit dashboard under **Agents**. Then stop the local one (Ctrl+C) and test the website again.
- Check LiveKit's current free-tier limits for hosted agents before you share the link widely.

---

## If something doesn't work

| What you see | Fix |
|---|---|
| Status dots stay grey after adding keys | You didn't redeploy, or the variable name has a typo. Names must match exactly. |
| "Gemini failed (HTTP 404)" | The model name isn't available on your key. Remove `GEMINI_MODEL` or set one listed in AI Studio. |
| "Gemini failed (HTTP 429)" | Free-tier rate limit. Wait a minute, or untick **Settings → Use Gemini for every reply**. |
| Live call says "waiting for the agent…" forever | The agent isn't running (step 6), or its LiveKit keys are for a different project than Vercel's. |
| Agent talks, but no report appears | `SPEEDBOT_API_URL` is missing or wrong in the agent's `.env.local` / secrets. |
| No sound from the agent | Check your speaker volume and that the tab isn't muted. Use Chrome. |
| "This operation was aborted", or slow AI replies | Set `GEMINI_MODEL` to `gemini-3.5-flash-lite` and redeploy. |
| "Mic blocked" | Click the lock icon in the address bar → allow Microphone → reload. |

## Keeping your free credits safe

The site is public, so anyone who opens it can use your Gemini, Sarvam and LiveKit credits. Share the link with the people you're pitching, keep an eye on usage in each dashboard, and set spending limits where the service offers them. You can switch any feature off by deleting its environment variable and redeploying.
