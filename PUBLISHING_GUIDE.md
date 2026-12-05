# How to Publish Your Coastal Karnataka Seafood Wiki on GitHub Pages

This bundle excludes `.env` and `.venv` so your `GEMINI_API_KEY` is **never** uploaded to GitHub.

## 1. Unzip & Configure Your Repo Slug

1. Unzip `coastal-karnataka-seafood-github-bundle.zip` into a folder on your PC.
2. Create a new **public** GitHub repository (for example, `coastal-karnataka-seafood`).
3. Open `docs/site-config.js` and set `githubRepo` to your repo:
   ```js
   githubRepo: "YOUR_GITHUB_USERNAME/coastal-karnataka-seafood",
   ```
   This enables 1-click **"Submit via GitHub Issue"** when visitors edit Kannada/Konkani/Tulu names, fix facts, or write recipes!

## 2. Upload or Push to GitHub

Either upload the unzipped folder contents via GitHub's web UI or run:

```powershell
git init
git add .
git commit -m "Initial Coastal Karnataka trilingual seafood wiki"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/coastal-karnataka-seafood.git
git push -u origin main
```

## 3. Turn On GitHub Pages

In your GitHub repository:
1. Go to **Settings -> Pages**.
2. Under **Build and deployment**, choose **GitHub Actions** (the included `.github/workflows/deploy-pages.yml` deploys `docs/` automatically) — or choose **Deploy from a branch -> `main` -> `/docs`**.
3. Your live site will appear at:
   `https://YOUR_GITHUB_USERNAME.github.io/coastal-karnataka-seafood/`

## 4. Reviewing Community Edits & Recipes (Safe Wikipedia Workflow)

Visitors see their edits/recipes locally in their browser and submit a structured GitHub Issue. Nothing changes the study dataset until you approve it:
1. Verify Konkani names/scripts (or ask Kannada/Tulu speakers to review flagged items in Issues).
2. Update `data/staging_seafood.csv` (or `data/community_recipes.json`), mark checked rows `review_status=verified` with a valid `license_status` (`permission_granted`, `cc_by`, etc.), and run:
   ```powershell
   ck-seafood promote
   ck-seafood build-site
   ck-seafood export-dataset
   ```
3. Push the updated `docs/data/seafood.json` to `main` and GitHub Pages updates automatically!
