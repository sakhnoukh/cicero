# Product requirements document: Cicero Socratic voice coach

## Product overview

**Problem.** Speakers often lose clarity mid-sentence because their ideas are still half-formed when they start talking. Existing speaking apps count filler words and track vocal pace, while default AI voice assistants agree too fast and finish arguments for the user. Neither builds command over an idea under live questioning.

**Objective.** Build a local-first, voice-driven Socratic coach inspired by classical rhetoric. The tool helps a speaker clarify personal arguments and technical concepts through short, targeted spoken probes, then records measurable improvements between an opening take and a closing take.

**Target user.** Version 1 targets a single user practicing solo in English. Version 2 may expand to technical professionals, founders, students, and debate practitioners if personal use validates the workflow.

## Differentiating factors

This product separates itself from existing speech apps and default voice assistants across four dimensions:

| Dimension | Delivery apps like Orai and Speeko | Default AI voice assistants | Cicero Socratic voice coach |
| --- | --- | --- | --- |
| Primary skill trained | Vocal pace, filler words, and energy | Open conversation and Q and A | Idea clarity, logic, and spoken structure |
| Coach behavior | Post-talk scorecards | Agrees quickly, talks long, and supplies answers | Strict 25-word cap, single question, zero praise |
| Audio interaction | One-way recording | Full-duplex voice that cuts in during pauses | Push-to-talk that preserves thinking pauses |
| Progress tracking | Session averages for speech metrics | Disconnected chat history | Persistent Markdown idea log with before and after comparisons |

## Core user workflow

Every session follows a fixed five-stage loop lasting 10 to 12 minutes:

1. **Select mode and topic.** The user picks either `argument` or `technical` mode and enters a short topic title.
2. **Deliver opening take.** The user holds the push-to-talk key and speaks for roughly 60 seconds with no notes. The app saves this transcript as the baseline.
3. **Run Socratic questioning.** The coach asks one short question per turn across 6 to 8 exchanges. The app rotates probe types automatically so the coach does not repeat generic prompts.
4. **Deliver closing synthesis.** After the final probe, the coach asks the user to restate the entire position or technical concept in 90 seconds from scratch.
5. **Generate idea log.** A post-session pass compares the opening and closing transcripts, extracts the strongest lines and hesitation points, and writes a Markdown file to a local folder.

## Functional requirements

### Mode one: personal arguments

The coach acts as a calm, skeptical peer testing whether a position holds together. The probe deck contains five moves:

* **Hidden premise check.** Ask what unstated assumption must be true for the claim to hold.
* **Definition check.** Pick one loaded or vague term the user spoke and ask for a plain-language definition.
* **Edge-case stress test.** Present one concrete scenario where the user's rule breaks down and ask whether the user still defends it.
* **Steelman check.** Ask the user to state the strongest argument against their own position in two sentences.
* **Compression check.** After a rambling answer, ask the user to state the core point in one sentence.

### Mode two: technical concepts

The coach acts as a senior engineer testing whether the user understands the underlying mechanism rather than repeating terminology. The probe deck contains five moves:

* **Jargon ban.** Flag an abstract technical term the user spoke and ask them to explain the mechanism one layer down without using that word.
* **Concrete trace.** Ask the user to walk one specific input through the system from start to finish.
* **Failure mode check.** Ask what breaks first under high load, malformed input, or network failure.
* **Tradeoff check.** Ask what the user gives up by choosing this design over a simpler alternative.
* **Audience shift.** Ask the user to explain the same concept to a non-technical stakeholder in 30 seconds.

### Coach behavioral constraints

Code and system prompts enforce five hard rules during live turns:

1. Limit every coach turn to one question.
2. Cap every coach turn at 25 words.
3. Ban praise, filler agreement, and summaries during the questioning loop.
4. Never supply a missing premise, technical step, or better phrasing for the user.
5. Trigger the closing 90-second synthesis automatically once the turn counter reaches the configured limit of 6 to 8 turns.

### Session state schema

The backend maintains a lightweight JSON state object per session so the reasoning model tracks probe coverage and hesitations without losing context:

```json
{
  "session_id": "2026-12-07-cap-theorem",
  "mode": "technical",
  "topic": "CAP theorem tradeoffs in distributed databases",
  "stage": "probing",
  "turn_count": 3,
  "max_turns": 7,
  "opening_transcript": "",
  "closing_transcript": "",
  "used_probes": ["jargon_ban", "concrete_trace", "failure_mode"],
  "available_probes": ["tradeoff_check", "audience_shift"],
  "stumble_log": [
    {
      "turn": 2,
      "issue": "circular_definition",
      "excerpt": "Partition tolerance means the system tolerates partitions."
    }
  ],
  "history": []
}

```

### Audio interaction model

Version 1 uses push-to-talk rather than full-duplex real-time audio. Holding the spacebar or a single UI button records audio. Releasing the key sends the audio clip for transcription. This removes accidental interruptions when the user pauses for three to five seconds to think through an argument.

### Persistent idea log

