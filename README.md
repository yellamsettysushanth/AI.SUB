# Subtitle Tool

Turns English videos into MP4 videos with editable subtitles that are part of the picture.

You upload a video, Faster-Whisper writes down what is said, you check and style the subtitles, and FFmpeg draws them into a new MP4. Everything runs on your own computer. The internet is only needed for the installation and to download a speech model once.

Whisper is very good, but no speech model is perfect. Lines it was unsure about are marked, so you know what to check.

![The editor, with the video, the subtitle styles and the timeline](docs/editor.png)

## Install on Windows

You need Windows 10 or 11 (64-bit), about 5 GB of free disk space and Python 3.11 to 3.14.

1. **Download** the project: on GitHub, click **Code**, then **Download ZIP**. Unzip it, for example to `C:\Projects\subtitle-tool`. Avoid OneDrive folders, because syncing slows the app down.
2. **Install Python** if you don't have it. Open PowerShell and run:
   ```powershell
   winget install -e --id Python.Python.3.13
   ```
   Then close PowerShell and open it again.
3. **Run the setup.** Double-click `setup.bat`, or in PowerShell:
   ```powershell
   cd C:\Projects\subtitle-tool
   .\setup.bat
   ```
   It creates a private Python environment, installs the packages, installs FFmpeg if it's missing, and checks everything. If you have an NVIDIA graphics card, it asks whether to add GPU support.
4. **Start the app.** Double-click `run.bat`, or run `.\run.bat`. Your browser opens http://127.0.0.1:5000. Keep the black window open while you work, and press Ctrl+C in it to stop.

The first video takes longer, because the speech model is downloaded then. To do that beforehand:

```powershell
.venv\Scripts\python scripts\download_model.py balanced
```

### In VS Code

Open the project folder, then open a terminal with Ctrl+` and run `.\setup.bat` once and `.\run.bat` to start. If VS Code asks for a Python interpreter, choose the one in `.venv`.

### Every step by hand

```powershell
cd C:\Projects\subtitle-tool
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
winget install -e --id Gyan.FFmpeg
copy .env.example .env
.venv\Scripts\python scripts\check_setup.py
.venv\Scripts\python run.py
```

### Install FFmpeg by hand

Use this when `winget` isn't available.

1. Open https://www.gyan.dev/ffmpeg/builds/ and download `ffmpeg-release-essentials.zip`.
2. Unzip it. Rename the folder inside to `ffmpeg` and move it into the project folder, so that `subtitle-tool\ffmpeg\bin\ffmpeg.exe` exists.
3. Start the app again. It looks there by itself, so you don't have to change PATH.

To use an FFmpeg from another place, set `FFMPEG_PATH=C:\path\to\ffmpeg\bin` in `.env`.

### macOS and Linux

Install FFmpeg (`brew install ffmpeg` or `sudo apt install ffmpeg`), then run `./setup.sh` and `.venv/bin/python run.py`.

## Use your NVIDIA graphics card

A graphics card makes transcription many times faster and lets the app use the larger, more accurate models.

1. Install the newest driver from https://www.nvidia.com/drivers. You don't need the CUDA Toolkit.
2. Add the CUDA files to the project (about 1.3 GB):
   ```powershell
   .venv\Scripts\python -m pip install -r requirements-gpu.txt
   ```
3. Check it:
   ```powershell
   .venv\Scripts\python scripts\check_setup.py
   ```
   You should see your card, `CUDA files: found`, and `on cuda` behind the models.

If the card can't be used for any reason, the app switches to the processor by itself.

### Which model is used

| Setting | NVIDIA card, 5 GB or more | NVIDIA card, 3.5 to 5 GB | Smaller card | Processor |
|---|---|---|---|---|
| Fast | distil-large-v3 | distil-large-v3 | base.en | base.en |
| Balanced | large-v3-turbo | large-v3-turbo | small.en | small.en |
| Best | large-v3 | large-v3-turbo | small.en | large-v3-turbo |

With less than 6 GB of memory and no card, Balanced uses base.en and Best uses small.en. To always use one model, set `WHISPER_MODEL` in `.env`.

## Test it with the sample video

`samples/sample-speech.mp4` is 11 seconds of a famous public speech by John F. Kennedy.

1. Start the app, drop the sample on the page, and click **Generate subtitles**.
2. The subtitles should say: *And so my fellow Americans, ask not what your country can do for you, ask what you can do for your country.* Punctuation can differ between models.
3. Click a subtitle. The video jumps there.
4. Change a word. It changes on the video while you type. Try undo and redo.
5. Drag the edge of a block in the timeline, or type a new time.
6. Open **Style**, pick a preset and change the color.
7. Click **Export**, then **Export MP4**. When it's ready, click **Download MP4**.
8. Play the file in another program. Your changed words and style should be in the picture, and the sound should be there.

### Automated tests

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

These run real uploads, real speech recognition and real exports, and check the pixels of the exported video. The base.en model (about 150 MB) is downloaded the first time. The test that compares the browser's layout with the export needs Node.js and is skipped without it.

## Tips for the best accuracy

- Type names and unusual words before you click **Generate subtitles**.
- Use **Best** for strong accents, several speakers or music.
- Turn on **Reduce background noise** only when the noise is clearly audible. On clean recordings it can make results worse.
- Click **to check** above the list to go through the uncertain lines.

Keyboard: Space plays and pauses, the arrow keys jump 2 seconds, Ctrl+Z undoes and Ctrl+Y redoes. In a time field, the up and down arrows move the time by 0.1 seconds.

## If something doesn't work

First run `.venv\Scripts\python scripts\check_setup.py`. It names the problem in most cases.

| Problem | Solution |
|---|---|
| `py` or `python` is not recognized | Install Python (step 2), then open a new window. |
| FFmpeg is missing, although you installed it | Close all windows and start again. If that doesn't help, follow "Install FFmpeg by hand". |
| "This FFmpeg build can't draw subtitles" | Your FFmpeg was built without libass. Install `Gyan.FFmpeg`. |
| Port 5000 is already in use | Set `PORT=5001` in `.env` and start again. |
| The speech model could not be downloaded | Check the internet connection. Company networks and VPNs often block huggingface.co. |
| The GPU isn't used, or `cublas64_12.dll` or `cudnn64_9.dll` is missing | Update the driver and install `requirements-gpu.txt` again. |
| Not enough memory | Choose **Fast**, or set `WHISPER_MODEL=base.en`. |
| Transcription is slow | Without an NVIDIA card, use **Fast** or **Balanced**. |
| A DLL load error when starting | Install the Microsoft Visual C++ runtime: `winget install -e --id Microsoft.VCRedist.2015+.x64` |
| No subtitles were found | Check that the video has clear English speech. You can add subtitles by hand. |
| A project disappeared | Projects are deleted after 24 hours without changes. Change `JOB_RETENTION_HOURS` in `.env`. Projects also belong to one browser, so a private window starts empty. |

Details of every error are in the black window.

## Settings

All settings are in `.env`, with an explanation in `.env.example`. To show another name in the app, change `BRAND_NAME`.

## How it is built

```
run.py                    starts the app
app/
  config.py               settings from .env
  pipeline.py             the workflow from upload to export
  errors.py, security.py  error messages, project ownership, security headers
  routes/                 the REST API
  jobs/                   background jobs, cancelling, saved state, cleanup
  media/                  FFmpeg, file checks, audio, preview video
  transcription/          hardware and model choice, speech detection, Faster-Whisper
  subtitles/              line building, checks, styles, layout, ASS file
  rendering/              the final MP4
  templates/, static/     the web page
