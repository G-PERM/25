# add_to_playlist

Single-user command-line script that adds a list of public YouTube videos to one playlist owned by the person running it, using the YouTube Data API v3 (`playlistItems.list` and `playlistItems.insert`).

It is not a public app or service. It has no users other than its author, no server, no accounts and no revenue.

## What it does

- Reads a local JSON file of episodes (`episode number -> {title, url, video_id, ...}`).
- Signs in with the owner's own Google account through OAuth (scope `https://www.googleapis.com/auth/youtube`).
- Reads the target playlist once, then inserts each video in file order.
- Skips any video already in the playlist or repeated earlier in the file.
- Stops on the first error and prints it. Re-running resumes where it stopped.

## Usage

1. Create an OAuth client of type Desktop app in Google Cloud and save it as `client_secret.json` next to the script.
2. `py -m pip install requests`
3. `py add_to_playlist.py episodes.json PLAYLIST_ID`

`PLAYLIST_ID` is the `list=` value in the playlist URL.

## Quota

`playlistItems.insert` costs 50 units, so the default 10,000 units/day allows about 200 inserts per day. A larger quota is requested only to finish a one-time import of about 4,800 videos sooner.

## Privacy

See [PRIVACY.md](PRIVACY.md).

This project uses YouTube API Services and is subject to the [YouTube Terms of Service](https://www.youtube.com/t/terms) and the [Google Privacy Policy](https://policies.google.com/privacy).
