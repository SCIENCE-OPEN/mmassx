"""Libraries saved by mMassX must load again, whatever the names contain."""

from mspy import blocks


def test_monomer_names_with_xml_characters_survive_save_and_load(tmp_path):
    saved = dict(blocks.monomers)
    try:
        name = 'N-(2-aminoethyl) & "glycine" <test>'
        blocks.monomers['TstAe'] = blocks.monomer(
            abbr='TstAe', formula='C4H8N2O', name=name, category='R&D <own>')
        path = tmp_path / 'monomers.xml'
        assert blocks.saveMonomers(str(path))

        blocks.monomers.clear()
        blocks.monomers.update(saved)
        blocks.loadMonomers(str(path), clear=False)

        assert blocks.monomers['TstAe'].name == name
        assert blocks.monomers['TstAe'].category == 'R&D <own>'
        assert blocks.monomers['TstAe'].formula == 'C4H8N2O'
    finally:
        blocks.monomers.clear()
        blocks.monomers.update(saved)
