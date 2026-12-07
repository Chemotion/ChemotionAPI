# MCP coverage inventory (M0.3, M0.5)

Maps the 71 tools of `docs/mcp/min_tools.json` to the `chemotion_api` client. Verified against the client source of this
worktree (branch `mcp/coverage-contract`, line numbers refer to it) and the ELN source (a sibling `chemotion_ELN` checkout,
branch `variation-reaction-schema` = v4.0.2 + 69 commits; the local test stack runs ELN 4.0.2 with LabIMotion 2.3.4).
Where docs and source disagree, the source wins and the difference is stated.

Conventions. `P:` = `chemotion_api/`. `I` = `Instance` (`P:__init__.py`), `C` = `Collection` (`P:collection.py`), `E` = `AbstractElement`
(`P:elements/abstract_element.py`). Every snippet starts from `instance`; `result` is plain data for reads (decision 1 in section 6). Effect class: `read`, `write`, `destructive` (max over the actions of the tool; `confirm: true`
is proposed only for the destructive actions, see Q2).

Totals: 34 read, 25 write, 12 destructive (71; `run_write_operation` counts as destructive, Q12). Mixed-action tools are listed with the class of their worst action.

## 0. Cross-cutting findings

- **`list_table_layouts` is NOT a gap.** `I.research_plan_table_schemas()` (`P:__init__.py:347`) -> `GET /api/v1/research_plans/table_schemas` returns the
  user's saved table layouts `{'id','name','value'}` (ELN `research_plan_api.rb:120-124`, only the current user's). Save/delete exist too (`:351`, `:355`).
