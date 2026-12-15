# Changelog

The version scheme tracks the server: `401.x.y` ↔ ELN 4.0.x (from 4.0.1; 401.1.2 is tested
against 4.0.2), `312.x.y` ↔ ELN 3.1.2, `211.x.y` ↔ ELN 2.1.1.

## Unreleased

### Fixed

- A reaction's start and stop times are read and written day first, as the ELN stores them
  (`DD/MM/YYYY hh:mm:ss`): `17/11/2026 18:45:00` is 17 November. They were read month first, so
  a day above 12 did not parse and every save of the reaction deleted both times, and a day of
  12 or below had day and month swapped. A time left unchanged is saved back as exactly the text
  loaded; a stored text in another format stays a `str` in `properties` and is saved back
  unchanged instead of being deleted. A `date` is written as its midnight, and a text set in the
  ELN's format counts for the duration. Times saved by an earlier version of this client were
  written month first and now read (as in the ELN) with day and month swapped: check them (#72).
- A built-in element type the server's list (`/api/v1/generic_elements/klasses.json`) leaves
  out now has the ELN's label, description and icon (`Sample`, `ELN Sample`, `icon-sample`), not
  its name as label (`sample`), so it reads the same whether the server lists it or not (#71).
- `Admin.fetchUsers()` called `/api/v1/admin_user/listUsers/all.json`, which ELN 4.0.x answers
  with 404. It now reads `GET /api/v1/admin/users` and also returns the accounts it sorted into
  `users`, `admins`, `devices` and `groups` (ELN 4.0.2 lists every kind of account there).
- `Admin.create_person()` returned the record of the name search: no email, and the full name as
  the first name. It now loads the new account by id. A rejected account (the ELN answers `201`
  with an `error`) raises `ConnectionError`.
- `User.populate()` let the combined `name` overwrite `first_name` when the ELN sent `name` after
  `first_name`. A non-empty `first_name` now wins, whatever the key order.
- `User.populate()` turned every empty string (e.g. an empty `email`) into `{}`. It now stays `''`.
- Analysis files are uploaded in chunks of 100 MiB, as the web interface sends them, instead of
  5,000 bytes (a 16.8 MB file took 3,367 requests). `Instance(..., upload_chunk_size=...)` or the
  connection sets another size; `MAX_UPLOAD_SIZE` still applies when neither does. A server or
  proxy that refuses the first chunk as too large (`413`) gets the file in smaller chunks, down
  to 5,000 bytes, and the connection keeps the size it took (#95).
- The type of an upload comes from its extension; python-magic is used only with
  `CHEMOTION_API_LIBMAGIC=1`. Importing it could hang on Windows. The ELN stores the type it
  determines itself (#99).
- `Reaction.save()` recomputes equivalents and the yield only for a new reaction or after a
  stoichiometric change (a material added or removed, an amount, purity, density, molarity,
  coefficient, the reference, a molecular weight or gas data), as the web interface does. A
  text-only save rewrote the stored yield and cleared solvent equivalents.
  `save(update_equivalents=True/False)` decides it explicitly (#96).
- A saved, unchanged sample added to a reaction or a well is no longer saved first
  (`Sample.has_unsaved_changes()`); the ELN creates the split when the reaction is saved. `a + b`
  of two material lists is a plain list and writes nothing; `+=` still adds splits (#97).
- `dataset.attachments.add_file(path)` adds another file to a dataset instead of raising
  `NotImplementedError` (#100).
- Analyses added to a sample, reaction or research plan right after its first save were dropped
  on the next save; the element now takes its container from the create response (#106).
- `Reaction.scaled_copy` sets each material's coefficient from its source material (#106).

### Changed

- python-magic is no longer a dependency but the extra `chemotion-api[magic]`. With
  `CHEMOTION_API_LIBMAGIC=1` and python-magic missing, adding a file raises `ImportError` with the
  install hint (#106).

### MCP server (M1)

- `chemotion_api mcp` starts a stdio MCP server (optional extra `chemotion-api[mcp]`, MCP Python SDK
  2.x). Its tools return Python source to run with an authenticated `instance`; the server never
  contacts the ELN. Importing `chemotion_api` does not need the SDK.
- `chemotion_api.mcp.render.lit()` encodes user values as checked Python literals; the tool catalog
  (`chemotion_api.mcp.catalog`) validates arguments against closed JSON schemas.
- First tool: `get_reaction`.

### MCP server (M2): collections, records, search and annotations

- Tools `list_collections`, `get_collection`, `get_collection_graph`, `create_collection`,
  `update_collection`, `check_selection_rights`, `add_elements_to_collection`, `organize`,
  `list_elements`, `get_elements`, `create_elements`, `update_records`, `split_elements`,
  `search_elements`, `search_text`, `search_advanced`, `search_structure`,
  `find_similar_reactions`, `add_comment`, `add_literature`, `edit_notes`, `list_labels`.
- Client: `Collection.graph()` (the sample explorer graph), `Collection.check_selection_rights()`,
  `Collection.split_cell_lines()`, `Instance.search_elements()` and `Instance.find_by_code()`,
  `Instance.search_advanced()` for eight element types, `find_reactions_by_structure()` with a
  role filter; comments and literature on device descriptions, macromolecule samples and cell
  lines.

### MCP server (M3): samples, reactions and experiment records

- Tools `get_sample`, `update_sample`, `change_sample_structure`, `get_reaction` (now plain data),
  `remove_materials`, `calculate_stoichiometry`, `scale_reaction`, `get_research_plan`,
  `create_research_plan`, `edit_research_plan_body`, `list_table_layouts`, `get_wellplate`,
  `create_wellplate`, `assign_wells`, `remove_well_samples`, `edit_readout_titles`,
  `import_wellplate_spreadsheet`, `edit_screen_contents`, `design_experiments`,
  `create_variation_screen`, `edit_variation_rows`, `analyze_screen`, `reaction_series_table`.
- Fixed: the built-in element types are always known, also when the server's `klasses.json`
  leaves them out (#71; with the ELN's label, see Fixed above).
- Fixed: a reaction's product yield is capped at 100 % and solvents get an equivalent, as in the
  ELN; `Sample.max_amount`, gas TON and TOF.
- Fixed: setting a reaction's reference sample compared materials by id, so every unsaved material
  counted as the reference.
- `Reaction.scale_factor` and `Reaction.scaled_copy()`; research plan body editing
  (`add_sample`, `add_reaction`, `set_richtext`, `remove_entry`, `move_entry`, table row and
  column removal); wellplate `Well` objects, `readout_titles`, `well()` and `move_well()` (a swap);
  `chemotion_api.variations` (design, analysis and series tables of reaction variations), which
  raises `UnsupportedVariationsFormat` on the uuid variations format of newer ELN branches.

### MCP server (M4): analyses, files, reports and lab data

- Tools `get_analyses`, `create_analysis`, `update_analysis`, `delete_analysis`, `attach_files`,
  `record_files`, `get_spectrum`, `get_safety_data`, `save_safety_sheet`, `preview_import`,
  `create_report`, `list_reports`, `check_entries`, `summarize_work`.
- `AbstractElement.delete_dataset()`, `Analyses.spectrum_info()` (what the ELN stores about a
  spectrum, without ChemSpectra processing).
- `chemotion_api.imports.preview_sample_file()`: a local parse of an SDF, MOL, CSV or XLSX sample
  file with the ELN importer's row rules; writes nothing.
- `Instance.check_entries()` and `Instance.summarize_work()` (`chemotion_api.notebook`);
  `ElementSet.load_elements(filter_created_at=)`.

### MCP server (M5): LabIMotion and account

- Tools `list_element_klasses`, `get_account`, `update_account_settings`, `edit_affiliations`,
  `edit_group`, `list_notifications`, `update_notifications`, `list_text_templates`,
  `edit_text_template`.
- `User.add_affiliation()`, `update_affiliation()`, `delete_affiliation()`.
- `Instance.notifications()`, `notification_channels()`, `acknowledge_notifications()`,
  `set_channel_subscription()`. ELN 4.0.2 answers `GET /messages/channels_user` with an error;
  the client then lists the channels without the subscription state (`subscribed: None`).
- Fixed: `Group.users` and `Group.admins` were dropped when a group was loaded.

### MCP server (M6): operation discovery

- Tools `find_operation` (ranks the catalog's tools for a plain-language description and returns
  their names, effect classes and input schemas), `run_read_operation` and `run_write_operation`
  (return the same snippet as the named tool, byte for byte; a read runner refuses write tools and
  the write runner refuses read tools).
- `chemotion_api mcp --extended` also offers the tools marked `extended` (none yet; M8 adds them).

### MCP server (M7): coverage verification and local release

- Offline checks: the tool listing equals `docs/mcp/min_tools.json` (71 names); every minimum tool
  has a live test; every `calls` entry resolves to a real class method or data function; every
  tool's snippet (rendered from a minimal valid argument set) parses, reads only `instance`,
  assigns `result` and its `instance.<method>(...)` calls fit the client's signatures.
- Stdio tests of the server: discovery lists exactly the active tools, a schema error comes back
  as an error reply, replies are one text block; `--extended` lists the same set while no tool is
  extended.
- README: supported versions, `pip install 'chemotion-api[mcp]'`, the build command, client
  configuration and how to run a returned snippet with an authenticated `instance`.

### MCP server (M8): extended coverage

- 29 extended tools, offered only by `chemotion_api mcp --extended` and listed in
  `docs/mcp/extended_tools.json`:
  - administration (M8.1): `admin_users`, `admin_user_access`, `admin_groups`, `admin_devices`,
    `admin_system`, `admin_support_links`, `admin_ontologies`, `edit_predefined_text_templates`;
  - optional services (M8.2): `scifinder_search`, `predict_reaction`, `simulate_nmr`,
    `compute_tasks`, `sample_tasks`, `list_instruments`, `spectra_process`;
  - records, history and exchange (M8.3): `create_samples`, `create_reaction`,
    `edit_reaction_materials`, `list_solvents`, `locate_record`, `record_history`,
    `delete_records`, `delete_collection`, `import_samples`, `export_records`,
    `transfer_collection_zip`, `get_structure_image`, `download_file`, `share_collection`.
- Tools that write local files refuse an existing file; `overwrite` needs `confirm`.

## 403.0.1-rc.1 — `chemotion/main` rebuilt on the 401.1.2 line

`chemotion/main`, the line for unreleased ELN `main`, now carries everything on `main` up to
401.1.2: the milestones M0–M7 as ported and fixed there, the robustness work, the refusal of
changes the ELN would drop, Triethylamine and the one-reaction-per-sample guard. Where the two
lines had built the same feature differently, `main`'s API is kept.

### Removed: `chemotion/main` API that `main` built differently

Scripts written against earlier `chemotion/main` builds have to move to `main`'s API:

- **Collections:** `RootCollection.export_collections()` and `import_collections()`,
  `Collection.export()`, `chemotion_api.collection.export_collections()`. Use
  `Collection.export_zip()` and `Instance.import_zip()`.
- **Screens:** `add_wellplate()`, `remove_wellplate()`, `add_research_plan()`,
  `remove_research_plan()`, `new_research_plan()`. Edit `screen.wellplate_ids` and
  `screen.research_plan_ids`, then save the screen.
- **User labels:** `AbstractCollection.update_user_labels()`, `User.save_user_label()`.
- **SBMM samples:** the module `chemotion_api.elements.sbmm` (`SbmmSample`, `SbmmUpdateNotAllowed`,
  `load_macromolecule`, `search_macromolecules`, `macromolecule_attributes`, `request_change`),
  `Instance.get_macromolecule()`, `Instance.search_macromolecules()`. Use
  `chemotion_api.elements.sbmm_sample`.
- **Cell lines:** `CellLine.split()`, `copy()`, `attachments`, `material_id`, `clean_data()`;
  `chemotion_api.elements.cell_line.load_material()` and `material_names()`;
  `Instance.cell_line_materials()`.
- **Chemicals:** `AbstractElement.chemical`, `save_chemical()`, `attach_safety_sheet()`,
  `save_vendor_safety_sheet()`; `chemotion_api.chemicals.Chemical`, `load_chemical()`,
  `save_chemical()`. Safety sheets go through `attach_safety_sheet()` and
  `save_vendor_safety_sheet()` in `chemotion_api.chemicals`; `Chemical` is in
  `chemotion_api.elements.sample`.
- **Devices:** `Admin.add_device()`, `AdminMenu.create_device()` and `greate_device()`,
  `DeviceManager.create_new_device()` and `get_jwt_for_device()`, `Device.get_jwt()`. Use
  `Admin.create_device()`.
- **Device descriptions:** `ancestor_ids`, `download_analyses()`, `Instance.device_ontologies()`,
  `chemotion_api.elements.device_description.ontologies()`.

### Fixed (also missing on `main`)

- **Research plans:** every error path of the research-plan calls (drawing upload, metadata,
  table schemas) raised `NameError`, because `request_error` was not imported.
- **Unsaved collections:** `metadata()`, `save_metadata()`, `take_ownership()`, `gate_token()`,
  `register_gate()` and the transmit calls sent requests to `/collections/None/…`. They now raise
  `ValueError` first, as the split calls do.
- **Reports:** `create_report(wait=True)` could return an archive that was listed but not yet
  downloadable.
- **Compute tasks:** `submit_compute_task()` could return an earlier task of the sample instead of
  the new one.

### Test stack

- **p2d stays on this line:** `just stack-p2d-build`, `just stack-p2d`, `just stack-p2d-down`,
  `tests/test_config/p2d.sh` and `eln-ref.env`. `main` tests against tagged releases only.

## 401.1.2 — tested against ELN 4.0.2; Triethylamine; a sample is in a reaction only once

Tested against `complat/chemotion:eln-4.0.2` (digest-pinned; `/about` reports `v4.0.2`): the
integration suite, on a freshly seeded instance, **217 passed, 1 skipped, 0 failed**, the same
as on 4.0.1. The skip is `weighing_tasks`, which the test ELN does not enable. ELN 4.0.2 changed
no route, parameter or entity field, so 401.1.1 works against it unchanged apart from the
solvent below.

### Added

- **Triethylamine** in the solvent list (SMILES `CCN(CC)CC`, density 0.726), as ELN 4.0.2 added
  it (ComPlat/chemotion_ELN#3710). `collection.new_solvent('Triethylamine')` now works.

### Changed

- **Adding a sample the reaction already holds raises `ValueError`**, in any role and through
  every way of adding one (`append`, `insert`, `append_no_split`, item assignment); the message
  names the role it is already in. The ELN keeps one link per sample, so the second entry was
  dropped on save without an error: the same sample as starting material and reactant came
  back as a reactant only, and a solvent appended twice came back once. To move a sample to
  another role, remove it from the first list. A sample of another reaction is still accepted
  (see below).

### Note for servers upgraded to 4.0.2

- **A sample belongs to at most one reaction** (ComPlat/chemotion_ELN#3646). The upgrade
  migration repairs links that an earlier save had moved and then splits every sample that is
  still used by several reactions: the earliest reaction keeps the sample, every other reaction
  gets a new split of it, with a new id. A script that keeps sample ids from before the upgrade
  should look them up again through their reaction.
- Adding a sample that another reaction already uses (`append_no_split`, or a solvent, which
  `solvents.append` adds as it is) does not move the link: the reaction you save gets a split
  of the sample, with a new id, and the other reaction keeps the original. The ELN has done this
  since 4.0.1; checked live on 4.0.2, where no error is raised.

## 401.1.1 — the AI-assistant skill ships in the package

### Changed

- **The skill covers 401.1.0**: refused requests raise `ChemotionRejectedError`, amounts that are
  missing or cannot be converted answer `None`, and the changes the ELN would drop are refused.
- **The wheel now contains the skill** at `chemotion_api/skills/chemotion-api/` (`SKILL.md` and
  `references/api.md`), so an installed package carries the skill that matches its version.
  No code changes.

## 401.1.0 — changes the ELN would drop are refused

### Changed

- **Changes the ELN would not store are refused.** The ELN keeps only the fields a route declares
  and drops the rest without an error. Changing a sample's place in a reaction (`reference`,
  `coefficient`, `waste`, …) and then calling `sample.save()` raises `ValueError`; save the reaction
  instead. Changing a saved sample's short label, or a reaction's RInChI, raises `ValueError`.
- **New elements start from the ELN editor's own defaults**, so one created through the client
  matches one created in the web interface: samples, reactions, wellplates, research plans,
  device descriptions and SBMM samples gained the fields the editor sets.

### Fixed

- A file queued on an element that was not loaded yet, such as a sample of a wellplate, was dropped,
  and so was a segment edit. Segments, analyses and attachments now load the full record first.
- Display units (`metrics`) set on a new sample were lost: the create route does not take them, so
  the client now sends them again after creating the sample.
- A SciFinder-n search that failed on the provider's side (a timeout, a bad structure) raised
  `PermissionError` as if the credential were missing; it now raises `ConnectionError`. Only the
  ELN's "token missing or expired" answer is a `PermissionError`.
- A collection export that times out names the notifications that did arrive, so a change in the
  ELN's wording does not look like a job that never finished. A failed export is recognised by the
  notification's channel, so a collection label that reads like a failure is not taken for one.
- `Sample.mol` raised `TypeError` on a sample whose amount was never entered, while `gram` answered
  `None` and `liter` NaN. The three now all answer `None` when there is no amount or it cannot be
  converted (no molecular weight, no density or molarity). Setting an amount in equivalents when
  the reference sample has no amount in mol raises `ValueError` instead of `TypeError`.

### Also

- `Collection.export_zip()` notes that the ELN also emails you when the export is ready.
- `CONTRIBUTING.md` lists the rules for code that talks to the ELN, and the sample and reaction
  pages say which fields only `reaction.save()` stores.

## 🚨 401.0.0 — Chemotion ELN v4 only, verified against a released server

**Breaking: this release supports ELN v4 exclusively.** ELN 3.x and older are not supported and
cannot be, in any meaningful sense — v4 rewrote collections and sharing from the ground up.
**Stay on the `312.x` line for an ELN 3.1.x server.**

This is the **first release of the 4xx line**; no `400.x` was ever tagged.

**It is also the first release verified against a published ELN v4 image rather than a release
candidate.** Until 2026-11-10 the only v4 container was a rolling `next-release` tag, so earlier
work could only claim alignment "by source inspection". ComPlat now publishes immutable
per-release images, and this client is tested against `complat/chemotion:eln-4.0.1`
(digest-pinned; `/about` reports `v4.0.1-0-g84f58f4`): the integration suite, on a freshly seeded
instance, **106 passed, 0 skipped, 0 failed**.

**`.eln` / RO-Crate export is not in this release.**

### Changed: a success reply that reports a failure now raises

The ELN answers some refused requests with a success status and the reason in the body:
`{"errors": …}`, `{"error": …}` or `{"success": false}`. A method that checked only the status code
read these as success. The connection now checks every JSON reply and raises
`ChemotionRejectedError`, with the server's reason in its message and the decoded reply in `body`.
It is a `ConnectionError` and a `ValueError` as well, so existing handlers keep catching it. Empty
values (`{"error": 0}`, `{"errors": []}`) count as success. 312.1.0 does the same.

### Deprecated: logging in with a user name and password

`Instance.login(user, password)` and `Instance(url, username=..., password=...)` still log in, but
issue a `FutureWarning`: password login is deprecated. Create an API
token in the ELN (*Account & Profile* → *Account* → *Authentication Token*; the ELN requires
two-factor authentication for this) and use
`Instance.login_token(token)`, or the new `Instance(url, token=...)`. Giving a token together
with a user name or password raises `ValueError`.

### Removed: three device methods that never worked

Each posted to a route no Chemotion release serves, so every call raised `ConnectionError` on a
404:

| Removed | Called |
|---|---|
| `DeviceManager.get_jwt_for_device()` | `GET /api/v1/devices/remote/jwt/:id` |
| `DeviceManager.create_new_device()` | `POST /api/v1/devices/remote/create` |
| `Device.get_jwt()` | (via `get_jwt_for_device`) |

Checked against ELN 3.1.1, 3.1.2, 3.1.3, 4.0.0 and 4.0.1: the `devices/remote` namespace exists in
none of them, and appears in no version of the server's own Swagger document.

Neither could be repaired in place. There is no device-JWT route in any release. And
`POST /api/v1/devices` describes an *instrument* — `title`, `code`, `types`, `samples` — not the
device-*user* these methods took, so pointing them at it would have changed what they mean.

**Use `Admin.create_device()`** — but note its signature changed in this release, because it was
broken too:

```python
admin = instance.get_user()                         # an Admin, when logged in as one
device = admin.create_device("Device Name", "ABC")  # was (first_name, last_name, abbreviation)
```

It posted to `/api/v1/admin/group_device/create` with `rootType: 'Device'`, supplying
`first_name`/`last_name`. But `Device` has `validates :name, presence: true` — since at least ELN
3.1.2 — and that endpoint declares no `name` parameter, so Grape's `declared` dropped any attempt
to pass one. **Every call failed** with `Validation failed: Name Please enter a name`. It now
posts to `/api/v1/admin_devices`, which takes `name` and `name_abbreviation` (plus optional
`email` and `serial_number`).

`Admin.create_group()` is unaffected and still uses the group endpoint: groups carry no such
validation.

It also raises on a rejected create. The device endpoint answers a duplicate `name_abbreviation`
with **`201` and an `errors` body** — plural, where the group endpoint uses `error` — so checking
the status code, or only the singular key, reads a failure as a success.

There is no replacement for `get_jwt_for_device()` / `Device.get_jwt()`, because the server offers
none.

`DeviceManager` itself remains: `add_users_to_group()` and `add_users_to_group_by_id()` use
`PUT /api/v1/admin/group_device/update/:id`, which is real and unaffected.

`docs/Admin.rst` showed device creation and listing on `DeviceManager`; both are on `Admin`, and
the page is corrected.

### Fixed: `get_generic_by_name()` could return an element of the wrong type ([#14])

Asking for one generic type and passing the id of another returned the other element, silently:

```python
instance.get_generic_by_name("elyte", 2).klass_name   # -> "ecell"
```

The name was only checked against the list of types the server knows; it never constrained the
lookup. The server resolves a generic element **by id alone**, so the id decided what came back
and the caller got an object of the wrong type with nothing to indicate it. Both methods now
verify the element's `klass_name` and raise `ValueError` naming both types.

`get_generic_by_label()` delegated to the same path and had the same bug, as the report suspected.

Reported by **@SebaWitt** against 312.0 / ELN 3.1.2, and confirmed still present on ELN v4.0.1.

[#14]: https://github.com/Chemotion/chemotionapi/issues/14

### Transport: reads are retried, writes are not, credentials stay on your server

Prompted by a downstream consumer that had to subclass `Connection` and override a private method
to get both of these.

- **Reads are retried on a transport failure** — `GET`, `HEAD` and `OPTIONS`, three attempts by
  default with a 1s/2s backoff. Configurable per connection with
  `Connection(..., retries=n)`; `retries=1` switches it off.
- **Writes are never retried.** A `POST` or `PUT` that fails after the server received it would be
  applied twice on a second attempt, so the caller is told plainly that the write's fate is
  unknown instead of risking a duplicate. This holds whatever `retries` is set to.
- Only *connection* failures are retried — a dropped connection, or a timeout while connecting. An HTTP
  error status is a considered answer from the server and is returned to the caller untouched.
  Certificate and proxy errors are not retried either: they are configuration, and fail the same
  way every time.
- A read timeout is not retried: the server may still be working, and the timeout is long on
  purpose. It raises `requests.Timeout` at once, as before.
- **An expired login token is refused before it is sent**, with `TokenExpiredError` (a
  `PermissionError`) saying when it expired and how to log in again. The check reads the JWT's own
  `exp` claim; Chemotion tokens last six months. A `401` from the server is deliberately *not*
  treated as "log in again": the server answers `401` for ordinary permission denials too. Public
  routes are exempt, so logging in again with an expired token still set works.
- **A request whose URL is not on this connection's host is now refused.** Every request carries
  the bearer token, so a URL pointing elsewhere would hand over the session. Relative paths —
  which is everything this client issues itself — are unaffected; this guards a caller that
  passes an absolute URL, such as one the server supplied for a download or thumbnail. Host case
  and default ports are not significant: `https://ELN.example.org:443` is the same origin as
  `https://eln.example.org`.

### `Sample.gas_type` no longer makes a request or changes anything

Reading it used to load the sample's linked reaction and, when there was none, write
`GasType.OFF` back. So reading one property issued a request *and* mutated the sample — and it
raised whenever the linked reaction held a field this client could not parse, an error with no
relation to the value being read.

It still reads as `GasType.OFF` for a sample that belongs to no reaction, but decides that from
the sample's own data — a reaction object attached to it, or a reaction id in its tag — and
leaves the stored value alone. To change the stored value, use `set_gas_type()`.

### Changed: `Sample.vessel_size` is a volume in ml

It returned the reaction's stored `{'amount': 10, 'unit': 'ml'}` mapping. Both of its consumers —
the gas amount conversions and the gas-product equivalent — do arithmetic with it, so a gas
calculation on a reaction loaded from the server divided a mapping by a molecular weight. It now
returns a float in millilitres (a `'l'` unit is scaled), or `None` when there is no vessel size.
`reaction.properties['vessel_size']` is unchanged: still the `{amount, unit}` mapping.

### Aligned with ELN v4.0.1

- **LabIMotion 2.3.4** (ELN v4.0.1 ships it; v4.0.0 shipped 2.3.2). Its klass payloads carry a new
  `metadata_release` field — the metadata a release was cut with, kept apart from the klass's own
  `metadata`, which follows every save including drafts. The bundled schemas declare it.
  It is **declared, not tolerated**: the schemas keep `additionalProperties: False`, which is what
  turns an unannounced server field into a visible failure instead of silence.
- The unit and field-type tables are confirmed in sync: `units.rb` is byte-identical between gem
  2.3.0 and 2.3.4, so the hand-maintained mirror needed no change (65 unit types).
- Routes removed in v4.0.1 — `device_api.rb`, `devices_analysis_api.rb`, `icon_nmr_api.rb` and five
  `chemspectra` endpoints — are **not called by this client**, verified rather than assumed.
- Server fields added in v4.0.1 (`attachment.root_id`, `reaction_sbmm_material.parent_id`) are read
  leniently and need no change here.

### Version gate

- `Instance.test_connection()` now refuses any server whose major version is not 4, raising
  `UnsupportedServerVersion` and naming both the detected version and the release line to use
  instead. The check reads `/about`, which is unauthenticated, so it fires **before** credentials
  are sent.
- `login()` and `login_token()` apply the same check, so `Instance(url).login(...)` refuses an
  unsupported server before sending the password. The result is cached per connection; after
  `test_connection()` it costs no further request.
- Version parsing no longer degrades silently. It previously fell back to the literal string
  `'TEST'`, which then appeared in every built-in element's JSON-LD `@type` IRI with no error.
- Built-in `@type` IRIs now carry `major.minor` (`chemotion:type/sample/4.0`). Deployments track
  dated release candidates, so a patch-level segment made an unchanged element's semantic type
  churn on every server rebuild.

### Collections and sharing (the bulk of the v4 delta)

- **Elements shared with you below the full detail level now load.** The server sends them with
  `is_restricted: true` and the string `'***'` in place of each withheld field — numbers and
  booleans included — and the client used to fail parsing them, so a recipient could not even list
  the collection's samples. Withheld fields now read as `chemotion_api.utils.withheld.WITHHELD`, a
  sentinel that is neither `None` nor a number: test for it with `value is WITHHELD`; using it as a
  number (or adding, multiplying, comparing it) raises `WithheldValueError`, a `PermissionError`.
  It is a `str` whose text is `'***'`, the server's own mask, so `json_data` still serialises
  exactly as the server sent it (`json.dumps`, `str()`, f-strings). Consequently
  `WITHHELD == '***'` is true and `isinstance(WITHHELD, str)` too — check identity, not equality. `element.is_restricted` says whether this applies, and `save()` on such an
  element raises `PermissionError`, since it would write placeholders over the real values.

- `GET /collections/roots.json` is gone — it now answers **400 `id is invalid`**, because v4 routes
  it to `/collections/:id` whose id pattern rejects `"roots.json"`. Replaced by
  `GET /api/v1/collections/`, which returns `{own, shared_with_me}` as flat lists; the tree is
  rebuilt from each entry's `ancestry` materialized path.
- `PATCH /collections` (whole tree + `deleted_ids`, now 405) is split into per-collection
  `POST`/`DELETE` plus `PUT /collections/bulk_update_own_collections`.
- The entire `/syncCollections` namespace is removed (a genuine 404). Collections shared with you
  arrive in `shared_with_me` from the same listing, so no extra request is made.
- Sharing moves to `/api/v1/collection_shares`. `user_ids` is now a flat list of integers (it was a
  list of `{value: …}` hashes), and the create endpoint's per-type detail levels grew from five to
  nine. Only one of the nine is a *rename* — `research_plan_detail_level` → `researchplan_detail_level`;
  `celllinesample` and `sequencebasedmacromoleculesample` are newly exposed (they already carried
  those spellings in the old `sync_collections_users` table).
- **`SyncPermission` is replaced by `CollectionSharePermission`, and the same integer now grants a
  different permission.** The ladder still runs 0-5 — nothing was renumbered — but the capabilities
  were **reassigned to different levels**: share administration moved from 2 to 4
  (`ManageShares`), and adding/importing elements moved from 4 to 2 (`AddElements`). Level 3 stayed
  put (`Delete` → `RemoveElements`). Port call sites **by name, not by number**.
- `PUT /collections/elements` (the single-call "move elements between collections" verb) was removed
  server-side. The replacement is the `POST` / `DELETE /api/v1/collection_elements` pair — i.e.
  add-then-remove, as two calls. `Collection.assign_elements()`, `remove_elements()` and
  `move_elements()` use this pair (below).

### LabIMotion 2.3

- The bundled validation schemas accept LabIMotion 2.3 klass payloads: all 49 generic klasses on the
  reference instance validate, where previously none did. New optional keys (`metadata`,
  `placeholder`, `ontology`, `hasOwnRow`, `condition`, `desc`, `released_at`, `_checksum`, `is_new`),
  `eln.current_revision` corrected from `number` to a string, and `cols: 1` accepted.
- Layer-key and option-set-name regexes were dropped: real templates use names they rejected
  (trailing digits, spaces). Requirements were relaxed only where the server genuinely omits a
  field — audited against every klass rather than loosened wholesale.

### LabIMotion: surviving klasses the client does not fully understand

- **One unparseable klass no longer takes the whole generic API down.** `load_all()` skips it with a
  warning naming it; before, every accessor (`get_element`/`get_segment`/`get_dataset`) routed
  through it and raised — so a single legacy klass made `generic_manager()` return nothing usable,
  including for klasses that parse perfectly. On a real instance this was 5 of 29 klasses failing
  and taking the other 24 with them.
- **Parsing a server payload no longer inherits user-assignment strictness.** `BaseField._parse_json`
  assigns through the property setters, which validate — right for user code, wrong for parsing, and
  it made values the server is perfectly happy with unreadable here. A rejected value is now kept
  verbatim and reported once. This is also what makes the unit-table leniency below actually work on
  the real parse path.
- `FieldType` gains `select-multi` (which the server emits but the gem deliberately does not declare)
  plus `date`, `wf-next`, `sys-reaction`, `drag`, `drag_reaction`. Unmodelled types are kept opaque
  and round-trippable rather than fatal.
- The unit table is re-synced with the gem: it was 25 of 65 unit types behind, so a klass using
  `kg`, `kWh`, `mpa`, or a `mass_flow` field raised on load. `scripts/sync_labimotion_units.py`
  regenerates or checks it from rubygems; a `.gem` is a plain tar, so this needs no Ruby toolchain.
- Five real failing klasses are committed as fixtures, because the seeded test stack's klasses are
  too clean to reproduce any of this — the integration suite stayed green over a dead feature area.

### User labels (helpdesk #501526)

- `Instance.get_user_labels()` returns the id-to-title map that reading `user_labels` off an element
  never provided, and `AbstractElement.user_labels_resolved` turns an element's bare ids into
  titles. The label list is fetched **once per connection**, so resolving across 500 samples is one
  request; the cache is dropped on every bearer-token change, since serving one user's private
  labels to another after a re-login would be a cross-user leak rather than mere staleness.
- A label owned by another user resolves to a placeholder carrying only the id — never an error.
- `Instance.save_user_label(label)` creates a label or updates one of yours. The server overwrites
  every field a request leaves out, so the whole label is always sent. Labels are put on an element
  through `properties['user_labels']` (a list of ids) and `save()`; for reactions, labels set this
  way used to be dropped on save, and reaction `properties` had no `user_labels` key.

### Caught up with ELN v4.0.0

Two things were **broken against the released server** and are fixed:

- **Groups.** `POST /groups/create` and `PUT /groups/upd/:id` no longer exist; the endpoints moved
  into a new `group_api.rb` with flat params and REST sub-resources. `Person.create_group()` and
  `Group.add_users()` are retargeted, and the previously unwrapped operations are now available:
  `Group.remove_users()`, `promote_admin()`, `demote_admin()`, `delete()`, and
  `Person.get_groups()`. Failures map to `PermissionError` (401) and `ValueError` (404/422)
  instead of a blanket `ConnectionError`.
- **Wellplate dimensions.** v4 removed `width`/`height` from the ordinary wellplate `PUT`, so
  assigning them and calling `save()` was a **silent no-op**. Use the new
  `Wellplate.resize(width, height)`. Growing always works; shrinking is refused when a well that
  would fall outside the new grid still holds data, and the server names the blocking positions.

New surface:

- **Every built-in element type validates its properties.** Wellplates, research plans, screens and
  device descriptions now have pydantic models, as samples and reactions did. Each
  `properties[...] = …` write is validated for that field alone. A value from the server that
  does not fit is kept as sent, with a warning, so the element still loads.
- **Rich-text helpers.** Reaction `description`/`observation` and wellplate/screen `description`
  are Quill deltas, the ELN editor's format. New public `chemotion_api.quill_to_text()` flattens
  one to text and `chemotion_api.text_to_quill()` builds one from text (the shape the ELN creates
  itself). Writing these properties accepts a plain string (stored via `text_to_quill`), a
  well-formed delta, formatting included, or `None`, which clears the field; anything else now
  raises `ValueError` at assignment rather than at save.

- **Screens.** `Collection.get_screens()` / `new_screen()`, `Instance.get_screen()`. The linked
  wellplates and research plans are id lists (`wellplate_ids`, `research_plan_ids`) that a save
  sends as the new links; `wellplates` / `research_plans` load them.
- **Cell lines.** `Collection.get_cell_lines()` / `new_cell_line(material_name, source)`,
  `Instance.get_cell_line()`. The sample's own fields are in `properties`; the cell line itself —
  organism, tissue, growth medium and the rest, shared by every sample of it — is `material`.
  Every save sends the full material, so a sample-only edit never re-links it. The server ignores
  changes to a material someone else created while reporting success; the client checks and
  raises `PermissionError` instead.
- **Moving elements between collections** now covers wellplates, screens, device descriptions,
  cell lines, SBMM samples and generic elements, each verified against ELN v4.0.1.
- Saving an element no longer sends an empty attachment-upload request when no file is queued.
- **A molecule assigned to a sample from a listing is kept.** Setting `sample.molecule` on a
  sample obtained by iterating a collection loaded the sample's full record afterwards, which
  replaced the new molecule with the stored one.
- **Loading a reaction and saving it no longer clears its reference material.** Each material
  fetched its own sample record, which lacks the fields of its link to the reaction (reference,
  equivalent, coefficient, position), and the save wrote those back as empty. Materials of a loaded
  reaction now keep the reaction's complete data, and a material that does reload reads its
  reaction's record rather than `/samples/:id`.
- **`Collection.parent`** (read-only; `None` for a root) and **`element.is_loaded`** (whether the full
  record has been fetched) are public.
- **`ElementSet.page = n` works before anything is loaded**, and a page that does not exist raises
  `IndexError`. It used to compare `n` with a page count that is only known after a first load, so
  every page but the first was refused — silently, the set staying where it was.
- **A variation created through the client is fully editable in the ELN.** Starting materials and
  reactants get the `concentration` entry ELN v4 expects; without it the web UI showed that
  concentration as not editable.
- **SBMM samples** (sequence-based macromolecules). `Collection.get_sbmm_samples()` /
  `new_sbmm_sample(uniprot='P69905')`, `Instance.get_sbmm_sample()`. Quantities are
  `{'value', 'unit'}` pairs in `properties`; the protein is readable as `macromolecule`.
  Limitations: a new sample's protein is chosen by UniProt accession only, and a sample's protein
  is read-only. If these affect you, please open an issue.
- **Device descriptions.** `Collection.get_device_descriptions()` / `new_device_description()`,
  `Instance.get_device_description()`. A `DeviceDescription` reads and saves its fields through
  `properties` (fields it does not model survive a save) and exposes its ontology annotations as
  `ontology_terms()`. A create the server rejects raises `ValueError` (the route answers `201`
  with an `errors` body). Previously the type fell through to the generic-element endpoint and
  listed as empty. A built-in type the client does not model raises a `TypeError` naming the
  type.

- **`Collection.assign_elements()` / `remove_elements()` / `move_elements()`** — put an element in
  another collection, take it out, or both. `move_elements()` is **not atomic**: v4 has no move
  endpoint, so it adds and then removes, and returns the ids of anything left in both. A sample
  belonging to a reaction or wellplate still in the collection cannot be removed alone — v4
  reports that as **200 with `locked_sample_ids`**, a 2xx that is not success. Covers every
  element type the client models.
- **`Collection.update_share()`** — edit one share, and the only route accepting
  `include_new_subcollections`, which cascades into sub-collections *not previously shared*. That
  grants access rather than adjusting it, so it is off by default and refused without
  `apply_to_subcollections`. Note `share()` now **sends mail**: v4 added a share notifier.
- **`element.can_update`** and **`attachment.previewable`** — read-only server hints. `None` means
  the server did not say, which is not `False`.
- **`reaction.properties['concentration_mode']`** — replaces the `use_reaction_volume` boolean,
  whose two values could not express `combined`.
- **`sample.molecule.molecular_weight`** — molecule fields are readable as attributes.
- **Chemical inventory.** `Sample.get_chemical()` returns the sample's inventory and safety record
  (a `Chemical`); when there is none yet, saving it creates one.
- **Molecule names.** `MoleculeManager.get_names(molecule_id)` lists the names a molecule is known
  by and `add_name(molecule_id, name)` adds one (surrounding whitespace is dropped, and a `;` is
  refused, because the ELN splits names there). `Sample.molecule_name_id` chooses which of them a
  sample shows.
- **The server's own collection export and import.** `Collection.export_zip(destination)` waits
  for the ELN to build its export archive and saves it; `Instance.import_zip(path)` imports such an
  archive and returns the collections it created. This is Chemotion's native format, not `.eln`.
- `Collection.load_collection()` / `load_sync_collection()` take an optional listing to reuse;
  called alone, each fetches afresh instead of sharing a cached listing.

Fixes to existing behaviour:

- `create_molecule_by_smiles()` no longer defaults `density` to `0.0` and write it back, which
  silently replaced the server's real density for every caller that omitted one. An unresolvable
  SMILES now raises instead of producing an empty molecule that fails later with a 500.
- Products can be expressed in **mol** (gas products excepted — their amount is derived).
- `append_no_split()` now binds the sample to the reaction (role, position, amount) as the
  splitting path does; it previously added a detached sample and saved it that way.
- A missing reference amount yields `equivalent = None` instead of raising out of a getter, and a
  failed equivalent update is logged rather than silently swallowed.
- Unknown solvent names suggest near matches.
- `reaction.properties['vessel_size'] = 200` (or `'200'`) sets the amount and keeps the unit. It
  used to store the bare number, which the server does not accept in place of `{amount, unit}`.
  A mapping without a unit keeps the current unit too, and a reaction stored with a bare number
  loads, reading it as ml.
- Joining collection paths no longer drops the segments after an absolute one:
  `'a', '/b', 'c', 'd'` now gives `/b/c/d`.
- **Search:** a search on a field the collection's detail level
  hides now raises `PermissionError`; it used to return an empty result.
- **Listing elements** no longer fetches each element's full record; it is fetched when you first
  read data the listing did not carry.
- **Adding materials to a reaction** recomputes only the equivalents the change affects, about ten
  times faster for a reaction with 60 materials.
- **Research plans** with an empty text block, a deleted or unreadable linked sample or reaction,
  or a missing image load and save. Image zoom and a table's collapsed state survive a save.
- **Inbox:** with exactly 20, 40, … sender boxes, every box appeared twice. `Inbox.upload()`
  closes its file and raises when the server refuses the upload.
- **Command line:** `insert-dataset` never inserted anything; it does now, and fails loudly.
  `new` works for a directory that does not exist yet. Image versions match exactly (`1.2` no
  longer matches `1.1.2`).
- **LabIMotion field conditions** are validated; a typo in the schema meant they never were.
- `Molecule['missing']` raises `KeyError`, so `in` and `.get(default)` behave. A wellplate cannot
  be resized to 0, which the server refuses. Attachments are sized without reading the file into
  memory.
- Richer request errors (`ChemotionRequestError`, `ChemotionServerError`) carry the status, method,
  URL and a readable snippet instead of an entire HTML error page. They also subclass the builtin
  `ConnectionError`, so existing `except ConnectionError` handlers keep working.

This release depends only on `requests`, `python-dateutil`, `python-magic`, `click`, `jinja2`,
`pyyaml`, `jsonschema` and `pydantic`. It does not pull in an RDF stack.

