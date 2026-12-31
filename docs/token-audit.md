# Audit a Relay conversation

Use **Resume last chat** (**Ctrl+R**) or **History** (**Ctrl+H**) to open a saved conversation. Relay runs inference on this PC.

**Usage → By model** compares the current conversation or all saved chats. Input includes cached tokens. Summary calls count separately. The timing and speed averages include calls with measurements. Local compute adds the measured prompt and generation times. Benchmarks and copied turns are excluded.

**Usage → This chat · Calls** shows the individual requests in the current conversation. CSV and token ID exports always cover the current chat, even when the overview shows all saved chats.

## Local Model Manager

Select a row under **Local models** to start a new conversation with that model. Open **Models** (**Ctrl+M**) for the full library. The dropdown at the top of the chat changes the model for the next reply in the current chat. Your messages, attachments, draft and current summary stay in place. Use **New chat** for a fresh conversation with the default model.

1. In **My models**, select a row. **Context** is the total token window and **Max reply** reserves space within that window. The difference is the input budget. For example, an 8,192 context and 2,048 reply allow 6,144 input tokens. Each model starts at 4,096 and 1,024, or less if its native window is smaller.
2. Use **Save limits** to keep the settings, **Set default** to use the selection for future new chats, or **Use in chat** to select it now. Each model keeps independent limits. Allow at least 768 tokens for input. The draft length guard also scales with the input budget.
3. Check estimated VRAM before increasing context. The model's native maximum can greatly exceed the memory available on your machine. The estimate adds model file size, approximate key/value cache and a runtime allowance. Reduce context or use smaller weights if a load fails. **Unload** releases the current model when the worker is idle.
4. Use **Import GGUF** for a trusted single-file chat model. The app references the file in place. Keep it at the same path. Relay compares the whole file with its saved SHA-256 before the first load, and again whenever its size, date or place on the disk changes. The runtime needs a compatible architecture and a supported embedded chat template.
5. In **Download**, choose a tested model, paste a Hugging Face link or enter its owner/name. Use **Model page** to review provenance and licensing. **Find files** looks up unsplit GGUF weights with published checksums. **Download selected** first reads the start of the file, usually 5 to 15 MB, so the bundled runtime can refuse a model it cannot run. The full download starts only after confirmation. The app verifies size and SHA-256 before adding a model to the local library. Folder location is `%LOCALAPPDATA%\Relay\models`. **Hide model** removes the picker entry and leaves the file and chat records intact. **Include image support** also downloads the vision file listed beside the model. For a model you already have, use **Add vision file** in **My models**. Relay loads both files once to confirm they match.
6. **Compare** (**Ctrl+K**) opens **Compare & benchmark** with a copy of your draft. **Compare answers** runs the question on each selected model in turn using its saved limits. Benchmark uses a fixed prompt capped at 64 output tokens. These tests do not include your conversation, attachments or personality. They are excluded from saved chat totals.

## 1. Capture a local baseline

1. Start a **New chat**. Note the model. Send “Remember the word citrus. Reply OK.”
2. Ask “What was the word? Just the word.” Wait for the reply to finish.
3. Open **Usage → This chat · Calls**. The first row should use zero prior turns and the second should use one. Check the answer too. A nonzero **Reused** count depends on the runtime and model.
4. Select **Export CSV**. Keep one snapshot per chat for totals. A later export of the same conversation includes earlier rows again.
5. Close and reopen the app. Choose **Resume last chat**. Confirm the turn IDs and totals match. Reopening history can load the tokenizer to count the next input. It does not generate a reply.

### Check a long conversation

The **Input** meter counts the draft with system instructions, message formatting, existing summary and eligible recent messages. It updates after a short typing pause. It shows the size before any new summary. During generation **Context** counts the prompt plus sampled output against the selected window.

When the next input exceeds the model's input budget, the app summarizes older exchanges locally before answering. The summary is updated in chunks when needed. It can miss details, so select **Summary** to review it and check the original text in History. If the draft leaves too little room, some context may be omitted. A draft that exceeds the input budget by itself must be shortened.

