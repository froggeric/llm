from logicctl.notepad import read_note_pad

from helpers import data_stream, note_pad_record, record, short_notes_record

RTF = b"{\\rtf1\\ansi Hello\\par world}"


def test_the_words_of_the_note_pad_come_back():
    pad = read_note_pad(data_stream(note_pad_record(RTF)))
    assert pad is not None
    assert pad.text == "Hello\nworld"


def test_none_without_a_note_pad():
    assert read_note_pad(data_stream(record(b"abcd", b"x"))) is None


def test_the_short_record_before_it_is_passed_over():
    pad = read_note_pad(data_stream(short_notes_record(), note_pad_record(RTF)))
    assert pad is not None
    assert pad.text == "Hello\nworld"


def test_lines_and_first_line():
    pad = read_note_pad(data_stream(note_pad_record(b"{\\rtf1\\ansi one\\par\\par  two   words\\par}")))
    assert pad is not None
    assert pad.line_count == 2
    assert pad.first == "one"
    assert pad.lines == ["one", "two words"]
