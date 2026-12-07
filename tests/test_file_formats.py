"""Loading every supported data format, and saving/re-opening mSD documents.

The files in tests/data are tiny hand-made examples: one scan of three
centroid peaks (an angiotensin II-like isotope cluster), plus a profile
scan in the mzML file.
"""

from pathlib import Path

import numpy
import pytest

import mspy
from gui import doc


DATA = Path(__file__).parent / 'data'

PEAKS = [(1046.5418, 100.0), (1047.5447, 60.0), (1048.5470, 20.0)]


def peak_tuples(scan):
    return [(round(p.mz, 4), p.intensity) for p in scan.peaklist]


@pytest.mark.parametrize('parser, name', [
    (mspy.parseMZML, 'tiny.mzML'),
    (mspy.parseMZXML, 'tiny.mzXML'),
    (mspy.parseMZDATA, 'tiny.mzData'),
    (mspy.parseMGF, 'tiny.mgf'),
])
def test_centroid_scan_loads(parser, name):
    document = parser(str(DATA / name))
    document.load()
    first = sorted(document.scanlist())[0]
    assert peak_tuples(document.scan(first)) == PEAKS


def test_mzml_profile_scan_loads():
    document = mspy.parseMZML(str(DATA / 'tiny.mzML'))
    document.load()
    scan = document.scan(2)
    assert scan.profile.shape == (9, 2)
    assert scan.profile[4].tolist() == pytest.approx([1046.54, 100.0])


def test_mgf_reads_precursor():
    document = mspy.parseMGF(str(DATA / 'tiny.mgf'))
    document.load()
    scan = document.scan(0)
    assert scan.precursorMZ == pytest.approx(1046.5418)
    assert scan.precursorCharge == 1


def test_xy_loads_as_profile_and_as_peaks():
    profile = mspy.parseXY(str(DATA / 'tiny.xy')).scan('continuous')
    assert profile.profile.tolist() == [list(p) for p in PEAKS]
    peaks = mspy.parseXY(str(DATA / 'tiny.xy')).scan('discrete')
    assert peak_tuples(peaks) == PEAKS


def test_fasta_loads_sequences():
    sequences = mspy.parseFASTA(str(DATA / 'tiny.fasta')).sequences()
    assert [''.join(s.chain) for s in sequences] == ['DRVYIHPFHL', 'PEPTIDEK']
    assert sequences[1].title == 'second'


def make_document():
    document = doc.document()
    document.title = 'roundtrip'
    x = numpy.linspace(1000, 1010, 101)
    y = numpy.exp(-((x - 1005) / 0.5)**2) * 100
    document.spectrum = mspy.obj_scan.scan(
        profile=numpy.column_stack((x, y)),
        peaklist=mspy.obj_peaklist.peaklist([mspy.obj_peak.peak(1005.0, 100.0)]),
    )
    peptide = mspy.obj_sequence.sequence('MAKMR', title='peptide')
    peptide.modify('Oxidation', 'M')
    peptide.matches = []
    document.sequences.append(peptide)
    document.annotations.append(doc.annotation('label', 1005.0, 100.0))
    return document


def test_msd_save_and_reopen(tmp_path):
    original = make_document()
    path = tmp_path / 'roundtrip.msd'
    path.write_text(original.msd())

    reopened = doc.parseMSD(str(path)).getDocument()

    assert reopened.spectrum.profile.shape == (101, 2)
    assert numpy.allclose(reopened.spectrum.profile, original.spectrum.profile, rtol=1e-6)
    assert [(p.mz, p.ai) for p in reopened.spectrum.peaklist] == [(1005.0, 100.0)]
    assert [''.join(s.chain) for s in reopened.sequences] == ['MAKMR']
    assert reopened.sequences[0].modifications == [['Oxidation', 'M', 'f']]
    assert [(a.label, a.mz) for a in reopened.annotations] == [('label', 1005.0)]


def test_msd_saved_with_bytes_repr_still_opens(tmp_path):
    # earlier Python 3 versions wrote b'...' around the base64 data
    text = make_document().msd()
    for tag in ('mzArray', 'intArray'):
        start = text.index('>', text.index('<' + tag)) + 1
        stop = text.index('</' + tag)
        text = text[:start] + "b'" + text[start:stop] + "'" + text[stop:]
    path = tmp_path / 'legacy.msd'
    path.write_text(text)

    reopened = doc.parseMSD(str(path)).getDocument()
    assert reopened.spectrum.profile.shape == (101, 2)
