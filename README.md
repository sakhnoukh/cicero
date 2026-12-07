# Cicero

A local-first Socratic voice coach. Audio is sent to Deepgram for transcription,
and transcripts are sent to Anthropic for coaching and the post-session audit.
Session transcripts and idea logs remain on your computer; raw audio is not
saved unless `SAVE_DEBUG_AUDIO=true`.

## Start

Requires Python 3.11 or later, [uv](https://docs.astral.sh/uv/getting-started/installation/),
and API keys for Deepgram and Anthropic.

```sh
cp .env.example .env
# Set DEEPGRAM_API_KEY and ANTHROPIC_API_KEY in .env.
uv sync
uv run uvicorn cicero.main:app
```

Open <http://127.0.0.1:8000> and allow microphone access. Hold the spacebar or
the on-screen button while speaking; release to send. Sessions can be restored
after a refresh in the same browser tab. Coach audio is only kept in memory, so
replay is unavailable after a refresh.

Session JSON is saved under `data/sessions/`, and topic Markdown logs under
`idea_logs/`. Both locations can be changed in `.env`.

Run tests with `uv run pytest`. Tests use fake providers and need no API keys.
For a real voice session, configure valid keys and check microphone access,
playback, recording timers, and the resulting Markdown in your browser.

If `uv` is installed inside the project virtual environment rather than on
`PATH`, use `.venv/bin/uv` in place of `uv` in the commands above.
