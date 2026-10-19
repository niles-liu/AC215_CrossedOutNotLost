from src.pipeline.preprocess.cells import (
    column_cells,
    drop_duplicates,
    find_header,
    inset,
    is_column_number,
    scale_for,
)


def cell(text, x0, y0, x1, y1):
    return {"page": "p", "text": text, "box": [x0, y0, x1, y1]}


# A weather table laid out like the US naval forms: the dry-bulb header printed in two halves
# ("AIR," beside "DRY BULB") over one value column, numbered columns, then hourly readings.
HEADERS = [
    cell("AT. THER.", 100, 0, 200, 100),
    cell("AIR,", 200, 0, 280, 100),
    cell("DRY BULB", 280, 0, 360, 100),
    cell("AIR,", 360, 0, 440, 100),
    cell("WET BULB", 440, 0, 520, 100),
]
NUMBERS = [
    cell("10", 100, 100, 200, 140),
    cell("11", 195, 100, 365, 140),
    cell("12", 360, 100, 520, 140),
]
READINGS = (
    [cell(at, 100, y, 200, y + 40) for at, y in (("71", 140), ("72", 180), ("70", 220))]
    + [cell(dry, 195, y, 365, y + 40) for dry, y in (("68", 140), ("69", 180), ("67", 220))]
    + [cell(wet, 360, y, 520, y + 40) for wet, y in (("66", 140), ("67", 180), ("65", 220))]
)
TABLE = HEADERS + NUMBERS + READINGS


def texts(cells):
    return [c["text"] for c in cells]


def test_the_header_is_the_narrowest_dry_bulb_cell():
    merged = cell("AIR, DRY BULB", 200, 0, 360, 100)
    assert find_header([*TABLE, merged]) == (280, 0, 360, 100)


def test_a_transcribed_day_bulb_is_the_header_and_wet_bulb_is_not():
    assert find_header([cell("DAY BULB", 0, 0, 10, 10)]) == (0, 0, 10, 10)
    assert find_header([cell("WET BULB", 0, 0, 10, 10)]) is None


def test_the_column_takes_cells_spanning_the_split_header_and_not_the_wet_bulb():
    column = column_cells(TABLE, find_header(TABLE))
    assert texts(column) == ["11", "68", "69", "67"]


def test_a_cell_spanning_the_table_is_not_in_the_column():
    remarks = cell("Remarks", 0, 260, 900, 300)
    assert "Remarks" not in texts(column_cells([*TABLE, remarks], find_header(TABLE)))


def test_the_column_stops_at_a_gap_so_a_second_table_is_not_read():
    second_table = cell("40", 195, 900, 365, 940)
    assert "40" not in texts(column_cells([*TABLE, second_table], find_header(TABLE)))


def test_a_number_between_its_neighbours_is_a_column_number():
    assert is_column_number(NUMBERS[1], TABLE)


def test_a_reading_is_never_a_column_number():
    assert not is_column_number(READINGS[3], TABLE)
    hour_70_row = [
        cell("69", 100, 0, 200, 40),
        cell("70", 195, 0, 365, 40),
        cell("68", 360, 0, 520, 40),
    ]
    assert not is_column_number(hour_70_row[1], hour_70_row)
    assert not is_column_number(cell("1O", 0, 0, 1, 1), TABLE)


def test_inset_never_passes_the_centre():
    assert inset((0, 0, 100, 40), 6, 8) == (6, 8, 94, 32)
    x0, y0, x1, y1 = inset((0, 0, 10, 10), 6, 8)
    assert x0 < x1 and y0 < y1


def test_scale_brings_the_median_cell_to_the_target():
    assert scale_for(READINGS, 20) == 0.5


def test_a_reading_annotated_twice_is_kept_once():
    first, again = cell("54", 195, 600, 365, 640), cell("54", 190, 604, 362, 642)
    other = cell("55", 195, 640, 365, 680)
    assert drop_duplicates([first, again, other]) == [first, other]


def test_a_zero_height_cell_is_not_in_the_column():
    flat = cell("70", 195, 400, 365, 400)
    assert "70" not in texts(column_cells([*TABLE, flat], find_header(TABLE)))
