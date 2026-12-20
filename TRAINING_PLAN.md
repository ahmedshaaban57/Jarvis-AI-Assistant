# Phase 33: training shosho on everything Ahmed works on (plan for Ahmed's OK)

Nothing here runs until Ahmed says yes to this plan. Facts were checked on 18 Dec 2026; the sources are at the end.

## The goal

Train shosho (Qwen3.5 9B) to work offline across all of Ahmed's subjects and daily jobs, and to beat qwen3.5:4b at
coding, security, PowerShell and Teacher Mode. It must not get worse at what it already wins (Arabic, Office, Rya,
files, study, LinkedIn, memory). Once it wins in two benchmark runs, qwen3.5:4b can go, with Ahmed's yes. Image
questions need another model first.

## What training can and can't do

| Training (LoRA) is good at | Training is weak at | So for those we use |
|---|---|---|
| How to behave: teach step by step, quiz, correct mistakes kindly, ask the placement question | Adding lots of new facts reliably (it can mix them up) | Jarvis's Knowledge and Lectures folders, which quote the real file and page |
| Using Jarvis's tools correctly (read the file, run the right command, say "unknown") | Facts that change (versions, prices, news) | Web search, off by default |
| Skills: PowerShell 5.1, Linux and WSL commands, bug fixing, reading logs | Pronunciation: Jarvis hears your words through Whisper as text, so it can't really judge your accent | Word-level feedback, minimal pairs, read-aloud practice with the British voice |
| Style: British English, short and direct, tables, English replies to Arabic questions | General knowledge it already has (capitals, currencies, history) | The base model already knows these. Training only checks it answers them plainly and says when it isn't sure |

## What it learns from (two rounds of about 6,000 examples each)

Approved by Ahmed (18 Dec 11:49 UTC), with two rounds. **Round 1** covers about 6,000 examples in one Kaggle session. **Round 2** covers about 6,000 new ones in a second session and continues from round 1's result. Round 2 also repeats about 10% of round 1, so the first round isn't forgotten. Two 12-hour sessions stay under the weekly quota of about 30 hours. An example only goes in if it passes a quality check: correct, useful, in the right style and not a near-duplicate. If a round has fewer good examples than planned, it runs with fewer, not with filler.

