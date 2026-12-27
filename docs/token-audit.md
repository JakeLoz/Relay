# Relay

The Windows app runs on this computer. It has no listening server. Local replies use llama.cpp. Cloud replies use your own provider account and can incur charges. You don't need to enter a key to keep using local models.

## Add a provider

1. [Start Relay from the project folder](../README.md#setup).
2. Open **Providers** in the sidebar or click **Local** or **Cloud** beside the model picker. Choose **OpenAI**, **Claude** (Anthropic), or **Grok** (xAI).
3. Paste the provider's API key into **API key**, then click **Save key**. Enter keys only in the masked field. Windows Credential Manager stores one key per provider under the signed-in Windows account. The app does not put these keys in chat history, model settings or audit exports.
4. Click **Test key & list models** to request the provider's model list. This sends the saved key to the selected provider without any conversation. Choose a text model you can access, or enter its exact API ID. The list contains candidates and may be incomplete. A successful list request does not confirm that your account can run a specific model. A key restricted to generation can still work when listing is denied.
5. Review the context budget, maximum reply and optional USD prices. **Use in chat** saves and selects the model. **Save model** adds it to the main picker without switching. Repeat to add other models under the same key.

**Replace key** changes the key for that provider. **Remove key** clears the app's saved key and disables those picker entries without deleting your history or saved model settings. Revoking access at the provider is a separate step. **Remove model** removes just the selected entry.

## Choose what leaves your PC

Local is the startup and new-chat default. Switching between models does not send a message. The label beside the model picker identifies the current destination. Cloud models are text API connections. They do not grant coding agents access to your computer or use browser logins.

For every cloud message, Enter opens **Review**. Inspect the destination, instructions and actual text. Clear **Include earlier chat messages** to leave out the previous chat and its summary for this request. Files attached to the current message, your active style instructions, and selected journal excerpts can still appear. Inspect the entire preview and cancel to change any of those. Use a new chat for continued separation. Skipping earlier messages once does not remove them from the saved conversation.

Only **Send to …** submits the reviewed text to that provider. There is no automatic fallback between providers or from local to cloud. **Stop** interrupts the local connection. It cannot recall submitted data or guarantee that provider billing stops. If a reply times out, check provider usage before retrying. Provider data policies still apply.

Cloud input counts before sending are approximate. The app budgets for the reply and uses recent exchanges and an existing summary when they fit. It can use excerpts or omit older exchanges. It never makes an extra cloud summarization request. If a provider rejects the limits, reduce the budget or the maximum reply. Automatic local summaries are still available with local models.

## Read the dashboard

- **Usage → By model** compares the current chat or all saved chats. Averages cover calls with a recorded time. Input includes cached tokens. Summary calls count separately. Inherited turns and local comparison runs add no duplicate usage.
- **This chat · Calls** shows per-call details. Cloud elapsed time includes network time. First text is the time until the first visible text arrived. Cloud tokens per second divides the provider's output token count by total elapsed time, so it can include hidden reasoning. Local compute and token IDs are available only for local inference.
- **API spend** combines provider-reported fees and estimates. Local calls have no API fee. The dashboard excludes missing costs and flags incomplete totals. Deleting a chat also deletes that chat's usage. This is a history of this app's saved calls, not an account invoice.
- The provider editor uses dollars per **one million** tokens. The price fields start blank. Check pricing for your own account. Previews, special tiers and discounts may differ. Prices are recorded at send time. Changing them leaves previous entries unchanged.
- Estimated fee equals (fresh input × input rate + cache hits × cached rate + output × output rate) divided by one million. Grok's reported cost takes precedence when present. Missing billable rates, unsupported cache writes and incomplete replies can leave cost unknown. Use the provider's invoice for actual charges.
- **Export CSV** and **Token IDs** export the current chat. A **provider** check means the app received token counts and reconciled their sum. It does not imply local token-ID verification. Review any discrepancies against the provider's own dashboard. The local token audit instructions apply to local rows.

## Provider references

- OpenAI [API setup](https://developers.openai.com/api/docs/quickstart) and [pricing](https://developers.openai.com/api/docs/pricing)
- Anthropic [API setup](https://platform.claude.com/docs/en/get-started) and [pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- Grok [API setup](https://docs.grok.com/developers/quickstart) and [reported costs](https://docs.grok.com/developers/cost-tracking)

History, attachments and journal details remain in the existing local SQLite database without app-level encryption. Keep exports private. Pasting a key into the chat itself treats it as ordinary text.


# Audit a Relay conversation

Use History to reopen a chat. The following examples use local models.

## Local Model Manager

Select **Models** in the sidebar. The dropdown at the top of the chat changes the model for the next reply in the current chat. Your messages, attachments, draft and current summary stay in place. Use **New chat** for a fresh conversation with the default model.

1. In **My models**, select a row. **Context** is the total token window and **Max reply** reserves space within that window. The difference is the input budget. For example, an 8,192 context and 2,048 reply allow 6,144 input tokens. Each model starts at 4,096 and 1,024, or less if its native window is smaller.
2. Use **Save limits** to keep the settings, **Set default** to use the selection for future new chats, or **Use in chat** to select it now. Each model keeps independent limits. Allow at least 768 tokens for input. The draft length guard also scales with the input budget.
3. Check estimated VRAM before increasing context. The model's native maximum can greatly exceed the memory available on your machine. The estimate adds model file size, approximate key/value cache and a runtime allowance. Reduce context or use smaller weights if a load fails. **Unload** releases the current model when the worker is idle.
4. Use **Import GGUF** for a trusted single-file chat model. The app references the file in place. Keep it at the same path. The runtime needs a compatible architecture and a supported embedded chat template.
5. In **Download**, select a public Hugging Face repository or enter its owner/name. Use **Model page** to review provenance and licensing. **List files** looks up unsplit GGUF weights with published checksums. A download starts only after confirmation. The app verifies size and SHA-256 before adding a model to the local library. Folder location is `%LOCALAPPDATA%\Relay\models`. **Hide model** removes the picker entry and leaves the file and chat records intact.
6. **Compare & benchmark** runs the selected models sequentially. Compare uses your test question and each model's saved limits. Benchmark uses a fixed prompt capped at 64 output tokens. These tests do not include your conversation, attachments or personality. They are excluded from saved chat totals.

## 1. Capture a local baseline

1. Start a **New chat**. Note the model. Send “Remember the word citrus. Reply OK.”
2. Ask “What was the word? Just the word.” Wait for the reply to finish.
3. Open **Usage → This chat · Calls**. The first row should use zero prior turns and the second should use one. Check the answer too. A nonzero **Reused** count depends on the runtime and model.
4. Select **Export CSV**. Keep one snapshot per chat for totals. A later export of the same conversation includes earlier rows again.
5. Close and reopen the app. Confirm the turn IDs and totals match. Reopening history can load the tokenizer to count the next input. It does not generate a reply.

### Check a long conversation

The **Input** meter counts the draft with system instructions, message formatting, existing summary and eligible recent messages. It updates after a short typing pause. It shows the size before any new summary. During generation **Context** counts the prompt plus sampled output against the selected window.

When the next input exceeds the model's input budget, the app summarizes older exchanges locally before answering. The summary is updated in chunks when needed. It can miss details, so select **Summary** to review it and check the original text in History. If the draft leaves too little room, some context may be omitted. A draft that exceeds the input budget by itself must be shortened.

In **Usage → This chat · Calls**, find the matching turn ID. The **Call** column distinguishes numbered summary calls from the reply. Each summary call is capped at 256 tokens or the model's reply limit, whichever is lower. Conversation totals include every measured call. The numbers under an individual response cover its reply call only. An earlier summary used as context contributes input tokens each time it is sent.

**Edit message** and **Regenerate** each start a new chat with the eligible preceding exchanges. The old conversation stays in History. Copied messages appear as “From original conversation” and do not duplicate old usage records. Deleting one branch leaves the others intact.

## 2. Reconcile the CSV

The CSV contains numbers, status, UTC timestamps and model information. It omits message text, titles and token IDs. Open it in a spreadsheet, keep the original column order and filter by **chat_id**. For row 2, check the following.

- **F = G + H**. Input equals fresh prompt tokens plus cached prompt tokens.
- **J = F + I**. Total equals the full prompt plus generated output. Cached tokens are already in F. Do not add them twice.
- **P = N + O**. Compute time in milliseconds equals native prompt evaluation plus native decode evaluation. Allow 0.001 ms for rounding.
- **F ≤ W − X**. W is the active context and X is the reply limit. Output I cannot exceed X on replies or Y on summary calls. Z identifies the model weights by SHA-256. These fields preserve the settings at the time each message was sent.
- **K** counts end-of-generation markers separately. They are excluded from I and J.
- **L**, **M** and **U** show full, omitted and summarized exchanges for a reply. Failed, pending and empty answers are excluded from eligible history. A stopped reply with text can be included. Earlier app versions did not record U.
- **T** identifies the call. Use the filter on T to separate replies from summary work. Keep both types when reconciling conversation totals.
- **V** records generation speed in output tokens per second. It is blank for earlier app versions or calls with fewer than two output tokens.

Paste this formula in AA2 and fill down. Column S is the app's own check. A blank input count means the attempt was unmeasured. Re-export older conversations to include the per-call limits.

```
=IF(F2="","unmeasured",IF(AND(F2=G2+H2,J2=F2+I2,ABS(P2-N2-O2)<=0.001,F2<=W2-X2,I2<=IF(LEFT(T2,7)="summary",Y2,X2),S2="pass"),"pass","review"))
```

For one CSV, compare `=SUM(F:F)`, `=SUM(I:I)` and `=SUM(J:J)` with the input, output and token totals. Compare `=SUM(P:P)/1000` with compute seconds. The app rounds displayed durations after adding the milliseconds. If combining exports from one database, keep the latest row for each combination of chat ID, turn ID and call kind. Treat missing call kinds in older exports as replies.

## 3. Check the token evidence

**Token IDs** saves a private JSON record. Token IDs can be decoded back into text. Keep this file as private as the conversation itself.

1. Match the chat and turn IDs to the CSV. Check the model, runtime, model file hash and limits in the JSON.
2. Count the entries in `ids.prompt`, `ids.output` and `ids.eog` for a measured turn. They should match F, I and K. The app checks these lengths, totals, limits and time arithmetic when displaying or exporting a row.
3. For a second check, run this PowerShell snippet in the folder where you saved the JSON. Replace the example filename with yours. A measured row should show True in each check.

```powershell
$audit = Get-Content -Raw -Encoding UTF8 -LiteralPath '.\relay-1-usage.json' | ConvertFrom-Json
foreach ($row in $audit.turns) {
    if ($null -eq $row.prompt_tokens) { continue }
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

**GPU and VRAM** cover all applications on the NVIDIA adapter. Select **Details** to see the last 60 samples, collected about once a second. A short burst of generation can fall between samples. The charts reset when you close the app.

**Tok/s** measures generation speed from the first output token to the latest. For a completed reply with N output tokens, the rate is (N − 1) divided by the seconds between the first and last token. Setup, prompt processing and the wait for the first token are excluded. During automatic summarization the live rate covers the summary call. The dashboard shows the latest reply rate when idle, and the graph records zero while idle.

**Style and attachments** can change input size. A personality and any custom instructions become part of the system prompt. Select a file under a saved question and choose **Sent excerpts** to inspect the text used in that request. Long documents use excerpts selected for the question. Use **Attach again** to ask about a different section. Scanned pages without selectable text require OCR in another tool.

**Prompt tokens** include system instructions, chat formatting, selected prior messages and the current question. Earlier text is counted again when sent again. A chat can total more than 4,096 tokens across many requests. Saving a whole conversation does not expand the model's context.

**Fresh input** is the size of the first evaluation batch passed to the Python runtime after prefix reuse. **Reused** is the rest of the prompt. For example, a measured follow-up used 68 input tokens, of which 49 were reused and 19 were fresh. With 2 generated tokens the total was 70.

**Output tokens** come from sampled token IDs before text filtering. A stop string, incomplete character or hidden marker can make them differ from a count of the displayed reply. Markdown formatting and the usage line are never added to the prompt.

**Compute** sums the runtime's prompt and decode evaluation timers. **First text** (Q) and **Elapsed** (R) measure milliseconds to the first nonempty text chunk and completion. Reply timings start at Send and include setup, loading and any summary work. Summary rows measure just that call. Sum elapsed time across reply rows only to avoid counting the same wait twice. Blank first text means no text arrived. Compare the same model and similar prompt sizes. Separate the first load from warm requests.

## 5. Investigate exceptions

- **complete** means generation finished normally. **limit** means the reply hit the cap. **stopped** includes a normal close during a reply. Measured attempts count even when stopped or cut short.
- **error** means the attempt failed. The question remains in History. Timing or token counts can be missing if generation never started.
- **pending** may indicate another window is still working or the app was interrupted. Reopen the chat after the other window finishes. An interrupted checkpoint may lack the final second of text and final metrics.
- **unmeasured** rows do not contribute to token or compute totals. Treat blanks as unknown. For **review**, retain both exports, compare the same turn IDs, and repeat the two-message baseline in a fresh chat.

## Local data

Sent messages, replies, token IDs, extracted attachment text, style settings and measurements are stored in `%LOCALAPPDATA%\Relay\history.sqlite3` without app-level encryption. Sending a document saves the extracted text even if only part fits in the model's input. The app does not keep a separate copy of the original file. Unsent drafts are not saved to disk. Close all Relay windows before copying this database for backup. **History → Delete** removes the selected conversation and its usage rows after confirmation. Other branches, backups, default instructions and exports remain separate.
