from types import SimpleNamespace

import pytest

from gui import config, panel_mass_to_formula
from gui.ids import *
from gui.panel_mass_to_formula import panelMassToFormula


def search(menu_id, formula, monkeypatch, tmp_path):
    """Choose a database in the context menu and return the address opened."""
    opened = []
    monkeypatch.setattr(panel_mass_to_formula.webbrowser, "open",
                        lambda url, **kwargs: opened.append(url))
    monkeypatch.setattr(panel_mass_to_formula.tempfile, "gettempdir", lambda: str(tmp_path))
    panel = SimpleNamespace(
        formulaeList=SimpleNamespace(getSelected=lambda: [0], GetItemData=lambda row: 0),
        currentFormulae=[[formula]],
    )
    for name in ("makeSearchURL", "makeSearchHTML", "_escape"):
        setattr(panel, name, getattr(panelMassToFormula, name).__get__(panel))
    panelMassToFormula.onItemSearch(panel, SimpleNamespace(GetId=lambda: menu_id))
    assert len(opened) == 1
    return opened[0]


@pytest.mark.parametrize("menu_id, url", [
    (ID_massToFormulaSearchPubChem,
     "https://pubchem.ncbi.nlm.nih.gov/#query=C6H12O6&input_type=formula"),
    (ID_massToFormulaSearchChemSpider,
     "https://www.chemspider.com/search?params=C6H12O6"),
    (ID_massToFormulaSearchLipidMaps,
     "https://www.lipidmaps.org/data/structure/LMSDSearch.php"
     "?Mode=ProcessTextOntologySearch&ResultsPerPage=50&Formula=C6H12O6"),
])
def test_results_page_opens_directly(menu_id, url, monkeypatch, tmp_path):
    assert search(menu_id, "C6H12O6", monkeypatch, tmp_path) == url


def test_special_characters_are_escaped(monkeypatch, tmp_path):
    url = search(ID_massToFormulaSearchChemSpider, "C6H12O6 & more", monkeypatch, tmp_path)
    assert url.endswith("?params=C6H12O6%20%26%20more")


@pytest.mark.parametrize("menu_id, server", [
    (ID_massToFormulaSearchKEGG, "KEGG"),
    (ID_massToFormulaSearchHMDB, "HMDB"),
    (ID_massToFormulaSearchMETLIN, "METLIN"),
])
def test_other_databases_still_get_a_form(menu_id, server, monkeypatch, tmp_path):
    url = search(menu_id, "C6H12O6", monkeypatch, tmp_path)
    assert url.startswith("file://")
    page = (tmp_path / "mmass_formula_search.html").read_text(encoding="utf-8")
    assert 'action="%s"' % config.massToFormula[server + "Script"] in page
    assert 'value="C6H12O6"' in page
