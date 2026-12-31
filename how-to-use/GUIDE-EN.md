# How to use Jarvis, from zero

Jarvis is an AI assistant that runs on your own Windows laptop. It answers questions, fixes errors, reads
your files and screenshots, runs commands after you approve them, and helps you study. Most of it works
with no internet, and nothing you type is sent anywhere unless you turn on an online feature yourself.

This guide starts from a laptop that has nothing installed. Every picture in it is a real screenshot of
Jarvis, taken on 29 December 2026. Folder paths in the pictures are blurred because they are personal.

## 1. What you need

| Thing | Why | Size to download |
|---|---|---|
| Windows 11 laptop | Jarvis is built and tested on Windows 11 | — |
| 16 GB of memory (RAM) | the AI model and Windows share it | — |
| An NVIDIA graphics card with 8 GB (recommended) | answers come 5 to 10 times faster | — |
| Ollama | the program that runs the AI model on your laptop | about 1 GB |
| An AI model, for example `qwen3.5:9b` | the "brain" that writes the answers | about 6.6 GB |
| Jarvis itself (this folder) | the window, the tools and the safety checks | small; setup downloads about 90 MB of Python parts |

Without a graphics card Jarvis still works, only slower. With 8 GB of memory, use the smaller model
`qwen3.5:4b` (about 3.3 GB).

## 2. Install, step by step

1. Install **Ollama** from <https://ollama.com>. Open it once so it starts in the background.
2. Open **PowerShell** and download a model. This is the big download, so use Wi-Fi:

   ```powershell
   ollama pull qwen3.5:9b
   ```

3. Put the Jarvis folder somewhere simple, for example `C:\AI\jarvis`.
4. If your model is not called `shosho`, open `jarvis.py` in Notepad and change the line
   `MODEL = "shosho"` to your model's name, for example `MODEL = "qwen3.5:9b"`.
   You can see your model names with:

   ```powershell
   ollama list
   ```

5. Double-click **setup.bat**. It installs Python if it is missing, makes a private Python folder
   (`venv`), checks Ollama and your model, and writes what it did to `setup-log.txt`.
6. Double-click **make-shortcut.bat** once if you want a Jarvis icon on the desktop.
7. Double-click **run.bat** (or the desktop icon). A black window opens and then the Jarvis window.
   Leave the black window open: closing it closes Jarvis.

The first answer after starting takes a few seconds while the model loads into the graphics card.

## 3. The main window

![The Jarvis window when you start a new chat](images/01-welcome.jpg)

- **Left side (the sidebar):** status lights, your chats, and tools. Press any **?** to see what an item
  does, with an example.
- **The lights:** green means ready, yellow means "working on it" or "not installed yet", grey means off.
- **Middle:** your conversation. The buttons under "What do you need?" are ready examples: click one and it
  fills the message box for you.
- **Bottom:** the message box. Press **Enter** to send, **Shift+Enter** for a new line.

## 4. Ask anything

Type a question and press Enter. Jarvis answers in the language you used: Arabic, English or a mix.

![Real answers, in English and Arabic](images/02-answers.jpg)

What you can see in this picture:

- The weekday question ("If today is Monday, what day is it in 2 days and then 3 more days?") is worked out
  exactly by Jarvis's own calculator, so the answer is instant and always right: **Saturday**.
- The Arabic question gets an Arabic answer, written right to left.
- When Jarvis does not know something, it says so instead of guessing. Here it was asked for the exact
  population of Alexandria on one day in 1871, and it said it has no such record.

## 5. Check your laptop

Type `/sysinfo` and press Enter (or click **Check my laptop**). Jarvis reads the real numbers from
Windows: memory, drives, battery, graphics card and the programs using the most memory. It then says
"Everything looks fine" or lists what needs attention, using fixed rules, so the numbers are never
changed or guessed.

![The laptop check with real readings](images/03-laptop-check.jpg)

