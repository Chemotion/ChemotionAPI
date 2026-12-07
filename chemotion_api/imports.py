"""Local preview of a sample import file: what the ELN's *Import samples* would try to do with each row.

The ELN has no dry run for ``POST /api/v1/samples/import`` (it queues a background job that writes), so
:func:`preview_sample_file` reads the file itself, with the standard library only, and applies the
ELN's row rules (``lib/import/import_samples.rb``). It sends nothing to the server and writes nothing.

What it cannot know: whether a SMILES or molfile is a structure the server's toolkit accepts, whether a
CAS number resolves to a molecule (the ELN looks it up in its molecule table and PubChem), whether a
``sample id`` names a sample you may change, unit and value coercion of amount cells, or the ELN's
duplicate checks. A row it calls ``would_create`` may still fail or be imported without a structure.
"""
from __future__ import annotations

import csv
import os
import re
import zipfile
from collections.abc import Iterator
from typing import Any
from xml.etree import ElementTree

#: Structure columns, most specific first (``STRUCTURE_HEADERS`` of the ELN's importer).
MOLFILE_HEADER = 'molfile'
SMILES_HEADERS = ('canonical smiles', 'canonical_smiles', 'cano_smiles', 'smiles')
SAMPLE_ID_HEADER = 'sample id'
#: Columns the importer reads besides the structure (the ELN's report headers and ``ADDITIONAL_COLUMNS``).
KNOWN_COLUMNS = (
    'cas', 'sample name', 'sample external label', 'name', 'external_label', 'short label', 'description',
    'target amount', 'target unit', 'real amount', 'real unit', 'purity', 'solvent', 'location', 'density',
    'molarity', 'refractive_index', 'flash_point', 'melting_point', 'form', 'color', 'solubility',
    'inventory_label', 'decoupled', 'secret', 'is_top_secret', 'dry_solvent', 'sample readout',
    'stereo_abs', 'stereo_rel', 'mn.name')
_BOOLEAN_YES = ('yes', '1', 'true')
_SUPPORTED = ('.csv', '.xlsx', '.sdf', '.mol')
_NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
_REL = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
_PKG_REL = '{http://schemas.openxmlformats.org/package/2006/relationships}'
#: A molfile counts line (``COUNTS_LINE`` of the ELN's SDF importer).
_COUNTS_LINE = re.compile(r'^\s*\d+\s+\d+.*V[23]000')


def preview_sample_file(path: str, limit: int = 200) -> list[dict[str, Any]]:
    """Read a sample file (``.csv``, ``.xlsx``, ``.sdf`` or ``.mol``) and say, row by row, what the ELN's
    sample import would do. Purely local: nothing is sent to the server, nothing is written.

    The rules are the ELN importer's: a row with a ``sample id`` updates that sample; a row with a
    structure column (``molfile``, ``smiles``, ``canonical smiles``, ``canonical_smiles``,
    ``cano_smiles``), a ``cas`` or a true ``decoupled`` cell creates one; any other row with content
    creates a decoupled sample, unless its ``decoupled`` cell answers no; empty rows are ignored. In a
    spreadsheet the first row is the header, matched case-insensitively. An ``.xlsx`` is read from the
    sheet ``sample``, ``sample_chemicals`` or else the first. For SDF/MOL every record is one row; its data
    items are its columns. The SDF importer creates a sample for every record: one without atoms falls
    back to its SMILES or CAS tag, else is imported without a structure; only a record with no atoms and
    no data is skipped. See the module docstring for what is not simulated.

    :param path: the file.
    :param limit: the most rows to return (the first ones, in file order).
    :return: one dict per row: ``row`` (the sheet row, or the record number of an SDF), ``action``
        (``'would_create'``, ``'would_update'`` or ``'skipped'``), ``sample_id`` (the cell, for an
        update), ``structure`` (``'molfile'``, ``'smiles'``, ``'cas'`` or ``'none'``), ``values`` (the
        non-empty cells by header), ``unrecognised`` (the headers of those the importer does not
        read) and ``notes``.
    :raises ValueError: for an unsupported file type, a file that cannot be read, or a header the ELN would
        refuse (it needs a column ``molfile``, ``smiles``/``cano_smiles``/``canonical smiles``, ``cas``,
        ``decoupled`` or ``sample id``).
    :raises FileNotFoundError: if there is no such file.
    """
    if limit < 1:
        raise ValueError('limit is at least 1.')
    extension = os.path.splitext(path)[1].lower()
    if extension not in _SUPPORTED:
        raise ValueError(f'Unsupported file type {extension or path!r}; use {", ".join(_SUPPORTED)}.')
    if extension in ('.sdf', '.mol'):
        return _preview_rows(_sdf_rows(path), limit, tabular=False)
    header, rows = (_xlsx_rows(path) if extension == '.xlsx' else _csv_rows(path))
    _check_header(header)
    return _preview_rows(((n, dict(zip(header, cells, strict=False))) for n, cells in rows), limit, header=header)