scripts/                  setup check, model download
tests/                    automated tests
samples/                  sample video
storage/, models/         temporary projects and downloaded models
```

| Method | Address | What it does |
|---|---|---|
| POST | `/api/upload` | Announce a file. Returns the project and the position to continue from |
| PUT | `/api/upload/<job_id>` | Send one piece of the file |
| POST | `/api/transcribe` | Start generating subtitles |
| GET | `/api/jobs` | Your projects |
| GET, DELETE | `/api/jobs/<job_id>` | Status of a project, or delete it |
| GET | `/api/jobs/<job_id>/events` | Live progress (Server-Sent Events) |
| POST | `/api/jobs/<job_id>/cancel` | Stop what is running |
| GET, PUT | `/api/subtitles/<job_id>` | Read or save subtitles and style |
| POST | `/api/export` | Make the final MP4 |
| GET | `/api/download/<job_id>` | Download it |
| GET | `/api/media/<job_id>/<preview, thumb or result>` | Media for the player |

**Why PyTorch, Pydub and OpenCV are not installed.** Faster-Whisper runs on CTranslate2 and doesn't use PyTorch, which would add a download of up to several gigabytes without making anything faster. FFmpeg already does what Pydub and OpenCV would do here.

**Changing the layout.** `app/subtitles/layout.py` and `app/static/js/layout.js` do the same calculation for the export and the preview. Change both together. A test compares them.

## Before you put it on the internet

The app is made for one computer. It keeps visitors' projects apart, but has no accounts and no usage limits. For a public website, put it behind a web server with HTTPS, set `COOKIE_SECURE=true`, and add a login and limits first. Run only one copy of the app, because jobs are kept in its memory.

## License

Copyright (c) 2026 yellamsettysushanth. Released under the [MIT license](LICENSE).

The included fonts, the sample speech and the installed packages have their own licenses, listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Arial isn't included: Windows and macOS have it, and other systems use a font with the same widths.
