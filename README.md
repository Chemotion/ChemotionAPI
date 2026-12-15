# Chemotion API Python Client

A modernized Python client for the [Chemotion ELN](https://chemotion.net/) REST/Grape API,
targeting **ELN v4** and validating element properties with **Pydantic v2**.

The FAIR `.eln` (RO-Crate) export and the offline ingester are **not** in this release.

## Key features

- **Full REST client for ELN v4** — collections and sharing; samples, reactions, wellplates,
  research plans, screens, cell lines, device descriptions, sequence-based macromolecule samples,
  vessels and LabIMotion generic elements/segments/datasets; analyses, attachments and image
  annotations; comments, private notes, versions, literature and user labels.
- **Workflows beyond single elements** — structure and advanced search, deletion and splitting,
  collection export/import (ZIP), sample import (SDF/CSV/XLSX), reports and table exports, the
  inbox, chemical inventory and safety data sheets, measurements, spectra processing, text
  templates, ELN-to-ELN transfer.
- **Administration** — users, groups, devices and data collectors, background jobs, feature
  switches, ontologies, LabIMotion templates and the LabIMotion Hub. `MISSING_FEATURES.md` tracks
  what the web UI offers and the client does not.
- **Pydantic v2 type safety** — element properties are validated and normalized on read and write.
- **Instance management CLI** — the `chemotion_api` command scaffolds and manages local
  dockerized Chemotion instances (start/stop, ports, backups).

## Requirements & installation

- Python **>= 3.14** (managed automatically by [uv](https://docs.astral.sh/uv/))
- **A Chemotion ELN v4 server.** ELN 3.x and older are *not* supported: v4 rewrote collections and
  sharing, renumbered share permission levels and removed the `/syncCollections` API, so there is
  no meaningful overlap. Connecting to an older instance raises `UnsupportedServerVersion` at
  `test_connection()`, before any credentials are sent.
  **For an ELN 3.1.x server, use the `312.x` release line instead.**
  The version scheme tracks the server: `401.x.y` ↔ ELN 4.0.x (from 4.0.1; 401.1.2 is tested
  against 4.0.2), `312.x.y` ↔ ELN 3.1.2.
- For development: [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/)
  (plus docker for the integration test stack).

Install from source (dependencies resolve from PyPI):

```bash
git clone <this repository> && cd chemotionapi

# for development (locked environment with all dependency groups)
uv sync --all-groups      # or: just sync

# as a plain library install
pip install .
```

The type of an uploaded file is guessed from its extension. To read it from the file's content
with libmagic instead, install the `magic` extra (`pip install '.[magic]'`, which needs the native
libmagic, see [docs/Examples.rst](docs/Examples.rst)) and set `CHEMOTION_API_LIBMAGIC=1`.

## Development tasks

Rules for code that talks to the ELN are in [CONTRIBUTING.md](CONTRIBUTING.md).

Everything is automated through [`just`](./justfile) — run `just` for the full list:

```bash
just sync               # create/refresh the locked virtualenv (uv)
just check              # lint + mypy + offline test suite (the local gate)
just test-integration   # integration suite against the self-contained docker ELN (local only; not run in CI)
just cov                # offline-suite coverage report (gated at 54%)
just docs               # build the Sphinx documentation
just schemas            # dump the LabIMotion JSON schemas from a live ELN
just stack-up           # start / stop / reset / watch the dockerized test ELN
just build              # build sdist + wheel
```

## Quickstart

Log in with an API token. Create one in the ELN under *Account & Profile* → *Account* →
*Authentication Token*; the ELN requires two-factor authentication for this. Logging in with a user name and password still works but is deprecated: it issues a
`FutureWarning`.

Connect and create a validated sample and reaction:

```python
from chemotion_api import Instance

with Instance("https://chemotion.dept.uni.de", token="chemtoken_...") as instance:
    project = instance.get_or_create_collection("My Synthesis Project")

    sample = project.new_sample_smiles("CCO")
    sample.name = "Ethanol Stock"
    sample.properties.purity = 0.998        # validated by Pydantic
    sample.save()

    reaction = project.new_reaction()
    reaction.name = "Oxidation of ethanol"
    reaction.starting_materials.append(sample)
    reaction.save()
```

## Dumping the JSON validation schemas

The client validates LabIMotion generic structures (element/segment/dataset klasses, layers,
fields, select options) against JSON Schemas that ship as Python modules under
`chemotion_api/labImotion/items/validation/schemas/`. To export every registered schema as
plain JSON — e.g. for external tooling, documentation, or diffing against a server release —
use the generic manager:

```python
from chemotion_api import Instance

with Instance("https://...", token="chemtoken_...") as instance:
    instance.generic_manager().write_all_validation_schemas()
```

Or, against the local test stack (credentials overridable via `ELN_URL`/`ELN_USER`/`ELN_PASS`):

```bash
just schemas
```

This writes one `<kind>/draft-01.json` per schema (element, segment, dataset, layer, field,
properties, select_option, …) into a `schemas/` directory under the **current working
directory**. The dump is a generated artifact — regenerate it on demand rather than committing
it (the repository gitignores `schemas/`). The copy under `tests/schemas/` is rewritten
automatically by the integration test suite.

## Command-line interface

The package installs a `chemotion_api` command for managing local dockerized Chemotion
instances (useful for development and testing):

```bash
chemotion_api --help    # scaffold, start/stop, configure ports, back up local instances
```

## MCP server

`chemotion_api mcp` runs a [Model Context Protocol](https://modelcontextprotocol.io) server on
stdio. Its tools take JSON arguments and return **Python source**, not data: the server never
contacts the ELN or runs anything. You run the returned snippet in a scope where `instance` is an
authenticated `chemotion_api.Instance`; it leaves its value in `result`.

```bash
pip install 'chemotion-api[mcp]'
chemotion_api mcp              # the 71 minimum tools
chemotion_api mcp --extended   # also the 29 extended tools (docs/mcp/extended_tools.json)
```

Supported versions: this is the 4.0.x line, tested against ELN 4.0.2 (version scheme in
[`CHANGELOG.md`](CHANGELOG.md)). Install the release that matches your ELN; each release publishes the
wheel with the `mcp` extra (Python 3.14, MCP SDK 2.x). From a checkout, `uv build` writes the sdist
and wheel to `dist/`, and `pip install 'chemotion_api[mcp] @ file:///path/to/chemotion_api-<version>-py3-none-any.whl'`
installs it.

Client configuration (Claude Code `.mcp.json`, Claude Desktop and most other clients use the same shape):

```json
{
  "mcpServers": {
    "chemotion-api": { "command": "chemotion_api", "args": ["mcp"] }
  }
}
```

Example: `get_reaction` with `{"id": 42}` returns

```python
# chemotion_api <installed version> · get_reaction (read)
result = instance.get_reaction(42)
```

To run a returned snippet, pass an authenticated `Instance` (see [Quickstart](#quickstart)) as `instance`
and read `result`:

```python
from chemotion_api import Instance

with Instance("https://chemotion.dept.uni.de", token="chemtoken_...") as instance:
    source = '''result = instance.get_reaction(42)'''  # the text a tool returned
    scope = {"instance": instance}
    exec(source, scope)
    print(scope["result"])
```

The snippet format and tool rules are in [`docs/mcp/contract.md`](docs/mcp/contract.md); the
roadmap is [`MCP_MILESTONES.md`](MCP_MILESTONES.md).

## Documentation

Sphinx documentation (API reference + guides) lives in [docs/](./docs). Read the Docs builds it
from `main` and publishes it at <https://chemotionapi.readthedocs.io/>; to build it locally:

```bash
just docs    # → docs/_build/html/index.html
```

For AI coding assistants, [skills/chemotion-api/](./skills/chemotion-api/SKILL.md) is a skill with
the common workflows and a signature reference (`references/api.md`).
It also ships in the installed package, matching its version, at
`chemotion_api/skills/chemotion-api/` (find it with
`python -c "import chemotion_api, pathlib; print(pathlib.Path(chemotion_api.__file__).parent / 'skills')"`).

## Testing

The default test run is offline and memory-safe; integration tests run against a
**self-contained seeded docker environment** — see [tests/README.md](./tests/README.md) and
[tests/test_config/README.md](./tests/test_config/README.md):

```bash
# offline suite (no server; CI runs `just check` = mypy + this, on 3.14)
just test

# integration suite: boots + seeds the dockerized ELN automatically (docker required)
just test-integration
```

## Project layout

| Path | Contents |
| --- | --- |
| `chemotion_api/` | The client package (elements, collections, LabIMotion, CLI). |
| `tests/test_config/` | Self-contained dockerized Chemotion + seeded database for integration tests. |
| `docs/` | Sphinx documentation. |

## References

- [Chemotion ELN](https://chemotion.net/)

## License

GNU Affero General Public License v3 — see [LICENSE](./LICENSE).