- **`get_sample` (issue #71).** Cause: `I.get_sample` (`P:__init__.py:796`) -> `_get_element('sample')` (`:562`) -> `all_element_classes` (`:551`) ->
  `ElementManager.get_all_classes` (`P:element_manager.py:74`), which builds the type map only from `GET /api/v1/generic_elements/klasses.json`. LabIMotion
  returns there only rows of `element_klasses` with `is_active = true` (`labimotion-2.3.4 helpers/element_helpers.rb:13-19`); built-in types are ordinary rows
  seeded by migration `20210316132800_generic_elements_init.rb` from `API::ELEMENTS`. A server whose `sample` row is absent or inactive therefore makes
  the client raise `ValueError: The server has no element type "sample"` (the issue's server listed no `sample`, `GET /samples/:id.json` still works). The
  local seeded 4.0.2 stack has the row (`element_klasses` id 2, active) and `get_sample(6)` works there, so the failure depends on that server's data, not on
  4.0.2 code. Not reproduced here (would require editing the stack's DB). **Fix contract (M3.1):** `ElementManager.get_all_classes` merges the built-in types
  from `registered_element_types()` (`P:elements/registry.py:90`: cell_line, device_description, reaction, research_plan, sample, screen,
  sequence_based_macromolecule_sample, wellplate) as `{'name', 'label', 'is_generic': False}` when missing, so no built-in type depends on `klasses.json`. The same
  dependency exists in `C._element_set` (`:904`), `get_generic_by_*`, structure search (`P:search/structure.py:155`) and every `get_samples()/get_reactions()` listing;
  a regression test with a mocked `klasses.json` without `sample` covers them all.
- **Variations format drift (affects M3.5).** The client reads/writes the old variations body (integer ids, rows keyed by sample id, `P:elements/reaction.py:655-960`).
  ELN `variation-reaction-schema` stores a diff list with uuid ids and converts old bodies on save (`app/usecases/reactions/normalize_variations.rb`).
  `Variations.populate` takes `max(variation['id'])`, which probably fails on uuid ids (not run). M3.5 must state which ELN versions it supports and
  test against both stacks (see `computed` section).
- **Report jobs.** Reports are NOT anonymous jobs: `POST /api/v1/reports` creates an `Archive` row at once (`P:reports.py:207`), `Archive.downloadable` tells ready vs
  queued (the ELN starts generation ~30 s later), `I.report_archives()` lists them. `wait=False` returns the queued `Archive`. Collection export/import and sample import
  have no job id (client polls `/messages/list`, `P:notifications.py`); they are outside the 71 except `preview_import` (see there).
- **`add_comment` description vs source.** Description lists device description, macromolecule sample and cell line; the client accepts only five types
  (`P:elements/comments.py:11-17`), the ELN accepts eight (`app/models/comment.rb:27-29`, sections `:80-103`). Gap G8.
- **`get_safety_data` description vs source.** No "signal word" exists anywhere in the ELN source (grep of `app config lib`); the Chemicals tab stores
  `chemical_data[0]['safetyPhrases'] = {pictograms, h_statements, p_statements}` (frontend `utilities/chemicalDataValidations.js:55`) plus vendor, storage and
  `safetySheetPath`. Physical properties (boiling/melting/flash point) live on the sample (`xref.flash_point`, `boiling_point_*`). Drop "signal word" from the description or derive it (Q5).
- **Docs vs source.** `api.md` section 4 says `Wellplate.save()` takes no argument: correct (`P:elements/wellplate.py:288`). `api.md` says `Instance.get_generic_by_label/name` raise ValueError for built-in types: correct (`:864-870`). `SKILL.md`
  says parsing a wellplate "currently splits every well sample": source says the opposite, loaded wells are placed with `place_loaded` without splitting (`wellplate.py:61-77`);
  only *assigning* `wp.wells[c][r] = sample` splits (`wellplate.py:52-59`). api.md section 1 lists `.get_user()` for `Group`/`Device`; fine.

## 1. Element type names (section 2 of the deliverable)

`element_type` strings are the ELN klass names (`register_element_type`, `P:elements/registry.py`); they are case-sensitive and are what `E.element_type`,
`ui_state` keys and `C._COLLECTION_ELEMENT_KINDS` (`collection.py:~528`) use. Generic (LabIMotion) elements use their klass `name` (e.g. `wrk`) and class `GenericElement`.

| # | Type | `element_type` string | Get one | List in collection | Create (unsaved unless noted) | Notes |
|---|---|---|---|---|---|---|
| 1 | sample | `sample` | `I.get_sample(id)` :796 | `C.get_samples(per_page, updated_to_date, updated_from_date, product_only)` :941 | `C.new_sample()` :1258, `new_sample_smiles(smiles)` :1266, `new_sample_molfile(molfile)` :1278, `new_solvent(name)` :1290 | listing omits samples that are only reactants/solvents |
| 2 | reaction | `reaction` | `I.get_reaction(id)` :569 | `C.get_reactions(...)` :959 | `C.new_reaction()` :1303 | |
| 3 | research plan | `research_plan` | `I.get_research_plan(id)` :747 | `C.get_research_plans(...)` :973 | `C.new_research_plan()` :1311 | |
| 4 | wellplate | `wellplate` | `I.get_wellplate(id)` :582 | `C.get_wellplates(...)` :1100 | `C.new_wellplate()` :1372; `C.create_wellplates(*names)` :708 saves at once | `Wellplate.save()` takes no argument |
| 5 | screen | `screen` | `I.get_screen(id)` :787 | `C.get_screens(...)` :1087 | `C.new_screen()` :1364 | |
| 6 | device description | `device_description` | `I.get_device_description(id)` :778 | `C.get_device_descriptions(...)` :1047 | `C.new_device_description()` :1355 | |
| 7 | cell line (sample) | `cell_line` | `I.get_cell_line(id)` :760 | `C.get_cell_lines(...)` :1061 | `C.new_cell_line(material_name, source)` :1319 | server type `CelllineSample`; comments use `CellLine` |
| 8 | sequence-based macromolecule sample | `sequence_based_macromolecule_sample` | `I.get_sbmm_sample(id)` :769 | `C.get_sbmm_samples(...)` :1074 | `C.new_sbmm_sample(uniprot)` :1333 | |
| 9 | vessel | `vessel` (class attribute `Vessel.element_type`, `P:vessels.py:101`; NOT an `AbstractElement`, no registry entry, UUID string id) | `I.get_vessel(uuid)` :743 | `C.get_vessels()` :1188 (plain list, no paging/total) | `C.new_vessel(template, **fields)` :1192 / `C.new_vessels(template, count, base_name)` :1200 (both save at once); template: `I.new_vessel_template(name, **f).save()` :732 | no `properties`, no segments/analyses; fields name, description, bar_code, qr_code, weight_amount, weight_unit |
| 10 | generic element | klass name, e.g. `wrk`, `try`, `ttesa` (`I.all_element_classes` keys with `is_generic` true; label e.g. `Workflow`) | `I.get_generic_by_name(name, id)` :847 / `I.get_generic_by_label(label, id)` :886 | `C.get_generics_by_name(name, ...)` :1213 / `get_generics_by_label(label, ...)` :1235 | `C.new_generic(name)` :1381 / `new_generic_by_label(label)` :1392 / `new_element_by_iri(iri)` :1412 | the server resolves a generic id without checking the type; the client raises ValueError on mismatch (:880); only released+active klasses |

Aliases and traps: `I.get_generic_by_*` refuses built-in names; `C.get_generics_by_label` matches `elem['label']` exactly (case-sensitive). A new built-in type is one class plus `@register_element_type`.
Only the first eight types go through `ElementSet` (paged: `per_page` max 100 on the server, `len(es)` = server total from `X-Total`, `es.page = n` loads page n, `P:elements/__init__.py:204-262`).
Adding to/removing from collections (`C.assign_elements`, `C.remove_elements`, `C.move_elements`) accepts the eight built-ins and generic elements, NOT vessels (`_COLLECTION_ELEMENT_KINDS`).
Listings are partial: `id`, `name`, `short_label`, `json_data` are free; any other attribute loads the element (one request each).

## 2. Tool table

Format per tool: **Calls** (receiver.method, file:line, return type) / **Inputs** / **Result / effect** / **Class** / **Gap**.
`G<n>` refers to the client additions in section 5. "Verified" = signature read in source; "not run" = not executed against a server.

### M2.1 Collections

**list_collections**
- Calls: `I.get_root_collection(reload=True)` `__init__:397` -> `RootCollection`; `root.walk(include_self=False, max_depth=None)` `collection.py:419`; shared ones: `root.sync_root.walk()` `:1932`; `c.get_path()` :443; attributes `id,label,ancestry,position,is_locked,shared,permission_level,owner,owner_name,shared_via_group,inventory_*` (`:1448-1466`).
- Inputs: `include_shared: bool = true`; `max_depth: int 1-20 optional`.
- Result: list of dicts `{id, path, label, depth, shared, is_locked, position, permission_level|None, owner|None}` (built in the snippet). Effect: none. Class: read. Gap: none.

**get_collection**
- Calls: `I.get_collection_by_id(id)` :417 -> `Collection`; `root.get_collection(path)` `collection.py:2104` (ModuleNotFoundError if missing); `c.get_shares()` :1787 (needs ManageShares/owner; catch PermissionError); `c.metadata()` :1659; `c.inventory_label()` :1183 -> `InventoryLabel|None`; with `parts` containing `literature`: `c.references()` :815 -> `{'collection','sample','reaction','research_plan': [Reference]}`; elements: `c.get_samples()/get_reactions()/...` (section 1) with `len()` as the count.
- Inputs: `id: int` XOR `path: str` (exactly one); `parts: array of "sharing"|"metadata"|"inventory"|"literature"|"counts", unique, optional`.
- Result: dict with only the requested parts. Class: read. Gap: none. Note `metadata()`/shares are readable for own collections only (`:1662`).

**get_collection_graph**
- Calls: none. **Gap G2**: `C.graph() -> dict` -> `GET /api/v1/explorer?collection_id=<id>` (ELN `explorer_api.rb`, frontend `fetchers/ExplorerFetcher.js`); route answers 404 unless the `sample_explorer` UI component is enabled (`UiComponents.enabled?(:sample_explorer)`).
- Inputs: `collection_id: int`. Result: `{samples:[{id,ancestry,molecule_id,name,short_label,sample_svg_file}], reactions:[{id,name,short_label,starting_material_ids,reactant_ids,product_ids,created_at,updated_at,reaction_svg_file}], molecules:[{id,cano_smiles,inchikey,iupac_name}]}`. Class: read. Raise a clear error on 404 (feature disabled).

**create_collection**
- Calls: `root.get_or_create_collection(path)` `collection.py:490` (saves at once, parents must exist, returns existing if present: not idempotent-safe semantics, say so) or `parent.add_collection(name)` :1538 then `root.save()` :2072 (`POST /api/v1/collections/` with `parent_id`, `label`).
- Inputs: `label: str 1-255`; `parent: {id:int}|{path:str}|null` (null = top level); `allow_existing: bool=false` (false -> snippet calls `add_collection`, so a duplicate label is created as the ELN allows; true -> `get_or_create_collection`).
- Result: `{id, path}` of the new collection. Class: write. Gap: none. Parent must be one of the user's own collections (shared: raises).

**update_collection**
- Calls: rename `c.label = new; root.save()` (label setter :298; `PUT /collections/bulk_update_own_collections`, :2097); move `c.move(dest)` :1515 + `root.save()`; place among siblings: reorder the list returned by `parent.children` (the live list, `:258`) then `root.save()` (the server sets `position` = index+1, `usecases/collections/update_tree.rb:14-18`; not run, add a test); metadata `c.save_metadata(dict)` :1673 (`POST /collections/metadata`, replaces whole dict).
- Inputs: `id: int`; one of `label: str`, `move_to: {id|path|null}`, `position: int >= 1` (among siblings), `metadata: object` (DataCite keys). One operation per call.
- Result: the updated collection dict. Class: write (locked collections 'All' are refused by the client/server). Gap: none (`PUT /collections/:id` with `tabs_segment` is not covered; not required).

**check_selection_rights**
- Calls: none. **Gap G3**: `C.check_selection_rights(*elements) -> {'deletion_allowed','sharing_allowed','remove_allowed','update_allowed','is_top_secret'}` -> `POST /api/v1/permissions/status` with body `{currentCollection:{id}, <type>:{checkedAll:false, checkedIds:[...]}}` (ELN `permission_api.rb:6-92`, frontend `PermissionsFetcher.js`); build the body with `ui_state_selection` (`abstract_element.py:1641`); never send `checkedAll`.
- Inputs: `collection_id: int`; `elements: array(1-100) of {type: enum(8 built-in types), id: int}`. Class: read.

**add_elements_to_collection**
- Calls: `C.assign_elements(dest, *elements)` `collection.py:534` -> `POST /api/v1/collection_elements` (adds membership, element stays in source; returns None). Elements loaded with `I.get_sample(id)` etc. (not loaded fully: `id`/`element_type` suffice, but `get_*` builds lazily so no request).
- Inputs: `source_collection_id: int` (the source object only supplies the session; 'All' root works); `destination_collection_id: int`; `elements: array(1-100) of {type: enum(eight built-in types) | generic klass name, id}` (Q3: every type the client sends; not vessels).
- Result: none (`result = None`). Class: write. Raises ValueError for unsaved/unsupported, PermissionError (403). Gap: none.

**organize**
- Calls: add: as above; remove: `C.remove_elements(*elements)` :548 (`DELETE /collection_elements/:id`, returns ids of samples the server refused: locked samples, answer 200); `C.move_elements(dest, *elements)` :826 (add then remove, not atomic).
- Inputs: `action: "add"|"remove"`; `collection_id: int`; `type: enum`; `ids: array int 1-100`; `source_collection_id` only for add; `confirm: true` required for `remove`.
- Result: `list[int]` of locked ids for remove (non-empty = partial failure), None for add. Class: destructive (remove; elements stay in 'All'). Gap: none; vessels unsupported (`_COLLECTION_ELEMENT_KINDS`).

### M2.2 Records

**list_elements**
- Calls: `C.get_<type>s(per_page=n)` (section 1) -> `ElementSet`; `es.page = k` loads page k (`elements/__init__.py:115-130`); `len(es)` = total (`X-Total`); items give `id,name,short_label,json_data` without extra requests. Vessels: `C.get_vessels()` (unpaged). Generic: `C.get_generics_by_name(name, ...)`.
- Inputs: `collection_id: int`; `type: enum(9 built-in incl. vessel) | generic klass name`; `page: int>=1 =1`; `per_page: int 1-100 =25`; `updated_from/updated_to: ISO datetime optional` (client sends `from_date`/`to_date` epoch seconds; client hard-codes `filter_created_at=False`, so it filters by update time only); `product_only: bool` samples only.
- Result: `{total, page, pages (es.max_page), items:[{id, short_label, name, element_type, updated_at?}]}`. Class: read. Gap: none (creation-date filter would need `filter_created_at`, used by summarize_work G15).

**get_elements**
- Calls: `I.get_sample/get_reaction/get_research_plan/get_wellplate/get_screen/get_device_description/get_cell_line/get_sbmm_sample(id)`, `I.get_vessel(uuid)`, `I.get_generic_by_name(name, id)` (section 1). Lazy: first attribute access loads (one request each).
- Inputs: `type: enum`, `ids: array 1-25` (int; vessel: uuid strings), `generic_name` when generic. Result: list of `element.json_data` dicts (raw server JSON; large) or selected `properties` via `fields: array of str optional`. Class: read. Gap: none. 401 = not visible.

**create_elements**
- Calls: `C.new_wellplate()` :1372 / `C.create_wellplates(*names)` :708; `C.new_screen()` :1364; `C.new_research_plan()` :1311; `C.new_device_description()` :1355; `C.new_cell_line(material_name, source)` :1319; `C.new_sbmm_sample(uniprot)` :1333; `C.new_vessel(template, **fields)` :1192 (template via `I.vessel_templates()` or `I.new_vessel_template(...).save()`); `C.new_generic(name)` :1381; then set `e.properties[...]`, `e.save()` (`E.save` :1016; check `e.id` is int afterwards).
- Inputs: `collection_id: int`; `type: enum(wellplate|screen|research_plan|device_description|cell_line|sequence_based_macromolecule_sample|vessel|generic)`; `fields: object` (properties; validated by pydantic model of the type, `P:models.py`); type-specific required keys: cell_line `material_name`,`source`; sbmm `uniprot`; vessel `template_id`; generic `klass`.
- One record per call (as described). Result: the saved element (or its `json_data`). Class: write. Gap: none. (No `sample`/`reaction` creation by design, see MCP_MILESTONES decision.)

**update_records**
- Calls: `e.properties[key] = value` then `e.save()`; generic `e.properties[layer][field]`; segments `e.segments.get(name)[layer][field]`; vessels: set dataclass fields and `Vessel.save()` (`vessels.py:110`). Names `short_label` of saved samples/ `rinchi_*` are refused with ValueError (SKILL).
- Inputs: `type`, `updates: array(1-25) of {id, fields: object}`. Result: list of ids saved. Class: write (partial failure leaves earlier records saved: say so). Gap: none. Reaction-link fields on samples must be saved via the reaction (`Sample.save` raises).

**split_elements**
- Calls: `C.split_samples(*samples)` :585; `C.split_wellplates(*plates)` :675; `C.split_device_descriptions(*devs)` :1114; `C.split_sbmm_samples(*s)` :1125; `C.split_generic_elements(*els)` :1135. Cell lines: **Gap G9** `C.split_cell_lines(*lines)`. Research plans, reactions, screens, vessels: the ELN's Split does not apply.
- Inputs: `collection_id`, `type: enum(sample|wellplate|device_description|sequence_based_macromolecule_sample|cell_line|generic)`, `ids: array 1-25`. Result: list of the new records (id, short_label). The client finds new sample ids by label among the newest rows (`_find_new_rows`), not by response: another concurrent split can be mistaken (documented at :585). Class: write.

### M2.3 Search

**search_elements**
- Calls: **Gap G4**: `I.search_elements(term, collection=None, element_types=None, per_page=15, page=1) -> StructureSearchResult-like (dict type -> ElementSet)` -> `POST /api/v1/search/all` with `{selection:{elementType:'all', search_by_method:'substring', name:term, page_size}, collection_id, page, per_page, molecule_sort:false, is_public:false}` (ELN `search_api.rb:625-646`, backed by `PgSearch.multisearch`, needs sample detail level > 0); barcode/QR: `I.find_by_code(digits) -> dict` -> `GET /api/v1/code_logs/generic?code=<6-40 digits>` (`code_log_api.rb:22-47`; 6 digits -> `value_xs`, >=8 prefix match, >=39 uuid; 404 if none). Existing partial substitute: `I.find_sample_by_short_label` :809 / `find_reaction_by_short_label` :824 (exact, own samples only) and `I.suggestions(query, element_type, collection_id)` :291.
- Inputs: exactly one of `text: str 1-200` or `code: str /^\d{6,40}$/`; `collection_id: int optional`; `types: array optional`; `per_page: int 1-100=15`. Result: per type list `{id, short_label, name}` + totals. Class: read.

**search_text**
- Calls: **Gap G5 / Q4**. "Where something was written in free text" has no ELN route. Candidates in the ELN: `POST /search/advanced` over text columns (description, observation, content=private note, conditions, ...). Client today: `I.search_sample()` (private_note `content`, external label, name, short_label, cas, inventory_label) and `I.search_reaction()` (name, short_label, status, conditions, reaction_type, private_note ...) `P:search/*.py` -> `.request()` -> `ElementSet`. Recommendation: define `search_text` as a convenience over `search_advanced` limited to free-text fields (sample `content`/`description`? the client field list has no `description`; reaction `conditions`, `content`) and return hits with the matching field name; add the missing text fields in G6. Decided in Q4 (section 6): the text fields of samples and reactions through the advanced search, returning the matched field.
- Inputs: `text: str`, `collection_id`, `types: array(sample|reaction)`, `fields: array optional`. Class: read.

**search_advanced**
- Calls: `I.search_sample()` :476 / `I.search_reaction()` :504 -> `.in_collection(id)` `search_helper.py:36`, `.add_search_condition(EnumMatch, EnumConnector, **fields)`, `.find_max(n)`, `.request()` -> `ElementSet` (`POST /api/v1/search/advanced`; answers 201; raises PermissionError when the collection's detail level refuses a field). Fields: sample `name, short_label, external_label, inventory_label, cas, private_note`; reaction `name, short_label, status, conditions, reaction_type, temperature_in_c, duration_in_sec, private_note`. `EnumMatch`: LIKE (ILIKE), NOT_LIKE, LESS_THAN, BIGGER_THAN, EXACT; `EnumConnector`: AND/OR. **Gap G6**: wellplates, screens, research plans, SBMM, device descriptions, cell lines, segments, generic elements (ELN `table` values `samples reactions wellplates screens research_plans elements segments literatures sequence_based_macromolecule_samples device_descriptions cell_lines`; match values `= LIKE ILIKE NOT LIKE NOT ILIKE > < >= <= @> <@`) are not reachable.
- Inputs: `collection_id`, `type: "sample"|"reaction"`, `conditions: array(1-10) of {field, match: "like"|"not_like"|"exact"|"less_than"|"bigger_than", value: str, connector: "and"|"or"}`, `limit: int 1-100=15`. Result: `{count, items:[{id, short_label, name}]}`. Class: read. Note the client sends the first condition's connector as '' and `find_max` is also page size (no paging).

**search_structure**
- Calls: `I.search_structure()` :533 -> `StructureSearcher.substructure(smiles_or_molfile)` / `.similar(s, threshold=0.7)` (`P:search/structure.py:77-93`, threshold 0..1) -> `.in_collection(id).find_max(n).request()` -> `StructureSearchResult` (`.samples`, `.reactions`, `.total(type)`, `result[type]`), `POST /api/v1/search/structure`. SMILES are converted to molfile through `MoleculeManager.create_molecule_by_smiles` (`/molecules/smiles` creates/looks up a shared Molecule record: a write on the server's molecule table, no sample).
- Inputs: `structure: str` (SMILES or molfile), `mode: "substructure"|"similar"`, `threshold: float 0-1=0.7` (similar), `collection_id`, `limit: 1-100=50`. Result: per type `{total, items:[...]}`. Class: read. Gap: none. Known server drift: on ELN main (Rails 7.2) substructure `CO` no longer finds phenol (MCP_MILESTONES M7.4).

**find_similar_reactions**
- Calls: **Gap G7**. The ELN structure search matches samples, then returns every reaction linked to a matching sample in ANY role (`structure_search.rb:81-87`: `Reaction.by_sample_ids` joins `reactions_samples`); there is no role filter server-side. Client builds role filters: run `I.search_structure()` (above), take `result.reactions`, load each, and keep those where a material list contains a sample whose id is in `{s.id for s in result.samples}` (compare by `sample.molecule['inchikey']` too, since reaction materials are splits with their own ids). Contract: `I.find_reactions_by_structure(smiles, role='any'|'product'|'starting_material'|'reactant', mode='substructure'|'similar', threshold=0.7, collection=None, limit=50) -> list[Reaction]` implemented as above; roles map to `Reaction.products/starting_materials/reactants`.
- Inputs: those fields. Result: `[{id, short_label, name, status, matched_roles:[...]}]`. Class: read. Not run: needs a live check that matched sample ids appear in the reaction materials (splits of a sample have different ids but the same molecule; match by `molecule.id`).

### M2.4 Annotations

**add_comment**
- Calls: `e.add_comment(content, section=None)` `abstract_element.py:1315` -> `Comment`; `POST /api/v1/comments`. Sections per type in `P:elements/comments.py:20-37` (`header` = whole element). Types supported by client: sample, reaction, wellplate, screen, research_plan. **Gap G8**: device_description, sequence_based_macromolecule_sample, cell_line (ELN sections `device_description_{properties,detail,analyses,attachments,maintenance}`, `sequence_based_macromolecule_sample_{properties,analyses,attachments,references,metadata}`, `cell_line_sample_{properties,analyses,references}`, headers `device_description_header`, `sequence_based_macromolecule_sample_header`, `cell_line_header`; commentable types `DeviceDescription`, `SequenceBasedMacromoleculeSample`, `CellLine`, `comment_api.rb`/`comment.rb:27-29`). Extend `COMMENTABLE_TYPES`/`SECTIONS`.
- Inputs: `type`, `id`, `content: str 1-5000`, `section: str optional`. Result: comment `{id, content, section, status}`. Class: write (notifies collection owners). User must be able to read the element.

**add_literature**
- Calls: DOI: `I.doi_metadata(doi)` :310 (`{'bibtex','BTjson'}`, validates DOI pattern) then `e.add_reference(doi=doi, bibtex=..., litype='citedOwn')` :1379; URL: `e.add_reference(url=url)`. Types: sample, reaction, wellplate, screen, research_plan (`literature.py:18`); ELN accepts all `API::ELEMENT_CLASS` keys (**G8**: add device_description, sequence_based_macromolecule_sample, cell_line via the material for cell lines, `literature_api.rb:25-35`).
- Inputs: `type`, `ids: array 1-50` (same type), exactly one of `doi: str /^10\./` or `url: str /^https:\/\//`; `litype: enum REFERENCE_TYPES = citedOwn|citedRef|referTo|literatureOfSource|additionalLiterature` default `citedOwn`. Result: references per element. Class: write. Loop is not atomic.

**edit_notes**
- Calls: comment: `[c for c in e.comments() if c.id == id][0].update(text)` / `.resolve()` / `.delete()` (`comments.py:105-113`); citation: `e.references()` :1370 then `e.remove_reference(ref)` :1393 / `e.set_reference_type(ref, litype)` :1398; private note: `e.set_private_note(text)` :1340 / `e.delete_private_note()` :1350 (types: sample, reaction, wellplate, screen, research_plan).
- Inputs: `type`, `id`, `target: "comment"|"citation"|"private_note"`, `action: "update"|"resolve"|"delete"|"set_type"` (valid combos per target), `item_id` (comment id / reference `link_id`), `text`, `litype`; `confirm: true` for delete. Result: updated item or None. Class: destructive (deleting). Gap: none for the five types.

**list_labels**
- Calls: `I.get_user_labels(refresh=False)` :278 -> `list[UserLabel]` (own, shared, public; `P:user.py:56-123`; `GET /user_labels/list_labels`). Applied labels: `e.user_labels_resolved` (`abstract_element.py:721`). Inputs: `refresh: bool`. Result: `[{id,title,color,description,access_level}]`. Class: read. Gap: none.

### M3.1 Samples

**get_sample** (issue #71 see section 0). Calls: `I.get_sample(id)` :796 -> `Sample`; fields via `s.properties`, `s.molecule` (dict-like, :818), `s.gram/mol/liter`, `s.reaction`, `s.role_in_reaction`, `s.components()` :957, `s.json_data` (xref, collections in `tag.taggable_data.collection_labels`, `reaction` links via `linked_research_plans()` :1084). Reactions a sample takes part in: `s.reaction` (one) - the ELN lists all via `json_data['reactions_*']`? not verified. Inputs: `id: int`; `parts: array optional (molecule, amounts, structure_svg, components, analyses)`. Structure: `s.load_image()` :1114 -> Response, `.content` SVG (bytes). Result: dict. Class: read. Gap: G1 (fix), reaction memberships beyond `s.reaction` need a check in M3.1.

**update_sample**
- Calls: `s.properties[key] = v` (keys in api.md section 5: external_label, description, location, purity (0<p<=1), density, molarity, boiling/melting bounds, stereo, solvent (`SolventList.add_new_name/add_new_smiles`), is_top_secret, is_restricted, decoupled, inventory_sample, user_labels), `s.set_amount(value, unit)` :1554 (`'g'|'mol'|'l'|'Equivalent'`), `s.segments.get(seg)[layer][field]`, `s.save()` :1639 (raises for reaction-link fields), `s.save_components([...])` :966, chemical fields through `s.get_chemical()` (see save_safety_sheet).
- Inputs: `id`, `fields: object`, `amount: {value:number>=0, unit}`, `segments: object`. Result: saved sample. Class: write. Gap: none. Reaction-link fields (equivalent, coefficient, reference, waste, position) must go through the reaction (tool: `update_records` does not cover; M3.2).

**change_sample_structure**
- Calls: `m = I.molecule().create_molecule_by_smiles(smiles)` / `.create_molecule_by_molfile(molfile)` (`sample.py:440`/`:478`; ValueError for unresolved SMILES, DUMMY molecule) then `s.molecule = m` :828 (copies density/molarity only if the sample has none) and `s.save()`; `clean_data` then sends `molecule_id` and `molfile` (:1394-1397). Not run: confirm live that the ELN re-renders the structure image and keeps analyses.
- Inputs: `id`, exactly one of `smiles`, `molfile`. Result: `{id, old_inchikey, inchikey, cano_smiles, sum_formular}` (Q6). Class: write (previous structure not kept except in versions, Q6). Creates a shared Molecule record if new.

### M3.2 Reactions

**get_reaction**: `I.get_reaction(id)` :569 -> `Reaction`; materials `r.starting_materials/reactants/products/solvents/purification_solvents` (each `MaterialList` of `Sample`: role, `equivalent`, `reference`, `coefficient`, `gram/mol/liter`, `molecule`), `r.properties`, `r.reference_sample` :1247, `r.variations` :1183, `r.json_data`. Inputs `id: int`. Result: dict. Read. Gap: none (the result dict is built in the snippet, Q1).

**remove_materials**
- Calls: `del r.<role>[i]` / `r.<role>.remove(sample)` (MaterialList is a `list`, `reaction.py:63`) then `r.save()` :1480. The save sends only the remaining materials; the ELN then destroys materials not sent (`usecases/reactions/update_materials.rb:368-375`: unlinks samples shared with other reactions, `destroy_all` the others; soft delete). Select by sample id: `next(s for s in r.products if s.id == sid)`; sample ids must be searched in all five lists.
- Inputs: `reaction_id`, `sample_ids: array(1-50)`, `confirm: true`. Result: ids removed. Class: destructive. Gap: none; add a client test that removal persists (not run). Reference material removal: set another `r.reference_sample` first.

**calculate_stoichiometry**: no ELN service; formulas are frontend (section 4). Calls: `I.get_reaction(id)`; `r.reference_sample`; `s.mol/.gram/.liter/.equivalent`; `r.update_equivalent()` :1339 (local); `GasCalculations` (`P:utils/__init__.py:143`). Read-only snippet, no `save()`. Gap G16 (parity layer: cap at 100 %, maxAmount, TON/TOF, solvent equivalents). Inputs `reaction_id`, optional `overrides: [{sample_id, amount:{value,unit}}]` (local only). Result: per material `{id, role, g, mol, l, equivalent|yield, max_amount_g}`. Read.

**scale_reaction**: **Gap G17**: no reaction copy in the client (ELN: `Reaction.buildCopy` frontend + `POST /api/v1/reactions` with `origin`). Contract `Reaction.scaled_copy(collection, factor=None, target=None, keep_products=False) -> Reaction` (details in section 4). Inputs: `reaction_id`, `collection_id`, one of `factor: number >0 <=1000` or `target: {material_id, value, unit}`, `include_products: bool=false`. Result: new reaction (saved). Effect: creates reaction and split samples (several calls, failure part-way leaves partial records, as MCP_MILESTONES states). Class: write.

### M3.3 Research plans

**get_research_plan**: `I.get_research_plan(id)` :747; `rp.body` (list of entries `{id,type,value}`; `RichText`, `Table`, image attachment, linked `Sample`/`Reaction`; `research_plan.py:323`), `rp.name`, `rp.short_label`, `rp.metadata()` :430. Inputs `id`. Result `{id,name,short_label,body:[...]}` with RichText -> plain text, Table -> `{columns, rows}`. Read. No gap.

**create_research_plan**: `C.new_research_plan()` :1311; `rp.properties['name']='...'`; `rp.add_richtext(text)` :478; `rp.add_table()` :514 (`add_columns`, `add_row`); `rp.add_image(path)` :492; `rp.save()`. Inputs `collection_id`, `name`, `body: array of {type: richtext|table|image, ...}`. Write. No gap. Images are caller paths.

**edit_research_plan_body**
- Present: `add_richtext(text, at_idx)`, `add_table(at_idx)`, `add_image(path, at_idx)`, `Table.add_columns/add_row/set_entry/get_column`, `RichText.add_text(...)` (append only). `rp.body` is a plain list (`properties['body']`), so `del rp.body[i]`/`insert` may work (not run).
- **Gap G10**: `rp.add_sample(sample, at_idx=None)`, `rp.add_reaction(reaction, at_idx=None)` (private `_add_new_element` handles them, no public API), `rp.set_richtext(idx, text)` (replace text), `rp.remove_entry(idx)`, `rp.move_entry(from_idx, to_idx)`, `Table.remove_row(i)`, `Table.remove_column(col_id)`. ELN route: `PUT /api/v1/research_plans/:id` with the full `body`.
- Inputs: `id`, `step: {op: "add_text"|"add_table"|"add_image"|"add_sample"|"add_reaction"|"set_text"|"remove"|"move"|"table_add_row"|"table_set_entry", ...}` one step per call. Class: write (remove is a body edit, reversible only via versions: Q2 treats as write).

**list_table_layouts**: `I.research_plan_table_schemas()` :347 -> `list[{'id','name','value'}]`. Read. **No gap** (contradicts the "known gaps" list).

### M3.4 Wellplates and screens

**get_wellplate**: `I.get_wellplate(id)` :582; `wp.width/height/size` :147-157; `wp.wells[x][row]` (x 0-based column, row `'A'`...) -> Sample|None (`wellplate.py:212`); `wp.attachments`; `wp.properties` (name, description, user_labels). **Gap G11**: `readout_titles`, well `label`, `additive`, `color_code`, `readouts` exist in `wp.json_data['readout_titles']` / `json_data['wells'][i]` but have no accessor (the properties model has only name, description, user_labels, `models.py:248`). Result: name, size, titles (from `json_data`), non-empty wells. Read.

**create_wellplate**: `C.create_wellplates(*names)` :708 (saved; default 12x8) or `C.new_wellplate()` :1372 + `properties['name']` + `save()`. Size other than 12x8: `wp.resize(width, height)` :161 (provisional: "not verified against a server", docstring). Inputs `collection_id`, `name`, `width/height: int 1-100` (optional), `description`. Write. Gap: size verification only.

**assign_wells**
- Present: `wp.wells[x][row] = sample` stores a **split** of the sample (saves the source!) (`wellplate.py:52`), `wp.save()` :288 (saves and reloads).
- **Gap G11**: moving a sample to another well must NOT split: add `Wellplate.move_well(src, dst)` (uses `place_loaded`), `Wellplate.well(x, row) -> Well` with `.sample .label .additive .color_code .readouts` read/write, serialised in `_clean_properties_data` (currently only `sample`, `wellplate.py:~268`). ELN: `PUT /api/v1/wellplates/:id` params `wells` (position, sample, readouts, label, additive, color_code) (`wellplate_api.rb:155-157`).
- Inputs: `id`, `assignments: array of {position:"A1"|..., sample_id | move_from:"B2", label, additive, color_code, readouts:[{value,unit}]}`; only empty wells for samples. Class: write.

**remove_well_samples**: `wp.wells[x][row] = None` (allowed, `WellplateCol.__setitem__`) then `wp.save()`; the ELN removes the well link (soft-deleted sample if it was a split). Inputs `id`, `positions: array(1-96)`, `confirm: true`. Class: destructive. Not run: confirm that saving a `sample: null` well clears it on 4.0.2.

**edit_readout_titles**: **Gap G11**: `Wellplate.readout_titles` get/set (list[str]); on set, resize every well's `readouts` to the new length (ELN `models/Wellplate.js:167-189`, `WellplateDetails.js:147-170`: titles pair with `readouts[i]`; new readout `{value:'', unit:''}`). Route `PUT /api/v1/wellplates/:id` (`readout_titles`). Inputs `id`, `titles: array of str (1-20)`. Write.

**import_wellplate_spreadsheet**: `wp.download_template(path)` :306 for the layout; `wp.import_spreadsheet(path)` :317: uploads the file as an attachment, `PUT /wellplates/import_spreadsheet/:id`; unsaved local edits are discarded; replaces well content from the sheet (samples and readouts). Inputs `id`, `path: str` (caller's filesystem), `confirm: true`. Result: refreshed wellplate. Class: destructive (overwrites wells; the attachment stays). Gap none.

**edit_screen_contents**: `screen.wellplate_ids` / `research_plan_ids` (lists, replaced on save: `[]` unlinks all; `screen.py:65-85`), `screen.properties['component_graph_data'] = {'nodes': [...], 'edges': [...]}` (`screen.py:46`; ELN `screen_api.rb:116`), `screen.save()`. Inputs `id`, `add_wellplate_ids`, `remove_wellplate_ids`, `add_research_plan_ids`, `remove_...`, `component_graph: {nodes,edges}`. Write (the snippet reads the current lists first and sends the full new list). Gap: none.

### M3.5 Variations (all client-side; no ELN feature for DoE/analysis, see section 4)

**design_experiments**: pure computation, nothing in the ELN or client. **Gap G18**: `chemotion_api.variations.design_runs(reaction, factors, design='full_factorial'|'one_factor_at_a_time', max_runs=200) -> list[dict]`; factors: `temperature` (°C), `duration` (s), `equivalent` of a non-reference material, `quantity` of a material (g|mol|l), `notes`; each `{name, values: [...]}`. Returns run dicts, writes nothing. Read. Inputs `reaction_id`, `factors: array(1-6)`, `design`, `max_runs <= 200`.

**create_variation_screen**: `v = r.variations.add_new()` :867 per run (starts with the reaction's amounts), `v.properties['temperature']['value'] = 60` / `['duration']`, `v.<role>[i].set_quantity(value, unit)` :363 / `set_equivalent` :318 / `set_yield` :334, `v.notes`, then `r.save()`. Rows appended after existing (`_highest_id+1`). Inputs `reaction_id`, `runs: array(1-200)`. Write. Gap: mixtures raise NotImplementedError; format risk (section 0).

**edit_variation_rows**: `r.variations[i]` (sorted by id; `Variation.id` int); change as above; `r.variations.remove(v)` :853 for delete; `r.save()`. Inputs `reaction_id`, `edits: array of {row_id, action: "set"|"delete", ...}`, `confirm: true` for delete. Class: destructive (delete). Gap none.

**analyze_screen**, **reaction_series_table**: client-side summaries (section 4). **Gap G18**: `chemotion_api.variations.analyze(reaction) -> dict` and `series_table(reactions|reaction) -> list[dict]`. Read.

### M4.1 Analyses and files

**get_analyses**: `e.analyses` :775 (`AnalysesList`; each `Analyses` dict name, description, status, kind, content, report; `.id`, `.type`, `.datasets` -> `Dataset(.id,.name,.description,.attachments)`); `ana.preview_image()` :235 -> bytes|None. Inputs `type`, `id`. Result: list of dicts (no bytes). Read. Types with analyses: sample, reaction, wellplate, screen, research_plan, device_description, sbmm, cell_line, generic with analyses (verify per type: `e.analyses` always exists).

**create_analysis**: `a = e.analyses.add_analyses(name)` (`abstract_element.py:356`), `a['description']`, `a['kind']`, `a['status']`, `a['content']`, `e.save_analyses()` :1120 (only the analyses, `PUT /containers/container`) or `e.save()`. Inputs `type,id,name,description,kind,status,content`. Write. Note: kind/status vocabularies are ELN settings (check `extended_metadata.kind` values live).

**update_analysis**: `a = e.analyses.by_id(id)` / `by_name(name)` (StopIteration if missing), set keys, dataset metadata `ds['Layer']['Field']`, `e.save_analyses()`. Write. Gap none.

**delete_analysis**
- Analysis: `e.delete_analysis(a)` :1141 (immediate, files not restorable, `PUT /containers/container` with `is_deleted`). Dataset file: `att.delete()` (`attachments.py:172`, `DELETE /attachments/:id`). **Gap G12**: delete a whole dataset: `Analyses.delete_dataset(ds)` / `e.delete_dataset(analysis, dataset)` (same container PUT with `is_deleted` on the dataset child). Or `att.unlink()` :180 (keeps the file in the inbox).
- Inputs `type,id`, `analysis_id`, `dataset_id optional`, `attachment_id optional`, `confirm: true`. Class: destructive.

**attach_files**: `ds = a.add_dataset(path)` (`abstract_element.py:208`; one dataset per file, uploaded on save, converter profile fills metadata) then `e.save_analyses()`; inbox files: `I.inbox.assign(att, element, variation=None)` (`inbox/__init__.py:134`). Inputs `type,id,analysis_id,paths: array(1-20) of str` (paths in the caller's environment). Write. Gap none.

**record_files**: `e.attachments.add_file(path)` (`attachments.py:336`) then `e.save(load_after_save=True)`; remove: `e.attachments.load_attachment(id=...).delete()` (immediate) . `e.attachments` may be None for some generic elements. Inputs `type,id,action:"add"|"remove",paths|attachment_ids, confirm for remove`. Class: destructive (remove). Gap none.

### M4.2 Lab data

**get_spectrum**
- Present (write-side only): `I.spectra().infer(att, **params)` :75 creates a new JCAMP attachment and needs ChemSpectra; `.save()` :58 writes one. Neither reads what the ELN already holds.
- **Gap G13**: read-only `Analyses.spectrum_info() -> dict`: analysis `kind`, `status`, `content` (the peak/summary text the spectra editor stores, Quill delta -> text), per dataset attachments `{id, filename, aasm_state, content_type, is_jcamp, is_peak, thumb}` from the container JSON already loaded, plus optional `include_files=True` -> `att.load_file()` bytes for `.jdx`. No new ELN route (`GET /attachments/:id`); no ChemSpectra call; structure from `sample.molecule`. Inputs `type,id,analysis_id,dataset_id optional,include_files: false`. Read.

**get_safety_data**: `s.get_chemical()` :1080 -> `Chemical` (`.cas`, `.data` incl. `safetyPhrases`, `.safety_sheets`), `I.extract_safety_sheet(path)` :614 (H/P statements + section 9 from a stored PDF; ValueError for scanned PDFs), `I.find_safety_sheets(name, molecule, vendor)` :604 queries vendor sites (external). Inputs `sample_ids: array 1-25`, `extract: bool`. Result per sample `{cas, vendor, safetyPhrases, safety_sheets, physical}`. Read. Needs full read access (401 otherwise, `sample.py:~110`). "Signal word" absent from ELN (section 0).

**save_safety_sheet**: vendor: `ch = s.get_chemical(); ch.cas = ...; s.save_vendor_safety_sheet(ch, vendor_product)` :1105 (`vendor_product` key, e.g. `merckProductInfo`, from `I.find_safety_sheets`); PDF: `s.attach_safety_sheet(pdf_path, vendor_name, vendor_product, vendor_info, cas)` :1093. Inputs `sample_id`, `source: "vendor"|"pdf"`, vendor fields, `path`. Result `Chemical`. Write.

### M4.3 Import and reports

**preview_import**
- Client: `C.import_samples(path, as_chemicals, wait)` :735 **writes** (`POST /samples/import`, background `ImportSamplesJob`; no dry run in the ELN, `sample_api.rb:119-175`); it cannot be used. **Gap G14**: `chemotion_api.imports.preview_sample_file(path, limit=200) -> list[dict]`, a purely local parse (stdlib `csv`, `zipfile`+XML for xlsx, a small SDF block parser; no new dependency, no server call, no `molecules` POST). Per row: `row`, recognised columns (names from `lib/import/import_samples.rb:33-47`: `molfile`, `canonical smiles|canonical_smiles|cano_smiles|smiles`, `cas`, name, `density`, `molarity`, `purity`, `flash_point`, `location`, `decoupled`, `is_top_secret`, `dry_solvent`, `sample id` = update an existing sample ...), `structure` kind (molfile/smiles/cas/none), `would_create | would_update (sample id) | skipped (no structure, CAS or decoupled flag)`, notes for unreadable cells. State clearly that server-side structure resolution/CAS lookup is NOT simulated, so "what an import would create" is approximate. Inputs `path: str` (caller's), `limit`. Read.

**create_report**: `I.create_report(*elements, template='standard', wait=False, file_name=, description=, sample_settings=, reaction_settings=, si_reaction_settings=, page_break=, all_chemicals_in_schemes=, image_format=, molecule_serials=)` :324 -> `Archive` (`id`, `file_name`, `template`, `downloadable`); elements: samples and reactions only (`REPORTABLE_TYPES`). With `wait=False` the result is a queued `Archive` (`downloadable False`); ready later via `archive.refresh()` / `I.report_archives()`. Template `standard` and `supporting_information*`, `spectrum` -> docx; `rxn_list_xlsx|csv|html` -> other formats (description says Word only: Q7). Inputs `sample_ids`, `reaction_ids` (>=1 total, <=100), `template`, ... Result `{id, file_name, downloadable}`. Write.

**list_reports**: `I.report_archives()` :343 -> `list[Archive]`. Order: the client docstring says newest first; the ELN's order is not verified (`P:reports.py:142` does not sort; sort by `id` descending in the snippet). Inputs `limit`. Read. Download is outside the minimum list (Q8).

### M4.4 Notebook checks (new client code only)

**check_entries**: **Gap G15**. No ELN route and no client method. Contract `I.check_entries(collection=None, types=('reaction','sample'), checks=None, updated_from=None, updated_to=None, limit=200) -> list[Finding]`, `Finding = {type, id, short_label, check, message}`; built from listings (`C.get_reactions/get_samples(per_page=100, updated_from_date=...)`) and per-element loads. Proposed check catalogue (each documented and individually selectable): reaction: empty `status`; no description/observation; no temperature/duration; no products; product without real amount; no analyses; status Successful without analyses; sample: product sample without real amount; without purity/CAS/analysis; empty `short_label`-only records. Only elements the user can read (`can_update` ignored); never changes anything. Inputs `collection_id`, `checks: array enum`, `updated_from/to`, `limit<=500`. Read.

**summarize_work**: **Gap G15**. Contract `I.summarize_work(since, until, collection=None, types=(...)) -> dict {window, counts{type:{created, updated}}, items:[{type,id,short_label,name,status,updated_at}]}` using `C.get_<type>s(updated_from_date, updated_to_date)` (client already sends `from_date/to_date` as epoch s) plus a new `created=True` option (the payload has `filter_created_at` hard-coded False, `elements/__init__.py:231`; the ELN supports `filter_created_at`, `collection_helpers`). Inputs `since/until: ISO datetimes`, `collection_id optional`, `types`. Read.

### M5.1

**list_element_klasses**: `gm = I.generic_manager()` :971; `gm.load_all_elements()` :252 (`GET /generic_elements/klasses_all.json`, deprecated route that returns ALL klasses incl. inactive and built-ins, ELN `generic_element_api.rb:301`), `gm.load_all_segments()` :255, `gm.load_all_datasets()` :258; `gm.active_element_names(generic_only)` :229; `GenericElementKlass.klass_prefix/.name/.label/.icon_name`, version `k.revisions()`. Inputs `kind: "element"|"segment"|"dataset"`, `active_only: bool=true`. Result `[{name,label,klass_prefix,is_active,is_generic,version,desc}]`. Read. No gap (strict=False skips unparsable klasses with a warning).

### M5.2 Account

**get_account**: `u = I.get_user()` :259 (`Person|Admin|Group|Device`: id, email, first_name, last_name, initials, counters, layout, matrix, generic_admin, ...), `I.get_affiliations()` :270, `I.profile()` :665 (`Profile.data`, display flags, `structure_templates`), `I.get_user_labels()`, `u.get_groups()` (`user.py:421`), `I.two_factor_enabled()`, `I.api_tokens()` (names/expiry only), `I.ketcher_options()` :670. Never return tokens. Inputs `parts: array`. Read. No gap.

**update_account_settings** (one setting per call): `p = I.profile(); p.show_external_name|show_sample_name|show_sample_short_label|curation = ...; p.data[key] = ...; p.save()` (`profile.py:41`); `I.save_ketcher_options(dict)` :674; `I.set_short_label_counter(type, value)` :699; `I.set_reaction_short_label(prefix, count)` :703; inventory: `I.set_inventory_label(prefix, name, counter, *collections)` :595. Inputs `setting: enum(display_flag|profile_data|ketcher_options|short_label_counter|reaction_short_label|inventory_label)`, `key`, `value`. Write (counters can repeat labels). Gap none. Password/2FA/token creation are out (account security is extended).

**edit_affiliations**: read exists (`User.get_affiliations` `user.py:191`). **Gap G19**: `User.add_affiliation(organization, country=None, department=None, group=None, from_=None, to=None) -> Affiliation` (`POST /api/v1/affiliations`, `from/to` strings `YYYY-MM`), `User.update_affiliation(aff, **fields)` (`PUT /api/v1/affiliations`, body incl. `id` and `organization`), `User.delete_affiliation(aff)` (`DELETE /api/v1/affiliations/:id`) (ELN `affiliation_api.rb:47-103`, frontend `UserSettingsFetcher.js`). Inputs `action: add|change|delete`, fields, `confirm` for delete. Class: destructive (delete).

**edit_group**: `p = I.get_user()` (Person); `p.create_group(first, last, abbr, email=None, users=[ids])` :388; `g = p.get_groups()[i]`; `g.add_users(*users)` :268 / `add_users_by_id` :279, `g.remove_users(*users)` :295 / `remove_user_by_id` :302, `g.promote_admin(user_id)` :311 / `demote_admin` :316, `g.delete()` :325. Users via `I.find_user_by_name(name)` :384 (top 3). Inputs `action: create|add_members|remove_members|set_admin|delete`, ... , `confirm` for delete. Class: destructive (delete). Gap none.

**list_notifications / update_notifications**: **Gap G20**: client only has an internal poller (`P:notifications.py:18`, `GET /messages/list?is_ack=9`). Contract: `I.notifications(is_ack=0|1|2|9) -> list[dict]` (`GET /api/v1/messages/list`, fields id, message_id, subject, content, channel_type, sender_id, sender_name, receiver_id, is_ack, timestamps; 0 = unread, 1 = read, 2 = archived, 9 = all; the list route auto-acks channel-5 and silent messages), `I.notification_channels() -> list[dict]` (`GET /messages/channels_user`: id, subject, msg_template, user_id set when subscribed), `I.acknowledge_notifications(ids, archive=False)` (`PUT /messages/ack` `{ids, archive}`), `I.set_channel_subscription(channel_id, subscribe: bool)` (`POST /messages/subscribe`) (ELN `message_api.rb`, `MessagesFetcher.js`). Inputs list: `is_ack`; update: `action: ack|archive|subscribe|unsubscribe`, `ids|channel_id`. Classes: read / write.

**list_text_templates**: `tt = I.text_templates()` :359; `tt.predefined_names()` :74, `tt.predefined(name)` :81 (`.ops`, `.text`), `tt.personal()` :116. Inputs `scope: personal|predefined|all`, `name`. Read.
**edit_text_template**: `tt.create_personal(name, ops)` :123, `tt.update_personal(t)` :136, `tt.delete_personal(t|id)` :148. (`create/update/delete_predefined` :89-98 need admin: extended.) Inputs `action: add|change|delete`, `name|id`, `text|ops`, `confirm` for delete. Class: destructive (delete).

### M6 Meta tools (no client call)

**find_operation** (read): searches the tool catalog (this inventory) by description; returns name, effect class, input schema. **run_read_operation** (read) / **run_write_operation** (destructive in the catalog, Q12; `confirm` is passed through and the target's rule applies): delegate to the specific tool's template; no client receiver of their own. Inputs `operation_id: str` (a tool name), `arguments: object`. `run_write_operation` must refuse a `read` tool id and vice versa, and must refuse destructive tools without `confirm: true`.

## 3. Documented-method classification (`references/api.md` sections 1-25, SKILL.md)

Legend: **min(tool)** minimum; **ext 8.1** admin; **ext 8.2** optional services (SciFinder, predictions, compute, sample tasks, instruments, ChemSpectra writes); **ext 8.3** other; **setup** caller setup. Methods not listed in a row follow the row's default.

| Receiver | Methods | Class |
|---|---|---|
| Instance (1) | `Instance(...)`, `__enter__/__exit__`, `test_connection`, `login`, `login_token`, `token`, `host_url` | setup |
| | `get_user` | min(get_account, edit_group) |
| | `find_user_by_name` | min(edit_group) |
| | `get_root_collection`, `get_collection_by_id` | min(list_collections, get_collection, and all collection tools) |
| | `get_collection_of_element` | ext 8.3 |
| | `get_sample`, `get_reaction`, `get_wellplate`, `get_research_plan`, `get_generic_by_name/label`, `get_screen`, `get_cell_line`, `get_sbmm_sample`, `get_device_description`, `get_vessel` | min(get_elements and the per-type tools) |
| | `get_json_ld_id`, `get_all_types`, `all_element_classes` (Instance), `get_vessel_template`, `vessel_templates`, `new_vessel_template` | ext 8.3 except `new_vessel_template` min(create_elements) and `all_element_classes` min(list_element_klasses, get_sample fix) |
| | `search_sample`, `search_reaction`, `search_structure` | min(search_advanced, search_structure, find_similar_reactions) |
| | `molecule()` (`create_molecule_by_smiles/molfile`) | min(change_sample_structure, search_structure); rest of `MoleculeManager` (`get_names`, `add_name`, `get_molecule_by_inchikey`, `load_cas`, `lookup_cas`, `render_svg`, `load_svg`, `molecular_weight`) ext 8.3 |
| | `get_solvent_list` | ext 8.3 (creating samples is out of the minimum) |
| | `get_profile_manager` (converter profiles: `profiles`, `get_profile`, `new_profile_from_file`, `Profile.save/delete`) | ext 8.3 (preview_import does not need them) |
| | `generic_manager()` and its `load_all_*`, `active_element_names` | min(list_element_klasses); `get_element/get_segment/get_dataset`, authoring (`create_new_element`, fields, layers, save), hub, revisions, `delete(confirm=)`, ontology, `ols_terms`: ext 8.3 (admin parts ext 8.1) |
| | `inbox` (`unlinked_attachments`, `assign`, `upload`, `search_*`) | `assign` min(attach_files); others ext 8.3 |
| | `device_manager` | ext 8.1 |
| | `spectra()` (`save`, `infer`, `regenerate*`, `lcms_page`, `convert`, `combine`, `layouts`, `nmrium_url`) | ext 8.2 (get_spectrum needs a new read helper, G13) |
| | `import_zip` | ext 8.3 |
| | `suggestions` | min(search_elements, optional) |
| | `doi_metadata` | min(add_literature) |
| | `find_sample_by_short_label`, `find_reaction_by_short_label` | min(search_elements) |
| | `report_templates` | ext 8.3 (create_report accepts template names); `create_report`, `report_archives` min(create_report, list_reports) |
| | `get_affiliations` | min(get_account, edit_affiliations); `get_user_labels`, `save_user_label` | min(list_labels) / ext 8.3 |
| | `text_templates()` personal methods | min(list_text_templates, edit_text_template); `create/update/delete_predefined`, `toolbar`, `set_toolbar` ext 8.1/8.3 |
| | `profile`, `ketcher_options`, `save_ketcher_options`, `set_short_label_counter`, `set_reaction_short_label`, `set_inventory_label`, `inventory_collections` | min(get_account, update_account_settings) |
| | `two_factor_enabled` | min(get_account); `request_two_factor_change`, `api_tokens` (list min get_account), `create_api_token`, `revoke_api_token` | ext 8.3 (security) / setup (token creation) |
| | `scifinder_credential`, `scifinder_search`, `simulate_nmr`, `predict_products/reactants`, `compute_tasks`, `submit_compute_task`, `sample_tasks`, `create_sample_task`, `instruments` | ext 8.2 |
| | `find_safety_sheets`, `download_safety_sheet`, `extract_safety_sheet` | min(get_safety_data, save_safety_sheet) (download: ext 8.3) |
| | `research_plan_table_schemas` | min(list_table_layouts); `save_/delete_research_plan_table_schema` ext 8.3 |
| Collections (2, 17) | `get_path`, `get_root`, `find`, `walk`, `get_collection`, `children`, `id`, `label`, aliases | min(list_collections, get_collection) |
| | `get_or_create_collection`, `add_collection`, `move`, `RootCollection.save/move/add_collection`, `label` setter | min(create_collection, update_collection) |
| | `Collection.delete`, `RootCollection.delete` | ext 8.3 (no minimum tool deletes collections) |
| | `get_samples ... get_wellplates`, `get_screens ... get_vessels`, `get_generics_*`, `get_elements_of_iri` | min(list_elements); `get_elements_of_iri` ext 8.3 |
| | `new_*` | min(create_elements); `new_sample*`, `new_solvent`, `new_reaction` ext 8.3 (removed tools) |
| | `assign_elements`, `remove_elements`, `move_elements` | min(add_elements_to_collection, organize) |
| | `delete_elements`, `Element.delete` | ext 8.3 |
| | `split_*`, `create_wellplates` | min(split_elements, create_wellplate) |
| | `import_samples`, `export_elements`, `export_reaction_smiles`, `export_zip`, `gate_token`, `register_gate`, `check_transmission`, `transmit` | ext 8.3 |
| | `share`, `get_shares`, `update_share`, `unshare`, `take_ownership` | ext 8.3 (`get_shares` read used by get_collection) |
| | `metadata`, `save_metadata`, `references`, `inventory_label` | min(get_collection, update_collection) |
| | `sync_root`, `all` | min(list_collections) |
| ElementSet (3) | `page`, `max_page`, `iter_*`, `next/prev_page`, `len` | min(list_elements) |
| AbstractElement (4, 18) | `id, name, short_label, element_type, last_update, json_data, json_ld, properties, segments, analyses, attachments`, `load`, `save` | min(get_elements, update_records, ...) |
| | `url`, `open` | ext 8.3 (`url` may be added to results) |
| | `move_to`, `assign_to`, `remove_from` | min(organize) via collection methods; ext 8.3 as element methods |
| | `comments`, `add_comment`, `private_note`, `set_/delete_private_note`, `references`, `add_/remove_reference`, `set_reference_type` | min(add_comment, edit_notes, add_literature) |
| | `versions`, `Version.changes/revert` | ext 8.3 (M2.4 note) |
| | `save_analyses`, `delete_analysis`, `linked_research_plans`, `measurements`, `create_measurements` | min(create_analysis, update_analysis, delete_analysis); `linked_research_plans` min(get_sample); measurements ext 8.3 |
| Sample (5) | `molecule`, `set_amount`, `get_amount`, `allowed_quantity_units`, `gram/mol/liter`, `equivalent`, `reference`, `reaction`, `role_in_reaction`, `is_mixture`, property keys | min(get_sample, update_sample, calculate_stoichiometry) |
| | `gas_type`, `set_gas_type`, `allowed_gas_types` | min(get_reaction, calculate_stoichiometry reads); writes ext 8.3 |
| | `split`, `copy`, `toggle_decoupled`, `load_image`, `components`, `save_components` | `components` min(get_sample, update_sample); `copy/split` used by scale_reaction; rest ext 8.3 |
| | `get_chemical`, `Chemical`, `attach_safety_sheet`, `save_vendor_safety_sheet` | min(get_safety_data, save_safety_sheet) |
| Reaction (6, 7) | material lists, `reference_sample`, `variations`, `gas_schema`, `get_feedstock/get_catalyst`, `update_equivalent/amount`, properties keys, `Temperature` | min(get_reaction, calculate_stoichiometry, remove_materials, design/variation tools); `MaterialList.append/append_no_split` ext 8.3 (editing materials removed from minimum) except use inside scale_reaction |
| | `Variations.add_new/remove`, `Variation.*`, `SampleVariation.*` | min(create_variation_screen, edit_variation_rows, analyze_screen, reaction_series_table) |
| | `render_scheme_svg`, `report_docx`, `export_samples_excel`, `load_image` | ext 8.3 |
| ResearchPlan (8, 18) | `body`, `add_richtext`, `add_table`, `add_image`, `RichText.*`, `Table.*` | min(get/create/edit_research_plan_body) |
| | `metadata`, `save_metadata`, `upload_svg` | ext 8.3 |
| Wellplate (9, 18) | `wells`, `save`, `properties` | min(get/create/assign_wells/remove_well_samples) |
| | `import_spreadsheet`, `download_template` | min(import_wellplate_spreadsheet); `export_samples_excel` ext 8.3; `resize` min(create_wellplate) |
| Generic (10) | `properties`, `label`, `klass_*`, `wf_*`, `field`, `layers_without_fields` | min(update_records, get_elements) for property access; `wf_*` workflow calls ext 8.3 |
| | template authoring (`GenericElementKlass`, `create_new_element`, `FieldType`, `add_field`, ontology, `save`, `is_active`), hub, `revisions`, `delete(confirm=)`, `download` (23) | ext 8.3 (authoring/admin: ext 8.1) |
| | `export_docx`, `variations()`, `save_variations`, `export/import_variations`, `create_mtt_request`, `mtt_requests`, `variation_key` (23) | ext 8.3 |
| Segments (11) | `segments[...]`, `available`, `get`, `field`, `field_type`, `options`, `units` | min(update_sample/update_records segments) |
| Analyses (12) | `AnalysesList.by_name/by_id/add_analyses`, `Analyses.*`, `add_dataset`, `dataset_by_name`, `preview_image`, `Dataset.*`, `write_zip`, `write_data_set_xlsx` | min(get/create/update/delete_analysis, attach_files); `write_zip/xlsx` ext 8.3 |
| | `Attachments.add_file/load_attachment`, `Attachment.load_file/save_file/delete/unlink/load_image/load_thumbnail/load_annotation/save_annotation` | min(record_files, delete_analysis); load/save file, image, annotation ext 8.3 |
| Converter (13) | `ProfileManager`, `Profile` | ext 8.3 |
| Search (14) | searcher builders, `EnumMatch`, `EnumConnector` | min(search_advanced) |
| Enums (15) | `QuantityUnit`, `GasType` | min |
| Exceptions (16) | all | n/a (error mapping) |
| Specific element types (19) | `Screen` (`wellplate_ids`, `research_plan_ids`, properties) | min(edit_screen_contents); `CellLine`, `DeviceDescription`, `SbmmSample`, `VesselTemplate`, `Vessel` | min(create_elements, update_records, get_elements) |
| Molecules (20) | see Instance row; `Component`, `sample.components`; `col.new_sample_molfile` | min(change_sample_structure) / ext 8.3 |
| Inbox/spectra (21) | see Instance rows | ext 8.3 / 8.2 |
| Reports (22) | `create_report`, `report_archives`, `Archive.refresh` | min(create_report, list_reports); `Archive.download/delete`, `export_*` ext 8.3 |
| LabIMotion (23) | see Generic | ext 8.3 |
| Account (24) | see Instance rows | min / ext 8.2 / setup |
| Admin (25) | all `Admin` methods | ext 8.1 |
| README/SKILL | `element.open()/url()`, `Instance(url).login(...)`, `token=` | setup / ext 8.3 |

## 4. Computed tools (reference values from the ELN formulas)

Paths: ELN = a `chemotion_ELN` checkout (branch `variation-reaction-schema`, v4.0.2 + 69 commits, HEAD b8258cf1e). Client = `chemotion_api/` of this branch. In the lists below `S:` = `app/javascript/src/`, `RV:` = `S:apps/mydb/elements/details/reactions/variationsTab/`, `SC:` = `S:apps/mydb/elements/details/reactions/schemeTab/`.

**Key fact for all four tools.** The ELN has no stoichiometry service. All maths is frontend JS on the models `S:models/Sample.js` and `S:models/Reaction.js`, driven by `SC:ReactionUpdateUtils.js`. The server only stores what the frontend sends (`reactions_samples.equivalent` holds a product's yield as a fraction). The Ruby side has no scaling, no DoE and no cross-row analysis. Searched `app lib config` for design-of-experiments and scale/duplicate logic and found none.

**Variations format drift (matters for analyze_screen / reaction_series_table).** The client reads and writes the OLD variations body: a list of rows `{id:int, properties, metadata, startingMaterials|reactants|products|solvents: {sample_id: {mass, amount, volume, equivalent|yield, aux{...}}}}` (`reaction.py:231-587, 655-960`). That is what ELN <= v4.0.2 stores. The checked-out ELN branch stores a diff list per row (`{id: uuid, idx, group:[major,minor], analyses, notes, data:{diff of reaction attributes}}`). It converts old bodies on save (`app/usecases/reactions/normalize_variations.rb`, `convert_legacy_variations.rb`) and in the browser (`RV:ReactionVariationsLegacyConversion.js:74`, `RV:ReactionVariationsUtils.js:347-360`). The client's `Variations.populate` does `max(variation['id'])` (`reaction.py:~847`), which assumes integer ids, so it would likely fail on uuid ids from a diff-list ELN. This is not run, only read. Specify reference values from the formulas, not from a stored `variations` blob, and state which ELN version the test targets.

---

### 1. calculate_stoichiometry

### (a) ELN formulas

Amount model. A sample stores one amount `{value, unit}` in g, mg, l or mol, as target or real (`S:models/Sample.js` `amountType` 1159, `defaultAmountType` 1167: target while only a target is set, else real). The other two units are derived (`amount_g` 1253, `amount_l` 1257, `amount_mol` 1262). Products edited in the scheme tab normally use real amounts. MW = `molecule_molecular_weight` (1670; `molecular_mass` if decoupled). `purity` defaults to 1 (`|| 1.0`).

| Conversion | Formula | Where |
|---|---|---|
| g -> mol | n = g * purity / MW | `Sample.js:1441` (`convertGramToUnit`, 1378) |
| mol -> g | g = n / purity * MW | `Sample.js:1498-1503` (`convertToGram`, 1449) |
| l -> g (density) | g = V[L] * density[g/mL] * 1000 | `Sample.js:1491-1493` |
| g -> l (density) | V[L] = g / (density * 1000) | `Sample.js:1423-1426` |
| l -> g (molarity) | g = V[L] * M * MW (purity NOT used) | `Sample.js:1488-1490` |
| g -> l (molarity) | V[L] = g * purity / (M * MW) | `Sample.js:1420-1422` |
| mol with molarity | n = amount_l * M | `Sample.js:1438-1440` |
| density / molarity switch | `has_density` = density > 0 and molarity == 0; `has_molarity` = molarity > 0 and density falsy. With both set, litres convert to 0. | `Sample.js:1209-1215`; `setDensity` zeroes molarity, `setMolarity` zeroes density (1140-1157) |
| polymers | n = loading[mmol/g] * g / 1000 | `Sample.js:1385-1390` |

Equivalent (starting materials, reactants, solvents):
- eq = n / n_ref, with n_ref = `referenceMaterial.amount_mol`. The reference itself is 1. It is independent of the coefficient ("NB: sample equivalent independent of coeff").
- Code: `SC:ReactionUpdateUtils.js:1952-1992` (`updatedSamplesForEquivalentChange`, branches ~1984-1999), `1729-1878` (`updatedSamplesForAmountChange`, branch ~1824-1834 solvents included), `Reaction.js:1290-1298` (`_updateEquivalentForMaterial`), `Reaction.js:1372-1400` (`refreshEquivalent`).
- If n_ref is 0, non-finite or missing, eq = 0 (`ReactionUpdateUtils.js:1993-1996`). With no reference nothing is computed.
- `Reaction.referenceMaterial` = first of `allReactionMaterials` with `reference` (`Reaction.js:1229`). Only starting materials and reactants (and SBMM) can be the reference.
- Equivalents locked (`switchEquiv`, `ReactionUpdateUtils.js:343`): editing a non-reference amount rebases the reference, n_ref = n_edited / eq_edited (`Reaction.js:1845-1890`). Editing the reference sets every other n = eq * n_ref via `handleEquivalentBasedAmountUpdate` (`ReactionUpdateUtils.js:1903-1950`). This is the only proportional "scale" mechanism in the UI.
- Editing an equivalent sets n = eq * n_ref (`ReactionUpdateUtils.js:1957-1975`).

Coefficient (stoichiometric number):
- coeff_ratio = (product.coefficient || 1) / (reference.coefficient || 1) (`ReactionUpdateUtils.js:1733-1734`).
- Must be a positive integer, else reset to 1 with an error (`updatedSamplesForCoefficientChange`, 2053-2072).
- It only enters yields and max amounts.

Product yield (a fraction 0-1, shown as %), non-polymer, non-gas:
- yield = n_prod / n_ref / coeff_ratio, where n_prod = g * purity_prod / MW_prod (`ReactionUpdateUtils.js:1760-1770` and 1810-1818).
- If n_ref is 0: yield = 0.
- If n_prod = 0 and g = 0: yield = 0 (1859-1861).
- Cap: if `amount_g > maxAmount`, yield = 1 and a warning shows (1862-1866, `triggerNotification`).
- maxAmount (g) = n_ref * coeff_ratio * MW_prod / purity_prod (`ReactionUpdateUtils.js:1757-1759, 1872-1877`; `Sample.js:2032-2039` `calculateMaxAmount` ignores purity; `Reaction.js:1599` `updateMaxAmountOfProducts` uses the first reference starting material).
- Alternative path (after an equivalent edit): yield = amount_g / maxAmount (`ReactionUpdateUtils.js:971-991`). It equals the mol form because both carry purity_prod.
- Polymer products use loading-based yield (`checkMassPolymer`, 1674-1706; `calculateEquivalent`, 1574-1607). Weight-percentage schemes use `calculateAmountBasedOnWeightPercentage` (`Sample.js:2958`).

Gas schema. Constants R = 0.0821, T_feedstock = 294 K, ppm factor 1e6 (`S:utilities/UnitsConversion.js:19-21`). Temperature in K is `abs(...)` of the converted value (68-81).
- Feedstock mol = V_vessel * purity / (R * 294) (`UnitsConversion.js:162`); feedstock litres = n * R * 294 / purity (109).
- Gas product mol = ppm * V_vessel / (R * T_K * 1e6) (126-131); gas volume = n * R * T_K (113-123); concentration (mol/L) = ppm * 4.1e-8 (140-143).
- Gas yield = n_gas / n_feedstock, capped at 1 (`ReactionUpdateUtils.js:971-977, 1880-1892`) = ppm * 294 / (T_K * 1e6 * purity_feedstock).
- TON = n_gas / n_catalyst (`UnitsConversion.js:175-183`, `Sample.js:1327-1335`; the catalyst mol comes from `GasPhaseReactionStore`). TOF = TON / time in h (`calculateTONPerTimeValue`, `UnitsConversion.js:185-`).

Variations-table version of the same maths, for rows (ELN <= v4.0.2, via `git show v4.0.2:` of `RV:ReactionVariationsMaterials.js`):
- `getMolFromGram` 283 (g * purity / MW; with molarity it round-trips through litres to the same value); `getGramFromMol` 297; `getVolumeFromGram` 307; `getGramFromVolume` 316.
- `computeEquivalent` 343 = n / n_ref.
- `computePercentYield` 348 = min(n / n_ref / coeff_ratio, 1) * 100 (no cap for polymers).
- `computePercentYieldGas` 357.
- `updateYields` 408, `updateEquivalents` 425.
- `EquivalentParser` (Components.js:56): n = n_ref * eq, then mass and volume.

On the dev branch a row is a diff over a cloned Reaction. Derived values come from the same Sample/Reaction code: `RV:ReactionVariationsUtils.js:111-207` (`productYield` 130-141: same formula plus the cap; `refreshDerivedValuesOf` 143-191, `deriveEquivalent`).

### (b) What the client computes

| Item | Client | vs ELN |
|---|---|---|
| g/mol/l conversions | `elements/utils/__init__.py` `_get_from_gram` 46, `_get_from_mol` 67, `_get_from_liter` 88, `calculate_quantity` 108; used by `Sample._get_converted_amount` (`sample.py:893`), properties `gram`/`mol`/`liter` (869-891) | Matches. l->g with molarity uses purity 1 (`_get_from_liter` ~100) and g->l divides by M*MW with purity, as ELN. Real/target by role (products real, rest target, `sample.py:1541`), whereas ELN uses real once a real amount exists. Minor difference: molarity wins if both molarity and density are set; ELN returns 0 litres. |
| Gas | `GasCalculations` (`utils/__init__.py:143-221`, same constants, `_gas_converter` 208) | Matches (ppm, V, T). |
| Equivalent (SM/reactant) | `Sample.update_equivalent` 1474 -> `_set_equivalent` 1498 -> `get_equivalent` (`elements/utils/equivalent.py:33`) = mol/ref_mol; reference = 1; `None` if incomplete | Matches. Locked-equivalent mode does not exist (equivalents are always recomputed). |
| Solvent equivalent | `get_equivalent` returns `None` for `solvents` | Differs: ELN gives n_solvent/n_ref when a density or molarity exists. |
| Product yield | same function: `mol / ref_mol / (coeff_p / coeff_ref)` (`equivalent.py:50-55`); stored fraction in `properties['equivalent']`; `Reaction._yield_to_serialise` (`reaction.py:1460`) = equivalent * 100 | Matches the formula, but NO cap at 1, no maxAmount, no polymer/weight-% handling. |
| Gas product yield | `calculate_equivalent_for_gas_product` (`equivalent.py:11-30`) = ppm*294/(purity_feed*T*1e6) | Matches; not capped. |
| TON/TOF | none computed (only stored fields `models.py:75-84`; written to variation gas entries `reaction.py:522`) | Missing. |
| maxAmount (theoretical mass) | none | Missing. |
| Setting by equivalent | `Sample.set_amount(value, QuantityUnit.Equivalent)` (`sample.py:1554`) = mol of reference * eq | Matches. |
| Variation rows | `SampleVariation.set_quantity` 363 (g: value/MW*purity; mol; l*molarity or density path), `get_mass` 441 (n*MW/purity), `get_volume` 423, `get_equivalent_or_yield` 408 (amount / ref amount; ref falls back to 1 if missing, `Variation.get_ref_amount` 676), `set_yield` 334 (amount = ref * pct/100) | Differs: variation yield has NO coefficient ratio and NO cap; with no reference the ELN skips the row and the client divides by 1. `set_equivalent` 318 matches. |

For the tool: compute n_ref, then per material the g/mol/l triple, eq or yield, maxAmount, and gas TON. Use the Sample-level path (`sample.mol`, `sample.gram`, `sample.liter`, `sample.equivalent`) for existing reactions. Add a cap at 1 and a maxAmount as an ELN-parity layer in the tool (or the client).

### (c) Reference cases (arithmetic by hand)

**Case 1.1: unit conversions of one sample.**

| Input | Steps | Expected |
|---|---|---|
| Ethanol, MW 46.07, density 0.789, purity 1, 5 mL | g = 0.005 L * 0.789 * 1000 = 3.945 g; n = 3.945 / 46.07 | 3.945 g, 0.085631 mol (85.631 mmol) |
| Same, purity 0.96 | n = 3.945 * 0.96 / 46.07 | 0.082205 mol |
| Ethanol 0.100 mol, purity 0.96 (reverse) | g = 0.1 * 46.07 / 0.96 = 4.79896 g; V = 4.79896 / (0.789*1000) = 6.0823e-3 L | 4.7990 g, 6.082 mL |
| n-BuLi 2.5 M, MW 64.06, 4 mL, purity 1 | n = 0.004 * 2.5 = 0.0100 mol; g = 0.004 * 2.5 * 64.06 = 0.6406 g | 0.0100 mol, 0.6406 g |
| Asymmetry check: 0.6406 g of the same, purity 0.9 | l = 0.6406*0.9/(2.5*64.06) = 3.6e-3 L; n = 3.6e-3*2.5 = 9.0e-3 mol (consistent); but 4 mL at purity 0.9 -> g still 0.6406 | 3.600 mL / 0.00900 mol |

**Case 1.2: equivalents, yield, max amount (NaBH4 reduction).** Benzaldehyde MW 106.12 (reference, 1.000 g, purity 1); NaBH4 MW 37.83, 0.600 g; benzyl alcohol MW 108.14 (coefficient 1 everywhere).
- n_ref = 1.000 / 106.12 = 9.4233 mmol.
- NaBH4: n = 0.600 / 37.83 = 15.860 mmol; eq = 15.860 / 9.4233 = 1.6831. Reverse: 1.5 eq -> n = 14.135 mmol -> g = 14.135e-3 * 37.83 = 0.5347 g (purity 0.98: 0.5456 g).
- maxAmount of product = 9.4233e-3 * 108.14 = 1.01904 g.
- Product real 0.850 g, purity 1: n = 0.850 / 108.14 = 7.8602 mmol; yield = 7.8602 / 9.4233 = 0.83412 (83.41 %). Check: 0.850 / 1.01904 = 0.83412.
- Product purity 0.95: n = 0.850 * 0.95 / 108.14 = 7.4672 mmol; yield 0.79242; maxAmount (with purity) = 1.01904 / 0.95 = 1.07267 g; 0.850 / 1.07267 = 0.79242.
- Product 1.200 g: 1.200 > 1.01904 -> ELN yield = 1.000 (100 %, capped, warning). Client sample-level would give 1.200/1.01904 = 1.1776 (117.8 %): a known drift to record.

**Case 1.3: coefficient (2 A -> B).** Benzaldehyde coefficient 2, reference, 2.000 g; benzoin MW 212.25, coefficient 1, real 1.500 g.
- n_ref = 2.000 / 106.12 = 18.847 mmol; coeff_ratio = 1/2 = 0.5.
- maxAmount = 18.847e-3 * 0.5 * 212.25 = 2.0001 g.
- n_prod = 1.500 / 212.25 = 7.0671 mmol; yield = 7.0671 / 18.847 / 0.5 = 0.75000 (75.00 %; 0.74996 unrounded).
- A starting material with coefficient 2 still has eq = n / n_ref. Without the coefficient ratio a variation row would show 37.5 % (the client's `SampleVariation` drift).

**Case 1.4 (gas schema).** Vessel 25 mL = 0.025 L, feedstock purity 1, gas product 5000 ppm at 25 degC (T = 298.15 K), catalyst 1.0e-6 mol, time 2 h.
- n_gas = 5000 * 0.025 / (0.0821 * 298.15 * 1e6) = 125 / 2.44781e7 = 5.1066e-6 mol.
- n_feed = 0.025 * 1 / (0.0821 * 294) = 1.03574e-3 mol; yield = 5.1066e-6 / 1.03574e-3 = 0.0049304 (0.4930 %); closed form 5000*294/(298.15*1e6) = 0.0049304.
- Gas volume = 5.1066e-6 * 0.0821 * 298.15 = 1.25e-4 L; TON = 5.1066e-6 / 1e-6 = 5.1066; TOF = 5.1066 / 2 = 2.5533 TON/h.

---

### 2. scale_reaction

### (a) ELN

There is no scale feature in the ELN (searched the reaction frontend and `app/api`; the only "scaling" is the locked-equivalent proportional update above, and `Sample.updateMixtureComponentAmounts`, `Sample.js:856-870`, which scales mixture solvent volumes by the mass ratio). What exists is **copy reaction**:
- UI: `S:components/common/CopyElementModal.js:58-64` asks "keep amounts?" -> `ElementActions.copyReaction(element, colId, keepAmounts)` (`S:stores/alt/actions/ElementActions.js:564-579`) -> `ElementStore` 989-998 -> `Reaction.copyFromReactionAndCollectionId` (`Reaction.js:849-864`) -> `Reaction.buildCopy(params, keepAmounts)` (`Reaction.js:724-791`).
- `copyFromReactionAndCollectionId` resets role, timestamps, `rf_value`, status and copies segments, and sets `origin = {id, short_label}`.
- `buildCopy` assigns a new short label, replaces every material by `Sample.copyFromSampleAndCollectionId` (`Sample.js:93-`, `buildCopy` 384: new short label, `gas_type` re-set from the source), and rebuilds the product names. Variations are copied by `copyVariationForReactionCopy` (`Reaction.js:247`): new ids, analyses dropped.
- `keepAmounts = false`: `_real_amount_value = null` for SM, reactants, solvents, purification solvents (the target amount stays). Their equivalents are nulled unless a target amount or the reference flag exists. Products lose real AND target amount and equivalent.
- `keepAmounts = true`: everything stays.
- Server: `POST /api/v1/reactions` (`app/api/chemotion/reaction_api.rb:~296-345`) takes `origin`, checks read rights on the source (`readable_origin_reaction`, 30), renames products from the origin short label to the new one (327-331), and `Usecases::Reactions::UpdateMaterials` (`origin_reaction:`) lets a split of an origin material join the copy.

So `scale_reaction` = copy + multiplying amounts by factor f. Proposed rules (these are NOT an ELN behaviour; record this in the tool description):
1. f is given directly, or computed from a target: f = target_n_ref / n_ref after converting the target (g, mol, mL via the reference's MW/purity/density) to mol of the reference material. Without a reference, only an explicit f is allowed.
2. Multiply by f the **target amount value** (keep its unit) of every starting material, reactant and solvent / purification solvent. All conversions g<->mol<->l are linear, so f in the stored unit equals f in mol; eq stays unchanged. This is exactly what locked equivalents do in the UI.
3. Products: the ELN default copy clears real amounts. Either clear them (default, a scaled run has no results) or, as an option, set expected amounts = f * (maxAmount x yield). Do not multiply experimental real amounts.
4. Gas schema: vessel size, ppm and catalyst do not scale linearly; refuse or leave gas-phase data unchanged and say so. Mixtures (components) and polymers need special handling: reject.

### (b) Client

- No reaction copy exists (`grep copy|duplicate`: only `Sample.copy` `sample.py:1163`, `Sample.split` 1127, `MaterialList` copy rules `reaction.py:154-171`; `MISSING_FEATURES.md` has no entry for reactions). `MCP_MILESTONES.md:96` already says `scale_reaction` creates a reaction in several calls.
- Needed calls: `collection.new_reaction()` (`collection.py:1303`); copy `properties` that are plain fields (name, description, temperature, duration, rxno, solvent, `vessel_size`, `gaseous`, ...); for each material of the source append to the new reaction's `starting_materials` / `reactants` / `products` / `solvents` / `purification_solvents`. `MaterialList._prepare_element` (`reaction.py:154`) does `element.split()` for SM and reactants (new child samples with split label), `element.copy()` for products (`sample.py:1163`: saved, new short label, unsaved), and attaches solvents as is. Then `new_sample.set_amount(value*f, unit)` (`sample.py:1554`; for products the real amount; skip them), `new_sample.reference = ...` / `reaction.reference_sample = ...` (`reaction.py:1274`), copy coefficient and purity, then `reaction.save()`. Solvents attached as is would be linked to two reactions: use `collection.new_solvent(name)` or split.
- Differences from the ELN copy: the ELN makes plain copies (`buildCopy`, new unlinked samples with origin recorded), the client makes splits (children of the source sample). Equivalents are recomputed by the client after each `set_amount` (`sample.py:1462`).
- Not carried over unless added: segments, analyses, variations (the ELN copies variations), literature, vessel_size.

### (c) Reference cases

Source reaction: benzaldehyde 1.000 g (reference, MW 106.12), NaBH4 0.600 g (MW 37.83, eq 1.6831), ethanol solvent 5.0 mL, product benzyl alcohol real 0.850 g (yield 83.41 %).

**Case 2.1: factor f = 2.5.**
- Benzaldehyde 1.000 * 2.5 = 2.500 g = 23.558 mmol (9.4233 * 2.5); NaBH4 0.600 * 2.5 = 1.500 g = 39.651 mmol; eq = 39.651 / 23.558 = 1.6831 (unchanged); ethanol 5.0 * 2.5 = 12.5 mL.
- Product: real amount cleared (default); expected max = 1.01904 * 2.5 = 2.5476 g; at the 83.41 % yield of the source, 2.125 g if "expected amounts" is chosen.

**Case 2.2: target amount: reference to 5.000 mmol.**
- f = 5.000e-3 / 9.4233e-3 = 0.53060. Benzaldehyde = 0.5306 g; NaBH4 = 0.600 * 0.5306 = 0.3184 g (8.416 mmol, eq 1.6831); ethanol = 5.0 * 0.5306 = 2.653 mL; max product = 5.000e-3 * 108.14 = 0.5407 g.
- Same with "target 0.500 g benzaldehyde": f = 0.5 exactly; NaBH4 0.300 g; ethanol 2.5 mL.

**Case 2.3: reference given in volume.** Benzaldehyde density 1.044 g/mL, 1.00 mL: g = 1.044, n = 1.044 / 106.12 = 9.838 mmol. Target 3.00 mL gives f = 3; the scaled target amount is 3.00 mL (stored unit l: 0.003), g = 3.132, n = 29.51 mmol. The check is that the stored unit is kept and only the value is multiplied.

---

### 3. analyze_screen

### (a) ELN

The ELN computes no cross-row analysis (no summary, ranking or statistics anywhere in the variations tab or on the server). What it does define is the per-row numbers, which analyze_screen must reproduce:
- Per row and product: mass, amount (mol), volume, yield %; per SM/reactant: eq (all derived from the formulas in section 1; v4.0.2 `computeDerivedQuantitiesVariationsRow`, `RV:ReactionVariationsMaterials.js:718`: `updateEquivalents` then `updateYields`, then gas TON/TOF `updateVariationsRowOnCatalystMaterialChange` 677 and gas yield `...FeedstockMaterialChange` 702).
- Row yield = per product `min(n_prod / n_ref / coeff_ratio, 1) * 100`, where the reference is the reference material **of that row** (`getReferenceMaterial` 325) and n_ref is the row's own amount. Rows without a reference or with n_ref = 0 get yield 0 (dev branch `RV:ReactionVariationsUtils.js:130-141`) or are left untouched (v4.0.2).
- Dev branch: yields are always worked out from amounts, never taken from the stored value, because the stored one can be stale (`RV:ReactionVariationsUtils.js:62-70` comment; `convertVariationDatasetToInternalVariations` 382-419). Treat a stored `yield` as untrusted and recompute.
- Rows carry `group` `[major, minor]` (dev; `metadata.group {group, subgroup}` in v4.0.2) for replicates (`copyVariationDataset`, `RV:ReactionVariationsUtils.js:310-317`: a copy keeps the group, "a repetition of the same experiment") and numbers (`idx`, 'ReactionLabel-V#idx', `getVariationsRowName` 40).
- Design-of-experiments (design_experiments, create_variation_screen) does not exist in the ELN; its output is only rows written into variations (`addNewVariationDataset`, 286-308).

### (b) Client

- `reaction.variations` (`reaction.py:1183`) -> `Variation` rows with `properties` (temperature, duration), `segments`, `starting_materials`/`reactants`/`products`/`solvents` lists of `SampleVariation` (`get_mass` 441, `get_amount` 417, `get_volume` 423, `get_equivalent_or_yield` 408). `clean()` writes `mass`, `volume`, `yield` (% = amount/ref*100) and `equivalent` back (`_update_equivalent` 349).
- Mismatch to handle in analyze_screen: client yield has no coefficient and no 100 % cap (see 1b). Recompute from `get_amount()`, `sample.properties['coefficient']`, and the row's reference; do not use `SampleVariation['yield']`.
- No statistics helper exists; add them in the tool (pure python).
- Format risk: see the note at the top (diff-list ELN).

### (c) Reference case (3 rows)

Reaction as in 1.2 (reference benzaldehyde, NaBH4, product benzyl alcohol MW 108.14, coefficients 1, purities 1). Rows:

| Row | Benzaldehyde g (n_ref mmol) | NaBH4 g (eq) | Product g | n_prod mmol | Yield % |
|---|---|---|---|---|---|
| V#1 | 1.000 (9.4233) | 0.600 (1.6831) | 0.850 | 7.8602 | 83.412 |
| V#2 (60 degC) | 1.000 (9.4233) | 0.600 (1.6831) | 0.930 | 8.6000 | 91.263 |
| V#3 | 0.500 (4.7116) | 0.300 (1.6831) | 0.480 | 4.4387 | 94.207 |

Arithmetic: V#2 yield = (0.930 / 108.14) / (1.000 / 106.12) = 8.6000e-3 / 9.4233e-3 = 0.91263; V#3 = (0.480 / 108.14) / (0.500 / 106.12) = 4.4387e-3 / 4.7116e-3 = 0.94207. Expected summary: best = V#3 (94.21 %); worst = V#1 (83.41 %); mean = (83.412 + 91.263 + 94.207) / 3 = 89.627 %; median = 91.263 %; range = 10.795 points; sample std dev (n-1) = 5.580, population std dev = 4.556. Note that V#3 has the best yield at half the scale. If the product were over the maximum in a row (e.g. 1.200 g from 1.000 g reference: 117.8 %) the row's yield must be 100 % (cap), flagged.

Replicates example: V#1 and its copy V#1b (same group [1,0]) with products 0.850 and 0.870 g: yields 83.412 % and 85.375 % (0.870 / 108.14 = 8.0451 mmol; 8.0451 / 9.4233 = 0.85375); group mean (83.412 + 85.375) / 2 = 84.394 %. Use unrounded values.

---

### 4. reaction_series_table

### (a) ELN

Not in the ELN as a feature; the closest thing is the Variations tab grid and the reaction report's `variations` setting (`reports.py:38`). Definitions to reuse:
- Row identity: `getVariationsRowName(reactionLabel, rowId)` = `<short_label>-V#<id>` (dev, `RV:ReactionVariationsUtils.js:40`; v4.0.2: `<label>-<id>`).
- Columns: temperature and duration (`properties`), notes/analyses/group (`metadata`), segment fields (`VARIATION_FIELD_TYPES` in `utils/segment_fields.py:18`: integer, system-defined, select, text), and per material mass / amount / volume / equivalent or yield / concentration (`concentration` = n / reaction volume, `S:models/Sample.js:897-957` `updateConcentrationFromSolvent`, `refreshConcentrations` `RV:ReactionVariationsUtils.js:209-227`). Gas products add turnoverNumber, turnoverFrequency (TON per hour), ppm.
- The derived numbers are as in section 1 (equivalent = n/n_ref, yield with coefficient and cap).
- For "substrate scope" a series means separate reactions (each with its own reference and product); for "optimisation" and "screening" it means rows of one reaction.

### (b) Client

- Rows: `reaction.variations` as in 3b. For several reactions: `collection.get_reactions()` or `instance.get_reaction(id)` and read each reaction's reference material, product `sample.properties['real_amount']`, `sample.mol`, `sample.equivalent`, `Reaction._current_yield` (`reaction.py:1471`), `sample.gram`. No table or comparison helper exists.
- Mismatches: `SampleVariation` yield (see 3b); the reaction-level `yield` is the first product's equivalent * 100 (`_yield_to_serialise` 1460), which is not necessarily the reaction's main product.

### (c) Reference cases

**Case 4.1: optimisation series, one reaction, 3 rows.** Same data as 3(c). Expected table (units fixed: g, mmol, %, eq):

| Row | T degC | ref (g / mmol) | NaBH4 (g / eq) | product (g / mmol) | yield % |
|---|---|---|---|---|---|
| ...-V#1 | 25 | 1.000 / 9.423 | 0.600 / 1.683 | 0.850 / 7.860 | 83.41 |
| ...-V#2 | 60 | 1.000 / 9.423 | 0.600 / 1.683 | 0.930 / 8.600 | 91.26 |
| ...-V#3 | 25 | 0.500 / 4.712 | 0.300 / 1.683 | 0.480 / 4.439 | 94.21 |

Columns that do not vary (NaBH4 eq) can be dropped, varying ones listed first (tool choice).

**Case 4.2: substrate scope, 3 reactions with the same transformation (ArCHO -> ArCH2OH, NaBH4 1.5 eq, reference 5.00 mmol each).**

| Reaction | Aldehyde, MW | Alcohol, MW | Product g | Calculation | Yield % |
|---|---|---|---|---|---|
| R1 | benzaldehyde 106.12 | benzyl alcohol 108.14 | 0.480 | 0.480/108.14 = 4.4387 mmol; /5.00 | 88.77 |
| R2 | 4-anisaldehyde 136.15 | 4-methoxybenzyl alcohol 138.17 | 0.560 | 0.560/138.17 = 4.0530 mmol; /5.00 | 81.06 |
| R3 | 4-chlorobenzaldehyde 140.57 | 4-chlorobenzyl alcohol 142.58 | 0.600 | 0.600/142.58 = 4.2082 mmol; /5.00 | 84.16 |

Each reaction: aldehyde mass = 5.00 mmol * MW (0.5306 g, 0.6808 g, 0.7029 g); NaBH4 = 7.50 mmol * 37.83 = 0.2837 g (eq 1.500).

**Case 4.3 (series with a gas product).** Two rows of the 1.4 gas reaction, ppm 5000 and 10000, other inputs equal: n_gas = 5.1066e-6 and 1.02132e-5 mol; yield 0.4930 % and 0.9861 %; TON 5.107 and 10.213; TOF (2 h) 2.553 and 5.107 TON/h. Yield is linear in ppm.

---
Notes on citations: function start lines are exact (grep); sub-ranges inside `ReactionUpdateUtils.js` `updatedSamplesForAmountChange` (1729-1878) and `updatedSamplesForEquivalentChange` (1952-1992) are approximate to a few lines. Numeric reference values were computed with a script (python) from the formulas above and rounded as shown. The v4.0.2 files were read with `git show v4.0.2:<path>` (no repo state changed).

## 5. Client additions (gap contracts)

All additions get docstrings, offline unit tests with captured payloads, and an integration test on the seeded stack. "Lines" = client lines that need it (`release/40x.x`, `chemotion/main`); assume both unless noted.

| ID | Owner | Addition (receiver.method(params) -> return) | ELN route | Used by |
|---|---|---|---|---|
| G1 | M3.1 | `ElementManager.get_all_classes` seeds built-in types from `registered_element_types()` when `klasses.json` lacks them | none | get_sample and every listing |
| G2 | M2.1 | `Collection.graph() -> dict {samples, reactions, molecules}` | `GET /api/v1/explorer?collection_id=` (404 when `sample_explorer` disabled) | get_collection_graph |
| G3 | M2.1 | `Collection.check_selection_rights(*elements) -> dict {deletion_allowed, sharing_allowed, remove_allowed, update_allowed, is_top_secret}` | `POST /api/v1/permissions/status` | check_selection_rights |
| G4 | M2.3 | `Instance.search_elements(term, collection=None, element_types=None, per_page=15, page=1)`; `Instance.find_by_code(code: str of 6-40 digits) -> dict` | `POST /api/v1/search/all` (`search_by_method: 'substring'`); `GET /api/v1/code_logs/generic?code=` | search_elements |
| G5 | M2.3 | `search_text`: decision Q4; minimum = convenience over G6 for free-text fields | `POST /api/v1/search/advanced` | search_text |
| G6 | M2.3 | generalise `SearchHelperBase` to `Instance.search_advanced(element_type, collection=None)` for wellplate, screen, research_plan, sbmm, device_description, cell_line with their ELN field lists (table names listed in `search_api.rb:57-60`) | `POST /api/v1/search/advanced` | search_advanced, search_text |
| G7 | M2.3 | `Instance.find_reactions_by_structure(structure, role='any', mode='substructure', threshold=0.7, collection=None, limit=50) -> list[Reaction]` (client-side role filter over G4/search_structure) | `POST /api/v1/search/structure` | find_similar_reactions |
| G8 | M2.4 | extend `COMMENTABLE_TYPES`/`SECTIONS` (comments.py) and `REFERENCEABLE_TYPES` (literature.py) and private-note types if the ELN allows (it does not: `private_note_api.rb:35` allows five) with device_description, sequence_based_macromolecule_sample, cell_line | `POST /api/v1/comments`, `/literatures` | add_comment, add_literature |
| G9 | M2.2 | `Collection.split_cell_lines(*lines) -> list[CellLine]` | `POST /api/v1/cell_lines/split {id, collection_id[, container]}` (`cell_line_api.rb:130`, `CellLinesFetcher.js:101`) | split_elements |
| G10 | M3.3 | `ResearchPlan.add_sample/add_reaction(element, at_idx)`, `set_richtext(idx, text)`, `remove_entry(idx)`, `move_entry(i, j)`, `Table.remove_row(i)`, `Table.remove_column(id)` | `PUT /api/v1/research_plans/:id` | edit_research_plan_body |
| G11 | M3.4 | `Wellplate.readout_titles` (get/set, keeps wells' `readouts` in step), `Wellplate.well(x, row) -> Well(sample,label,additive,color_code,readouts)`, `Wellplate.move_well(src, dst)` (no split) | `PUT /api/v1/wellplates/:id` | get_wellplate, assign_wells, edit_readout_titles |
| G12 | M4.1 | `Analyses.delete_dataset(ds)` / `AbstractElement.delete_dataset(analysis, dataset)` (immediate) | `PUT /api/v1/containers/container` with `is_deleted` | delete_analysis |
| G13 | M4.2 | `Analyses.spectrum_info(include_files=False) -> dict` (read-only, no ChemSpectra) | container JSON, `GET /api/v1/attachments/:id` | get_spectrum |
| G14 | M4.3 | `chemotion_api.imports.preview_sample_file(path, limit=200) -> list[dict]` (local parse only) | none (ELN has no dry run; columns from `lib/import/import_samples.rb`) | preview_import |
| G15 | M4.4 | `Instance.check_entries(...) -> list[Finding]`, `Instance.summarize_work(since, until, ...) -> dict`; `ElementSet` option `filter_created_at` | list routes (`GET /api/v1/<type>s.json` params `from_date/to_date/filter_created_at`) | check_entries, summarize_work |
| G16 | M3.2 | parity helpers `Sample`/`Reaction` stoichiometry: cap yield at 100 %, `max_amount`, solvent equivalent, TON/TOF (section 4) | none | calculate_stoichiometry |
| G17 | M3.2 | `Reaction.scaled_copy(collection, factor=None, target=None, include_products=False) -> Reaction` | `POST /api/v1/reactions` (via client `new_reaction` + materials) | scale_reaction |
| G18 | M3.5 | `chemotion_api.variations`: `design_runs`, `analyze`, `series_table` (pure) | none | design_experiments, analyze_screen, reaction_series_table |
| G19 | M5.2 | `User.add_affiliation/update_affiliation/delete_affiliation` | `POST/PUT/DELETE /api/v1/affiliations` | edit_affiliations |
| G20 | M5.2 | `Instance.notifications(is_ack)`, `notification_channels()`, `acknowledge_notifications(ids, archive)`, `set_channel_subscription(channel_id, subscribe)` | `/api/v1/messages/{list,channels_user,ack,subscribe}` | list_notifications, update_notifications |

Not gaps (checked): `list_table_layouts`, `create_report` job state, `get_safety_data`, `list_labels`, `edit_group`, `edit_text_template`, `get_account`.
Unverified items to test live in their work package: update_collection sibling reorder via `parent.children`; remove_materials persistence; remove_well_samples with `None`; change_sample_structure re-render; find_similar_reactions id matching; `Wellplate.resize` (docstring says provisional); notifications auto-ack side effect of `messages/list`.

## 6. Decisions on the open questions (2026-12-07)

These were the inventory's open questions; the orchestrator decided them as recommended unless stated. The contract
([`contract.md`](contract.md)) and `min_tools.json` were updated to match.

1. **Q1 result shape:** read tools assign plain JSON-compatible data (dict, list, str, number, bool, None) to `result`,
   built by helper functions in `chemotion_api/mcp/data/` (`common.py` and one module per area) (no SDK import, so a caller without the `mcp` extra can run
   snippets). Write tools assign a small dict naming what they wrote (ids, short labels). Helpers count as call targets
   (`common.element_summary` in `calls`).
2. **Q2 confirm:** a tool's effect class is its worst action. `confirm: true` is required (schema `if`/`then` on the
   action) only for the destructive actions of mixed tools, and always for `remove_materials`, `remove_well_samples`,
   `delete_analysis`, `import_wellplate_spreadsheet`. `edit_research_plan_body` removals and `change_sample_structure` need
   none.
3. **Q3:** `add_elements_to_collection` accepts every type the client sends (eight built-ins and generic elements;
   vessels not); description updated.
4. **Q4:** `search_text` searches the text fields of samples and reactions through the advanced search and returns the
   matched field; description reworded.
5. **Q5:** "signal word" removed from `get_safety_data`.
6. **Q6:** `change_sample_structure` is `write`; `result` records the old and new InChIKey.
7. **Q7:** `create_report` takes a `template` input (the client's report types, default `standard`); description says
   which give Word and which a spreadsheet.
8. **Q8:** `list_reports` gets an optional `download_to` (a path in the caller's environment) and `report_id`; the
   effect stays `read` (nothing in the ELN changes). Description updated.
9. **Q9:** M3.5 supports the 4.0.x variations format and raises a clear error on the uuid diff-list format of newer ELN
   branches.
10. **Q10:** the yield drift is fixed in the client (G16), with the ELN numbers of section 4 as the contract.
11. **Q11:** to be checked in M3.1.
12. **Q12:** `run_write_operation` is `destructive` in the catalog (its worst case) and passes `confirm` through to the
    delegated tool, whose own rule decides.
13. **Q13:** yes: `search_elements` resolves a code log to the record with the matching `get_*`.
14. **Q14:** yes: shared collections are listed, with their permission level.
15. **Q15:** as recommended in section 4.

The supported versions (M0.4): this line (`chemotion/main`, the 402.x/403.x client) is tested against ELN 4.0.2 (the
pinned stack); unreleased ELN `main` is checked with `just stack-p2d` in M7.4. A snippet does not check the client
version at run time; its header names the version it was generated for.
