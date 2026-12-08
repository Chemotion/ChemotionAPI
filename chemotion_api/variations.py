"""Design, edit and analyse the variations of reactions: runs, per-row numbers, summaries, series tables.

Everything here works on the variations format of ELN 4.0.x (integer row ids); the ELN has no feature for
designing or analysing a screen, so the rules are this module's, written down in each docstring. The numbers per
row follow the ELN's formulas (equivalent = n / n(reference); yield = n / n(reference) / coefficient ratio, at most
100 %). Results are plain data: dicts, lists, numbers and strings.

Usage::

    >>> from chemotion_api import variations
    >>> runs = variations.design_runs(reaction, [{'factor': 'temperature', 'values': [25, 60]},
    ...                                          {'factor': 'equivalent', 'sample_id': 12, 'values': [1.0, 1.5]}])
    >>> variations.add_runs(reaction, runs)
    >>> reaction.save()
    >>> variations.analyze(reaction)['summary']['best']
"""
import itertools
import statistics
from collections import Counter
from collections.abc import Iterable
from typing import Any

from chemotion_api.elements.reaction import Reaction, SampleVariation, Variation
from chemotion_api.elements.utils import GasCalculations, QuantityUnit

#: The factors of a design: what a run can set.
FACTORS = ('temperature', 'duration', 'equivalent', 'quantity', 'notes')
DESIGNS = ('full_factorial', 'one_factor_at_a_time')
_MATERIAL_ROLES = ('starting_materials', 'reactants', 'products', 'solvents')


def _entries(variation: Variation) -> Iterable[tuple[str, SampleVariation]]:
    for role in _MATERIAL_ROLES:
        for entry in getattr(variation, role):
            yield role, entry


def _find(variation: Variation, sample_id: int) -> tuple[str, SampleVariation]:
    for role, entry in _entries(variation):
        if entry.sample.id == sample_id:
            return role, entry
    raise ValueError(f'Sample {sample_id} is not a material of the reaction.')


def _material(reaction: Reaction, sample_id: int | None) -> tuple[str, Any]:
    for role in _MATERIAL_ROLES:
        for sample in getattr(reaction, role):
            if sample.id == sample_id:
                return role, sample
    raise ValueError(f'Sample {sample_id} is not a material of reaction {reaction.id}.')


# --- design ---------------------------------------------------------------------------------------------

def _factor_key(factor: dict[str, Any]) -> str:
    kind = factor['factor']
    return f"{kind}:{factor['sample_id']}" if kind in ('equivalent', 'quantity') else kind


