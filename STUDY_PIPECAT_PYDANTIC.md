# Pipecat and Pydantic AI in Jarvis

These are independent prototypes for Jarvis Studio on Windows. They use synthetic data and leave the live voice loop and tool dispatcher alone. The work-copy environment has Pipecat 1.18.0 and Pydantic AI 2.82.0 from the slim distribution.

## Pipecat voice pipeline

| Stage | Jarvis today | Possible Pipecat mapping |
| --- | --- | --- |
| Capture and wake | The browser owns its push-to-talk microphone. A local sounddevice worker in `core/voice_in.py` handles wake-word detection and can capture a clip. | Put an input adapter in front of the pipeline. Keep wake-word detection as the local gate to listening and preserve microphone ownership and the current fallback. |
| End of turn and recognition | Browser energy and silence determine when to submit a clip. The server resamples its WAV and Faster-Whisper runs with Silero VAD, Arabic/English detection and Jarvis-specific hints. The optional whisper.cpp path processes a clip too. | Feed audio incrementally into a VAD-driven turn strategy and send completed segments to an STT adapter around the existing recognizer. Run its blocking work outside the audio frame loop. |
| Model and tools | `core/llm.py` streams from Ollama. The server relays text, reasoning, tool state and retractions over SSE. The agent enforces local approvals and records tool outcomes. | Adapt the existing agent text stream to LLM text frames and keep the SSE event types and approval step. Treat an interrupted generation and a launched tool as separate lifecycles. |
| Speech output | Browser `Speech` groups text into sentences. `/api/tts` returns WAV clips. Piper and Kokoro handle local voices and Arabic may use the configured Egyptian voice. | Wrap the selected backend as a TTS stage. The player still needs an explicit clear instruction for audio already queued on the client and a way to discard late audio from an old turn. |
| Interruption | Esc, the Stop control and wake-listening events can stop playback. A browser generation counter drops stale audio. Starting the mic while a chat is busy is currently blocked, and an in-flight synthesis HTTP response may still finish. | Broadcast an interruption on confirmed speech during playback, clear queued audio and cancel the applicable text and audio work. Preserve stop controls and keep approvals for pending side effects visible. |

The prototype uses the current frame processor and worker APIs. It passes synthetic audio through fake VAD, STT, LLM and TTS stages, then clears a fake speaker queue on an interruption. [Pipecat source and BSD-2-Clause license](https://github.com/pipecat-ai/pipecat) · [Frame flow and interruption behavior](https://github.com/pipecat-ai/pipecat/blob/main/AGENTS.md)

Frames would make cancellation and stale audio easier to track. Moving end-of-turn detection earlier may reduce the delay before STT starts, and pipelining text and audio could reduce the delay before first speech. Faster-Whisper still waits for a segment and Ollama still pays for a cold model load. The prototype measures neither benefit. Live playback needs tests for microphone echo, false starts during Egyptian Arabic speech, mixed Arabic/English recognition, disconnects, and late WAV responses. The same tests should verify that cancelling an answer preserves any approval or launched action that already exists.

Estimate two to four engineering days for one local transport and a Windows comparison build, then one to two weeks for both capture paths, voice routing, approvals, cancellation, and regression coverage. Compare turn-end to first text, turn-end to first audible output, and interruption to last audible output on the same device and clips. Record errors and false interruptions alongside median and p95 latency.

## Pydantic AI and Ollama tool calls

| Detail | Jarvis lecture tool today | Typed prototype |
| --- | --- | --- |
| Model-visible schema | Required course string and lecture integer, plus an optional question. Bounds are enforced later by `core/tool_rules.json`. | The generated schema also advertises the inclusive range 1–999 and the optional question's empty-string default. |
| Validation | `core/tool_args.py` validates before the tool runs and converts numeric strings such as `"6"` to integers. | A strict integer accepts JSON numbers and rejects numeric strings. The fake model attempts `0`, receives a validation retry and sends `6`. The fixture tool runs once. |
| Protocol and recovery | Jarvis uses Ollama native chat and can recover some malformed tool arguments, trim schemas, and apply its own retries. | Pydantic AI's Ollama model uses the OpenAI-compatible chat endpoint. The prototype uses a local `FunctionModel`. It measures schema and validation only. |

A typed schema gives the model more useful field constraints and supplies structured feedback when arguments fail validation. It can also increase prompt size or turn recoverable calls into retries if strict types are applied wholesale. Correct tool selection, source frames, file permissions, and the provenance of values still require Jarvis's existing checks. A move to the compatible endpoint would need to verify streamed tool fragments, reasoning settings, cancellation and traces against the installed Ollama and shosho model. Budget a day for a side-by-side read-only tool trial and several days to cover error handling and existing argument compatibility before expanding. [Pydantic AI MIT license](https://github.com/pydantic/pydantic-ai/blob/main/LICENSE) · [Ollama provider documentation](https://pydantic.dev/docs/ai/models/ollama/)

Run from the work-copy root with the optional packages already installed.

```powershell
.\venv\Scripts\python.exe -B -m prototypes.pipecat.fake_voice
.\venv\Scripts\python.exe -B -m prototypes.pydantic_ai.lecture_tool
```

## Recommendation

1. Keep the current voice loop in use.
2. Compare Pipecat interruption handling on a single Windows capture path with the same voice backends.
3. Measure first speech and cut-off latency, then check for echo and false interruptions.
4. Trial generated Pydantic schemas on one read-only tool with the installed Ollama model.
5. Keep Jarvis's permission checks and adopt the trial code only where the measured benefit justifies the change.
