"""Sequence slicing, digestion and fragmentation.

Expected masses are computed here from standard monoisotopic residue
masses, independently of mspy, so these tests check mspy against an
outside reference rather than against itself.
"""

import pytest

from mspy import mod_proteo
from mspy.obj_sequence import sequence


# monoisotopic residue masses (Unimod / NIST)
RESIDUE = {
    'A': 71.037114, 'R': 156.101111, 'N': 114.042927, 'D': 115.026943,
    'C': 103.009185, 'E': 129.042593, 'Q': 128.058578, 'G': 57.021464,
    'H': 137.058912, 'I': 113.084064, 'L': 113.084064, 'K': 128.094963,
    'M': 131.040485, 'F': 147.068414, 'P': 97.052764, 'S': 87.032028,
    'T': 101.047679, 'W': 186.079313, 'Y': 163.063329, 'V': 99.068414,
}
WATER = 18.010565
PROTON = 1.007276
OXYGEN = 15.994915

TOLERANCE = 0.0005


def peptide_mh(chain, extra=0.0):
    """[M+H]+ of a linear peptide with free termini."""
    return sum(RESIDUE[aa] for aa in chain) + WATER + PROTON + extra


def test_slice_returns_sequence_object_with_termini():
    protein = sequence('PEPTIDEK')

    middle = protein[2:5]
    assert isinstance(middle, sequence)
    assert middle.chain == ['P', 'T', 'I']
    assert middle.itemBefore == 'E'
    assert middle.itemAfter == 'D'

    assert protein[:].chain == protein.chain
    assert protein[5:].chain == ['D', 'E', 'K']
    assert protein[-2:].chain == ['E', 'K']
    assert protein[:-1].chain == list('PEPTIDE')


def test_slice_keeps_and_shifts_residue_modifications():
    protein = sequence('AAMKGGMR')
    protein.modify('Oxidation', 6)

    tail = protein[4:]
    assert tail.chain == list('GGMR')
    assert [mod[1] for mod in tail.modifications] == [2]
    assert tail.mz(1)[0] == pytest.approx(peptide_mh('GGMR', OXYGEN), abs=TOLERANCE)

    head = protein[:4]
    assert head.modifications == []
    assert head.mz(1)[0] == pytest.approx(peptide_mh('AAMK'), abs=TOLERANCE)


def test_cyclic_slice_wraps_around():
    ring = sequence('ACDEFG', cyclic=True)
    assert ring[4:2].chain == list('FGAC')


def test_slice_with_step_is_rejected():
    with pytest.raises(ValueError):
        sequence('PEPTIDE')[::2]


def test_residue_specific_modification_mass():
    # NameError on Python 3 before the fix (undefined `unicode`)
    peptide = sequence('MAKMR')
    peptide.modify('Oxidation', 'M')
    assert peptide.mz(1)[0] == pytest.approx(peptide_mh('MAKMR', 2 * OXYGEN), abs=TOLERANCE)


def test_trypsin_digest():
    protein = sequence('AAKGGRPLLKCCR')

    peptides = mod_proteo.digest(protein, 'Trypsin', miscleavage=1)
    found = {(''.join(p.chain), p.miscleavages) for p in peptides}

    # no cleavage before proline (R-P), one missed cleavage allowed
    assert found == {
        ('AAK', 0), ('GGRPLLK', 0), ('CCR', 0),
        ('AAKGGRPLLK', 1), ('GGRPLLKCCR', 1),
    }

    for p in peptides:
        chain = ''.join(p.chain)
        assert p.mz(1)[0] == pytest.approx(peptide_mh(chain), abs=TOLERANCE), chain


def test_digest_marks_adjacent_residues():
    peptides = mod_proteo.digest(sequence('AAKGGRPLLKCCR'), 'Trypsin')
    middle = [p for p in peptides if ''.join(p.chain) == 'GGRPLLK'][0]
    assert middle.itemBefore == 'K'
    assert middle.itemAfter == 'C'


def test_b_and_y_fragments_of_peptide():
    peptide = sequence('PEPTIDE')
    fragments = mod_proteo.fragment(peptide, ['b', 'y'])

    def series(name):
        found = [f for f in fragments if f.fragmentSerie == name]
        return {f.fragmentIndex: f.mz(1)[0] for f in found}

    b = series('b')
    y = series('y')

    # b ions: residues + proton; y ions: residues + water + proton
    for index, value in b.items():
        expected = sum(RESIDUE[aa] for aa in 'PEPTIDE'[:index]) + PROTON
        assert value == pytest.approx(expected, abs=TOLERANCE), ('b', index)
    for index, value in y.items():
        expected = sum(RESIDUE[aa] for aa in 'PEPTIDE'[-index:]) + WATER + PROTON
        assert value == pytest.approx(expected, abs=TOLERANCE), ('y', index)

    # well-known values for PEPTIDE
    assert b[2] == pytest.approx(227.1026, abs=TOLERANCE)
    assert y[1] == pytest.approx(148.0604, abs=TOLERANCE)
    assert y[6] == pytest.approx(703.3148, abs=TOLERANCE)
