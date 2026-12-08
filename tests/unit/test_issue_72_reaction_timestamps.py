"""Issue #72: a reaction's start and stop times are day first, and a save keeps them.

The ELN stores `timestamp_start` / `timestamp_stop` as text and writes them day first
(`DD/MM/YYYY hh:mm:ss`; ELN v4.0.2 `ReactionDetailsDuration.js` uses `toLocaleString('en-GB')`
and parses them with moment's `DD-MM-YYYY HH:mm:ss`). The client read them month first: a day
above 12 did not parse and the save sent `''`, which deleted the times; a day of 12 or below
swapped day and month.
"""
import json
import os
import sys
from datetime import date, datetime

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_sample_properties import SEGMENTS, SESSION  # noqa: E402

import chemotion_api  # noqa: E402
from chemotion_api.elements.reaction import Reaction  # noqa: E402
from chemotion_api.utils.withheld import WITHHELD  # noqa: E402

EMPTY_ELEMENTS = os.path.join(os.path.dirname(chemotion_api.__file__), 'elements', 'empty_elements')


def _reaction(start, stop) -> Reaction:
    """A loaded reaction: the ELN's empty reaction (the web editor's defaults) with these times."""
    with open(os.path.join(EMPTY_ELEMENTS, 'reaction.json')) as f:
        data = json.load(f)
    data |= {'id': 1, 'type': 'reaction', 'is_new': False, 'timestamp_start': start, 'timestamp_stop': stop}
    reaction = Reaction(SEGMENTS, SESSION, json_data=data)
    reaction._data_loaded = True
    return reaction


def _sent(reaction: Reaction) -> tuple:
    data = reaction.clean_data()
    return data['timestamp_start'], data['timestamp_stop']


def test_the_format_is_day_first():
    assert datetime.strptime('17/11/2026 18:45:00', Reaction.datetime_format) == datetime(2026, 11, 17, 18, 45)


def test_a_day_above_12_is_read_and_saved_back_unchanged():
    reaction = _reaction('17/11/2026 18:45:00', '18/11/2026 14:10:39')
    assert reaction.properties['timestamp_start'] == datetime(2026, 11, 17, 18, 45, 0)
    assert reaction.properties['timestamp_stop'] == datetime(2026, 11, 18, 14, 10, 39)
    assert _sent(reaction) == ('17/11/2026 18:45:00', '18/11/2026 14:10:39')


def test_a_day_of_12_or_below_is_not_swapped_with_the_month():
    reaction = _reaction('05/11/2026 10:00:00', '06/11/2026 11:30:00')
    assert reaction.properties['timestamp_start'] == datetime(2026, 11, 5, 10, 0, 0)
    assert reaction.properties['timestamp_stop'] == datetime(2026, 11, 6, 11, 30, 0)
    assert _sent(reaction) == ('05/11/2026 10:00:00', '06/11/2026 11:30:00')


def test_an_unchanged_value_is_sent_as_the_exact_text_loaded():
    """strptime accepts an unpadded day; strftime would pad it. An untouched save must not."""
    reaction = _reaction('5/11/2026 10:00:00', '6/11/2026 9:00:00')
    assert reaction.properties['timestamp_start'] == datetime(2026, 11, 5, 10, 0, 0)
    assert _sent(reaction) == ('5/11/2026 10:00:00', '6/11/2026 9:00:00')


def test_a_text_in_another_format_is_kept_and_saved_back():
    """The ELN field is free text; a value the client cannot parse must not be deleted."""
    reaction = _reaction('17/11/2026 18:45', 'yesterday')
    assert reaction.properties['timestamp_start'] == '17/11/2026 18:45'
    assert reaction.properties['timestamp_stop'] == 'yesterday'
    assert _sent(reaction) == ('17/11/2026 18:45', 'yesterday')


def test_a_datetime_set_by_the_caller_is_written_day_first():
    reaction = _reaction('17/11/2026 18:45:00', '')
    reaction.properties['timestamp_start'] = datetime(2026, 3, 4, 8, 5, 9)
    reaction.properties['timestamp_stop'] = datetime(2026, 12, 25, 23, 0, 0)
    assert _sent(reaction) == ('04/03/2026 08:05:09', '25/12/2026 23:00:00')


def test_the_duration_is_computed_from_day_first_times():
    reaction = _reaction('17/11/2026 18:00:00', '18/11/2026 20:00:00')
    assert reaction.clean_data()['durationCalc'] == '1 day 2 hours'


@pytest.mark.parametrize('raw', ['', None])
def test_an_empty_time_stays_empty(raw):
    reaction = _reaction(raw, raw)
    assert reaction.properties['timestamp_start'] is None
    assert _sent(reaction) == ('', '')


@pytest.mark.parametrize('cleared', [None, ''])
def test_a_time_cleared_by_the_caller_is_sent_empty(cleared):
    reaction = _reaction('17/11/2026 18:45:00', '18/11/2026 14:10:39')
    reaction.properties['timestamp_start'] = cleared
    assert _sent(reaction) == ('', '18/11/2026 14:10:39')


def test_a_withheld_time_is_still_the_sentinel_and_sends_nothing():
    reaction = _reaction(WITHHELD, WITHHELD)
    assert reaction.properties['timestamp_start'] is WITHHELD
    assert _sent(reaction) == ('', '')


def test_a_date_set_by_the_caller_is_written_as_midnight():
    """A `date` was written as midnight before (strftime on any value); it must not clear the time."""
    reaction = _reaction('17/11/2026 18:45:00', '18/11/2026 14:10:39')
    reaction.properties['timestamp_start'] = date(2026, 11, 17)
    assert _sent(reaction) == ('17/11/2026 00:00:00', '18/11/2026 14:10:39')
    assert reaction.clean_data()['durationCalc'] == '1 day 14 hours 10 minutes 39 seconds'


def test_a_text_set_in_the_elns_format_counts_for_the_duration():
    reaction = _reaction('17/11/2026 18:00:00', '18/11/2026 20:00:00')
    reaction.properties['timestamp_start'] = '17/11/2026 10:00:00'
    assert reaction.clean_data()['durationCalc'] == '1 day 10 hours'