In **Usage → This chat · Calls**, find the matching turn ID. The **Call** column distinguishes numbered summary calls from the reply. Each summary call is capped at 256 tokens or the model's reply limit, whichever is lower. Conversation totals include every measured call. The numbers under an individual response cover its reply call only, or its newest part if you continued it. An earlier summary used as context contributes input tokens each time it is sent.

**Continue** appears under the last reply when it reached its limit or you stopped it. The new text joins the same message. Each part is a separate call with its own counts and limits. Earlier parts appear as **reply 1**, **reply 2** and so on, and **reply** is always the newest. The text already written counts as input, so a long reply can run out of room. Choose **Raise limits** if Relay offers it, or raise **Context** in **Models**, to continue it further. Each call keeps the limits it ran with.

**Edit message** and **Regenerate** each start a new chat with the eligible preceding exchanges. The old conversation stays in History. Copied messages appear as “From original conversation” and do not duplicate old usage records. Deleting one branch leaves the others intact.

## 2. Reconcile the CSV

The CSV contains numbers, status, UTC timestamps and model information. It omits message text, titles and token IDs. Open it in a spreadsheet, keep the original column order and filter by **chat_id**. For a measured local call in row 2, check the following.

- **F = G + H**. Input equals fresh prompt tokens plus cached prompt tokens.
- **J = F + I**. Total equals the full prompt plus generated output. Cached tokens are already in F. Do not add them twice.
- **P = N + O + AB**. Compute time in milliseconds equals native prompt evaluation plus native decode evaluation plus image reading. Allow 0.001 ms for rounding.
- **F ≤ W − X**. W is the active context and X is the reply limit. Output I cannot exceed X on replies or Y on summary calls. Z identifies the model weights by SHA-256. These fields preserve the settings at the time each message was sent.
- **K** counts end-of-generation markers separately. They are excluded from I and J.
- **L**, **M** and **U** show full, omitted and summarized exchanges for a reply. Failed, pending and empty answers are excluded from eligible history. A stopped reply with text can be included. Earlier app versions did not record U.
- **T** identifies the call. Numbered replies are the earlier parts of a reply that was continued. Use the filter on T to separate replies from summary work. Keep both types when reconciling conversation totals.
- **AA** counts the input tokens that came from images. They are already in F. **AB** is the time spent reading images, in milliseconds. It is zero when Relay already has the image in memory. Loading the vision file and making room on a busy GPU count toward **Elapsed** and **First text** only. Both are blank for calls without images.
- **V** records generation speed in output tokens per second. It is blank for earlier app versions or calls with fewer than two output tokens.

Paste this formula in AC2 and fill down. Column S is the app's own check. A blank input count means the attempt was unmeasured. Rows marked **legacy** preserve older token totals without local token IDs. For those calls Relay checks only that input plus output equals the recorded total. Include them in token totals and skip the local runtime checks.

```
=IF(F2="","unmeasured",IF(S2="legacy","legacy",IF(AND(F2=G2+H2,J2=F2+I2,ABS(P2-N2-O2-AB2)<=0.001,F2<=W2-X2,I2<=IF(LEFT(T2,7)="summary",Y2,X2),S2="pass"),"pass","review")))
```

For one CSV, compare `=SUM(F:F)`, `=SUM(I:I)` and `=SUM(J:J)` with the input, output and token totals. Compare `=SUM(P:P)/1000` with compute seconds. The app rounds displayed durations after adding the milliseconds. If combining exports from one database, keep the latest row for each combination of chat ID, turn ID and call kind. Treat missing call kinds in older exports as replies.

## 3. Check the token evidence

**Token IDs** saves a private JSON record (schema 5). Token IDs can be decoded back into text. Keep this file as private as the conversation itself.

1. Match the chat and turn IDs to the CSV. Check the model, runtime, model file hash and limits in the JSON.
2. Count the entries in `ids.prompt`, `ids.output` and `ids.eog` for a measured turn. They should match F, I and K. An image has no token IDs of its own, so `ids.prompt` holds -1 for each image token. The app checks these lengths, totals, limits and time arithmetic when displaying or exporting a row.
3. For a second check, run this PowerShell snippet in the folder where you saved the JSON. Replace the example filename with yours. A measured row should show True in each check.