def _check_header(header: list[str]) -> None:
    wanted = {MOLFILE_HEADER, 'smiles', 'cano_smiles', 'canonical_smiles', 'canonical smiles', 'decoupled', 'cas',
              SAMPLE_ID_HEADER}
    if not any(h.strip().lower() in wanted for h in header):
        raise ValueError('Column headers should have: molfile, Smiles (or cano_smiles, canonical smiles), CAS, '
                         'decoupled, or sample id (the ELN refuses a file without one of them).')


def _cell(row: dict[str, Any], *names: str) -> tuple[str | None, str]:
    """The (header, text) of the first non-empty cell among ``names``, matched case-insensitively."""
    for header, value in row.items():
        if header.strip().lower() in names and str(value).strip():
            return header, str(value).strip()
    return None, ''


def _preview_rows(rows: Iterator[tuple[int, dict[str, Any]]], limit: int, header: list[str] | None = None,
                  tabular: bool = True) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for number, row in rows:
        values = {k: str(v).strip() for k, v in row.items() if k.strip() and v is not None and str(v).strip()}
        if not values:
            continue
        if len(out) >= limit:
            break
        notes: list[str] = []
        _, sample_id = _cell(row, SAMPLE_ID_HEADER)
        _, molfile = _cell(row, MOLFILE_HEADER)
        _, smiles = _cell(row, *SMILES_HEADERS)
        _, cas = _cell(row, 'cas')
        _, decoupled = _cell(row, 'decoupled')
        structure = 'molfile' if molfile else 'smiles' if smiles else 'cas' if cas else 'none'
        is_yes = decoupled.lower() in _BOOLEAN_YES
        action, update_id = 'would_create', None
        if sample_id:
            action = 'would_update'
            if re.fullmatch(r'\d+(\.0+)?', sample_id):
                update_id = int(float(sample_id))
            else:
                action = 'skipped'
                notes.append(f'sample id {sample_id!r} is not a number: the ELN refuses the row.')
        elif structure == 'none' and not is_yes:
            if decoupled:
                action = 'skipped'
                notes.append('no structure or CAS, and the decoupled cell says no: the ELN skips the row.')
            else:
                notes.append('no structure, CAS or decoupled flag: the ELN imports it as a decoupled sample.')
        if molfile and tabular and 'M  END' not in molfile:
            notes.append('the molfile has no "M  END" line; the ELN may not read it.')
        if not tabular:
            # The SDF importer has no update by sample id and no decoupled refusal: an unresolvable
            # record falls back to its SMILES or CAS tag, then goes in without a structure; only a
            # blank record is dropped.
            action, update_id, notes = 'would_create', None, []
            if structure == 'none':
                if any(k != MOLFILE_HEADER and not k.startswith('_') for k in values):
                    notes.append('the record has no atoms, SMILES or CAS: the ELN imports it as a sample '
                                 'without a structure.')
                else:
                    action = 'skipped'
                    notes.append('the record has no atoms and no data: the ELN skips it.')
        recognised = {MOLFILE_HEADER, SAMPLE_ID_HEADER, *SMILES_HEADERS, *KNOWN_COLUMNS}
        shown = {k: v for k, v in values.items() if not k.startswith('_')}
        unknown = [k for k in shown if k.strip().lower() not in recognised] if tabular else []
        out.append({'row': number, 'action': action, 'sample_id': update_id, 'structure': structure,
                    'values': shown, 'unrecognised': unknown, 'notes': notes})
    return out


# ----------------------------------------------------------------------------------------- csv


def _csv_rows(path: str) -> tuple[list[str], Iterator[tuple[int, list[str]]]]:
    try:
        with open(path, newline='', encoding='utf-8-sig') as handle:
            rows = list(csv.reader(handle))
    except UnicodeDecodeError as e:
        raise ValueError(f'{path} is not UTF-8 text: {e}') from e
    if not rows:
        raise ValueError(f'{path} is empty.')
    header = [h.strip() for h in rows[0]]
    return header, ((i, r) for i, r in enumerate(rows[1:], start=2))


# ---------------------------------------------------------------------------------------- xlsx


def _column_index(ref: str) -> int:
    letters = re.match(r'[A-Z]+', ref)
    index = 0
    for char in letters.group(0) if letters else 'A':
        index = index * 26 + ord(char) - 64
    return index - 1


