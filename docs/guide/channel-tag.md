# The channel tag: where each request came from

[Back to the guide](../guide.md)

## What the admin sees

On Proses Yosan ("Yosan at work", D33) and the Logs page (D101), every request row has a
small tag after its status: **Telegram**, **WhatsApp** or **Web**. The opened request and
the phone's opened card show it too. A request from before the channel was stored, that no
Ask exchange names, shows a quiet dashed **Unknown**. The filters have a channel choice
next to kind, so the admin can look at WhatsApp's requests alone.

## The flow

One real run. A made-up person, Dewi, types "kopi 35rb" on WhatsApp.

1. **The client says where it is.** Each front end builds one `AvaClient` with its channel:
   `src/whatsapp/app.py: create_whatsapp_app` passes `"whatsapp"`, `src/bot/app.py` passes
   `"telegram"` and `src/web/app.py` passes `"web"`. `src/ava_client/__init__.py:
   AvaClient._headers` puts it on every call as `X-Ava-Channel`, beside the caller key.
2. **Ava keeps it for the call.** `src/ava/request/channel.py: note_channel` is a middleware
   (`src/ava/api/app.py: create_app` adds it). It reads the header into a context
   variable for the length of the call, then resets it so it can't label the next call.
   A value that names no channel is refused with a 400 that lists the three.
3. **The request takes it.** The draft route builds a `Recorder`
   (`src/ava/request/recording.py`), whose `channel` defaults to `current_channel()`, the
   way its trace id defaults to the current span's. `Recorder.save` writes the request,
   then `src/ava/metadata/writer.py: record_channel` writes a `request_channels` row
   (`whatsapp`); a later write of the same request leaves it as it is. No route passes
   the channel by hand, so a new route gets it by itself. Dewi's "ya" is a second call from the same client, so the confirm
   request is tagged WhatsApp too.
4. **The list reads it.** `src/ava/activity/details.py: listed_requests` joins
   `request_channels` (an outer join: a request with no row has no channel) into each
   `RequestRow`. `src/ava/activity/overview.py: _response_of`
   copies it onto `RequestActivityResponse.channel`. A filter with `channel` adds
   `request_channels.channel = :channel` in `_request_rows`. The web back end forwards the filter
   (`src/web/routes/business.py: RunFilter.channel`).
5. **The page shows it.** `web/src/lib/activity.ts: ActivityRequest` carries it in `channel`.
   `web/src/components/admin/RequestRow.vue` and `RequestPanel.vue` draw
   `web/src/components/admin/ChannelTag.vue`, which takes the channel as a prop and gets
   its words from `activity.channels.*` and its colours from theme tokens. The filter's
   options are `web/src/lib/runChoices.ts: channels`, from the one list `CHANNELS`.

```mermaid
sequenceDiagram
  participant WA as WhatsApp service
  participant Ava as Ava (note_channel)
  participant Rec as Recorder
  participant DB as request_channels
  participant Page as Proses Yosan
  WA->>Ava: POST /v1/entries/drafts, X-Ava-Channel: whatsapp
  Ava->>Rec: Recorder(...), channel = current_channel()
  Rec->>DB: request_channels row: whatsapp
  Page->>Ava: GET /api/admin/activity?channel=whatsapp (through the web back end)
  Ava-->>Page: requests[].channel = "whatsapp"
  Page->>Page: ChannelTag shows "WhatsApp"
```

## Older requests

Migration `migrations/versions/0068_request_channel.py` makes the table and fills it for
requests from before. Each one gets the channel of the Ask exchange (`chat_messages`) that
names it, either as its own request or as the save of its draft. A receipt, a holding or a
web-form draft from before left no record of where it came from, so it gets no row
("Unknown").

## Why a table of its own

Recorded, not guessed: reading the channel from the chat thread at list time would miss
receipts and holdings (they have no thread row, and all three channels send receipts). It
would also guess a save's channel from its draft's. So the client names its channel, and
each new request records where it came from.

Not a column on `requests`: the ingest freezes the columns of the tables it reads
(`src/pipeline/ingest/run.py: FROZEN_COLUMNS`). A drill showed that a new column on
`requests` stops the ingest of a pipeline that has already run. The warehouse needs no
channel, so `request_channels` sits beside `requests`, unread by the ingest, like
`grades`.

## Where to change things

- **Add a channel:** add it to `ChatChannel` in `src/ava/metadata/vocabulary.py` and to
  `CallerChannel` in `src/ava_client/channel.py` (a test keeps the two the same). Then
  add a migration that widens the `request_channel` and `chat_channel` CHECK constraints,
  `CHANNELS` in `web/src/lib/activity.ts`, its words in `web/src/i18n/*/activity.ts`, and
  a colour in `ChannelTag.vue: CHANNEL_TONES`.
- **Change the header's name:** `CHANNEL_HEADER` in both `src/ava/request/channel.py` and
  `src/ava_client/channel.py`.
- **Change how the tag looks:** `web/src/components/admin/ChannelTag.vue`.

## Glossary

| Term | Meaning | Where |
| --- | --- | --- |
| Channel | Where a request came in: Telegram, WhatsApp or Web | `ChatChannel` in `src/ava/metadata/vocabulary.py` |
| `X-Ava-Channel` | The header each front end puts on every call to Ava, naming its channel | `src/ava_client/channel.py`, `src/ava/request/channel.py` |
| Context variable | A value Python keeps per task, so each call sees only its own; here, the call's channel | `src/ava/request/channel.py: _channel` |
| Unknown | A request with no recorded channel: from before migration 0068 with no Ask exchange naming it, or started by Ava itself | `ChannelTag.vue` |
