JARVIS PLUGINS
==============
Each file in this folder adds one command to Jarvis Studio.

  sysinfo.py   /sysinfo   checks memory, disk, battery, GPU, top programs
  ports.py     /ports     lists programs listening on network ports, flags risky ones
  notes.py     /note      a quick notebook: /note text, /note, /note find word
  lab.py       /lab       lab/CTF notebook: scope guard, nmap import, findings, report
  github.py    /github    your repos, PRs, issues and local work not on GitHub (read-only)
  linkedin.py  /linkedin  Add to profile links for your certificates
  voice.py     /voice     choose the reading-aloud voice (natural British male: /voice george)
  onenote.py   /onenote   read your OneNote notebooks (list, find, read, save a section; read-only)

Jarvis can also use every plugin as a tool by itself (run_plugin), so plugins
that measure things make it more reliable than commands the model writes.
  _template.py            the starting point for a new plugin (never loads)


ADDING A NEW FEATURE
--------------------
1. Ask Claude: "Write me a Jarvis Studio plugin that does X."
   Paste _template.py into the chat so it uses the right format.
2. Save the file it gives you into this folder, for example  wifi.py
3. In Jarvis, press "Reload plugins" in the sidebar. No restart needed.
4. Type /  and your new command is in the list.

If a plugin has a mistake, Jarvis keeps working and shows the error under
"Plugins" in the sidebar. Fix the file and press Reload again.


PLUGIN, SKILL OR MCP SERVER?
---------------------------
  Plugin      a /command you type, written in Python (this folder)
  Skill       instructions Jarvis reads when a task needs them (skills folder,
              SKILL.md files; Jarvis writes new ones itself as it learns)
  MCP server  a ready-made tool server from the MCP ecosystem (mcp.json)

Memory, web search, searching your files and past chats are built in now.

MORE PLUGIN IDEAS
-----------------
  /redact     hide passwords, keys and IPs in text before sending it online
  /timer      reminders that pop up and speak
              (Leon skills)
  /wifi       saved Wi-Fi networks and signal problems
  /hash       hash a file and explain what the hash is for
  /yara       run YARA rules over a folder for your blue-team track
  /pcap       summarise a capture file with tshark


SAFETY
------
Plugins are real Python code with full access to your laptop. ctx.run()
runs commands WITHOUT asking you, unlike commands in the chat.
Only add plugins you got from Claude or wrote yourself, and read them first.
Plugins can use ctx.lab, ctx.memory and ctx.knowledge as well.
Never add a plugin file someone sent you without knowing what it does.