def design_runs(reaction: Reaction, factors: list[dict[str, Any]], design: str = 'full_factorial',
                max_runs: int = 200) -> list[dict[str, Any]]:
    """Design the runs of a screen for ``reaction``. Nothing is written.

    :param factors: 1 to 6 factors, each ``{'factor': one of FACTORS, 'values': [...]}``: ``temperature``
        (degrees C), ``duration`` (seconds), ``notes`` (text), ``equivalent`` (needs ``sample_id`` of a starting
        material or reactant that is not the reference) and ``quantity`` (needs ``sample_id`` and ``unit``: g, mol
        or l; for a product also ``yield`` in percent as unit). A factor appears once per kind and sample.
    :param design: ``'full_factorial'``: every combination (the first factor varies slowest); or
        ``'one_factor_at_a_time'``: a baseline run with the first value of every factor, then one run for each
        other value of one factor with the rest at their baseline.
    :param max_runs: the most runs accepted
    :return: the runs, each ``{'run': 1-based number, 'label': text, 'temperature'?, 'duration'?, 'notes'?,
        'equivalent'?: {'<sample id>': value}, 'quantity'?: {'<sample id>': {'value', 'unit'}}}``, in the format of
        :func:`add_runs`
    :raises ValueError: for an unknown factor or design, a sample that is no suitable material, no values, a factor
        given twice, or more runs than ``max_runs``
    """
    if design not in DESIGNS:
        raise ValueError(f'design must be one of {", ".join(DESIGNS)}.')
    if not 1 <= len(factors) <= 6:
        raise ValueError('Give 1 to 6 factors.')
    seen: set[str] = set()
    for factor in factors:
        kind = factor.get('factor')
        if kind not in FACTORS:
            raise ValueError(f'Unknown factor {kind!r}; use one of {", ".join(FACTORS)}.')
        if not factor.get('values'):
            raise ValueError(f'Factor {kind} has no values.')
        if kind in ('equivalent', 'quantity'):
            role, sample = _material(reaction, factor.get('sample_id'))
            if kind == 'equivalent' and (role not in ('starting_materials', 'reactants') or sample.properties['reference']):
                raise ValueError(f"Sample {sample.id}: an equivalent can be set for a starting material or reactant "
                                 f"that is not the reference.")
            if kind == 'quantity' and factor.get('unit') not in ('g', 'mol', 'l', 'yield'):
                raise ValueError("A quantity factor needs unit g, mol, l or yield.")
        key = _factor_key(factor)
        if key in seen:
            raise ValueError(f'Factor {key} is given twice.')
        seen.add(key)

    if design == 'full_factorial':
        combos = list(itertools.product(*[f['values'] for f in factors]))
    else:
        baseline = [f['values'][0] for f in factors]
        combos = [tuple(baseline)]
        for i, factor in enumerate(factors):
            for value in factor['values'][1:]:
                combos.append(tuple(value if j == i else baseline[j] for j in range(len(factors))))
    if len(combos) > max_runs:
        raise ValueError(f'The design has {len(combos)} runs, more than max_runs={max_runs}.')
    return [_run(n, factors, combo) for n, combo in enumerate(combos, 1)]


def _run(number: int, factors: list[dict[str, Any]], combo: tuple) -> dict[str, Any]:
    run: dict[str, Any] = {'run': number}
    parts = []
    for factor, value in zip(factors, combo):
        kind = factor['factor']
        if kind in ('equivalent', 'quantity'):
            run.setdefault(kind, {})[str(factor['sample_id'])] = value if kind == 'equivalent' else {
                'value': value, 'unit': factor['unit']}
            parts.append(f"{kind}[{factor['sample_id']}]={value}")
        else:
            run[kind] = value
            parts.append(f'{kind}={value}')
    run['label'] = ', '.join(parts)
    return run


# --- writing runs -----------------------------------------------------------------------------------------

def apply_run(variation: Variation, run: dict[str, Any]) -> None:
    """Set the values of ``run`` on ``variation`` (no save).

    ``run`` may hold ``temperature`` (degrees C), ``duration`` (seconds), ``notes``, ``equivalent``
    ``{sample_id: value}`` and ``quantity`` ``{sample_id: {'value', 'unit'}}`` (unit g, mol or l for materials,
    ``yield`` in percent for a product). Quantities of the reference are set first, so equivalents and yields of
    the others are relative to the new amount.

    :raises ValueError: for a sample that is not a material, or a unit or role the client refuses
    """
    quantities = {int(k): v for k, v in (run.get('quantity') or {}).items()}
    equivalents = {int(k): v for k, v in (run.get('equivalent') or {}).items()}
    for sample_id in [*quantities, *equivalents]:
        _find(variation, sample_id)
    if run.get('temperature') is not None:
        variation.properties.setdefault('temperature', {'unit': '°C'})['value'] = run['temperature']
    if run.get('duration') is not None:
        variation.properties.setdefault('duration', {'unit': 'Second(s)'})['value'] = run['duration']
    if run.get('notes') is not None:
        variation.notes = run['notes']
    for sample_id in [k for k in quantities if _find(variation, k)[1].is_ref]:
        _set_quantity(variation, sample_id, quantities.pop(sample_id))
    for sample_id, value in equivalents.items():
        _find(variation, sample_id)[1].set_equivalent(value)
    for sample_id, quantity in quantities.items():
        _set_quantity(variation, sample_id, quantity)


