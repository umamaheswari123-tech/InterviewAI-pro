# Deployment Guide - InterviewAI Pro

## Read this first (final version)

The project stores data per user in a database (no shared JSON file) and has login, so the
"everyone sees everyone's scores" problem is fixed in code. For a public deployment you must still:

1. **Database:** Community Cloud resets the filesystem on every redeploy, so SQLite data would be lost.
   Create a free PostgreSQL database (e.g. Supabase) and set, in the app's *Secrets* (or environment):
   ```
   DATABASE_URL = "postgresql://user:password@host:5432/dbname"
   CODE_EXEC = "off"
   ```
   and add `psycopg2-binary` to `requirements.txt` (for MySQL use `pymysql`).
2. **Disable code execution** with `CODE_EXEC = "off"`. The coding round runs submitted Python on
   the server and is not a hardened sandbox, so it must not be open to strangers.
3. **Admin account:** the first registered account becomes administrator. To make a specific
   username the only admin, set `ADMIN_USERNAME`.
4. **FastAPI/React app only:** set a long random `JWT_SECRET` (otherwise a secret is generated
   and stored in `backend/data/.jwt_secret`, or generated per process on a read-only filesystem, which
   logs everyone out on restart). Start with `uvicorn api.main:app --app-dir backend --host 0.0.0.0 --port 8000`.
5. **Optional:** `SEMANTIC_SCORING=on` (needs `sentence-transformers` and a model download).
6. Complete the pre-launch checklist in `PRIVACY_PLAN.md` (legal review for camera/mic data).

---

## Recommended path: Streamlit Community Cloud (free)

This is the realistic "deploy it so anyone can use it" path for this project —
free, directly built for Streamlit apps, and needs no server management.

### Steps

1. **Push the project to a public (or Community-Cloud-linked private) GitHub repo.**
   ```bash
   cd interviewai-pro
   git init
   git add .
   git commit -m "InterviewAI Pro - initial deploy"
   git branch -M main
   git remote add origin https://github.com/<your-username>/interviewai-pro.git
   git push -u origin main
   ```

2. **Go to** [share.streamlit.io](https://share.streamlit.io) **and sign in with GitHub.**

3. **Click "New app"**, select your repo, branch `main`, and set the main file path to
   `frontend/streamlit/app.py`.

4. **Click Deploy.** Streamlit Cloud will read `requirements.txt` and install everything
   automatically. First deploy can take a few minutes (OpenCV + the speech libraries are
   not tiny).

5. You'll get a public URL like `https://<something>.streamlit.app` - that's the link
   you share with "everyone."

### If the build fails on a missing system library

Streamlit Cloud runs on a minimal Debian container - some of this project's Python
packages (`opencv-python-headless`, `pocketsphinx`) depend on system-level libraries
that aren't installed by default. If the deploy log shows an error naming a missing
`.so` file, add a `packages.txt` file (plain text, one package per line, no versions)
at the project root - Streamlit Cloud installs these via `apt-get` before the Python
install. A reasonable starting point:

```
ffmpeg
libsndfile1
```

Add more only if the specific build error names them - don't pre-guess beyond this;
unnecessary system packages just slow down every deploy.

### Resource limits to know about

- Community Cloud free tier apps have **limited CPU/RAM** and will **sleep after
  inactivity**, waking on the next visit (with a ~30 second cold start). Fine for a
  portfolio/demo/small-group tool; not meant for real production traffic at scale.
- The default SQLite file is **not persistent across redeploys** on Community Cloud
  (the filesystem resets). Use a hosted PostgreSQL `DATABASE_URL` (step 1 above).

## Before you flip this on for "everyone"

- Read **`PRIVACY_PLAN.md`** (camera/mic consent gate, DPDP Act notes) before a public launch.
- Keep `CODE_EXEC=off` unless the coding round runs inside a container.
- Use PostgreSQL and a fixed `JWT_SECRET`/`ADMIN_USERNAME` as described above.

## Next steps for real production (beyond a Community Cloud demo)

1. **Container sandbox for the coding round** (Docker) so code execution can be turned on safely.
2. **Move off Community Cloud's free tier** once usage is real: a small VM behind `systemd` + nginx
   removes the sleep/cold-start behaviour.
3. **Rate limiting / abuse protection:** transcription and OpenCV detection are CPU-bound.
4. **HTTPS and backups** for the database.