| Area | Share | Examples of what it practises |
|---|---|---|
| Jarvis tools and honesty | 15% | Read the named file first, PowerShell 5.1 commands, "command only", say "unknown", no invented output |
| Coding and bug fixing | 12% | Python and PowerShell bugs, reading tracebacks, ready-to-run whole files (you don't write code) |
| Linux, WSL and the kernel | 10% | Kali and WSL commands, permissions, services, kernel messages (dmesg), building and debugging modules |
| Networking | 8% | TCP/IP, DNS, subnetting, Wireshark captures, nmap reports (lab only) |
| Red team (lab only) | 8% | Pen-test method, reporting, CTF write-ups, staying inside the lab scope rule |
| Blue team, forensics, malware analysis | 12% | Sleuth Kit, timelines, event logs, triage, static analysis, YARA, Rya reports, ATT&CK, threat intel |
| Your courses | 8% | Ethical hacking, cyber threat intelligence, blockchain, cyber-physical systems security, ISC2 courses |
| Teacher Mode: German | 8% | A1 to B1 lessons, grammar drills, vocabulary, speaking practice, aimed at a Master's in Germany |
| Teacher Mode: English | 6% | British English level-up, conversation practice, correcting mistakes, pronunciation tips as text |
| Business and general knowledge | 5% | Clear short answers (capitals, currencies, history, business basics), saying when unsure |
| Replay of what shosho already does well | 8% | Arabic questions, Office files, LinkedIn, memory, study cards, so nothing is forgotten |

Where the examples come from:
- **Your own material on this laptop:** lecture files, Jarvis's saved corrections and lessons. They're used only
  inside the training kit and never published.
- **Examples I write and check by hand,** in your style.
- **Open datasets with licences that allow it.** I check each licence first and list it in CREDITS.md.

**Never used for training:** the 71 benchmark questions. A separate set of 200 new test questions, covering every
area in the table, checks progress after training.

## Settings (quality first)

- 16-bit LoRA (not the 4-bit shortcut), rank 64, alpha 64, all attention and MLP layers. The higher rank is because
  there are many more subjects now.
- Context of 4,096 tokens (Jarvis's tool prompts are long).
- 2 epochs, stopping early if the held-out score stops rising.
- **One run with the full mix, not several separate models.** Ollama runs one model at a time, so separate models
  would need switching all the time. To keep quality, the kit starts with a pilot of about 500 examples. We check it
  before the full run.

## Where to train: Kaggle, "GPU T4 x2" (free)

| Option | GPU memory | Fits 16-bit training of shosho (about 22 GB)? |
|---|---|---|
| This laptop | 8 GB | No |
| **Kaggle T4 x2** | 2 x 16 GB in one notebook | **Yes**: Unsloth splits the model's layers over both cards |
| Colab free | 1 x 16 GB | No (only the 4-bit shortcut, which Unsloth advises against for Qwen3.5) |
| Two separate PCs or services | 16 GB each | No: the cards must be in the same machine to share memory |

- Kaggle gives about 30 free GPU hours a week, with up to 12 hours per session. Your Kaggle page shows the exact
  number.
- T4 cards train in float16, which can sometimes break a run (the "NaN" loss). If that happens, the kit stops and
  reports it.
- The first run compiles slowly.
- **Time:** not measured yet. The pilot prints the real time per step. With about 5,000 examples, the full run may
  need more than one 12-hour session. If so, the kit saves checkpoints and the next session continues from the
  last one.

## Bringing it home

The notebook saves one merged GGUF file (Q4_K_M, about 6-7 GB, the same size as shosho today). You download it,
and one command adds it to Ollama as `shosho-v2`, while shosho stays as it is. The benchmark then runs twice, along
with the 200 new test questions. shosho-v2 replaces shosho only if it wins.

## Order of work

1. You OK this plan (done, 18 Dec), including two rounds.
2. I build the dataset and the Kaggle notebook. This is the longest step. I'll send you samples from each area to
   check first.
3. You make a free Kaggle account, verify your phone number, open the notebook, choose "GPU T4 x2" and press
   **Run all** for the pilot.
4. We check the pilot together, then run the full training.
5. You download the file; I install it as shosho-v2 and test it.

## Sources

- Unsloth, Qwen3.5 fine-tune guide. VRAM in 16-bit LoRA: 4B 10 GB, 9B 22 GB. QLoRA not recommended. Has a multi-GPU
  note: https://unsloth.ai/docs/de/modelle/qwen3.5/fine-tune
- Unsloth 2x T4 walkthrough (layers split over both cards, float16 on T4):
  https://unsloth.ai/docs/models/inkling-2-mini/fine-tuning.md
- Unsloth notebooks list: https://unsloth.ai/docs/get-started/unsloth-notebooks
- Kaggle quota (about 30 GPU hours a week, 12-hour sessions):
  https://aiagentskit.com/blog/google-colab-vs-kaggle-notebooks-free-gpu/

## Other Kaggle quotas (checked 18 Dec; numbers are from Ahmed's Kaggle page)

- **TPU (20 hours a week):** TPUs need different software. Unsloth trains on NVIDIA GPUs, so the TPU isn't used
  for training here.
- **Private datasets and models (about 215 GB each):** this is where the training data, round 1's checkpoints and
  each finished model version are stored. Round 2 starts from the stored round 1 result.
- **"AI Models" credits ($10 a day / $100 a month):** I couldn't find Kaggle's own page explaining what they cover
  or which models they reach. If Ahmed's Kaggle page shows they're for hosted models in Kaggle notebooks, they
  could do a second check on the examples (correctness and duplicates). That would be an online AI helping to
  build the data, never a part of Jarvis itself, so it needs Ahmed's yes before use.
