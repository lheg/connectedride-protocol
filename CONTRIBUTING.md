# Contributing

Thanks for helping. The most useful contributions, in order:

1. **Hardware confirmation.** You tried a call from the specification against a real cluster. State the bike, model year, cluster size and software version, what you sent, and what came back.
2. **Resolving open questions** in [spec/status.md](spec/status.md): object identities, which clusters implement which interfaces, the unresolved optional tags.
3. **Corrections** where the specification disagrees with what you observe.
4. **Tooling** such as a Wireshark dissector or a Bluetooth probe.

## What must never be committed

- The BMW Motorrad Connected APK or any other vendor binary, firmware, decompiled or decoded source, or app assets.
- Captures that contain Wi-Fi credentials, PINs, tokens, VINs, GPS positions or account data. Scrub them or describe them instead. The `.gitignore` blocks common capture and archive extensions on purpose.
- Anything obtained by bypassing access controls on a device or service you do not own.

## Workflow

```bash
python -m pip install -e ".[dev]"
pytest -q
ruff check .
```

- Tag every new claim in the specification with how it is known: read in the app, reported by a third party, inferred, or observed on hardware (give the device).
- `slice/`, `data/model.json`, `data/lin.json`, `data/myspin.json` and `spec/reference.md` are generated. Change the extractor or the generator, not the output, and run `python tools/gen_reference.py` before committing.
- Add or update tests for code changes. Data tables should be covered by a consistency test.

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org/), subject line only, imperative mood, at most 72 characters.

```text
feat(tools): resolve optional tags in operation parameters
fix(ice): encode enums wider than 127 as short
docs(spec): document the access point credential reply
```

Types in use: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`.

## Reporting hardware results

Open an issue with the title `hardware: <bike> <year> <cluster size>` and include: software version shown on the cluster, phone model and app version, the exact operations and message ids you tried, and the outcome. Please do not paste credentials.