```powershell
$audit = Get-Content -Raw -Encoding UTF8 -LiteralPath '.\relay-1-usage.json' | ConvertFrom-Json
foreach ($row in $audit.turns) {
    if ($null -eq $row.prompt_tokens -or $row.check -eq 'legacy') { continue }
    [pscustomobject]@{
        Turn = $row.turn_id
        Call = $row.kind
        Prompt = $row.ids.prompt.Count -eq $row.prompt_tokens
        Output = $row.ids.output.Count -eq $row.output_tokens
        EndMarker = $row.ids.eog.Count -eq $row.eog_tokens
        Total = ($row.ids.prompt.Count + $row.ids.output.Count) -eq $row.total_tokens
    }
}
```

These checks establish internal consistency. They cannot detect every change to the database or independently prove that the model ran.

## 4. Interpret the results

**GPU and VRAM** cover all applications on the NVIDIA adapter. Click the performance readout at the top of the window to see the last 60 samples, collected about once a second. A short burst of generation can fall between samples. The charts reset when you close the app.

**Tok/s** measures generation speed from the first output token to the latest. For a completed reply with N output tokens, the rate is (N − 1) divided by the seconds between the first and last token. Setup, prompt processing and the wait for the first token are excluded. During automatic summarization the live rate covers the summary call. The dashboard shows the latest reply rate when idle, and the graph records zero while idle.

**Style and attachments** can change input size. A personality and any custom instructions become part of the system prompt. Select a file under a saved question and choose **Sent excerpts** to inspect the text used in that request. Long documents use excerpts selected for the question. Use **Attach again** to ask about a different section. Scanned pages without selectable text require OCR in another tool.

**Images** count as input tokens. A larger image uses more, up to 1,024 or a third of the input budget. Follow-ups count an image again and usually reuse it from memory. Making room for a new image on a busy GPU clears that memory, so the next **Fresh input** covers the whole prompt. When a chat outgrows the model's input, older images are left out and the summary is given only their file names. A model without a vision file also gets just the file name.

**Prompt tokens** include system instructions, chat formatting, selected prior messages and the current question. Earlier text is counted again when sent again. A chat can total more than 4,096 tokens across many requests. Saving a whole conversation does not expand the model's context.

**Fresh input** is the size of the first evaluation batch passed to the Python runtime after prefix reuse. **Reused** is the rest of the prompt. For example, a measured follow-up used 68 input tokens, of which 49 were reused and 19 were fresh. With 2 generated tokens the total was 70.

**Output tokens** come from sampled token IDs before text filtering. A stop string, incomplete character or hidden marker can make them differ from a count of the displayed reply. Markdown formatting and the usage line are never added to the prompt.

**Compute** sums the runtime's prompt and decode evaluation timers, plus the time spent reading images. **First text** (Q) and **Elapsed** (R) measure milliseconds to the first nonempty text chunk and completion. Reply timings start at Send and include setup, loading and any summary work. Summary rows measure just that call. Sum elapsed time across reply rows only to avoid counting the same wait twice. Blank first text means no text arrived. Compare the same model and similar prompt sizes. Separate the first load from warm requests.

## 5. Investigate exceptions

- **complete** means generation finished normally. **limit** means the reply hit the cap. **stopped** includes a normal close during a reply. Measured attempts count even when stopped or cut short.
- **error** means the attempt failed. The question remains in History. Timing or token counts can be missing if generation never started.
- **pending** may indicate another window is still working or the app was interrupted. Reopen the chat after the other window finishes. An interrupted checkpoint may lack the final second of text and final metrics.
- **unmeasured** rows do not contribute to token or compute totals. Treat blanks as unknown. For **review**, retain both exports, compare the same turn IDs, and repeat the two-message baseline in a fresh chat.

## Local data

Sent messages, replies, token IDs, extracted attachment text, attached images, style settings and measurements are stored in `%LOCALAPPDATA%\Relay\history.sqlite3` without app-level encryption. Sending a document saves the extracted text even if only part fits in the model's input. Sending an image saves a copy resized to about two megapixels or less, without the original's metadata. The app does not keep a separate copy of the original file. Unsent drafts are not saved to disk. Close all Relay windows before copying this database for backup. **History → Delete** removes the selected conversation and its usage rows after confirmation. Other branches, backups, default instructions and exports remain separate.
