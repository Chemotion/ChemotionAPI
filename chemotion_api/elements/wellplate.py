"""Wellplate element: a grid of wells, each optionally holding a :class:`~chemotion_api.elements.sample.Sample`."""
import logging
import uuid
from chemotion_api.models import WellplatePropertiesModel
from chemotion_api.elements.abstract_element import AbstractElement
from chemotion_api.elements.registry import register_element_type

from chemotion_api.elements.sample import Sample
from collections.abc import MutableMapping
from typing import cast

logger = logging.getLogger(__name__)

#: Largest width/height the server accepts (``wellplate_api.rb``: ``values: 1..100``). The web
#: client caps its own input one lower (``Wellplate.MAX_DIMENSION == 99``), so a 100-row plate
#: is reachable through the API but not through the UI.
MAX_DIMENSION = 100

#: Default plate, and the ``wellplates.width``/``.height`` column defaults in the v4 schema.
DEFAULT_WIDTH = 12
DEFAULT_HEIGHT = 8


def row_label(index: int) -> str:
    """Return the row label for a 0-based row index: ``A``-``Z``, then ``AA``-``AZ``, ``BA``-…

    A hand-mirror of ``Wellplate.rowLabel`` in the ELN's ``app/javascript/src/models/Wellplate.js``,
    which spells the same sequence out literally up to ``CZ``. Labels must agree with the web
    client's, or the same well is named differently in each.
    """
    if index < 26:
        return chr(ord('A') + index)
    return chr(ord('A') + (index - 26) // 26) + chr(ord('A') + (index - 26) % 26)


class WellplateCol(MutableMapping):
    """
    One column of a well plate: a mapping from row label to a
    :class:`~chemotion_api.elements.sample.Sample` (or None for an empty well).

    Keys are case-insensitive. The available labels depend on the plate's height — ``A``-``H`` for
    the default 8-row plate, up to ``CV`` for a 100-row one — and any other key raises ``IndexError``.
    """

    def __init__(self, *args, height: int = DEFAULT_HEIGHT, **kwargs):
        self._keys = [row_label(i) for i in range(height)]
        self.store = dict.fromkeys(self._keys, None)
        self.update(dict(*args, **kwargs))  # use the free update to set keys

    def __getitem__(self, key: str):
        return self.store[self._keytransform(key)]

    def __setitem__(self, key: str, value: Sample | None):
        """Assign a sample to this well, as a *split* of it — the ELN's own semantics.

        Putting an existing sample into a well creates a subsample, which is why assignment goes
        through :meth:`~chemotion_api.elements.sample.Sample.split`. Note that ``split()`` saves
        the source sample first if it is new or has unsaved changes, which is a request.
        """
        self.store[self._keytransform(key)] = value.split() if value is not None else None

    def place_loaded(self, key: str, value: Sample | None) -> None:
        """Put a sample that already belongs to this well into it, as-is.

        Parsing the server's own payload must not go through ``__setitem__``: that splits, and
        ``split()`` could PUT the source sample and returns a *new, unsaved* subsample labelled
        ``…-NaN``. Merely reading a wellplate therefore wrote to the server once per occupied
        well and then held samples that were not the ones on the plate — so a subsequent save
        replaced every well's contents.
        """
        self.store[self._keytransform(key)] = value

    def __delitem__(self, key):
        del self.store[self._keytransform(key)]

    def __iter__(self):
        return iter(self.store)

    def __len__(self):
        return len(self.store)

    def _keytransform(self, key):
        key = key.upper()
        if key not in self._keys:
            raise IndexError(
                f"This wellplate has {len(self._keys)} rows, so its row keys are "
                f"{self._keys[0]}-{self._keys[-1]}; got {key!r}")
        return key


#: The label the ELN gives every well that has none of its own.
DEFAULT_WELL_LABEL = 'Molecular structure'


class Well:
    """The details of one well of a :class:`Wellplate`: its sample and what is recorded beside it.

    A view on the wellplate, not a copy: assigning :attr:`label`, :attr:`additive`,
    :attr:`color_code` or :attr:`readouts` changes the wellplate and is saved with
    :meth:`Wellplate.save`. Get one with :meth:`Wellplate.well`.

    :ivar x: column, 0-based
    :ivar row: row label (``'A'`` ...)
    """

    def __init__(self, plate: Wellplate, x: int, row: str):
        self._plate = plate
        self.x = x
        self.row = row.upper()

    @property
    def _data(self) -> dict:
        return self._plate._well_record(self.x, self.row)

    @property
    def sample(self) -> Sample | None:
        """The sample in the well. Assigning one stores a split of it (see :class:`WellplateCol`)."""
        return self._plate.wells[self.x][self.row]

    @sample.setter
    def sample(self, sample: Sample | None):
        self._data                              # makes sure the well has a record to be saved with
        self._plate.wells[self.x][self.row] = sample

    @property
    def label(self) -> str | None:
        """The well's label (the ELN's default is ``'Molecular structure'``)."""
        return self._data.get('label')

    @label.setter
    def label(self, value: str | None):
        self._data['label'] = value

    @property
    def additive(self) -> str | None:
        """The additive recorded for the well."""
        return self._data.get('additive')

    @additive.setter
    def additive(self, value: str | None):
        self._data['additive'] = value

    @property
    def color_code(self) -> str | None:
        """The well's colour, e.g. ``'#ff0000'``."""
        return self._data.get('color_code')

    @color_code.setter
    def color_code(self, value: str | None):
        self._data['color_code'] = value

    @property
    def readouts(self) -> list[dict]:
        """One ``{'value', 'unit'}`` per readout title of the wellplate (see :attr:`Wellplate.readout_titles`)."""
        return self._data.setdefault('readouts', [])

    @readouts.setter
    def readouts(self, values: list[dict]):
        titles = len(self._plate.readout_titles)
        if len(values) > titles:
            raise ValueError(f'The wellplate has {titles} readout title(s); got {len(values)} readouts. '
                             f'Set Wellplate.readout_titles first.')
        self._data['readouts'] = [{'value': v.get('value', ''), 'unit': v.get('unit', '')} for v in values] + [
            {'value': '', 'unit': ''} for _ in range(titles - len(values))]

    @property
    def position(self) -> str:
        """The position as the ELN's grid names it: row letters and 1-based column, ``'A1'``."""
        return f'{self.row}{self.x + 1}'

    def is_empty(self) -> bool:
        """Whether the well holds nothing: no sample, additive or colour, and no readout value."""
        return (self.sample is None and not self.additive and not self.color_code
                and not any(r.get('value') not in (None, '') for r in self.readouts))

    def __repr__(self) -> str:
        return f'Well({self.position}, sample={self.sample!r})'


@register_element_type('wellplate', url='/api/v1/wellplates')
class Wellplate(AbstractElement):
    """
    Wellplates represent the localization of materials (chemicals)
    for biological experiments and are therefore some kind of link between chemical and biological operations.
    It extends the :class:`chemotion_api.elements.abstract_element.AbstractElement`

    - Plate size: :attr:`width` x :attr:`height`, 12 x 8 by default, up to 100 x 100
    - Vertical indexing: ``0`` to ``width - 1``
    - Horizontal indexing: ``'A'`` upwards (``'A'``-``'H'`` on a default plate)

    The plate's dimensions are fixed once it exists: the v4 update endpoint does not accept
    ``width``/``height`` (only creation does), so an existing wellplate cannot be resized through
    the API.

    Usage::

    >>> from chemotion_api import Instance
    >>> from chemotion_api.collection import Collection
    >>> import logging
    >>> try:
    >>>     instance = Instance('http(d)://xxx.xxx.xxx').test_connection().login_token('<API TOKEN>')
    >>> except ConnectionError as e:
    >>>     logging.error(f"A connection to Chemotion ({instance.host_url}) cannot be established")
    >>> # Get the wellplate with ID 1
    >>> wp = instance.get_wellplate(1)
    >>> # Add samples to wellplate
    >>> wp.wells[0]['A'] = instance.get_sample(1)
    >>> wp.wells[0]['B'] = instance.get_sample(1)
    >>> wp.wells[0]['C'] = instance.get_sample(1)
    >>> wp.wells[1]['A'] = instance.get_sample(2)
    >>> wp.wells[1]['B'] = instance.get_sample(2)
    >>> wp.wells[1]['C'] = instance.get_sample(2)
    >>> wp.save()

    """

    def _set_json_data(self, json_data):
        super()._set_json_data(json_data)
        # Cleared rather than parsed: `wells` is gated behind `unless: :displayed_in_list` in
        # v4's WellplateEntity, so a list payload carries an empty array. Parsing eagerly would
        # build an empty grid, and a later save would then write every well back as empty —
        # the same destructive asymmetry Slice 2 fixed for `properties`, which is why `wells`
        # is lazy for exactly the same reason.
        self._wells: list[WellplateCol] | None = None

    @staticmethod
    def _dimension(json_data: dict, key: str, default: int) -> int:
        value = json_data.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= MAX_DIMENSION:
            if value is not None:
                logger.warning("Wellplate %s of %r is not an integer in 1-%d; using %d",
                               key, value, MAX_DIMENSION, default)
            return default
        return value

    @property
    def width(self) -> int:
        """Number of columns, as the server reports it (12 by default)."""
        return self._dimension(cast(dict, self.json_data), 'width', DEFAULT_WIDTH)

    @property
    def height(self) -> int:
        """Number of rows, as the server reports it (8 by default)."""
        return self._dimension(cast(dict, self.json_data), 'height', DEFAULT_HEIGHT)

    @property
    def size(self) -> int:
        """Total number of wells (``width * height``), matching the server's ``Wellplate#size``."""
        return self.width * self.height

    def resize(self, width: int, height: int) -> Wellplate:
        """Change the plate's grid (``PUT /api/v1/wellplates/resize/:id``).

        .. warning::
           **Not verified against a server.** This route was added to the ELN *between* the
           release-candidate image the test stack pins (``v4.0.0-rc-260818``, which has no
           ``resize`` route at all) and tagged ELN v4.0.0. It is covered by unit tests against a
           mocked session only. Treat it as provisional until the integration suite has run
           against a real v4.0.0 server.

        **This is the only way to resize a plate on ELN v4.** The ordinary wellplate ``PUT`` does
        not declare ``width``/``height`` at all, so assigning them and calling :meth:`save` is
        silently a no-op — the server drops undeclared params. Upstream did that deliberately, so
        a stale tab cannot revert somebody else's resize.

        Growing is always allowed. **Shrinking is refused when a well that would fall outside the
        new grid still holds data**; the server answers 422 and names the blocking positions. Clear
        those wells first — this client will not clear them for you, because deleting someone's
        samples to satisfy a resize is not a decision a wrapper should take.

        :param width: new column count, 0..100.
        :param height: new row count, 0..100.
        :return: self, refreshed from the server's response.
        :raises ValueError: if a dimension is out of range, or the server refuses the shrink (422).
        :raises PermissionError: if you may not update this wellplate (401).
        """
        for name, value in (('width', width), ('height', height)):
            if not isinstance(value, int) or isinstance(value, bool) \
                    or not 1 <= value <= MAX_DIMENSION:
                raise ValueError(
                    f"{name} must be an integer from 1 to {MAX_DIMENSION}; got {value!r}")

        res = self._session.put(f'/api/v1/wellplates/resize/{self.id}',
                                data={'id': self.id, 'width': width, 'height': height})
        if res.status_code == 401:
            raise PermissionError(f'You may not update wellplate {self.id}.')
        if res.status_code == 404:
            raise ValueError(f'Wellplate {self.id} does not exist.')
        if res.status_code == 422:
            # The message names the wells that block the shrink, which is the actionable part.
            raise ValueError(f'The server refused the resize: {res.text}')
        if res.status_code not in (200, 201):
            raise ConnectionError(f'{res.status_code} -> {res.text}')

        payload = res.json()
        if isinstance(payload, dict) and 'wellplate' in payload:
            self._set_json_data(payload['wellplate'])
            self._wells = None          # the grid changed; drop the parsed columns
        return self

    @property
    def readout_titles(self) -> list[str]:
        """The titles of the wellplate's readouts, in order. Setting them resizes the ``readouts`` of
        every well to the number of titles (a new readout is ``{'value': '', 'unit': ''}``; readouts
        beyond the last title are dropped), as the ELN's wellplate editor does. Saved with :meth:`save`."""
        self._ensure_loaded()
        return self.json_data.setdefault('readout_titles', [])

    @readout_titles.setter
    def readout_titles(self, titles: list[str]):
        titles = list(titles)
        if not all(isinstance(t, str) for t in titles):
            raise ValueError('Readout titles must be strings.')
        self._ensure_loaded()
        self.json_data['readout_titles'] = titles
        for well in self.json_data.get('wells') or []:
            readouts = list(well.get('readouts') or [])[:len(titles)]
            well['readouts'] = readouts + [{'value': '', 'unit': ''} for _ in range(len(titles) - len(readouts))]

    def _well_record(self, x: int, row: str) -> dict:
        """The well's record in ``json_data['wells']``; a new one is added if the server sent none."""
        height = self.height
        labels = [row_label(i) for i in range(height)]
        if not (0 <= x < self.width) or row.upper() not in labels:
            raise IndexError(f'This wellplate has columns 0-{self.width - 1} and rows {labels[0]}-{labels[-1]}; '
                             f'got {x}, {row!r}')
        y = labels.index(row.upper()) + 1
        self._ensure_loaded()
        wells = self.json_data.setdefault('wells', [])
        # An index by position, rebuilt when the list is replaced or grows: every Well property looks its
        # record up, so a linear scan per lookup made reading a large plate quadratic.
        cached = getattr(self, '_well_index', None)
        if cached is None or cached[0] is not wells or cached[1] != len(wells):
            index: dict[tuple, dict] = {}
            for item in wells:
                position = item.get('position') or {} if isinstance(item, dict) else {}
                index.setdefault((position.get('x'), position.get('y')), item)
            cached = (wells, len(wells), index)
            self._well_index = cached
        record = cached[2].get((x + 1, y))
        if record is not None:
            return record
        record = {'id': str(uuid.uuid4()), 'is_new': True, 'type': 'well', 'position': {'x': x + 1, 'y': y},
                  'readouts': [{'value': '', 'unit': ''} for _ in self.readout_titles], 'sample': None,
                  'additive': None, 'color_code': None, 'label': DEFAULT_WELL_LABEL}
        wells.append(record)
        cached[2][(x + 1, y)] = record
        self._well_index = (wells, len(wells), cached[2])
        return record

    def well(self, x: int, row: str) -> Well:
        """One well of the plate as a :class:`Well`: sample, label, additive, colour and readouts.

        :param x: column, 0-based
        :param row: row label (``'A'`` ...)
        :raises IndexError: if the plate has no such well
        """
        self._well_record(x, row)               # validates the position
        return Well(self, x, row)

    def move_well(self, src: tuple[int, str], dst: tuple[int, str]) -> Well:
        """Exchange the samples of two wells, as dragging one well onto another does in the ELN.

        The samples themselves move, without being split; each well keeps its own label, additive,
        colour and readouts (the UI swaps only the samples). Saved with :meth:`save`.

        Both wells must hold a sample. The ELN cannot empty a well by an update (a well sent
        without a sample keeps the one it has, ``WellplateUpdater`` drops nil attributes), so moving a
        sample to an *empty* well would leave it in both wells on the server. To move a sample to an
        empty well, remove it (``wells[x][row] = None``, which deletes that split) and assign a split
        of its parent to the other well.

        :param src: ``(column, row)`` of the first well, e.g. ``(0, 'A')``
        :param dst: ``(column, row)`` of the second well
        :return: the :class:`Well` at ``dst``
        :raises ValueError: if a well holds no sample
        :raises IndexError: if a position is outside the plate
        """
        source, target = self.well(*src), self.well(*dst)
        first, second = source.sample, target.sample
        if first is None or second is None:
            empty = source if first is None else target
            raise ValueError(f'Well {empty.position} holds no sample. Moving a sample to an empty well is not '
                             f'possible: the ELN would keep it in both wells. Wells that both hold a sample '
                             f'can be exchanged.')
        self.wells[target.x].place_loaded(target.row, first)
        self.wells[source.x].place_loaded(source.row, second)
        return target

    @property
    def wells(self) -> list[WellplateCol]:
        """The plate's columns, each a :class:`WellplateCol` mapping row label to sample or None.

        Fetches the full record on first access, because the list payload omits ``wells``.
        """
        self._ensure_loaded()
        if self._wells is None:
            self._wells = self._parse_wells()
        return self._wells

    def _parse_wells(self) -> list[WellplateCol]:
        width, height = self.width, self.height
        wells = [WellplateCol(height=height) for _ in range(width)]
        for element in cast(dict, self.json_data).get('wells') or []:
            if not isinstance(element, dict) or element.get('sample') is None:
                continue
            position = element.get('position') or {}
            try:
                x = int(position['x']) - 1
                y = int(position['y']) - 1
            except (KeyError, TypeError, ValueError):
                logger.warning("Skipping wellplate well with an unreadable position: %r", position)
                continue
            if not (0 <= x < width and 0 <= y < height):
                # Previously an IndexError that aborted loading the whole element.
                logger.warning("Skipping well at position (%d, %d): outside this %dx%d plate",
                               x + 1, y + 1, width, height)
                continue
            wells[x].place_loaded(
                row_label(y), Sample(self._generic_segments, self._session, element['sample']))
        return wells

    _properties_model = WellplatePropertiesModel
    _rich_text_fields = ('description',)

    def _parse_properties(self) -> dict:
        return self._validated_properties({
            'name': cast(dict, self.json_data).get('name'),
            'description': cast(dict, self.json_data).get('description'),
            'user_labels': cast(dict, self.json_data).get('user_labels') or [],
        })

    def _clean_properties_data(self, serialize_data: dict | None = None) -> dict:
        # The former `wells[:json_data.get('size')]` was always `[:None]`, i.e. a no-op copy:
        # `size` is a *method* on the Rails model (width * height), not a column, and
        # WellplateEntity never exposes it.
        # Serialising must not mutate the element. This wrote the cleaned payloads straight into
        # `self.json_data['wells'][i]['sample']` and returned `json_data` itself, so after a failed
        # PUT (save() only reloads on success) the in-memory wellplate held serialised payloads
        # where the server's raw records had been, and anything that re-read or re-serialised it
        # saw the mutated shape. A shallow copy per well is enough: only these keys are replaced.
        wells, width, height = self.wells, self.width, self.height
        out_wells = []
        for element in cast(dict, self.json_data).get('wells') or []:
            element = dict(element)
            out_wells.append(element)
            position = element.get('position') or {}
            try:
                x = int(position['x']) - 1
                y = int(position['y']) - 1
            except (KeyError, TypeError, ValueError):
                continue
            if not (0 <= x < width and 0 <= y < height):
                continue
            element['is_new'] = element.get('is_new', False)
            sample = wells[x][row_label(y)]
            element['sample'] = None if sample is None else sample.clean_data()

        return cast(dict, self.json_data) | {
            'wells': out_wells,
            'name': self.properties.get('name'),
            'description': self.properties.get('description'),
            'user_labels': self.properties.get('user_labels'),
            'readout_titles': list(cast(dict, self.json_data).get('readout_titles') or []),
        }


    def save(self):
        """
        Save the well plate to the server and reload it to refresh the well/sample data.
        """
        super().save()
        self.load()

    def export_samples_excel(self, file_path: str) -> str:
        """
        Saves the samples of this wellplate as an XLSX table
        (``GET /api/v1/reports/excel_wellplate``), with the server's default columns.

        :return: ``file_path``
        """
        from chemotion_api.reports import download_to
        return download_to(self._session, '/api/v1/reports/excel_wellplate', {'id': self._saved_id_for('sample export')},
                           file_path, f'exporting the samples of wellplate {self.id}')

    def download_template(self, file_path: str) -> str:
        """
        Saves the XLSX template for :meth:`import_spreadsheet`: one row per well of this plate
        (``GET /api/v1/wellplates/template/:id``).

        :return: ``file_path``
        """
        from chemotion_api.reports import download_to
        return download_to(self._session, f'/api/v1/wellplates/template/{self._saved_id_for("template")}', {},
                           file_path, f'downloading the template of wellplate {self.id}')

    def import_spreadsheet(self, file_path: str) -> Wellplate:
        """
        Fills the wells from a spreadsheet, as the wellplate's *Import* button does: the file is
        attached to the wellplate, then ``PUT /api/v1/wellplates/import_spreadsheet/:id`` reads
        its samples and readouts into the wells. Use :meth:`download_template` for the layout.

        Only the file is uploaded: the wellplate itself is not saved, so edits you have not
        saved are not written. They are discarded, as the wellplate is refreshed from the
        server's answer.

        :return: self, refreshed from the server's answer.
        :raises ValueError: if the server cannot read the spreadsheet.
        """
        from chemotion_api.elements.attachments import Attachments
        wellplate_id = self._saved_id_for('spreadsheet import')
        before = {a['id'] for a in self.attachments}
        upload = Attachments(self._session)
        upload.add_file(file_path)
        upload.save(wellplate_id, 'Wellplate')
        attachments_data, record = self._load_data_from_server()
        if attachments_data is None:
            attachments_data = record.get('attachments') or []
        new = [a for a in attachments_data if a['id'] not in before]
        if not new:
            raise ConnectionError(f'The spreadsheet was not attached to wellplate {wellplate_id}.')
        res = self._session.put(f'/api/v1/wellplates/import_spreadsheet/{wellplate_id}',
                                data={'wellplate_id': wellplate_id, 'attachment_id': new[-1]['id']})
        if res.status_code == 401:
            raise PermissionError(f'You may not update wellplate {wellplate_id}.')
        if res.status_code == 500:
            raise ValueError(f'The server could not import {file_path}: {res.text}')
        if res.status_code not in (200, 201):
            raise ConnectionError(f'{res.status_code} -> {res.text}')
        self._set_json_data(res.json()['wellplate'])
        self._attachments = Attachments(self._session, attachments_data)
        self._wells = None
        return self
