# Swarline

One app with two tools for people who make videos:

- **Voices:** turn English text into natural AI speech with one of four ElevenLabs voices, listen, and download the MP3.
- **Subtitles:** upload a video, get accurate English subtitles, edit and style them, and download an MP4 with the subtitles in the picture.

Around them are accounts, three monthly plans with Razorpay payments, and an admin area.

![The subtitle editor](docs/editor.png)

The subtitle editor works right after the installation. Voices, accounts and payments need your own keys. Until you add them, the app says what is missing. It never makes fake audio or fake payments.

## Install on a Mac

You need about 5 GB of free disk space and [Homebrew](https://brew.sh). Open Terminal and run:

```bash
brew install python@3.13 ffmpeg-full
git clone https://github.com/yellamsettysushanth/AI.SUB.git
cd AI.SUB
./setup.sh
./run.sh
```

Your browser opens http://127.0.0.1:5050. Keep the Terminal window open while you work, and press Ctrl+C in it to stop.

`ffmpeg-full` matters. Homebrew's normal `ffmpeg` is built without the part that draws subtitles.

## Install on Windows

1. Install Python if you don't have it: `winget install -e --id Python.Python.3.13`
2. On GitHub, click **Code**, then **Download ZIP**, and unzip it, for example to `C:\Projects\swarline`.
3. Double-click `setup.bat`. It installs the packages and FFmpeg, and offers GPU support if you have an NVIDIA card.
4. Double-click `run.bat`.

If `winget` isn't available, download `ffmpeg-release-essentials.zip` from https://www.gyan.dev/ffmpeg/builds/, unzip it, and move the folder into the project so that `ffmpeg\bin\ffmpeg.exe` exists.

On Linux, run `sudo apt install ffmpeg`, then `./setup.sh` and `./run.sh`.

## Turn on accounts, voices and payments

All settings are in the file `.env`, which the setup created. Restart the app after each change. To see what works, run:

```bash
.venv/bin/python scripts/check_setup.py          # Windows: .venv\Scripts\python scripts\check_setup.py
```

It tries your real keys without using characters or money.

**Never share `.env`, and never put it on GitHub.** It is on the ignore list already.

### 1. Supabase: accounts and database

1. Create a project at https://supabase.com and save the database password.
2. Click **Connect**, choose **Session pooler**, and copy the address into `DATABASE_URL`. Replace the placeholder with your password.
3. Under **Project Settings > API keys**, copy the project URL, the publishable key and the secret key into `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` and `SUPABASE_SECRET_KEY`.
4. Under **Authentication > URL Configuration**, set the site URL to the value of `APP_URL`, and add these redirect URLs:
   - `http://127.0.0.1:5050/auth/confirm`
   - `http://127.0.0.1:5050/reset-password`
5. Under **Authentication > Sign In / Providers > Email**, keep **Confirm email** turned on. Without it, someone else could register your admin address.
6. Put your own email address into `ADMIN_EMAILS`, restart, and sign up with it. **Admin** then appears in the menu.

The app creates its tables by itself. They are in a separate area named `studio` that Supabase doesn't publish.

Supabase's built-in email sender is only meant for trying things out. Before you launch, add your own under **Authentication > Emails > SMTP Settings**.

### 2. ElevenLabs: voices

1. Create an API key at https://elevenlabs.io with access to text to speech, voices (read and write), models (read) and user (read). Put it into `ELEVENLABS_API_KEY`.
2. In the app, open **Admin > Voices**. For each voice, click **Find a voice on ElevenLabs**, search in your account or in the public library, and click **Use this voice**. The app stores the real voice ID.

You can also set the IDs as `VOICE_ID_JARNATHAN`, `VOICE_ID_DAN`, `VOICE_ID_MARK` and `VOICE_ID_NARRATOR`. No IDs are included, because only your account can tell which voices you may use. The names in the app are labels. They don't make a voice the same as an ElevenLabs voice with that name.

ElevenLabs limits which voices free accounts can use through the API, so you will probably need a paid ElevenLabs plan.

### 3. Razorpay: payments

1. At https://razorpay.com, stay in **Test Mode** first. Create API keys and put them into `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`.
2. Ask Razorpay to turn on **Subscriptions** if your account doesn't show it.
3. Under **Webhooks**, add `https://your-address/api/webhooks/razorpay`, choose a long secret, and put the same secret into `RAZORPAY_WEBHOOK_SECRET`. Select these events: all that start with `subscription.`, and `refund.processed`.
4. Buy a plan with Razorpay's test card or test UPI address.

On your own computer Razorpay can't reach the webhook. Put any long random text into `RAZORPAY_WEBHOOK_SECRET`. The app then asks Razorpay itself after each payment and when a plan is due.

The plans are created at Razorpay by themselves, with the prices from **Admin > Plans**.

## What you should test with your own keys

The automated tests use stand-ins for Supabase Auth, ElevenLabs and Razorpay. They follow the published formats, but only your accounts can show that everything fits together. Before you let customers in, check this list:

- [ ] Sign up, open the link in the email, log out, log in, reset the password
- [ ] Listen to all four samples, and make a short recording with each voice
- [ ] Make a recording of more than 3,000 characters and listen for the joins
- [ ] Buy Pro in Test Mode, upgrade to Premium, switch back to Pro, and cancel
- [ ] In the Razorpay dashboard, look that the webhook deliveries succeed
- [ ] Open **Admin** and compare the numbers with ElevenLabs and Razorpay

## Plans

These are the starting values. Change them under **Admin > Plans** at any time.

| | Free | Pro | Premium |
|---|---|---|---|
| Price a month | ₹0 | ₹299 | ₹499 |
| Characters a month | 2,000 | 20,000 | 40,000 |
| Characters at a time | 1,000 | 5,000 | 20,000 |
| Voices | Dan, Mark | All four | All four |
| Recordings a month | 10 | No limit | No limit |
| History | 5 newest | 100 newest | Everything |
| MP3 downloads | No | Yes | Yes |
| Similarity and style controls | No | No | Yes |
| First in line | No | No | Yes |

The admin page shows what a plan costs you at ElevenLabs when someone uses all of it. The estimate starts at $0.08 for 1,000 characters. Check it against your own ElevenLabs plan, and remember taxes and Razorpay's fees.

How changes work: an upgrade starts at once with a new month, and the old plan stops. A cheaper plan starts when the paid month is over. After cancelling, the plan stays until the end of the paid month. If a renewal fails, people keep their plan for two more days while Razorpay tries again.

## Put it on the internet

The whole app runs as one service, so logins, uploads and downloads share one address. This is simpler and safer than a separate frontend on Vercel, where login cookies and large video uploads would have to cross between two providers.

With [Render](https://render.com):

1. Choose **New > Blueprint** and select this repository. `render.yaml` describes the service.
2. Fill in the values Render asks for. `APP_URL` is the final address, for example `https://swarline.onrender.com`.
3. In Supabase, change the site URL and add the two redirect URLs with the new address. In Razorpay, add the webhook.

The blueprint uses a paid plan with a 20 GB disk, because speech recognition needs memory, and recordings must survive restarts. Any provider that runs a Dockerfile works. Run exactly one copy: running jobs and rate limits are kept in memory.

### Before customers pay you

- Read the ElevenLabs terms about offering its voices in your own product.
- Razorpay asks for terms of service, a privacy policy, a refund policy and contact details on your website. They aren't included, because they have to describe your business. Set `SUPPORT_EMAIL` to show a contact address.
- Make backups of the Supabase database and of the disk.

## If something doesn't work

First run `scripts/check_setup.py`. It names the problem in most cases. Details of every error are in the window where the app runs.

| Problem | Solution |
|---|---|
| "This FFmpeg build can't draw subtitles" | On a Mac: `brew install ffmpeg-full`. On Windows: `winget install -e --id Gyan.FFmpeg`. |
| Port 5050 is already in use | Set `PORT=5051` in `.env`, and change `APP_URL` to match. |
| `./setup.sh: Permission denied` | Run `bash setup.sh`, then `bash run.sh`. |
| The database can't be reached | Use the **Session pooler** address, and check the password. Special characters in it must be written in URL form, for example `@` as `%40`. |
| No confirmation email arrives | Look in the spam folder. Supabase's built-in sender only allows a few emails. |
| A voice "can't be used right now" | **Admin > Overview** shows the exact answer from ElevenLabs under "Recent failed recordings". |
| Paid, but the plan didn't start | Open **Plan** and wait a minute. Then check the webhook in the Razorpay dashboard. |
| The speech model could not be downloaded | Check the internet connection. Some networks block huggingface.co. |
| Transcription is slow | Use **Fast** or **Balanced**. An NVIDIA card helps a lot on Windows and Linux: `pip install -r requirements-gpu.txt`. |

## Development

The backend is Python (Flask) in `app/`, the page is React, TypeScript, Tailwind CSS and Framer Motion in `frontend/`. The finished page is included in `app/static/web`, so Node.js is only needed to change it:

```bash
cd frontend
npm install
npm run dev        # http://127.0.0.1:5173, needs the app running as well
npm run build      # writes the finished page into app/static/web
```

```
app/accounts/       database tables, login sessions, rate limits, Supabase Auth
app/voice/          ElevenLabs, splitting and joining long texts, background work
app/billing/        plans, allowances, Razorpay
app/routes/         the REST API
app/media, transcription, subtitles, rendering, jobs    the subtitle tool
frontend/src/pages, ui, lib    the React app
frontend/src/studio            the subtitle editor, in plain JavaScript for speed
```

Tests:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://localhost/swarline_test .venv/bin/python -m pytest
```

Use an empty database for this, because its contents are deleted. Without `TEST_DATABASE_URL`, the account and payment tests are skipped.

`app/subtitles/layout.py` and `frontend/src/studio/layout.js` do the same calculation for the export and the preview. Change both together. A test compares them.

### How it is kept safe

- Keys stay on the server. The browser only ever receives Razorpay's public key ID.
- Logins use a random key in a cookie that scripts can't read. The database only stores a hash of it.
- A plan starts only after the server has checked Razorpay's signature and Razorpay has confirmed a paid period.
- Allowances are checked and reserved in one database step, so several requests at once can't use more than allowed.
- Every recording and project is checked against its owner. For everyone else it doesn't exist.

## License

Copyright (c) 2026 yellamsettysushanth. Released under the [MIT license](LICENSE).

The included fonts, the sample speech and other software have their own licenses, listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
