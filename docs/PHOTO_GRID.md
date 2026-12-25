# Telegram Profile Photo Grid

**Status: planned; not implemented.** This document describes the intended product behavior and technical boundaries. The current main branch does not contain the Mini App, image-processing service, Story publisher, database records, or delete/replace workflows.

## Goal and scope

Photo Grid lets an approved TimePulse user turn one image into an ordered set of Telegram Stories that become permanent items on that user's personal profile after each Story expires. It is for the user's own Telegram account, not for a bot identity, group, or channel.

The flow has two user interfaces:

1. A static Telegram Mini App for choosing the grid dimensions and previewing the crop and individual tiles.
2. The private TimePulse bot chat for the final contact-sheet preview and explicit approval before any Story is published or deleted.

The Mini App does not publish Stories. The connected user account is used by the server-side Telethon client only after the user confirms the operation in the bot chat.

## User flow

1. The approved user opens **Photo Grid** from the private bot chat.
2. The Mini App accepts an image, grid dimensions, and renders the complete grid plus each output tile locally in the browser.
3. After the user accepts the crop, the Mini App uploads the generated tiles and a contact-sheet preview to the authenticated TimePulse backend as a draft. It returns to the bot with an opaque draft ID; image bytes and account credentials are not sent through Mini App sendData.
4. The bot verifies that the draft belongs to the sender and to the sender's currently connected Telegram account. It sends the final contact-sheet preview, tile count, and publishing summary to the chat.
5. The user chooses **Publish and replace existing Stories** or **Cancel**. No Story publication or deletion occurs before this confirmation.
6. TimePulse preflights Story availability, publishes tiles in the defined filename order, waits for each Story to expire and become profile-pinned, and verifies that all new tiles appear in the profile's pinned Story list.
7. Only after the complete new grid is verified does TimePulse delete the user's previous active, profile-pinned, and archived Stories. It re-reads those lists immediately before deletion so Stories added from another client during the operation are not silently left behind.
8. The bot reports completed, waiting, or failed status. A failed or interrupted job is resumable and must not trigger cleanup of the previous profile grid.

The replacement warning must explicitly say that all other active, profile-pinned, and archived Stories belonging to the account will be deleted. It must also say that Stories the user publishes manually while replacement is running are included in that cleanup. Deletion is irreversible.

## Mini App and image slicing

The Mini App frontend is static. Image decoding, crop calculation, grid rendering, contact-sheet rendering, and tile generation run in the browser with Canvas. Backend endpoints are still required for authenticated draft uploads, temporary file storage, bot handoff, and publishing; "static" describes the frontend, not a serverless publishing backend.

The uploaded telegram-photo-slicer.html is the behavioral reference for the initial slicer:

- Columns: 1–3.
- Rows: 1–8.
- Tile aspect ratio: 4:5.
- Output tile size: 1080 × 1350 pixels.
- Output format: JPEG at 0.95 quality.
- The source image is center-cropped to the total grid bounds.
- Horizontal and vertical separator gaps are omitted from the exported tiles. The reference geometry uses GX = 0.014, GY = 0.023, and TH = 1.25.
- The preview shows the full composition and labels each tile.

Tile filenames preserve the reference publishing order: post-01.jpg, post-02.jpg, and so on. In a 3 × 3 preview, post-09 is at the top-left and post-01 is at the bottom-right. Publication starts at post-01 and continues in ascending numeric order. The actual order shown by Telegram's profile UI must be verified on a real test account before release; the application must not claim a correct final mosaic until that acceptance check passes.

The Mini App must validate Telegram Web App initData on the server for every draft operation. Do not trust client-supplied Telegram IDs, account IDs, draft ownership, dimensions, or file metadata. Enforce image MIME/type checks, decoded pixel limits, upload-size limits, tile-count limits, and draft expiry. A draft can be submitted only by its owner and only for the account connected to that same TimePulse user.

## Publishing Stories

Publishing uses the user's own Telethon session and Telegram MTProto Story methods. It does not use Bot API messages as a substitute for profile Stories.

The intended API flow is:

- Call stories.canSendStory for inputPeerSelf before publishing and again as needed while the job runs. Its remaining-slot result and Telegram's weekly/monthly limits are authoritative; a successful preflight does not guarantee a later send will succeed.
- Send each tile using stories.sendStory with peer=inputPeerSelf, pinned=true, a unique random_id, a valid uploaded photo media object, explicit privacy_rules, and an allowed Story period.
- Persist the random_id before the RPC and map the returned updateStoryID to the corresponding tile. This prevents a retry from blindly duplicating a tile after a timeout.
- Reconcile published Story IDs with stories.getPinnedStories after their expiry.

A Story with pinned=true is **not** pinned to the profile immediately. Telegram moves it to the archive when it expires and also adds it to the profile because the pinned flag was set. The normal account period is 24 hours. Telegram Premium accounts can select 6, 12, 24, or 48 hours. The service must use an allowed period for the account and describe the delay honestly in the bot UI.