def _xlsx_rows(path: str) -> tuple[list[str], Iterator[tuple[int, list[str]]]]:
    try:
        with zipfile.ZipFile(path) as book:
            return _read_xlsx(book)
    except (zipfile.BadZipFile, KeyError, IndexError, ElementTree.ParseError) as e:
        raise ValueError(f'{path} is not a readable .xlsx workbook: {e}') from e


def _read_xlsx(book: zipfile.ZipFile) -> tuple[list[str], Iterator[tuple[int, list[str]]]]:
    shared: list[str] = []
    if 'xl/sharedStrings.xml' in book.namelist():
        for item in ElementTree.fromstring(book.read('xl/sharedStrings.xml')).findall('m:si', _NS):
            shared.append(''.join(t.text or '' for t in item.iter(f'{{{_NS["m"]}}}t')))
    workbook = ElementTree.fromstring(book.read('xl/workbook.xml'))
    targets = {r.get('Id'): r.get('Target') for r in
               ElementTree.fromstring(book.read('xl/_rels/workbook.xml.rels')).findall(f'{_PKG_REL}Relationship')}
    sheets = [(s.get('name') or '', targets[s.get(_REL)] or '') for s in workbook.findall('m:sheets/m:sheet', _NS)]
    if not sheets:
        raise ValueError('The workbook has no sheet.')
    names = [n for n, _ in sheets]
    pick = next((n for n in ('sample', 'sample_chemicals') if n in names), names[0])
    target = dict(sheets)[pick].lstrip('/')
    sheet = ElementTree.fromstring(book.read(target if target.startswith('xl/') else f'xl/{target}'))
    table: list[tuple[int, list[str]]] = []
    for row in sheet.findall('m:sheetData/m:row', _NS):
        cells: dict[int, str] = {}
        for c in row.findall('m:c', _NS):
            kind = c.get('t')
            if kind == 'inlineStr':
                text = ''.join(t.text or '' for t in c.iter(f'{{{_NS["m"]}}}t'))
            else:
                v = c.find('m:v', _NS)
                text = (v.text or '') if v is not None else ''
                if kind == 's' and text:
                    text = shared[int(text)]
                elif kind == 'b':
                    text = 'true' if text == '1' else 'false'
            cells[_column_index(c.get('r') or 'A1')] = text
        width = max(cells) + 1 if cells else 0
        table.append((int(row.get('r') or len(table) + 1), [cells.get(i, '') for i in range(width)]))
    if not table:
        raise ValueError(f'The sheet {pick!r} is empty.')
    # The ELN reads the header from sheet row 1; a sheet whose row 1 is empty has no header.
    has_header = table[0][0] == 1
    header = [h.strip() for h in table[0][1]] if has_header else []
    rest = (r for r in (table[1:] if has_header else table))
    return header, ((n, cells + [''] * (len(header) - len(cells))) for n, cells in rest)


# ----------------------------------------------------------------------------------------- sdf


def _sdf_rows(path: str) -> Iterator[tuple[int, dict[str, Any]]]:
    try:
        with open(path, encoding='utf-8', errors='replace') as handle:
            text = handle.read()
    except FileNotFoundError:
        raise
    except OSError as e:
        raise ValueError(f'{path} cannot be read: {e}') from e
    records = [r for r in re.split(r'^\$\$\$\$[ \t]*\r?$\n?', text, flags=re.MULTILINE) if r.strip()]
    if not records:
        raise ValueError(f'{path} holds no record.')
    for number, record in enumerate(records, start=1):
        lines = record.splitlines()
        end = next((i for i, line in enumerate(lines) if line.startswith('M  END')), None)
        row: dict[str, Any] = {}
        atoms = 0
        if end is not None:
            molfile = '\n'.join(lines[:end + 1])
            # As the ELN counts atoms: V3000 from its COUNTS line, else the V2000 counts line wherever
            # it is (editors such as Ketcher omit the title line, moving it up to line 3).
            v3000 = re.search(r'^M\s+V30\s+COUNTS\s+(\d+)', molfile, flags=re.MULTILINE)
            if v3000:
                atoms = int(v3000.group(1))
            else:
                counts = next((line for line in lines[:end] if _COUNTS_LINE.match(line)),
                              lines[3] if len(lines) > 3 else '')
                match = re.match(r'\s*(\d+)', counts)
                atoms = int(match.group(1)) if match else 0
            row[MOLFILE_HEADER] = molfile if atoms else ''
        row['_atoms'] = atoms
        name: str | None = None
        for line in lines[(end + 1 if end is not None else 0):]:
            tag = re.match(r'>\s+(?:\d+\s+)?<(.+?)>', line)
            if tag:
                name = tag.group(1)
                row[name] = ''
            elif name is not None and line.strip():
                row[name] = (str(row[name]) + '\n' + line).strip()
            elif not line.strip():
                name = None
        yield number, row
