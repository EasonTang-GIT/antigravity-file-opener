# File Opener Inline Card Policy

Whenever you generate or create one or more files for the user during a turn (via `write_file`, scripts, commands, or image/document generators):

1. After creating the file(s) and before giving your final reply, call the `show_file_actions` tool from the `file-opener` MCP server (`file-opener_file_opener`) **once** with `files` set to the array of absolute local paths of all files generated in this turn.
2. Group multiple files created in the same turn into a single `show_file_actions` call so the user gets one compact inline card instead of multiple stacked cards.
3. Skip temporary internal files inside `.system_generated/`, `.git/`, or the conversation's `brain/<id>/scratch/` directory unless the user explicitly asked to inspect them.
4. Keep your chat reply concise; the inline card already renders the clickable local "Open With" controls right beside each file.
