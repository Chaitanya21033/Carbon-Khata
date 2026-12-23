# Hosting CarbonKhata on Hugging Face Spaces

> **Update, December 2026:** Hugging Face now requires a paid plan (PRO) for Docker Spaces; only Static Spaces are free, and they cannot run CarbonKhata. For a free live link, use **GitHub Codespaces** ([codespaces.md](codespaces.md)). The steps below still apply with a PRO plan, and the same container runs on any Docker host.

One Docker container runs everything behind one public HTTPS address:
- the product (web app and API);
- an embedded PostgreSQL database;
- the plant simulator and its demo controls;
- the dummy-API hub.

On Hugging Face it needs a Docker Space, which requires a PRO plan; check their pricing page.

**Know before you start**
- **Sleep.** A Space on the basic hardware sleeps after about 48 hours without visitors. The next visitor wakes it, which takes a minute or two.
- **Data resets.** Each restart starts from the fictional demo data again. Nothing a visitor enters is kept.
- **Sign-in is open.** Anyone with the link can sign in with the demo accounts, because the sign-in code is shown on screen. Everything is fictional demo data, so this is safe; just don't put real data in.
- **Free terms change.** Check the current Spaces pricing page before you rely on it.

## 1. One-time setup (about 5 minutes)

1. Create a free account at **huggingface.co** and verify your e-mail.
2. Create the Space: **New → Space**.
   - **Space name:** `carbonkhata`.
   - **SDK:** **Docker**, then the **Blank** template.
   - **Hardware:** **CPU basic**.
   - **Visibility:** **Public** (anyone with the link can open it) or **Private** (only your account).
   - Press **Create Space**.
3. Make an access token: **Settings → Access Tokens → Create new token**, type **Write**. Copy it. It is shown only once.
4. Recommended: protect the demo tools with a password. In the Space, open **Settings → Variables and secrets → New secret**, name `DEMO_PASSWORD`, and enter a value. The demo tools are the demo controls, device pages, dummy-API control room and WhatsApp simulator. Without the secret, anyone with the link can inject events or reset the demo. With it, the browser asks for user **demo** and that password on those pages. The product itself stays open.

## 2. Publish (from your laptop, in the project folder)

```powershell
git pull
powershell -ExecutionPolicy Bypass -File scripts\deploy-hf.ps1 -Space <your-username>/carbonkhata
```

1. The script asks for the token from step 1.3. It is used for this push only and is not saved.
2. It exports the committed code, adds the Space settings to `README.md` and pushes to the Space. It leaves out the Word and PDF documents, because Spaces refuse plain binary files and the app doesn't need them.
3. Hugging Face then builds the container. Watch the **Logs** tab: the first build takes about 5–8 minutes. When the status shows **Running**, the line `[start] CarbonKhata is up` appears.

To update the Space later, commit your changes and run the same command again.

## 3. Addresses

Replace `<your-username>`; dots and underscores in names become dashes.

| What | Address |
|---|---|
| Product | `https://<your-username>-carbonkhata.hf.space` |
| Demo controls | `https://<your-username>-carbonkhata.hf.space/controls/` |
| Field-device pages | `https://<your-username>-carbonkhata.hf.space/controls/#/devices` |
| Dummy-API control room | `https://<your-username>-carbonkhata.hf.space/_admin` |
| WhatsApp simulator | `https://<your-username>-carbonkhata.hf.space/_whatsapp` |
| API docs (Swagger) | `https://<your-username>-carbonkhata.hf.space/docs` |

- **Open the `.hf.space` address directly**, not the huggingface.co/spaces page: the app gets the full window and the phone QR codes point to the right place.
- **Phones** work from any network: scan the product's **Open on phone** QR code.

## 4. How it is built (for maintainers)

| File | What it does |
|---|---|
| `Dockerfile` | Builds both front ends with Node, then a Python 3.12 image with nginx, the API requirements and `pgserver`. Runs as uid 1000, as Spaces require, and listens on 7860 |
| `deploy/start.sh` | Runs migrations and loads the demo data. Starts the hub (:9000), the API (:8000), the simulator (:5175) and nginx ($PORT). If any of them stops, the container exits so the host restarts it |
| `deploy/nginx.conf.template` | Single-port routing: `/` web app, `/api` + `/docs` API (streaming unbuffered for live updates), `/controls/` and `/sim/` simulator, `/_admin` and `/_whatsapp` hub. Optional password on the demo tools |
| `scripts/deploy-hf.ps1` | Publishes the committed code to a Space |

Environment variables you can set as Space secrets or variables:

| Name | Default | Meaning |
|---|---|---|
| `DEMO_PASSWORD` | empty | Password for the demo tools (user `demo`) |
| `JWT_SECRET` | random per start | Set it to keep sign-ins valid across restarts |
| Any provider `<PID>_URL` / `_KEY` | dummy hub | Point a provider at its real API (see `docs/api-integrations.md`) |

The same image runs anywhere Docker runs:

```bash
docker build -t carbonkhata .
docker run -p 7860:7860 -e DEMO_PASSWORD=choose-one carbonkhata
```

Then open http://localhost:7860.