Active Story slots and weekly/monthly sending limits can prevent all tiles from being published at once. The publisher must respect count_remains, handle Telegram flood/limit errors, and persist a queue that resumes when capacity becomes available. It must not delete existing profile Stories early merely to bypass these limits. The old profile remains intact until every new tile has expired and has been verified in the pinned profile list.

Story privacy is account-sensitive. The bot must show the audience/privacy rules that will be applied and must never silently broaden the audience. Reuse an existing privacy configuration only when it can be read and reproduced reliably; otherwise require the user to select an audience before final confirmation.

The current repository pins Telethon==1.46.0. Before implementation, verify that this exact pinned version's generated TL layer contains every required Story request and constructor. If not, update the dependency deliberately in a separate implementation change and test it in GitHub Actions; this documentation-only change does not alter dependencies.

## Replace existing Stories

Replacement is a destructive account-level operation and requires explicit confirmation in the bot chat. The confirmation screen must show:

- the number of tiles in the new grid;
- the detected counts of current active, profile-pinned, and archived Stories;
- the fact that all previous Story items will be deleted after the new grid is verified;
- the expected Story expiry delay and any known quota/capacity constraint;
- the fact that manually published Stories during the job will also be removed.

The job snapshots the initial old Story IDs, publishes and verifies the new IDs, then re-reads the current active, pinned, and archived lists. It deletes every current Story ID that is not part of the new grid. This second read is necessary to include Stories created in another Telegram client while the job was running.

If any new tile fails, the job pauses and retains the old pinned/archive set. It reports exactly which tiles were published, which are waiting or failed, and whether any old active Story naturally expired during the process. It never reports replacement as complete until the new profile set is verified and the old IDs are confirmed deleted.

## Delete all Stories

The bot provides a separate **Delete all Stories** action. It has its own confirmation; approval to replace a grid does not authorize a later standalone deletion, and vice versa.

To enumerate the user's Story items, the implementation must collect and de-duplicate IDs from:

- active Stories returned by stories.getPeerStories for inputPeerSelf;
- profile-pinned Stories returned by paginating stories.getPinnedStories;
- archived Stories returned by paginating stories.getStoriesArchive.

The confirmation shows the counts in all three categories and explains that deletion is irreversible. After confirmation, delete the collected IDs with stories.deleteStories in safe batches, then fetch the lists again and report any items that remain or could not be enumerated/deleted. Do not claim success if Telegram returns a partial result or a follow-up read still finds Stories.

This operation deletes Story items (active, pinned, and archived). Story Album definitions are separate Telegram objects and are not included in this feature's "delete all Stories" scope.

## Persistence, recovery, and privacy

Persist metadata, not image binaries, in SQLite. A future schema should represent:

- a draft owned by exactly one TimePulse user and one connected account;
- grid dimensions, tile count, draft state, expiry, and timestamps;
- each tile's ordinal, private file reference, content hash, Telegram random_id, Story ID, publication state, and expiry/pinning verification state;
- a durable job state and the IDs of previous Stories targeted for replacement.

Keep temporary source/preview/tile files outside the repository in a private persistent data directory with restrictive permissions. Delete temporary image files after the job is completed or cancelled and apply a bounded expiry cleanup to abandoned drafts. Never put uploaded user images in logs, public static directories, Git, or external image services.

A job must be isolated by both user_id and account_id, serialize operations for the same Telegram account, and survive process restarts. On recovery, reconcile persisted tile state with Telegram before retrying or deleting anything. Never allow one user's callback, Mini App payload, draft ID, or Telegram session to operate on another user's Story data.

## Release acceptance checks

- The exact reference slicer geometry, filenames, and publish order match the Mini App output.
- Mini App initData validation, owner binding, upload limits, and draft expiry are tested.
- A draft cannot be read, confirmed, or published by another user.
- Story privacy is never broadened silently.
- Story quota/active-slot limits, expiry delays, FloodWait, retries, and process restart are handled.
- Repeated or delayed requests do not create duplicate Story tiles.
- The old profile Stories are not deleted until all new tiles are verified as pinned.
- The replace warning and the separate delete-all confirmation are required and unambiguous.
- Delete-all covers active, pinned, and archived Story IDs, de-duplicates IDs, and verifies the result.
- The final 3 × 3 (and supported grid sizes) profile arrangement is checked on a real Telegram test account before release.

## Official references

- [Telegram Stories API](https://core.telegram.org/api/stories)
- [stories.canSendStory](https://core.telegram.org/method/stories.canSendStory)
- [stories.sendStory](https://core.telegram.org/method/stories.sendStory)
- [stories.getPeerStories](https://core.telegram.org/method/stories.getPeerStories)
- [stories.getPinnedStories](https://core.telegram.org/method/stories.getPinnedStories)
- [stories.getStoriesArchive](https://core.telegram.org/method/stories.getStoriesArchive)
- [stories.deleteStories](https://core.telegram.org/method/stories.deleteStories)
- [Telethon full API](https://docs.telethon.dev/en/stable/concepts/full-api.html)
