# Example data

Small, made-up versions of the files in `data/`. Nothing reads them yet. They show the
format of each file, and they are there for tests that need real files to run on.

| File | Format | The real file is written by |
|---|---|---|
| `files.txt` | one demo name per line | `shoxx_twitch_bot.tools.files_writer` |
| `current-queue.json` | a list of queue entries, first in line first | the bot |
| `banned-terms.txt` | one banned word per line; capitals and empty lines do not matter | by hand |
| `bingo-labels.txt` | one bingo square per line, at least 24 | `shoxx_twitch_bot.tools.sync_bingo_labels` |
