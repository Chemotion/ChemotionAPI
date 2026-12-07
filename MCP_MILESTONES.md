# Chemotion MCP roadmap

Build a local MCP server in Python, inside the `chemotion_api` package in this repository, next to the client it generates calls for. Every successful tool call returns Python source as text. The server validates inputs and renders source without executing it, contacting Chemotion, or opening files referenced by the snippet. Connection and login are caller setup. The caller creates and authenticates a `chemotion_api.Instance` and makes it available as `instance` in the Python scope. Generated snippets start from that object and can import supporting types. The caller runs each snippet, and its effects happen when it runs: the server has no approval step.

The tools depend on the client version: a snippet calls the methods, arguments and return shapes of one `chemotion_api` release line. The server therefore lives on each client line's branch (`release/40x.x`, `chemotion/main`, and any other supported line) and is released with that line's tags, so a server and the client it targets always come from the same commit. It ships in the same wheel, as an optional extra (`chemotion-api[mcp]`, which adds the MCP SDK) with a `chemotion_api mcp` command, so installing a client release installs the matching server.

[The minimum tool list](docs/mcp/min_tools.json) defines 71 required tool names and their intended behavior. It had 84. The 13 tools whose descriptions assumed a server that executes inside the ELN (the `chemotion_mcp` gem) were removed, because a generated snippet cannot deliver their transactions, action ids, per-token decisions, upload and download URLs, agent markers or image and file replies (see Decisions).

The [Chemotion API skill](skills/chemotion-api/SKILL.md) and its [API reference](skills/chemotion-api/references/api.md) define the wider coverage target. The release covers the 71 minimum tools (M0–M7). Documented methods beyond them are extended coverage (M8) and do not block the release. A tool may cover several related methods when its inputs let callers select each operation explicitly.

Use existing `chemotion_api` methods wherever they provide the required behavior. When an operation is missing, extend the Python client, document and test the new method, and have the MCP tool generate a call to it. Each feature work package owns its Python client additions; they land on the same branch as the tool that uses them.

Each milestone is developed on its branch and merged into `feature/mcp` through a PR. The snippet and tool contract is [`docs/mcp/contract.md`](docs/mcp/contract.md), the tool-to-client mapping [`docs/mcp/inventory.md`](docs/mcp/inventory.md).

| Milestone | Branch | State | PR |
|---|---|---|---|
| M0 Decisions, coverage inventory and snippet contract | `mcp/coverage-contract` | Done | #79 |
| M1 Local Python server and safe source rendering | `mcp/stdio-server` | Done | #80 |
| M2 Collections, records, search and annotations | `mcp/collections-and-records` | Done | #81 |
| M3 Samples, reactions and experiment records | `mcp/experiment-records` | Done | #82 |
| M4 Analyses, files, reports and lab data | `mcp/files-and-lab-data` | Done | #84 |
| M5 LabIMotion and account | `mcp/labimotion-and-account` | Done | #83 |
| M6 Operation discovery | `mcp/operation-discovery` | Done | #85 |
| M7 Coverage verification and local release | `mcp/local-release` | Done | #86 |
| M8 Extended coverage | `mcp/extended-coverage` | Done | #87 |

## Decisions