def _set_quantity(variation: Variation, sample_id: int, quantity: dict[str, Any]) -> None:
    role, entry = _find(variation, sample_id)
    unit = quantity['unit']
    if unit == 'yield':
        entry.set_yield(quantity['value'])
    else:
        entry.set_quantity(quantity['value'], QuantityUnit.from_string(unit))


def add_runs(reaction: Reaction, runs: list[dict[str, Any]]) -> list[int]:
    """Append one variation row per run, after the existing rows (no save).

    Each row starts with the amounts of the reaction's materials, then the run's values are set (see
    :func:`apply_run`).

    :return: the ids of the new rows
    :raises ValueError: if a run refers to a sample that is no material or a unit the material cannot have; the
        rows added by this call are removed again, so a later ``save()`` does not write half-set rows
    """
    added: list[Variation] = []
    try:
        for run in runs:
            variation = reaction.variations.add_new()
            added.append(variation)
            apply_run(variation, run)
    except Exception:
        for variation in added:
            reaction.variations.remove(variation)
        raise
    return [variation.id for variation in added]


def edit_rows(reaction: Reaction, edits: list[dict[str, Any]]) -> dict[str, list[int]]:
    """Change or delete rows of the reaction's variations (no save).

    Each edit is ``{'row_id', 'action': 'set' | 'delete'}``; a ``set`` carries the values of :func:`apply_run`.
    Nothing is changed if a ``row_id`` does not exist.

    :return: ``{'updated': [ids], 'deleted': [ids]}``
    :raises ValueError: for an unknown row id or action
    """
    rows = {v.id: v for v in reaction.variations}
    unknown = sorted({e['row_id'] for e in edits} - rows.keys())
    if unknown:
        raise ValueError(f'Reaction {reaction.id} has no variation rows {unknown}. Nothing was changed.')
    ids = [e['row_id'] for e in edits]
    doubled = sorted({i for i in ids if ids.count(i) > 1})
    if doubled:
        raise ValueError(f'Rows {doubled} are edited more than once; give one edit per row. Nothing was changed.')
    bad = [e.get('action') for e in edits if e.get('action') not in ('set', 'delete')]
    if bad:
        raise ValueError(f"Unknown action {bad[0]!r}; use 'set' or 'delete'. Nothing was changed.")
    done: dict[str, list[int]] = {'updated': [], 'deleted': []}
    for edit in edits:
        action = edit.get('action')
        if action == 'delete':
            reaction.variations.remove(rows[edit['row_id']])
            done['deleted'].append(edit['row_id'])
        elif action == 'set':
            apply_run(rows[edit['row_id']], edit)
            done['updated'].append(edit['row_id'])
        else:
            raise ValueError(f"Unknown action {action!r}; use 'set' or 'delete'.")
    return done


# --- numbers per row -------------------------------------------------------------------------------------

def _yield_fraction(n_product: float, n_ref: float | None, ratio: float) -> tuple[float | None, bool]:
    """``(yield capped at 1, whether it was capped)``; ``None`` without a reference; 0 if n(reference) is 0."""
    if n_ref is None:
        return None, False
    if not n_ref:
        return 0.0, False
    raw = n_product / n_ref / ratio
    return min(raw, 1.0), raw > 1.0