At the end of each session, the app writes one local Markdown file per topic, or appends a dated entry if the user revisits an existing topic. Each entry contains five sections:

* **Core thesis.** A two-sentence distilled version of the user's final position.
* **Opening versus closing delta.** Concrete differences in clarity, structure, and specificity between the 60-second baseline and the 90-second close.
* **Strongest lines.** Verbatim sentences where the user explained a point cleanly.
* **Hesitation and gap log.** Specific questions that caused pauses, circular phrasing, or contradictions.
* **Next session prompts.** Two follow-up angles to test when the user returns to the topic a week later.

## Non-functional requirements

* **Turn latency.** Target under 2.0 seconds from push-to-talk release to the start of spoken coach playback. Push-to-talk batch transcription plus a fast text model and streaming TTS makes this target achievable on standard broadband.
* **Operating cost.** Keep personal usage under $5 per month for 30 sessions of 12 minutes each, or $0 per month on the local stack.
* **Privacy.** Store all session logs and transcripts locally as plain Markdown and JSON files. Do not store raw audio recordings after transcription unless the user enables an explicit debug flag.

## Technical stack options for speech-to-text and text-to-speech

Pricing below reflects list rates as of late 2026 and may vary by plan or region.

### Speech-to-text comparison

Because push-to-talk sends complete audio clips per turn, batch transcription is cheaper and simpler than WebSocket streaming.

| Provider and model | Cost | Strengths | Tradeoffs |
| --- | --- | --- | --- |
| Deepgram Nova-3 Monolingual | $0.0043 per minute batch, $0.0077 per minute streaming | $200 free credit with no card and no expiry, high accuracy, low latency | Cloud API dependency |
| Groq `whisper-large-v3-turbo` | $0.04 per hour | Lowest cloud batch price, very fast inference on Groq hardware | Batch only, 100 MB file cap |
| OpenAI `gpt-transcribe` | $0.0045 per minute batch | Current OpenAI default replacing deprecated `whisper-1` and `gpt-4o-mini-transcribe` | No meaningful free tier; streaming costs $0.017 per minute |
| Local `faster-whisper` with `whisper-large-v3-turbo` | $0 | Zero API cost, full privacy, MIT license | Requires local CPU or GPU compute; slower on older laptops |

### Text-to-speech comparison

Coach turns average 15 to 25 words, roughly 100 to 150 characters per turn. A 7-turn session uses about 1,000 characters total.

| Provider and model | Cost | Latency and quality | Tradeoffs |
| --- | --- | --- | --- |
| Deepgram Aura-2 | $0.030 per 1,000 characters | Low latency, shares the same $200 Deepgram credit pool | Slightly less expressive than top commercial voice models |
| ElevenLabs `v4 Turbo` | $0.040 per 1,000 characters, 10,000 free credits per month | Vendor quotes ~100 ms median, measured around 131 ms over network, natural voice quality | Free tier excludes commercial use |
| Cartesia `Sonic 3.6` | $5 per month for 100,000 credits, 20,000 free credits per month | Strong voice quality, vendor quotes under 90 ms first audio | Credit-based monthly plans rather than pure pay-as-you-go; real network latency can sit higher than quoted |
| Local Kokoro | $0 | Fast local inference on CPU or GPU, Apache-2.0 license, clean conversational voices | Requires local Python setup and fewer voice options |

### Recommended stack configurations

Pair the audio layer with a two-model reasoning split. Use a fast, low-latency model for the live 25-word Socratic turns, then run a stronger reasoning model once at the end of the session to audit the transcripts and write the Markdown log.

* **Fastest cloud weekend build.** Use Deepgram Nova-3 batch for STT and Deepgram Aura-2 for TTS. One API key covers both services, and the $200 free starter credit lasts for months of personal practice. Build the client as a local Python CLI or a minimal local web app with a spacebar push-to-talk listener.
* **Lowest-cost cloud hybrid.** Use Groq `whisper-large-v3-turbo` for batch STT and local Kokoro for TTS. A full month of daily practice costs pennies in audio fees.
* **Fully local private build.** Run `faster-whisper` with `whisper-large-v3-turbo` for STT and Kokoro for TTS on your own machine, sending only text transcripts to your chosen LLM API or a local reasoning model.

## Scope boundaries and milestones

### Version 1 scope

* **In scope.** Local push-to-talk client, `argument` and `technical` modes, 5-probe rotation per mode, 25-word coach cap, 60-second opening and 90-second closing flow, and local Markdown idea logs.
* **Out of scope.** User accounts, cloud sync, billing, filler-word counters, vocal pitch scoring, full-duplex barge-in audio, mobile apps, and multi-language support.

### Validation plan

1. **Weekend build.** Ship the local prototype with push-to-talk, both probe decks, and Markdown export.
2. **Three-week personal trial.** Run at least 15 sessions across real personal arguments and technical topics you need to explain in interviews, meetings, or writing.
3. **Decision gate.** If you keep opening the tool voluntarily in week three and your closing takes show noticeably tighter structure, package a hosted web demo and test it with 10 to 15 external users from debate groups, engineering peers, or founder communities before considering a public launch.