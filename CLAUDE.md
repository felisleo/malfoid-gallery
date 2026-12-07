# Malfoid gallery: notes for Claude

## Keep the index JSON up to date

`malfoid-index/index.json` is generated from `malfoid-index/works.yaml` and `malfoid-index/greylist.yaml`
by `scripts/export_index_json.py`. People point their agents at this file, so it must match the YAML.

- Whenever a commit changes `malfoid-index/works.yaml` or `malfoid-index/greylist.yaml`, run
  `python3 scripts/export_index_json.py` first and include the regenerated `malfoid-index/index.json`
  in the same commit.
- Never edit `index.json` by hand.
- If the export fails (for example, a blocked account), fix the YAML or the blocklist. Do not commit
  the YAML change without the regenerated JSON.

## Commit the rebuilt YouTube channel list

`scripts/yt_feeds/channels.json` is generated from the YouTube channel links in `malfoid-index/works.yaml`
by `scripts/yt_feeds/build_channels.py`.

- Whenever it is rebuilt, commit it. Do not leave it as an uncommitted change.
- Never edit it by hand.