def row_numbers(reaction: Reaction, variation: Variation) -> dict[str, Any]:
    """The numbers of one variation row, recomputed from its amounts (stored yields are not trusted).

    ``row_id``, ``name`` (``<short_label>-V#<id>``), ``temperature`` (degrees C), ``duration`` (s), ``notes``,
    ``group`` (``{'group', 'subgroup'}`` or ``None``), ``reference`` (sample id or ``None``), ``reference_mmol``
    and ``materials``: one dict per material with ``sample_id``, ``short_label``, ``role``, ``mass_g``, ``mmol``
    (``None`` for a solvent), ``volume_ml``, and ``equivalent`` (starting materials, reactants) or ``yield_percent``
    (products; at most 100, ``capped`` says it was cut off) , and for a gas product ``ppm``, ``turnover_number``
    and ``turnover_frequency`` (per hour).
    """
    ref_entry = next((e for _, e in _entries(variation) if e.is_ref), None)
    n_ref = None if ref_entry is None else ref_entry.get_amount()
    ref_coefficient = 1.0 if ref_entry is None else (ref_entry.sample.properties['coefficient'] or 1.0)
    materials = []
    gas_rows = []
    for role, entry in _entries(variation):
        sample = entry.sample
        item: dict[str, Any] = {'sample_id': sample.id, 'short_label': sample.properties['short_label'],
                                'role': role}
        if role == 'solvents':
            item.update(mass_g=None, mmol=None, volume_ml=entry.get_volume() * 1000)
        else:
            item.update(mass_g=entry.get_mass(), mmol=entry.get_amount() * 1000,
                        volume_ml=entry.get_volume() * 1000)
        if role in ('starting_materials', 'reactants'):
            item['equivalent'] = None if n_ref is None else (1.0 if entry.is_ref else
                                                              (entry.get_amount() / n_ref if n_ref else 0.0))
        elif role == 'products':
            if entry.values['aux'].get('gasType') == 'gas':
                gas_rows.append((item, entry))
            else:
                ratio = (sample.properties['coefficient'] or 1.0) / ref_coefficient
                fraction, capped = _yield_fraction(entry.get_amount(), n_ref, ratio)
                item['yield_percent'] = None if fraction is None else fraction * 100
                item['capped'] = capped
        materials.append(item)
    for item, entry in gas_rows:
        item.update(_gas_numbers(variation, entry))
    return {'row_id': variation.id, 'name': f'{reaction.short_label}-V#{variation.id}',
            'temperature': variation.properties.get('temperature', {}).get('value'),
            'duration': variation.properties.get('duration', {}).get('value'), 'notes': variation.notes,
            'group': variation.group, 'reference': None if ref_entry is None else ref_entry.sample.id,
            'reference_mmol': None if n_ref is None else n_ref * 1000, 'materials': materials}


def _gas_numbers(variation: Variation, product: SampleVariation) -> dict[str, Any]:
    """Gas yield, TON and TOF of a gas product row, by the ELN's formulas (ppm, temperature in K, vessel volume)."""
    values = product.values
    ppm = (values.get('concentration') or {}).get('value')
    celsius = (values.get('temperature') or {}).get('value')
    seconds = (values.get('duration') or {}).get('value')
    out: dict[str, Any] = {'ppm': ppm, 'yield_percent': None, 'capped': False, 'turnover_number': None,
                           'turnover_frequency': None}
    if not ppm or celsius is None:
        return out
    kelvin = abs(celsius + 273.15) if celsius > -273.15 else abs(celsius)
    feedstock = next((e for _, e in _entries(variation) if e.values['aux'].get('gasType') == 'feedstock'), None)
    catalyst = next((e for _, e in _entries(variation) if e.values['aux'].get('gasType') == 'catalyst'), None)
    if feedstock is not None:
        purity = feedstock.values['aux'].get('purity') or 1.0
        fraction = ppm * GasCalculations.DEFAULT_TEMPERATURE_IN_KELVIN / (
            kelvin * GasCalculations.PARTS_PER_MILLION_FACTOR * purity)
        out['capped'] = fraction > 1
        out['yield_percent'] = min(fraction, 1.0) * 100
    vessel = product.values['aux'].get('vesselVolume')
    if catalyst is not None and vessel and catalyst.get_amount():
        n_gas = ppm * vessel / (GasCalculations.IDEAL_GAS_CONSTANT * kelvin * GasCalculations.PARTS_PER_MILLION_FACTOR)
        out['turnover_number'] = n_gas / catalyst.get_amount()
        if seconds:
            out['turnover_frequency'] = out['turnover_number'] / (seconds / 3600)
    return out


