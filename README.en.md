# free-up-disk-space

*[Leia em português](README.md)*

A Claude Code skill that finds what is filling your disk, shows it on a visual page, and deletes only what you confirm. Works on Windows, macOS and Linux.

![Example page: blocks sized by disk usage, grouped by what to keep, what is up to you, and what can go](docs/exemplo.png)

<sub>Made-up computer. The generated page is in Portuguese.</sub>

## Install

In Claude Code, send these one at a time:

```
/plugin marketplace add maiadanyllo/free-up-disk-space
```
```
/plugin install free-up-disk-space@maiadanyllo
```

Or download the zip from [Releases](https://github.com/maiadanyllo/free-up-disk-space/releases/latest) and put the `free-up-disk-space` folder in `~/.claude/skills/`.

Requires Claude Code and Python 3.9+. No other packages.

## Use

Start a new conversation and ask: *"My disk is full. What can I delete?"*

Claude measures the disk (read-only), you pick items on the page, paste the request back, and Claude checks everything again and asks before deleting.

## Safety

- The bundled scripts never delete anything. Claude does, after your confirmation.
- System folders, credentials and your home folder are refused in code. AI chat history is never listed as safe to delete.
- Before deletion, a script flags files in use, changes since the scan, Git repositories with unsaved work, and links pointing elsewhere.
- The scripts do not access the internet. Names, paths and sizes that Claude reads are part of your conversation with it.

No cleanup is risk-free: back up what matters first.

## License

[MIT](LICENSE)
