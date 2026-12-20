"""
TEMPLATE FOR A NEW JARVIS PLUGIN
================================
Files that start with an underscore are ignored, so this one never loads.

To make a plugin: copy this file, give the copy a normal name (for example
weather.py), change the three lines below and the run() function, then press
"Reload plugins" in the Jarvis sidebar. It appears as /weather.

You don't have to write these yourself: ask Claude (or Jarvis) for
"a Jarvis Studio plugin that does X" and paste this file into the chat
so it knows the format.
"""

COMMAND = "example"                       # what you type: /example
DESCRIPTION = "One line about what it does"
USAGE = "/example something"              # shown in the / menu and in /help


def run(arg, ctx):
    """
    arg  - the text typed after the command ("something" in "/example something")
    ctx  - helpers from Jarvis:
             ctx.run(command, timeout=120)  runs a PowerShell command, returns (exit_code, output)
             ctx.ask_model(prompt)          asks the local model one question, returns its answer
             ctx.read_document(path)        returns the text of a .txt .pdf .docx .md ... file
             ctx.workspace                  the workspace folder path
             ctx.cwd                        the current working folder
             ctx.here                       the Jarvis folder

    Return ONE of these:
      {"show": "text"}   show this to Ahmed as is (Markdown works). Instant, no model.
      {"ask":  "text"}   send this to the model as a question; its answer is shown and spoken.
      "text"             the same as {"show": "text"}
    """
    code, out = ctx.run("Get-Date")
    return {"show": f"You typed: {arg or '(nothing)'}\n\nThe time on this laptop is {out.strip()}."}