# --- analysis -------------------------------------------------------------------------------------------

def _stats(values: list[float]) -> dict[str, Any]:
    n = len(values)
    return {'count': n, 'mean': statistics.fmean(values), 'median': statistics.median(values),
            'min': min(values), 'max': max(values), 'range': max(values) - min(values),
            'std_sample': statistics.stdev(values) if n > 1 else None, 'std_population': statistics.pstdev(values)}


def analyze(reaction: Reaction, product_id: int | None = None) -> dict[str, Any]:
    """Summarise the variation rows of ``reaction`` by the yield of one product.

    The yield of every row is recomputed from its amounts (the stored value can be stale): the row's own
    reference amount is the basis, the stoichiometric coefficients enter, and a yield above 100 % counts as 100
    (the row is flagged ``capped``). Rows without a reference or product have no yield and are left out of the
    statistics.

    :param product_id: sample id of the product to rank by; default the first product with a yield
    :return: ``{'reaction_id', 'product', 'rows': [row_numbers + 'yield_percent'], 'summary': {...}}``. The summary
        is ``None`` without rows with a yield, else ``count``, ``best`` and ``worst`` (``row_id``, ``name``,
        ``yield_percent``), ``mean``, ``median``, ``min``, ``max``, ``range`` (percentage points), ``std_sample``
        (n-1, ``None`` for one row), ``std_population`` and ``groups``: for rows that share a ``group`` the mean and
        count per group (replicates).
    :raises ValueError: if ``product_id`` is no product of the reaction
    """
    rows = [row_numbers(reaction, v) for v in reaction.variations]
    products = [s.id for s in reaction.products]
    if product_id is not None and product_id not in products:
        raise ValueError(f'Sample {product_id} is not a product of reaction {reaction.id}.')
    chosen = product_id
    if chosen is None:
        # The first product, in the reaction's order, that has a yield in any row; so every row is
        # ranked by the same product, and a product without amounts listed first does not hide the others.
        with_yield = {m['sample_id'] for row in rows for m in row['materials']
                      if m['role'] == 'products' and m.get('yield_percent') is not None}
        chosen = next((i for i in products if i in with_yield), None)
    for row in rows:
        pick = next((m for m in row['materials'] if m['role'] == 'products' and m['sample_id'] == chosen), None)
        row['yield_percent'] = None if pick is None else pick.get('yield_percent')
        row['capped'] = bool(pick and pick.get('capped'))
    scored = [r for r in rows if r['yield_percent'] is not None]
    summary = None
    if scored:
        best = max(scored, key=lambda r: r['yield_percent'])
        worst = min(scored, key=lambda r: r['yield_percent'])
        summary = _stats([r['yield_percent'] for r in scored]) | {
            'best': {k: best[k] for k in ('row_id', 'name', 'yield_percent')},
            'worst': {k: worst[k] for k in ('row_id', 'name', 'yield_percent')}, 'groups': _groups(scored)}
    return {'reaction_id': reaction.id, 'product': chosen, 'rows': rows, 'summary': summary}


def _groups(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple, list[dict[str, Any]]] = {}
    for row in rows:
        group = row.get('group')
        if group:
            grouped.setdefault((group.get('group'), group.get('subgroup')), []).append(row)
    return [{'group': key[0], 'subgroup': key[1], 'count': len(items),
             'mean_yield_percent': statistics.fmean(r['yield_percent'] for r in items),
             'row_ids': [r['row_id'] for r in items]} for key, items in grouped.items() if len(items) > 1]


# --- series tables --------------------------------------------------------------------------------------

