# HFLIC clip agent: daily run

Set up 2026-12-27 at Tommy's request. It replaces the AI-voice reels with real clips of real people talking on camera. The 7 AM slideshow, the queue sheet, the repo, the brand look and the posting tasks stay the same. For slideshows follow playbook/daily-run.md (Steps 2 to 5) and research-guide.md.

## Hard rules
1. Real speakers on camera with their original audio. No AI voices, avatars, generated video, voice cloning or faceless reels. Never use tools/reel.py for a new reel.
2. Footage only from the sources below. Never rip podcasts, YouTube, TikTok, X, Spotify or TV news, even with credit. If a site refuses a download, move on. Don't look for a mirror, proxy or other route.
3. Keep the meaning. Cut pauses and side remarks only. Never join two answers so they read as one, reorder sentences, drop a "but" or "if", or cut a question that changes the answer. The hook must be something the speaker actually says or a fact with a source. Quotation marks are only for exact words.
4. Money, business, investing, tech and AI only. Skip anyone's private life, relationships, health, criminal claims and partisan fights, even when the clip is viral. The audience is high school students. Show policy without picking a side.
5. Never tell viewers to buy or sell anything. No em dash (U+2014) or en dash (U+2013) anywhere.
6. No good clip means no reel that day. Leave the slot empty and log why.

## Where footage comes from
| Source | License | How |
|---|---|---|
| Senate committee hearings (banking, commerce, judiciary, finance, smallbusiness .senate.gov) | us-gov | Hearing page has a player link www.senate.gov/isvp/?comm=...&filename=... Use yt-dlp on the hearing page or player link with --download-sections "*START-END" |
| Other .gov or .mil video a U.S. agency recorded itself (Federal Reserve press conferences, SEC, Treasury, White House) | us-gov | Only when the page offers the file. Check for third-party material |
| Wikimedia Commons (commons.wikimedia.org) | cc-by, cc-by-sa, cc0, public-domain | Read the file page. Use it only if the license is one of these, the uploader's source link supports it and there is no deletion or license-review warning. Download from upload.wikimedia.org |
| Shows in playbook/clip-permissions.json with "granted": true | permission | Follow what that row allows |

C-SPAN's own recordings are not on this list. Example of a Commons file that qualifies: File:Human connection is still important to people Sam Altman.webm (World Economic Forum, CC BY 3.0, Jan 18, 2024).

People to look for first: Jensen Huang, Sam Altman, Dario Amodei, Elon Musk, Mark Cuban, Jerome Powell or the current Fed chair, Jamie Dimon, Satya Nadella, Lisa Su, Brad Smith, and other well-known finance, tech and macro voices.

## Every run
1. Get the date and time in America/Chicago. Check "current" against it: is it still Q4 2026, or already Q1 2027? Is the figure the newest release? Older footage is fine only when the date is on screen, the caption says when it was said, and it still matters. Never call old footage new.
2. git pull --rebase origin main. Run bash tools/setup.sh, then bash tools/setup_clip.sh.
3. Read the queue 'Posts'!A:N and 30 days of Instagram results. Work out the empty slots, in this order: today (only if its posting time has passed and nothing posted), tomorrow, the day after tomorrow. Never rebuild a slot that already has a row, unless it is "Failed" because of missing files.
4. Research. Look at the week's news on earnings, the 2027 outlook, AI companies, rates, jobs and student money. Then find usable footage of someone talking about it. Published transcripts are for finding the moment, then check every word against the audio.
5. Pick moments of 20 to 50 seconds that open strong within 2 seconds, make one clear point and finish the thought. Score each out of 10 for hook, clarity to a 17-year-old, value and timeliness. Use it only at 28 of 40 or higher. No speaker more than twice in 7 days, no clip from the same answer twice.
6. Download only the part you need plus 10 seconds on each side, at the best quality up to 1080p. Run clip.py transcribe on it.
7. Write posts/<date>-<slug>/clip.json (see the docstring in tools/clip.py). Fill in the license evidence by quoting what the page says. Add 1 to 3 context lines, each a sourced fact that helps a student follow along: that is what makes it more than a repost. Hook of 9 words or fewer.
8. python3 tools/clip.py render ... --stills. Look at the sheet. The named speaker must be the person on screen and clearly visible, nothing cramped, no wrong face, captions correct. Use "crops" or a different cut to fix it. Fix names and numbers with "fixes". Then render without --stills and check 1080x1920, audio, 15 to 62 seconds, file under 60 MB.
9. Caption: line 1 says who and what. Then 2 to 4 short sentences on why it matters to a student, with a sourced number if it helps. Then "Clip: <event>, <date>. Credit: <credit>, <license>." Then "Follow @hflic.hebron for real money and tech clips." Then "Education only, not financial advice." Then up to 5 hashtags including #financialliteracy. No filler or corporate wording. Never suggest the speaker endorses HFLIC.
10. Copy reel.mp4, cover.jpg, clip.json, transcript.json and caption.txt into the folder (not the source video). Commit, push and verify as in daily-run.md Step 5. Then add the row: Type "Clip", Slot "9:00 AM", Status "Planned", Sources starting with "License: <license> | <page_url> | <evidence>".
11. Slideshows for the same open days: daily-run.md.
12. Add one line to logs/agent-log.md: date, what was made, what was skipped and why, sites that refused. Push it.
