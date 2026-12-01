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