It is normal for the graphics card memory to be almost full while Jarvis's model is loaded.

Type `/ports` to see which programs are listening on network ports and which of them other devices can
reach.

## 6. Commands need your approval

When an answer needs a command, Jarvis shows you the command first. Nothing runs until you press **Run**.

![Jarvis asks before running a command](images/04-approve-command.jpg)

- **Cancel** stops it. Nothing happens to your laptop.
- Commands that delete or change important things (Windows, programs, the AI model, Jarvis itself) need
  you to type **yes**, and the reason is shown.
- Scanning addresses outside your own lab needs you to type **authorized**.

## 7. Everyday things you can do

| You want to | Do this |
|---|---|
| Fix an error | Paste the error into the message box, or type `/fix` |
| Ask about a screenshot | Press Win+Shift+S, select the area, then Ctrl+V in Jarvis |
| Read a file | Drag the file onto the window |
| Change a code file | `/edit scan.py add a --verbose option`, check the changes, then press Apply |
| Search the web | `/search your question` (needs internet) |
| Ask about your course files | Sidebar → Knowledge → Add folder, then ask about them |
| Make Jarvis remember something | `/remember I use Kali in VirtualBox` |
| Study with lessons and quizzes | Sidebar → Teacher Mode |
| See every command | Type `/` or `/help` |
| Talk instead of typing | Run `setup-voice.bat` once (about 630 MB), then press the microphone or Ctrl+Space |

## 8. Using Jarvis from your phone (optional)

Jarvis can be reached from your phone only through **Tailscale**, a free private network between your
own devices. It is off by default.

1. Install Tailscale on the laptop and the phone and sign in on both with the same account.
2. In the Jarvis sidebar, press **Phone / remote access**, turn it on and set a passphrase (at least 6
   characters).
3. Right-click **allow-phone.bat** and choose **Run as administrator**. It opens port 8780 for Tailscale
   addresses only.
4. On the phone, open `http://<the laptop's Tailscale name>:8780` and type the passphrase.

## 9. When something goes wrong

| What you see | What to do |
|---|---|
| "Warming up shosho in the GPU..." for a long time | Wait one minute. If it stays, check Ollama is running (its icon is near the clock) |
| A yellow banner says the graphics card has no room | Close big programs (games, video editors), then press **Retry**. **Load anyway** loads it more slowly using normal memory |
| "The saved port was busy" | Another program uses port 8780. Jarvis picked the next free one and shows it |
| The window says it can't reach the server | The black window was closed. Start **run.bat** again |
| Anything else | Look in `jarvis-log.txt` (crashes and errors) or `setup-log.txt` (setup) |

## 10. What Jarvis cannot do

- It is a 9-billion-parameter model on a laptop, not a large online AI. It is good at everyday fixes,
  explanations, single files and summaries, and weaker at long multi-step plans and big projects.
- It knows recent news only through web search.
- The overnight "build a whole project while I sleep" mode is experimental: on 30 Dec it finished two small
  test projects end to end, after a failed first run on each. Bigger projects are untested.
- OneNote: type `/onenote` to list, find, read or save your notebooks (read only). The OneNote desktop app
  must be installed and your notebooks open in it.
- PDF, Word and PowerPoint files don't need OneNote or Adobe: add their folder under Knowledge and Jarvis
  reads them directly.
- To train the model itself, see `how-we-make/TRAINING-AR.md` (Arabic).
- "Check my laptop with Rya" needs Rya's dashboard to answer. When it does not, Jarvis tells you so.
- Talking needs the extra voice download; speaking speed depends on your laptop.

## 11. Keeping your data private

- Jarvis listens only on your own laptop (`127.0.0.1`), with a new secret key every time it starts.
- Your chats, memory and files stay in the Jarvis folder (`data` and `workspace`).
- Online models are off unless you add a key in `cloud.json` and turn them on. Never send passwords,
  exam answers or work data to a free online model.
