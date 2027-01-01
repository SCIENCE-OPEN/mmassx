"""Open the Processing and Sequence panels and choose presets in them.

They need a display: CI runs the suite under xvfb-run. Without one (a
plain terminal session) they are skipped.

Python 3.10 and newer no longer turn a float into an int for wxPython, and
"/" gives a float in Python 3, so both panels failed to open. Choosing
presets used wx.MenuItem.GetText, which wxPython 4 does not have.
"""

import os
import sys
from copy import deepcopy
from types import SimpleNamespace

import pytest

wx = pytest.importorskip('wx')

if sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    pytest.skip('needs a display (run under xvfb-run)', allow_module_level=True)

import mspy
from gui import config, libs
from gui.ids import *

DATA = os.path.join(os.path.dirname(__file__), 'data')


@pytest.fixture(scope='module')
def app():
    app = wx.App(False)
    yield app
    app.Destroy()


@pytest.fixture
def frame(app, monkeypatch):
    """The main window with one spectrum."""
    from gui.main_frame import mainFrame
    monkeypatch.setitem(config.main, 'updatesEnabled', 0)
    monkeypatch.setattr(config, 'processing', deepcopy(config.processing))
    frame = mainFrame(None, -1, 'mMassX')
    frame.onDocumentOpen(path=os.path.join(DATA, 'tiny.xy'))
    assert len(frame.documents) == 1
    wx.Yield()
    yield frame
    frame.Destroy()
    wx.Yield()


@pytest.fixture
def sequence_frame(frame):
    """The same, with a sequence selected."""
    sequence = mspy.obj_sequence.sequence('MKWVTFISLLFLFSSAYSRGVFRR', title='Test')
    sequence.matches = []
    frame.onSequenceNew(seqData=sequence)
    wx.Yield()
    return frame


def event(menu_id):
    return SimpleNamespace(GetId=lambda: menu_id, Skip=lambda: None)


def choose_preset(panel, name, monkeypatch):
    """Press the presets button and choose one in the menu."""
    def popup(menu):
        item, = [item for item in menu.GetMenuItems() if item.GetItemLabel() == name]
        panel.onPresetsSelected(event(item.GetId()))
    monkeypatch.setattr(panel, 'PopupMenu', popup, raising=False)
    panel.onPresets(None)


@pytest.mark.parametrize('tool', [
    ID_processingPeakpicking, ID_processingDeisotoping, ID_processingDeconvolution, ID_processingBaseline,
    ID_processingSmoothing, ID_processingCrop, ID_processingMath, ID_processingBatch,
])
def test_processing_panel_opens(frame, tool):
    frame.onToolsProcessing(event(tool))
    assert frame.processingPanel.IsShown()


@pytest.mark.parametrize('tool', [
    ID_sequenceEditor, ID_sequenceModifications, ID_sequenceDigest, ID_sequenceFragment, ID_sequenceSearch,
])
def test_sequence_panel_opens(sequence_frame, tool):
    panel = sequence_frame.sequencePanel
    panel.onToolSelected(event(tool))
    assert panel.IsShown()
    assert panel.currentTool == {
        ID_sequenceEditor: 'editor', ID_sequenceModifications: 'modifications', ID_sequenceDigest: 'digest',
        ID_sequenceFragment: 'fragment', ID_sequenceSearch: 'search'}[tool]


def test_processing_panel_opens_again_after_use(frame):
    frame.onToolsProcessing(event(ID_processingBaseline))
    assert frame.processingPanel.getParams()
    frame.processingPanel.Close()
    wx.Yield()
    assert not frame.processingPanel

    frame.onToolsProcessing(event(ID_processingBaseline))
    assert frame.processingPanel.IsShown()


def test_custom_sequence_grid_has_five_items_in_a_row(sequence_frame):
    grid = sequence_frame.sequencePanel.sequenceGrid
    assert [tuple(grid.grid.GetItemPosition(item)) for item in grid.items[:6]] == [
        (0, 1), (0, 3), (0, 5), (0, 7), (0, 9), (1, 1)]


def test_processing_presets(frame, monkeypatch):
    presets = deepcopy(config.processing)
    presets['baseline']['offset'] = 0.29    # 0.29 * 100 is 28.999...
    presets['peakpicking']['pickingHeight'] = 0.57
    monkeypatch.setitem(libs.presets['processing'], 'High & low', presets)
    frame.onToolsProcessing(event(ID_processingPeakpicking))
    panel = frame.processingPanel

    choose_preset(panel, 'High & low', monkeypatch)

    assert panel.baselineOffset_slider.GetValue() == 29
    assert panel.peakpickingHeight_slider.GetValue() == 57


@pytest.mark.parametrize('tool, kind', [
    (ID_sequenceModifications, 'modifications'),
    (ID_sequenceFragment, 'fragments'),
])
def test_sequence_presets(sequence_frame, monkeypatch, tool, kind):
    panel = sequence_frame.sequencePanel
    panel.onToolSelected(event(tool))
    name = sorted(libs.presets[kind])[0]
    applied = []
    method = 'apply%sPresets' % kind.capitalize()
    original = getattr(panel, method)
    monkeypatch.setattr(panel, method,
                        lambda name: (original(name), applied.append(name)), raising=False)

    choose_preset(panel, name, monkeypatch)

    assert applied == [name]


def test_document_information_presets(frame, monkeypatch):
    presets = {'operator': 'Jane', 'contact': 'jane@example.org', 'institution': 'Lab', 'instrument': 'MALDI'}
    monkeypatch.setitem(libs.presets['operator'], 'Jane', presets)
    frame.onDocumentInfo(event(ID_documentInfo))
    panel = frame.documentInfoPanel

    choose_preset(panel, 'Jane', monkeypatch)

    assert panel.operator_value.GetValue() == 'Jane'
    assert panel.instrument_value.GetValue() == 'MALDI'