def series_table(reactions: list[Reaction]) -> dict[str, Any]:
    """A comparison table in fixed units (g, mmol, ml, %, equivalents).

    One reaction: its variation rows (an optimisation or screening); several reactions: one row each, the
    reaction's own numbers (substrate scope). The result is ``{'kind': 'variations' | 'reactions', 'columns': [...],
    'varying': [columns whose values differ], 'rows': [{column: value}]}``; the columns that vary are listed
    first. Row columns: ``row``, then for variations ``temperature_c``, ``duration_s``, ``notes`` and per material
    ``<short_label> g``, ``<short_label> mmol`` and ``<short_label> eq`` or ``<short_label> yield_%``; for reactions
    ``name``, the reference's ``reference g`` / ``reference mmol``, the first product's ``product g``, ``product
    mmol`` and ``yield_%``, and the ``eq`` of every other starting material and reactant. Where several
    materials share a short label (every reactant is ``reactant``), ``#<sample id>`` is added to it.

    :raises ValueError: for no reaction, or one reaction without variation rows
    """
    if not reactions:
        raise ValueError('Give at least one reaction.')
    if len(reactions) == 1:
        reaction = reactions[0]
        numbers = [row_numbers(reaction, v) for v in reaction.variations]
        if not numbers:
            raise ValueError(f'Reaction {reaction.id} has no variation rows.')
        rows = [_variation_row(n) for n in numbers]
        kind = 'variations'
    else:
        rows = [_reaction_row(r) for r in reactions]
        kind = 'reactions'
    columns = list(dict.fromkeys(c for row in rows for c in row))
    varying = [c for c in columns if c != 'row' and len({repr(row.get(c)) for row in rows}) > 1]
    ordered = ['row'] + varying + [c for c in columns if c not in varying and c != 'row']
    return {'kind': kind, 'columns': ordered, 'varying': varying, 'rows': rows}


def _column_labels(labels: list[Any], ids: list[Any]) -> list[str]:
    """The column label of each material: its short label, with ``#<sample id>`` added where several materials
    share it (the ELN labels every reactant ``reactant`` and every solvent ``solvent``), so no column is lost."""
    counts = Counter(labels)
    return [f'{label} #{sample_id}' if counts[label] > 1 else str(label) for label, sample_id in zip(labels, ids)]


def _variation_row(numbers: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {'row': numbers['name'], 'temperature_c': numbers['temperature'],
                           'duration_s': numbers['duration'], 'notes': numbers['notes']}
    materials = numbers['materials']
    labels = _column_labels([m['short_label'] for m in materials], [m['sample_id'] for m in materials])
    for material, label in zip(materials, labels):
        if material['role'] == 'solvents':
            row[f'{label} ml'] = material['volume_ml']
            continue
        row[f'{label} g'] = material['mass_g']
        row[f'{label} mmol'] = material['mmol']
        if 'equivalent' in material:
            row[f'{label} eq'] = material['equivalent']
        elif 'yield_percent' in material:
            row[f'{label} yield_%'] = material['yield_percent']
        if material.get('turnover_number') is not None:
            row[f'{label} TON'] = material['turnover_number']
            row[f'{label} TOF'] = material['turnover_frequency']
    return row


def _reaction_row(reaction: Reaction) -> dict[str, Any]:
    reaction.update_equivalent()
    reference = reaction.reference_sample
    product = reaction.products[0] if len(reaction.products) else None
    row: dict[str, Any] = {'row': reaction.short_label, 'name': reaction.name}

    def grams(sample): return None if sample is None or sample.gram is None else sample.gram
    def mmol(sample): return None if sample is None or sample.mol is None else sample.mol * 1000

    row.update({'reference': None if reference is None else reference.properties['short_label'],
                'reference g': grams(reference), 'reference mmol': mmol(reference),
                'product': None if product is None else product.properties['short_label'],
                'product g': grams(product), 'product mmol': mmol(product),
                'yield_%': None if product is None or product.equivalent is None else product.equivalent * 100})
    others = [s for s in [*reaction.starting_materials, *reaction.reactants] if s is not reference]
    labels = _column_labels([s.properties['short_label'] for s in others], [s.id for s in others])
    for sample, label in zip(others, labels):
        row[f'eq {label}'] = sample.equivalent
    return row
