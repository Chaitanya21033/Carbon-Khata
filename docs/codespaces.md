# Running CarbonKhata live on GitHub Codespaces (free)

A Codespace is a cloud machine that GitHub runs for you. This repository includes a Codespaces configuration (`.devcontainer/`): it builds the same single container as the `Dockerfile` and starts CarbonKhata by itself. You get a public HTTPS link that works on any laptop or phone, with no install and no card.

**Know before you start**
- **Free hours.** Personal GitHub accounts get a free monthly allowance (at the time of writing, 120 core-hours, which is about 60 hours on the 2-core machine, plus 15 GB of storage). Check *github.com/settings/billing* for your current usage.
- **Not always on.** The link works only while the Codespace is running. It stops after a period without editor activity: 30 minutes by default, up to 4 hours (step 6). Visitors using the site do not count as activity.
- **Open sign-in.** Anyone with a public link can sign in with the demo accounts, because the sign-in code is shown on screen. All data is fictional; don't put real data in.

## 1. Create the Codespace (first time about 5–8 minutes)

1. Open **https://github.com/Chaitanya21033/Carbon-Khata**.
2. Switch to the working branch: click the branch selector (it shows `main`) and choose **`claude/wizardly-cerf-smtirc`**. The product code is on this branch, not on `main`.
3. Click the green **Code** button, open the **Codespaces** tab, and click **Create codespace on claude/wizardly-cerf-smtirc**.
4. A browser editor opens and builds the container. Click **View logs** to watch. The first build takes about 5–8 minutes; later starts take under a minute.
5. When the build finishes, CarbonKhata starts by itself (about 15 seconds) and port **7860** appears in the **Ports** tab at the bottom. A browser tab may open automatically. If the pop-up is blocked, click the globe icon next to port 7860.

## 2. Make the link public

By default, only you can open the link, after signing in to GitHub. To share it:

1. Open the **Ports** tab at the bottom of the editor.
2. Right-click the **7860 · CarbonKhata** row, then choose **Port Visibility → Public**.
3. Copy the **Forwarded Address**. It looks like `https://<codespace-name>-7860.app.github.dev`.

| What | Address |
|---|---|
| Product | `https://<codespace-name>-7860.app.github.dev` |
| Demo controls | `…app.github.dev/controls/` |
| Field-device pages | `…app.github.dev/controls/#/devices` |
| Dummy-API control room | `…app.github.dev/_admin` |
| WhatsApp simulator | `…app.github.dev/_whatsapp` |
| API docs | `…app.github.dev/docs` |

Sign in to the product as **Priya** (ESG custodian): **Send code → Fill dev code → Verify**. Phones on any network can scan the **Open on phone** QR code.

## 3. Optional: protect the demo tools with a password

The demo tools are the demo controls, device pages, control room and WhatsApp simulator. Without a password, anyone with the public link can inject events or reset the demo.

1. Go to **github.com/settings/codespaces**, then **Codespaces secrets → New secret**.
2. Enter the name `DEMO_PASSWORD` and a value. Under **Repository access**, choose **Chaitanya21033/Carbon-Khata**.
3. Stop and start the Codespace (step 5). The demo tools now ask for user **demo** and your password. The product itself stays open.

## 4. Before a demo or recording

- **Start it 30 minutes early.** The Energy screen then has a full simulated day to compare against.
- **Speed up the plant clock.** In the demo controls, set the speed to **60×** for that half hour, then back to **5×** for the recording.
- **Reset the dummy APIs.** Press **Reset** on every provider in the control room (`/_admin`).

## 5. Stop it when you're done (saves your free hours)

1. Go to **github.com/codespaces**.
2. On your Codespace, click **⋯ → Stop codespace**.

To start it again, open the same page and click the Codespace name. CarbonKhata restarts by itself with its data kept, and the link stays the same. Check that port 7860 is still **Public**.

Stopped Codespaces are deleted after a period of inactivity (30 days by default). Creating a new one only repeats step 1.

## 6. Keep it running longer

The idle timeout is the time until the Codespace stops without editor activity. To raise it, go to **github.com/settings/codespaces → Default idle timeout**, set it (up to 240 minutes) and save. The new setting applies to Codespaces you create or start afterwards.

## Troubleshooting

| Problem | What to do |
|---|---|
| Port 7860 shows a 502 or no running process | In the Terminal run `bash /app/deploy/start.sh` and keep that terminal open. To find the cause, run **Codespaces: View Creation Log** (Ctrl+Shift+P) |
| The app stopped working | Stop and start the Codespace (step 5): CarbonKhata starts again on every start |
| Changed code doesn't show | The app runs from the copy built into the container. Press F1, run **Codespaces: Rebuild Container**, and wait for the rebuild |
| A visitor sees a GitHub sign-in page | The port is still private: set it to **Public** (step 2) |
