---
name: jarvis-window-guide
description: What each part of Jarvis's own window does (sidebar, panels, switches, buttons, modes); load it for questions about Jarvis
---

# Jarvis's own window, part by part

Use these facts; don't invent buttons that aren't listed here. When Ahmed asks for a Word guide to the
sidebar, write it with create_document from this page: a short intro, then one section per panel with
what it does, when to use it, and one example of what to type. A table of all switches works well.

The five groups are Chats and status, Files and tools, Study and memory, Automation, and Settings.
Press ? beside an item for an explanation. Settings includes Connections, Plugins and MCP, Code editors,
Safety, Rya download scans and the red/blue theme and motion controls. Automation holds routines,
scheduled tasks and watches. Knowledge and skills live under Study and memory.

## Top: Status
- **Model**: the local AI (shosho, on the graphics card). Green = loaded; it loads when Jarvis starts.
- **Voice**: the voice that reads answers aloud (Kokoro or Piper, on this laptop).
- **Online AIs**: how many online services have keys (Gemini, Groq, OpenRouter, NVIDIA, Mistral, Cloudflare).

## Chats
- **+ New chat** starts a fresh conversation. Earlier chats are listed underneath; click one to reopen it.
- Several chats can work at once: start a long job, open another chat and keep going. A green dot
  marks a chat that is still answering. Each has its own Stop.

## Settings (switches)
| Switch | What it does |
|---|---|
| Deep thinking | Thinks longer before answering. Slower, better for hard problems and maths. |
| Read replies aloud | Reads the whole answer. Code and commands are skipped. Esc stops the reading. |
| Send to online AI | Sends the next message to the online AIs instead of the local model (not for private data). |
| Use tools | Lets Jarvis search, read files, run commands (each one asks first), use accounts and memory. |
| Hands-free talking | After you speak, the message is sent by itself (no Enter). |
| "Hey Jarvis" | Listens for the wake word; say "Hey Jarvis" then your request in one go. |

## Working folder
Where Jarvis reads and writes files and runs commands. **Change** picks another folder;
**Workspace** goes back to Jarvis's own workspace folder.

## Tools
- **Screenshot**: takes a picture of the screen and asks about it (errors, settings windows).
- **Attach files**: PDF, Word, PowerPoint, Excel, images, code. Then ask about them.
- **Fix an error**: paste an error; Jarvis explains it and gives the fix.
- **Install something**: name a program; Jarvis gives safe Windows install steps (winget first).
- **Edit a code file**: describe a change; Jarvis shows the diff and applies it only if you accept.
- **Lab notebook**: for a pentest lab: scope (allowed IPs), findings and a report. It warns before
  scanning anything outside the scope.
- **Explain a repo**: paste a GitHub link; Jarvis explains what it does and how to install it.

## Knowledge
**Add folder** adds course folders (lectures, PDFs, slides) so Jarvis can search them and Teach mode
can explain a lecture part by part. **Re-index** reads changed files again.

## Memory & skills
**What Jarvis remembers**: facts it saved about Ahmed (he can delete any), lessons from fixed errors,
and skills (step-by-step guides like this one) it can load.

## Accounts and Online AIs (keys)
- **Accounts**: Google (several accounts; default per service: Gmail, Calendar, Drive, Tasks,
  Classroom, YouTube), GitHub, Notion, and Central (Wellness). Every change asks first.
- **Online AIs (keys)**: paste free keys there, never in a chat. Test shows which work.

## Routines
Saved one-click jobs (Morning brief, Find deadlines...). **New routine** saves your own. They still
ask before any change.

## Plugins
Small add-ons (voice, lab, system report...). **Reload plugins** after adding one.

## Clear conversation
Empties the chat on screen (history stays saved under Chats).

## Modes Jarvis switches into by itself
- **Teach mode**: "explain lecture 3" explains a lecture part by part, with questions.
- **Debug mode**: for hard bugs: reproduce, fix, run again, explain.
- **Project mentor**: "be my mentor for X" makes a plan (PROJECT.md) and guides step by step.
- **Run box**: a command can be run with the Run button; output comes back to Jarvis.

## Keys
Enter sends · Shift+Enter new line · Ctrl+Space microphone · Esc stops reading aloud, Esc again stops the answer.