- 2026-12-07: the 13 tools whose descriptions assumed execution inside the ELN are removed from the minimum list (84 → 71): `create_reaction`, `create_samples`, `update_reaction`, `edit_materials`, `import_samples` (one transaction), `get_action_status`, `search_agent_activity` (action ids), `describe_operation` (the token's decision), `request_upload`, `export_records` (server-issued URLs), `append_observation` (agent marker), `get_structure_image`, `get_file` (image or file replies). `list_reports`, `preview_import`, `run_read_operation` and `run_write_operation` were reworded so they do not refer to removed tools. The minimum list therefore has no tool that creates samples or reactions, edits a reaction's materials, imports samples, or exports records; their client methods are extended coverage (M8.3).
- 2026-12-07: a tool returns its snippet as text. The caller (an agent, or an app such as ChemAssistent) decides how to run it and may adapt it first.
- 2026-12-07: the server lives in `chemotionapi`, on each client line's branch, because the tools depend on the client version.
- 2026-12-07: the server is written in Python, inside the package (M0.2).

## M0 — Decisions, coverage inventory and snippet contract

**Description** — Settle the remaining decisions and map the required tools to the capabilities of the checked-in client.

### Work packages

- M0.1 Record the decisions above, and update `docs/mcp/min_tools.json` to match (done).
- M0.2 Language: Python, inside the package (decided). The server ships in the wheel, needs no second toolchain, and its tests check each generated call against the real signatures of the client on the same commit. Decide the package layout (for example `chemotion_api/mcp/`) and keep the MCP SDK an optional dependency, so the client's own install does not grow. (done)
- M0.3 Build a coverage inventory with the tool name, skill reference, Python receiver and method, input schema, expected output or effect, and owning work package. Record aliases and case-sensitive names explicitly. Mark each documented method as minimum (M1–M6) or extended (M8), and connection and login methods as caller setup. (done)
- M0.4 Name the supported ELN versions and client lines. The server is versioned with the client (same wheel); decide whether a snippet checks `chemotion_api.__version__` when it runs in a different environment from the server's. A tool that a line's client cannot serve is left out of that line's server. (done)
- M0.5 Verify the 71 descriptions against the Python API. Record gaps in behavior such as report jobs, and what `preview_import` shows now that no import tool follows it. Specify the Python client additions needed, including their input and output contracts, and assign them to the work package that will generate the call. The client has nothing yet for `check_entries` or `summarize_work` (`list_table_layouts` turned out to be served by `Instance.research_plan_table_schemas`, see the inventory). For computed results (`calculate_stoichiometry`, `scale_reaction`, `analyze_screen`, `reaction_series_table`), record reference values taken from the ELN, so that a drift from the ELN's formulas shows up in tests. (done)
- M0.6 Define the snippet convention (done: [`docs/mcp/contract.md`](docs/mcp/contract.md)):
  - `instance` is the supplied binding, and `result` holds the value of an operation that produces one. A snippet uses other names only for local helpers, such as loop variables. A second value (a sample and its reaction, for example) goes into `result` as a dict with named keys.
  - Saves, deletes, transfers and other immediate effects are explicit calls.
  - Images and files are written to a path the caller gives, or returned as bytes in `result`; each such tool states which.
  - Destructive tools (deletes, removals, transfers, admin changes) take a `confirm: true` input, required for each destructive action (the contract gives the rule for mixed tools), and the snippet repeats the effect in a comment above the call.
  - Tool descriptions document return values and effects.

**Acceptance criteria**
- Every one of the 71 tools has an inventory row with receiver, method, schema and owning work package; every documented method is marked minimum, extended or caller setup.
- Every client addition has a contract, an owning work package and the client lines it goes to.
- The language, the versioning scheme and the snippet convention are written down.

## M1 — Local Python server and safe source rendering

**Description** — Provide a runnable stdio MCP server and verify the source-only contract end to end.

### Work packages

- M1.1 Create the `chemotion_api mcp` stdio entry point with the official MCP Python SDK. Importing `chemotion_api` without the `mcp` extra must keep working. Register named tools with JSON input schemas, return one text content block containing Python source, and send diagnostics to stderr. (done)
- M1.2 Render Python from fixed templates and encode user data as Python literals. Cover quotes, multiline strings, Unicode, nested lists and objects, numbers, booleans, and nulls. Keep identifiers, imports, and call targets under server control. Never build source by formatting user strings into code: encode values (for example with `repr` on validated JSON types) and check every rendered literal with `ast.literal_eval` and every snippet with `ast.parse`. (done)
- M1.3 Add a first vertical slice using `get_reaction`: emit `result = instance.get_reaction(...)` after validating the reaction ID. Verify tool discovery and the returned snippet through a local MCP client. (`get_sample` fails on ELN 4.0.2, see issue #71; it follows in M3.1.) (done)
- M1.4 Add tests for schema validation, deterministic output, and code-like input that must stay inside a literal. Verify the server works without ELN credentials or network access, and that rendering never executes or imports user input. (done)
- M1.5 Run the slice's snippet against the test stack (`just stack-reset`, or `just stack-p2d` for an unreleased ELN) and check its result. This sets up the live check M7.4 extends to every tool. (done)

**Acceptance criteria**
- `get_reaction` is listed and callable through a local MCP client, and its snippet returns the reaction from the test stack.
- Hostile input (quotes, newlines, `__import__`, `"); instance.delete(…`) ends up inside one literal (tests).
- The server's tests run in CI next to the client's (`just check`).

## M2 — Collections, records, search, and annotations

**Description** — Cover core ELN browsing, record organization, and record-level metadata.

### Work packages

- M2.1 Implement `list_collections`, `get_collection`, `get_collection_graph`, `create_collection`, `update_collection`, `check_selection_rights`, `add_elements_to_collection`, and `organize`. Cover documented tree traversal, shared collections, sharing permissions, ownership, collection metadata, and deletion. (done)
- M2.2 Implement `list_elements`, `get_elements`, `create_elements`, `update_records`, and `split_elements`. Cover documented element types, lazy loading, pagination, and element lifecycle methods. (done)
- M2.3 Implement `search_elements`, `search_text`, `search_advanced`, `search_structure`, and `find_similar_reactions`. Cover search builders, lookup by label and ID, collection filters, and result limits. (done)
- M2.4 Implement `add_comment`, `add_literature`, `edit_notes`, and `list_labels`. Cover comments, private notes, literature, and applied labels. Version history and revert have no minimum tool and belong to M8. (done)

Notes from the implementation: generic elements are addressed as `type: "generic"` plus their klass name; `add_elements_to_collection` and `organize` take an optional source collection (default: All); `search_elements` uses the ELN's word index (approximate, includes associated records), and `search_text` runs one advanced search per text field; `get_collection_graph` needs the ELN's explorer feature (not on the 4.0.2 test stack, so it is tested offline only); `add_literature` by DOI needs outbound access from the ELN.

**Acceptance criteria**
- Each tool's snippet runs against the test stack with the documented result or effect; destructive tools refuse a call without `confirm: true`.
- Integration tests create their data in their own collection and leave the seed as it was.

## M3 — Samples, reactions, and experiment records

**Description** — Cover the sample and reaction work that needs no transaction, research plans, wellplates, screens and reaction variations.

### Work packages

- M3.1 Fix `get_sample` on ELN 4.0.2 (issue #71), then implement it, `update_sample`, and `change_sample_structure`. Cover documented amounts, units, molecule lookups, components, and stored structures. (done)
- M3.2 Implement `get_reaction` in full, `remove_materials`, `calculate_stoichiometry`, and `scale_reaction`. Check role and amount semantics and sample splitting. `scale_reaction` creates a reaction in several calls; its description states that a failure part-way leaves the records written up to that point. (done)
- M3.3 Implement `get_research_plan`, `create_research_plan`, `edit_research_plan_body`, and `list_table_layouts`. Cover documented body entries, tables and schemas, metadata, measurements, and structure uploads. (done)
- M3.4 Implement `get_wellplate`, `create_wellplate`, `assign_wells`, `remove_well_samples`, `edit_readout_titles`, `import_wellplate_spreadsheet`, and `edit_screen_contents`. Cover documented wellplate templates, layouts, and screen links. (done)
- M3.5 Implement `design_experiments`, `create_variation_screen`, `edit_variation_rows`, `analyze_screen`, and `reaction_series_table`. Cover documented reaction variation methods, and test the calculations against the reference values from M0.5. (done)

Notes from the implementation: moving a sample to another well is a swap with an occupied well (the ELN cannot clear a well, so a move into an empty one would leave the sample in both); `import_wellplate_spreadsheet` sets readouts, readout titles and sample molarity, not which sample sits in which well; `remove_well_samples` leaves the samples in no well, and the ELN then deletes them; the variations tools support the 4.0.x variations format.

**Acceptance criteria**
- As M2; computed results match the reference values from M0.5.
- `get_sample` works against ELN 4.0.2.

## M4 — Analyses, files, reports, and lab data

**Description** — Cover the ELN features that read or write analyses, files, lab data, and background jobs when the caller runs the snippet.

### Work packages

- M4.1 Implement `get_analyses`, `create_analysis`, `update_analysis`, `delete_analysis`, `attach_files`, and `record_files`. Cover dataset methods, the inbox, attachment previews, and annotations. Treat file paths as paths in the caller's Python environment. (done)
- M4.2 Implement `get_spectrum`, `get_safety_data`, and `save_safety_sheet`. Cover documented ChemSpectra operations, chemical inventory, and safety-sheet lookup, download, and attachment. (done)
- M4.3 Implement `preview_import`, `create_report`, and `list_reports`. Cover report archives, polling, and converter profiles. `preview_import` writes nothing, and a queued report is distinct from a ready one. (done)
- M4.4 Implement `check_entries` and `summarize_work`, with the client additions M0.5 specified. Document selection rules, which fields and time ranges are checked, and what the snippet assigns to `result`. (done)

Notes from the implementation: `record_files` covers the types whose Attachments tab the ELN lists (wellplate, research plan, device description, macromolecule sample, generic elements); the inbox has no minimum tool (assigning an inbox file creates a new analysis); `save_safety_sheet` from a vendor needs the product found by the ELN's vendor lookup, which has no tool; `preview_import` cannot know what the server resolves (structures, CAS); a report is queued and `list_reports` downloads it once it is ready.

**Acceptance criteria**
- As M2; files a snippet writes land at the path the caller gave.

## M5 — LabIMotion and account

**Description** — Cover the documented templates and the user's own account through the same instance binding.

### Work packages

- M5.1 Implement `list_element_klasses` and cover LabIMotion element, segment, and dataset templates. Include documented field and layer authoring, validation, revisions, releases, hub operations, generic variations, MTT requests, and ontology lookup. (done)
- M5.2 Implement `get_account`, `update_account_settings`, `edit_affiliations`, `edit_group`, `list_notifications`, `update_notifications`, `list_text_templates`, and `edit_text_template`. Cover documented profile, personal templates, structure editor settings, account security, and inventory settings. (done)

Notes from the implementation: M5.1 has one minimum tool, `list_element_klasses`; the template authoring methods the client has (klass creation and upload, layers and fields, save/validate/release, revisions, the Hub, ontology terms, MTT, generic variations) have no minimum tool and are candidates for M8. Listing notifications lets the ELN mark silent and channel-type-5 messages as read. Group abbreviations are 2–5 characters.

**Acceptance criteria**
- As M2; template tests create their klasses and remove them afterwards.

## M6 — Operation discovery

**Description** — Cover operation lookup without adding execution to the server.

### Work packages

- M6.1 Implement `find_operation` as a lookup that names the specific tool for an operation and shows its input schema. `run_read_operation` and `run_write_operation` take their arguments from it.
- M6.2 Implement `run_read_operation` and `run_write_operation`. They delegate to the specific tools' templates, so there is one catalog, and validate operation IDs and arguments against it.

**Acceptance criteria**
- `find_operation` finds each of the 71 tools by a plain-language description of it (one test per tool).
- `run_*_operation` produce byte-identical snippets to the specific tools for the same arguments.

Notes from the implementation: `find_operation` ranks by term weight (IDF) over each tool's name and description, with a small synonym map; over the 68 operation tools a plain-language query puts the right tool first for 56 and in the top three for all 68. The three discovery tools are not operations and cannot run each other. The catalog also gained the `extended` flag (`chemotion_api mcp --extended`) that M8 uses. The test schema generator once grew exponentially on an `anyOf` inside `allOf` and filled the machine's memory; it is linear now and has a regression test.

## M7 — Coverage verification and local release

**Description** — Verify the complete tool surface on every supported client line and provide a build and local client setup.

### Work packages

- M7.1 Automate the comparison of MCP tool listings against the 71 exact names in the minimum JSON. Cross-check every minimum entry in the coverage inventory against a test case and a registered tool. Treat unresolved behavior gaps as release blockers.
- M7.2 Test representative snippets for each tool with an offline Python parser in CI. Keep this check outside the server. Use fixtures to verify argument encoding, the `instance` binding, result handling, and that only documented operations are generated. Check every generated call target against the client's signatures on the same branch.
- M7.3 Verify stdio tool discovery, schema errors, and text-only replies from the built server. Publish the build command, supported versions, client configuration, and examples of passing in an authenticated `instance`.
- M7.4 Run one snippet per tool against a freshly seeded test stack for each supported ELN version from M0.4 (`just stack-reset`, `just stack-p2d`). A parser cannot catch server behavior: on ComPlat `main` (Rails 7.2) a substructure search for `CO` no longer finds phenol, which the same search on 4.0.2 does.
- M7.5 Release the server with the client: each supported line's release publishes the wheel with the `mcp` extra, and the README documents `pip install chemotion-api[mcp]` and the client configuration.

**Acceptance criteria**
- The tool listing equals the minimum list on every supported line, minus the tools M0.4 leaves out of a line; every tool has a passing offline and live test, or a documented exception.
- A caller can find and install the server that matches their `chemotion_api` release.

Notes from the implementation: `tests/unit/test_mcp_coverage.py` compares the active tools with `min_tools.json` and scans `tests/test_mcp_*_live.py` for each tool name. Every one of the 71 tools has a live test; the one documented exception is `get_collection_graph`, whose live test skips because the test ELN has the sample explorer switched off. The DOI branch of `add_literature` needs the internet and skips without it; the other `add_literature` cases pass. The same file resolves every `calls` entry (a `<module>.function` entry may name a module of `chemotion_api` as well as of `mcp/data`: `imports.preview_sample_file`), renders each tool from a minimal valid argument set (the two runners with one read and one write operation as stand-ins), and binds each direct `instance.<method>(...)` call to the signature of `Instance`; other receivers are checked by name only. `test_mcp_server.py` covers stdio discovery, schema errors and text-only replies for the plain and the `--extended` server. The wheel was built with `uv build`, installed with the `mcp` extra into a clean venv, and `chemotion_api mcp` listed 71 tools and answered a call. M7.4 ran on the 4.0.2 stack only (2026-12-07, `feature/mcp` after M6: 127 passed, 2 skipped, 0 failed). Documented exception to the acceptance criterion: the p2d stack (ComPlat `main`) was not run, because it needs the ports of the 4.0.2 stack; that run is open, and the known difference there (the phenol substructure search) is in M7.4.

## M8 — Extended coverage

**Description** — Cover documented methods beyond the 71 minimum tools. Not a release blocker.

### Work packages

- M8.1 Cover documented user, group, device, ontology, and system administration through the appropriate object returned by `instance`. Identify effects, required permissions, and the `confirm` input of each destructive tool.
- M8.2 Cover documented optional services including SciFinder-n, predictions, compute tasks, sample tasks, and instruments. Document service availability as a requirement for running the associated snippets.
- M8.3 Cover version history and revert, and any other documented method the M0.3 inventory marks as extended. This includes the client methods behind the tools removed in M0.1 (creating samples and reactions, editing a reaction's materials, importing samples, exporting records, structure images and files), with descriptions that promise only what a snippet does.

Notes from the implementation: 29 extended tools (8 for M8.1, 7 for M8.2, 14 for M8.3), listed in `docs/mcp/extended_tools.json`; `tests/unit/test_mcp_coverage.py` checks that list against the registry and runs every extended tool through the same snippet checks as the minimum tools. Admin tools need an administrator login; their delete actions also take the record's `name_abbreviation` for the client's own guard, and users can only be soft-deleted. Service tools fail as the ELN does when the service is not configured; on the 4.0.2 test stack predictions, compute, weighing tasks and ChemSpectra are not, so their live tests skip, and `simulate_nmr` is not run live because the ELN sends the structure to nmrdb.org. `delete_collection` removes one collection; the ELN keeps its sub-collections at the top level. Client issues found: `Admin.fetchUsers()` called a route ELN 4.0.2 answers with 404 (so `admin_users` finds users by name only) and `Admin.create_person` returned the person of a name lookup without the email; both are fixed in #88. A reported 500 from `set_toolbar` with an empty `groups` did not reproduce. Left out: file upload (`record_files` covers it), measurements, converter profiles, gate transfer, `report_docx`, `export_samples_excel`, `upload_svg`, vessel templates and the safety-sheet download.
