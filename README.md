# Namasha OSINT

## Setup

### 1. OpenRouter Key
- Go to https://openrouter.ai/keys
- Create NEW key
- Put in `.env`:
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_MODEL=google/gemma-3-27b-it:free

text

### 2. Local test
```bash
pip install -r requirements.txt
python run_local.py "https://www.namasha.com/v/..."
3. GitHub
bash
git init
git add .
git commit -m "init"
gh repo create namasha-osint --private --source=. --push
Secrets:

OPENROUTER_API_KEY

OPENROUTER_MODEL

4. Cloudflare Worker
bash
cd workers
npx wrangler login
npx wrangler kv namespace create KV
# put ID in wrangler.toml
npx wrangler secret put GITHUB_TOKEN
npx wrangler deploy
5. Cloudflare Pages
Dashboard -> Pages -> Create

Connect Git -> select repo

Build output: site

Deploy

6. Final config
site/app.js: set API = Worker URL

workers/wrangler.toml: set GITHUB_REPO
