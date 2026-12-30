# Relay journal

## Find a conversation

Open **Journal** in the sidebar, choose **History → Journal**, or press **Ctrl+J**. The timeline reads saved messages on this computer. There's no separate save step.

1. Pick **Today**, **7 days**, **30 days**, or **All dates**. For a custom range enter local dates such as `2026-12-01` and `2026-12-14`. Both dates count. Leave a bound empty for an open-ended range.
2. Enter words that appeared in the conversation. Search ignores case. All words must match within an exchange and its chat title or folder. Put phrases in double quotes for an exact phrase.
3. Use **Pinned chats** to search only conversations you starred in History. **This chat** limits the results to your active conversation.
4. Click a row to preview it. Double-click or choose **Open original** to jump to that exchange.

## Ask Relay about a period

**Ask Relay** starts a separate chat using the model currently selected in Relay. The original conversation stays unchanged. By default the question covers all filtered matches. Clicking a row previews it. To limit recall to specific exchanges, Ctrl-click or Shift-click them and check **Selected only**. Check the count in the footer before asking.

Use **Recap**, **Decisions**, or **Open items** to fill in a question, or type your own. For example, “Which launch date did I settle on, what changed, and what still needs a decision? Cite the relevant entries.”

The chat saves the IDs of the exchanges in scope. Each follow-up searches the same original set again. New chats from the same dates won't quietly join the set. Reopen a recall chat in **History** to pick up where you left off. In that chat, **Journal → Saved set** shows the original set. Uncheck it to expand the search and start a different recall. **New chat** leaves recall mode.

## Check the evidence

- A citation like `[J42]` refers to an original exchange. Select **Sources** under a reply to review the passages provided to the model. Choose **Open original** to check the full conversation. A model can cite incorrectly, so check important claims.
- The status line reports how many of the matching exchanges reached the model and whether any were shortened. If an answer seems incomplete, narrow the date range or select specific exchanges.
- **Export .md** in the timeline saves the matching exchanges as Markdown. With **Selected only** checked, it saves just the selection. **Sources → Save recap .md** saves the question, answer, and the available source passages for a specific recall reply. Choose a local destination if you want the file to stay off synced drives.

## How recall works

The journal filters the existing local SQLite history by each exchange’s timestamp. It includes completed, reply-limited and stopped answers with text. Interrupted attempts, copied branch history and previous journal replies are excluded from retrieval. An attachment's extracted text isn't indexed separately in Journal, and images aren't searched or sent to the model.

The app ranks exchanges using words in your question and search terms. Rarer matching words get more weight. For broad recaps the app samples across the period. It clips long exchanges near relevant words, counts the formatted input with the selected model’s tokenizer, and supplies dated excerpts in time order while reserving room for the answer. Follow-ups can use the earlier recall conversation as well as fresh excerpts. This is keyword retrieval, so alternate names and synonyms can matter.

Relay searches locally when you ask a question. The model weights stay unchanged. Saved recall chats keep their own answers and token records, plus source IDs and passage positions. Deleting the original chat removes those exchanges from future retrieval and overwrites their text in the database file. It does not erase information already quoted in a saved reply, a token record, another conversation, or an exported file.
