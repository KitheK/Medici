# Use Medici from another AI app

Medici can offer its tools to an AI app on your computer: list, open and add roles, find and check people,
draft emails, make resumes and record opt-outs. The app starts Medici itself and talks to it directly. No port
is opened, and nobody outside your computer can reach it.

**Know this first.** The app sees what the tools return, including the names, quotes and unverified email guesses of
people Medici found. It passes that to its own AI provider. It is never given a key, or your own name, email,
phone or links. Your city stays where a posting or a quote already names it. Connect only an app you trust.

## Before you start (Windows)

1. Open Medici once, so that its database exists, and add your keys and the opt-out key under Profile, then Keys.
2. In PowerShell, go to your Medici folder and install the current version:

   ```powershell
   git pull
   python -m pip install -e .
   ```

3. Print the setup to paste. It has the full paths for your computer, and no key:

   ```powershell
   python -m medici.mcp --db data\medici.db --show-setup
   ```

   It looks like this. Use what your computer prints, not this example:

   ```json
   {
     "mcpServers": {
       "medici": {
         "type": "stdio",
         "command": "C:\\Python312\\python.exe",
         "args": ["-m", "medici.mcp", "--budget", "1.00", "--db", "C:\\medici\\data\\medici.db"]
       }
     }
   }
   ```

If the app's file already has an `mcpServers` part, add only the `"medici": { ... }` entry inside it, with a comma
after the entry before it. Keep a copy of the old file.

## Claude Desktop

1. Open Settings, then Developer, then Edit Config. The file is `%APPDATA%\Claude\claude_desktop_config.json`.
2. Paste the setup, save, quit Claude Desktop completely, and open it again.
3. If Medici is missing, look at `mcp-server-medici.log` in `%APPDATA%\Claude\logs`.

## Claude Code

In PowerShell, with the two paths from the setup above:

```powershell
claude mcp add --scope user --transport stdio medici -- "C:\Python312\python.exe" -m medici.mcp --db "C:\medici\data\medici.db"
claude mcp list
```

Do not set up an `Elicitation` hook that answers for you: it would say yes to a delete on your behalf.

## Cursor

1. Open or create `%USERPROFILE%\.cursor\mcp.json`.
2. Paste the setup, save, and look for Medici among the MCP servers in Cursor's settings.

## VS Code (Copilot)

1. Open or create `%USERPROFILE%\.copilot\mcp-config.json`, the file for all your projects.
2. Paste the setup, and add `"tools": ["*"]` to the `medici` entry.
3. Run **Chat: Open Customizations** from the Command Palette and choose **MCP Servers** to see that it started.

## ChatGPT

ChatGPT connects to MCP servers over the web and not to a program on your computer, so it cannot use this one.

## Try it

Ask the app: "Use Medici to list my open roles." This costs nothing. Finding people, drafting an email and making a
resume use your own AI keys, up to US$1.00 each time the app starts Medici, by Medici's estimate. Change that with
`--budget`; restart the app to start again from zero.

## When something would be replaced or deleted

Medici asks you first, in a box that the app shows. Nothing happens unless you tick it and accept. Claude Code, Cursor
and VS Code say that they can show such a question. If an app cannot, nothing is changed, and the answer says which page of
Medici to use instead.

The app may also ask you to allow each tool. Do not choose "always allow" for `record_opt_out`, `draft_email`,
`make_resume` or `find_people`.

## To disconnect

Remove the `medici` entry from the app's file and restart the app (`claude mcp remove medici` in Claude Code). What the app
has already seen stays in its own history, under its own provider's rules.

Sources, read 2026-12-26: [Claude Desktop](https://modelcontextprotocol.io/docs/develop/connect-local-servers),
[Claude Code](https://code.claude.com/docs/en/mcp), [Cursor](https://cursor.com/docs/mcp) (through a search result, not
read in full), [VS Code](https://code.visualstudio.com/docs/agents/reference/mcp-configuration). None of these apps was tried
with Medici yet.
