# -------------------------------------------------------------------------
#     Copyright (C) 2005-2013 Martin Strohalm <www.mmass.org>

#     This program is free software; you can redistribute it and/or modify
#     it under the terms of the GNU General Public License as published by
#     the Free Software Foundation; either version 3 of the License, or
#     (at your option) any later version.

#     This program is distributed in the hope that it will be useful,
#     but WITHOUT ANY WARRANTY; without even the implied warranty of
#     MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#     GNU General Public License for more details.

#     Complete text of GNU GPL can be found in the file LICENSE.TXT in the
#     main directory of the program.
# -------------------------------------------------------------------------

# load libs
from operator import add
import threading
import math
import wx

# load modules
from .ids import *
from . import mwx
from . import images
from . import config
from . import libs
from . import compound_libraries
import mspy
from . import doc

from gui.panel_match import panelMatch


# FLOATING PANEL WITH COUPOUND SEARCH TOOL
# ----------------------------------------

# $$
FORMULAS = {
    '[M+Li]+':'Li',
    '[M-H2O+H]+':'H-2O-1',
    '[M-H2O-H]-':'H-2O-1',
    '[+ACN+H]+':'CH3CN',
    '[+MeOH+H]+':'CH3OH',
    '[M-H]-': 'H',
    '[M+H]+': 'H',

    '(13)C1':'C{13}C-1',
    '(13)C2':'C{13}2C-2',
    '(13)C3':'C{13}3C-3',
    '(13)C4':'C{13}4C-4',
    '(13)C5':'C{13}5C-5',
    '(13)C6':'C{13}6C-6',
    '(15)N1':'N{15}N-1',
    '(15)N2':'N{15}2N-2',
    '(15)N3':'N{15}3N-3',
    '(15)N4':'N{15}4N-4',
    '(15)N5':'N{15}5N-5',
    '(15)N6':'N{15}6N-6',
    '(15)N7':'N{15}7N-7',
    '(15)N8':'N{15}8N-8',
    '(15)N9':'N{15}9N-9',

    '[M+Cl]-':'Cl',
    '[M+Na-2H]-':'Na',
    '[M+K-2H]-':'K',
    '[M-CH3]-':'C-1H-3',
    '[M-C3H10N]-':'C-3H-10N-1',
    '[M-C5H12N]-':'C-5H-12N-1',

    '[M+Na]+':'Na',
    '[M+K]+':'K',
    '[M+NH4]+':'NH4',

    '[2M-H]-':'H',
    '[2M+Cl]-':'Cl',
    '[2M+Na-2H]-':'Na',
    '[2M+K-2H]-':'K',

    '[2M+H]+':'H',
    '[2M+Na]+':'Na',
    '[2M+K]+':'K',
    '[2M+NH4]+':'NH4',

    '[M+FMP10]+':'C20H13N',
    '[M+2FMP10]+':'C40H26N2',
    '[M+2FMP10-CH3]+':'C39H24N2',

    '[M+AMPP]+':'C12H10N2O-1',
    '[M+2AMPP]+':'C24H20N4O-2',
    '[M+3AMPP]+':'C36H30N6O-3',
};

from pathlib import Path
try:
    import joblib
    HAS_JOBLIB = True
except ImportError:
    HAS_JOBLIB = False
import hashlib

ION_CACHE_DIR = Path.home() / '.mmass' / 'cache' / 'ions'
ION_CACHE_DIR.mkdir(parents=True, exist_ok=True)
CACHE_VERSION = 2

def config_to_hash(name: str, adduct: str, charge: int, isotope: str, mass_type: int) -> str:
    key = f"{CACHE_VERSION}|{name}|{adduct}|{charge}|{isotope or ''}|{mass_type}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]

def get_isotope_combinations(isotopes):
    """Return requested mixed carbon/nitrogen isotope labels."""
    carbon = [isotope for isotope in isotopes if isotope.startswith('(13)C')]
    nitrogen = [isotope for isotope in isotopes if isotope.startswith('(15)N')]
    return [carbon_isotope + nitrogen_isotope
            for carbon_isotope in carbon
            for nitrogen_isotope in nitrogen]

def get_signed_charges(max_charge):
    """Expand a signed maximum charge into every requested charge state."""
    if max_charge == 0:
        raise ValueError('Maximum charge cannot be zero.')
    polarity = -1 if max_charge < 0 else 1
    return [charge * polarity for charge in range(1, abs(max_charge) + 1)]

def get_adducts_for_polarity(adducts, polarity):
    """Keep only adducts whose label agrees with the requested polarity."""
    suffix = '-' if polarity < 0 else '+'
    return [adduct for adduct in adducts if adduct.endswith(suffix)]

def is_ion_cached(name, expression, adduct, charge, isotope, mass_type):
    hash_id = config_to_hash(name, adduct, charge, isotope, mass_type)
    folder = ION_CACHE_DIR / expression
    return (folder / f"{hash_id}.joblib").exists() or (folder / f"{hash_id}.invalid").exists()

def save_ions_to_cache(name, expression, adduct, charge, isotope, mass_type, ions):
    if not HAS_JOBLIB:
        return
    hash_id = config_to_hash(name, adduct, charge, isotope, mass_type)
    folder = ION_CACHE_DIR / expression
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{hash_id}.joblib"
    joblib.dump(ions, path)
    (folder / f"{hash_id}.invalid").unlink(missing_ok=True)

def mark_config_invalid(name, expression, adduct, charge, isotope, mass_type):
    if not HAS_JOBLIB:
        return
    hash_id = config_to_hash(name, adduct, charge, isotope, mass_type)
    folder = ION_CACHE_DIR / expression
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{hash_id}.invalid"
    path.touch()
    (folder / f"{hash_id}.joblib").unlink(missing_ok=True)

def load_compound_ions(name: str, adducts, charges, isotopes, mass_type, expression):
    """Load a complete set of requested ions from per-config cache files."""

    if not HAS_JOBLIB:
        return None

    folder = ION_CACHE_DIR / expression
    if not folder.exists():
        return None

    if isinstance(charges, int):
        charges = [charges]

    ions = []
    isotope_keys = [None] + list(isotopes) + get_isotope_combinations(isotopes)

    for charge in charges:
        for adduct in adducts:
            for isotope in isotope_keys:
                h = config_to_hash(name, adduct, charge, isotope, mass_type)
                joblib_path = folder / f"{h}.joblib"
                invalid_path = folder / f"{h}.invalid"

                if invalid_path.exists():
                    if isotope is None:
                        break
                    continue
                if not joblib_path.exists():
                    return None

                try:
                    loaded = joblib.load(joblib_path)
                    ions.extend(ion for ion in loaded if ion.isotope == isotope)
                except Exception as e:
                    print(f"[{name}] Failed to load {joblib_path.name}: {e}")
                    return None

    return ions


def get_radical_ions(name, compound, charges, mass_type):
    """Calculate the M* ions of a compound, one for each charge. They are quick
    to calculate and are not kept in the ion cache."""
    return [CurrentCompound(name=name,
                            mz=compound.mz(charge, agentFormula='e', agentCharge=-1)[mass_type],
                            z=charge, adduct='M*', formula=compound.expression)
            for charge in charges]


# $$
class CurrentCompound():
    # 0 name, 1 m/z, 2 z, 3 adduct, 4 formula, 5 error, 6 matches, 7 measured m/z
    def __init__(self, name, mz, z, adduct, formula, isotope=None, error=None, measuredMz=None, matches=None):
        self.name = name
        self.mz = mz
        self.z = z
        self.adduct = adduct
        self.isotope = isotope
        self.formula = formula
        self.error = error
        self.measuredMz = measuredMz
        self.matches = [] if matches is None else matches

    def __reduce__(self):
        return (self.__class__, (self.name, self.mz, self.z, self.adduct, self.formula, self.isotope, self.error, self.measuredMz, self.matches))

class panelCompoundsSearch(wx.MiniFrame):
    """Compounds search tool."""
    
    def __init__(self, parent, tool='compounds'):
        wx.MiniFrame.__init__(self, parent, -1, 'Compounds Search', size=(400, 300), style=wx.DEFAULT_FRAME_STYLE & ~ (wx.MAXIMIZE_BOX))
        
        self.parent = parent
        self.matchPanel = None
        
        self.processing = None
        
        self.currentTool = tool
        self.currentDocument = None
        self.currentCompounds = []
        
        self._compoundsFilter = 0
        
        # make gui items
        self.makeGUI()
        self.Bind(wx.EVT_CLOSE, self.onClose)
        
        # select default tool
        self.onToolSelected(tool=self.currentTool)
    # ----
    
    
    def makeGUI(self):
        """Make panel gui."""
        
        # make toolbar
        toolbar = self.makeToolbar()
        controlbar = self.makeControlbar()
        
        # make ADDU
        self.makeCompoundsList()
        gauge = self.makeGaugePanel()
        
        # pack elements
        self.mainSizer = wx.BoxSizer(wx.VERTICAL)
        self.mainSizer.Add(toolbar, 0, wx.EXPAND, 0)
        self.mainSizer.Add(controlbar, 0, wx.EXPAND, 0)
        self.mainSizer.Add(self.compoundsList, 1, wx.EXPAND|wx.ALL, mwx.LISTCTRL_NO_SPACE)
        self.mainSizer.Add(gauge, 0, wx.EXPAND, 0)
        
        # hide gauge
        self.mainSizer.Hide(3)
        
        # fit layout
        self.mainSizer.Fit(self)
        self.SetSizer(self.mainSizer)
        self.SetMinSize(self.GetSize())
    # ----
    
    
    def makeToolbar(self):
        """Make toolbar."""
        
        # init toolbar
        panel = mwx.bgrPanel(self, -1, images.lib['bgrToolbar'], size=(-1, mwx.TOOLBAR_HEIGHT))
        
        # make tools
        self.compounds_butt = wx.BitmapButton(panel, ID_compoundsSearchCompounds, images.lib['compoundsSearchCompoundsOff'], size=(mwx.TOOLBAR_TOOLSIZE), style=wx.BORDER_NONE)
        self.compounds_butt.SetToolTip(wx.ToolTip("Compounds search"))
        self.compounds_butt.Bind(wx.EVT_BUTTON, self.onToolSelected)
        
        self.formula_butt = wx.BitmapButton(panel, ID_compoundsSearchFormula, images.lib['compoundsSearchFormulaOff'], size=(mwx.TOOLBAR_TOOLSIZE), style=wx.BORDER_NONE)
        self.formula_butt.SetToolTip(wx.ToolTip("Formula search"))
        self.formula_butt.Bind(wx.EVT_BUTTON, self.onToolSelected)
        
        self.tool_label = wx.StaticText(panel, -1, "Compounds:")
        self.tool_label.SetFont(wx.SMALL_FONT)
        
        choices = compound_libraries.getGroupNames()
        choices.insert(0,'Compounds lists')
        self.compounds_choice = wx.Choice(panel, -1, choices=choices, size=(250, mwx.SMALL_CHOICE_HEIGHT))
        self.compounds_choice.Select(0)
        self.compounds_choice.Bind(wx.EVT_CHOICE, self.onGenerate)
        
        self.formula_value = wx.TextCtrl(panel, -1, "", size=(270,-1))
        
        # make buttons
        self.generate_butt = wx.Button(panel, -1, "Generate", size=(-1, mwx.SMALL_BUTTON_HEIGHT))
        self.generate_butt.Bind(wx.EVT_BUTTON, self.onGenerate)
        
        self.match_butt = wx.Button(panel, -1, "Match", size=(-1, mwx.SMALL_BUTTON_HEIGHT))
        self.match_butt.Bind(wx.EVT_BUTTON, self.onMatch)
        
        self.annotate_butt = wx.Button(panel, -1, "Annotate", size=(-1, mwx.SMALL_BUTTON_HEIGHT))
        self.annotate_butt.Bind(wx.EVT_BUTTON, self.onAnnotate)
        
        # pack elements
        self.toolbar = wx.BoxSizer(wx.HORIZONTAL)
        self.toolbar.AddSpacer(mwx.TOOLBAR_LSPACE)
        self.toolbar.Add(self.compounds_butt, 0, wx.ALIGN_CENTER_VERTICAL)
        self.toolbar.Add(self.formula_butt, 0, wx.ALIGN_CENTER_VERTICAL|wx.LEFT, mwx.BUTTON_SIZE_CORRECTION)
        self.toolbar.AddSpacer(20)
        self.toolbar.Add(self.tool_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        self.toolbar.Add(self.compounds_choice, 0, wx.ALIGN_CENTER_VERTICAL)
        self.toolbar.Add(self.formula_value, 0, wx.ALIGN_CENTER_VERTICAL)
        self.toolbar.AddStretchSpacer()
        self.toolbar.AddSpacer(20)
        self.toolbar.Add(self.generate_butt, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 10)
        self.toolbar.Add(self.match_butt, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 10)
        self.toolbar.Add(self.annotate_butt, 0, wx.ALIGN_CENTER_VERTICAL)
        self.toolbar.AddSpacer(mwx.TOOLBAR_RSPACE)
        
        self.toolbar.Hide(5)
        self.toolbar.Hide(6)
        
        mainSizer = wx.BoxSizer(wx.VERTICAL)
        mainSizer.Add(self.toolbar, 1, wx.EXPAND)
        panel.SetSizer(mainSizer)
        mainSizer.Fit(panel)
        
        return panel
    # ----
    
    
    def makeControlbar(self):
        """Make controlbar."""
        
        # init toolbar
        panel = mwx.bgrPanel(self, -1, images.lib['bgrControlbar'], size=(-1, mwx.CONTROLBAR_HEIGHT))
        
        # make elements
        massType_label = wx.StaticText(panel, -1, "Mass:")
        massType_label.SetFont(wx.SMALL_FONT)
    
        self.massTypeMo_radio = wx.RadioButton(panel, -1, "Mo", style=wx.RB_GROUP)
        self.massTypeMo_radio.SetFont(wx.SMALL_FONT)
        self.massTypeMo_radio.SetValue(True)
        
        self.massTypeAv_radio = wx.RadioButton(panel, -1, "Av")
        self.massTypeAv_radio.SetFont(wx.SMALL_FONT)
        self.massTypeAv_radio.SetValue(config.compoundsSearch['massType'])
        
        maxCharge_label = wx.StaticText(panel, -1, "Max charge:")
        maxCharge_label.SetFont(wx.SMALL_FONT)
        
        self.maxCharge_value = wx.TextCtrl(panel, -1, str(config.compoundsSearch['maxCharge']), size=(30, mwx.SMALL_TEXTCTRL_HEIGHT), validator=mwx.validator('int'))
        self.maxCharge_value.SetFont(wx.SMALL_FONT)
        
        self.radicals_check = wx.CheckBox(panel, -1, "M*")
        self.radicals_check.SetFont(wx.SMALL_FONT)
        self.radicals_check.SetValue(config.compoundsSearch['radicals'])
        
        adducts_label = wx.StaticText(panel, -1, "Adducts:")
        adducts_label.SetFont(wx.SMALL_FONT)

        
        
        self.adductACN_check = wx.CheckBox(panel, -1, "[+ACN+H]+")
        self.adductACN_check.SetFont(wx.SMALL_FONT)
        self.adductACN_check.SetValue(config.compoundsSearch['adducts'].count('[+ACN+H]+'))
        
        self.adductMeOH_check = wx.CheckBox(panel, -1, "[+MeOH+H]+")
        self.adductMeOH_check.SetFont(wx.SMALL_FONT)
        self.adductMeOH_check.SetValue(config.compoundsSearch['adducts'].count('[+MeOH+H]+'))


    	#fm edited
        Labeling_label = wx.StaticText(panel, -1, "Labeling")
        Labeling_label.SetFont(wx.SMALL_FONT)

        self.adduct13C1_check = wx.CheckBox(panel, -1, "(13)C1")
        self.adduct13C1_check.SetFont(wx.SMALL_FONT)
        self.adduct13C1_check.SetValue(config.compoundsSearch['isotopes'].count('(13)C1'))

        self.adduct13C2_check = wx.CheckBox(panel, -1, "(13)C2")
        self.adduct13C2_check.SetFont(wx.SMALL_FONT)
        self.adduct13C2_check.SetValue(config.compoundsSearch['isotopes'].count('(13)C2'))

        self.adduct13C3_check = wx.CheckBox(panel, -1, "(13)C3")
        self.adduct13C3_check.SetFont(wx.SMALL_FONT)
        self.adduct13C3_check.SetValue(config.compoundsSearch['isotopes'].count('(13)C3'))

        self.adduct13C4_check = wx.CheckBox(panel, -1, "(13)C4")
        self.adduct13C4_check.SetFont(wx.SMALL_FONT)
        self.adduct13C4_check.SetValue(config.compoundsSearch['isotopes'].count('(13)C4'))

        self.adduct13C5_check = wx.CheckBox(panel, -1, "(13)C5")
        self.adduct13C5_check.SetFont(wx.SMALL_FONT)
        self.adduct13C5_check.SetValue(config.compoundsSearch['isotopes'].count('(13)C5'))

        self.adduct13C6_check = wx.CheckBox(panel, -1, "(13)C6")
        self.adduct13C6_check.SetFont(wx.SMALL_FONT)
        self.adduct13C6_check.SetValue(config.compoundsSearch['isotopes'].count('(13)C6'))

        self.adduct15N1_check = wx.CheckBox(panel, -1, "(15)N1")
        self.adduct15N1_check.SetFont(wx.SMALL_FONT)
        self.adduct15N1_check.SetValue(config.compoundsSearch['isotopes'].count('(15)N1'))

        self.adduct15N2_check = wx.CheckBox(panel, -1, "(15)N2")
        self.adduct15N2_check.SetFont(wx.SMALL_FONT)
        self.adduct15N2_check.SetValue(config.compoundsSearch['isotopes'].count('(15)N2'))

        self.adduct15N3_check = wx.CheckBox(panel, -1, "(15)N3")
        self.adduct15N3_check.SetFont(wx.SMALL_FONT)
        self.adduct15N3_check.SetValue(config.compoundsSearch['isotopes'].count('(15)N3'))

        self.adduct15N4_check = wx.CheckBox(panel, -1, "(15)N4")
        self.adduct15N4_check.SetFont(wx.SMALL_FONT)
        self.adduct15N4_check.SetValue(config.compoundsSearch['isotopes'].count('(15)N4'))

        self.adduct15N5_check = wx.CheckBox(panel, -1, "(15)N5")
        self.adduct15N5_check.SetFont(wx.SMALL_FONT)
        self.adduct15N5_check.SetValue(config.compoundsSearch['isotopes'].count('(15)N5'))

        self.adduct15N6_check = wx.CheckBox(panel, -1, "(15)N6")
        self.adduct15N6_check.SetFont(wx.SMALL_FONT)
        self.adduct15N6_check.SetValue(config.compoundsSearch['isotopes'].count('(15)N6'))

        self.adduct15N7_check = wx.CheckBox(panel, -1, "(15)N7")
        self.adduct15N7_check.SetFont(wx.SMALL_FONT)
        self.adduct15N7_check.SetValue(config.compoundsSearch['isotopes'].count('(15)N7'))

        self.adduct15N8_check = wx.CheckBox(panel, -1, "(15)N8")
        self.adduct15N8_check.SetFont(wx.SMALL_FONT)
        self.adduct15N8_check.SetValue(config.compoundsSearch['isotopes'].count('(15)N8'))

        self.adduct15N9_check = wx.CheckBox(panel, -1, "(15)N9")
        self.adduct15N9_check.SetFont(wx.SMALL_FONT)
        self.adduct15N9_check.SetValue(config.compoundsSearch['isotopes'].count('(15)N9'))

        NEG1M_label = wx.StaticText(panel, -1, "NEG 1M:")
        NEG1M_label.SetFont(wx.SMALL_FONT)

        self.adductM_Cl_check = wx.CheckBox(panel, -1, "[M+Cl]-")
        self.adductM_Cl_check.SetFont(wx.SMALL_FONT)
        self.adductM_Cl_check.SetValue(config.compoundsSearch['adducts'].count('[M+Cl]-'))

        self.adductM_NA_2H_check = wx.CheckBox(panel, -1, "[M+Na-2H]-")
        self.adductM_NA_2H_check.SetFont(wx.SMALL_FONT)
        self.adductM_NA_2H_check.SetValue(config.compoundsSearch['adducts'].count('[M+Na-2H]-'))

        self.adductM_K_2H_check = wx.CheckBox(panel, -1, "[M+K-2H]-")
        self.adductM_K_2H_check.SetFont(wx.SMALL_FONT)
        self.adductM_K_2H_check.SetValue(config.compoundsSearch['adducts'].count('[M+K-2H]-'))


        self.adductM_H2O_H_minus_check = wx.CheckBox(panel, -1, "[M-H2O-H]-")
        self.adductM_H2O_H_minus_check.SetFont(wx.SMALL_FONT)
        self.adductM_H2O_H_minus_check.SetValue(config.compoundsSearch['adducts'].count('[M-H2O-H]-'))


        PCPA_label = wx.StaticText(panel, -1, "(L)-PC/PA loss:")
        PCPA_label.SetFont(wx.SMALL_FONT)

        self.adduct_M_CH3_check = wx.CheckBox(panel, -1, "[M-CH3]-")
        self.adduct_M_CH3_check.SetFont(wx.SMALL_FONT)
        self.adduct_M_CH3_check.SetValue(config.compoundsSearch['adducts'].count('[M-CH3]-'))

        self.adduct_M_C3H10N_check = wx.CheckBox(panel, -1, "[M-C3H10N]-")
        self.adduct_M_C3H10N_check.SetFont(wx.SMALL_FONT)
        self.adduct_M_C3H10N_check.SetValue(config.compoundsSearch['adducts'].count('[M-C3H10N]-'))

        self.adduct_M_C5H12N_check = wx.CheckBox(panel, -1, "[M-C5H12N]-")
        self.adduct_M_C5H12N_check.SetFont(wx.SMALL_FONT)
        self.adduct_M_C5H12N_check.SetValue(config.compoundsSearch['adducts'].count('[M-C5H12N]-'))

        POS1M_label = wx.StaticText(panel, -1, "POS 1M:")
        POS1M_label.SetFont(wx.SMALL_FONT)

        self.adduct_M_Na_check = wx.CheckBox(panel, -1, "[M+Na]+")
        self.adduct_M_Na_check.SetFont(wx.SMALL_FONT)
        self.adduct_M_Na_check.SetValue(config.compoundsSearch['adducts'].count('[M+Na]+'))

        self.adduct_M_K_check = wx.CheckBox(panel, -1, "[M+K]+")
        self.adduct_M_K_check.SetFont(wx.SMALL_FONT)
        self.adduct_M_K_check.SetValue(config.compoundsSearch['adducts'].count('[M+K]+'))

        self.adductLi_check = wx.CheckBox(panel, -1, "[M+Li]+")
        self.adductLi_check.SetFont(wx.SMALL_FONT)
        self.adductLi_check.SetValue(config.compoundsSearch['adducts'].count('[M+Li]+'))

        self.adduct_M_NH4_check = wx.CheckBox(panel, -1, "[M+NH4]+")
        self.adduct_M_NH4_check.SetFont(wx.SMALL_FONT)
        self.adduct_M_NH4_check.SetValue(config.compoundsSearch['adducts'].count('[M+NH4]+'))


        self.adductM_H2O_H_plus_check = wx.CheckBox(panel, -1, "[M-H2O+H]+")
        self.adductM_H2O_H_plus_check.SetFont(wx.SMALL_FONT)
        self.adductM_H2O_H_plus_check.SetValue(config.compoundsSearch['adducts'].count('[M-H2O+H]+'))


        NEG2M_label = wx.StaticText(panel, -1, "NEG 2M:")
        NEG2M_label.SetFont(wx.SMALL_FONT)

        self.adduct_M2_NEG_H_check = wx.CheckBox(panel, -1, "[2M-H]-")
        self.adduct_M2_NEG_H_check.SetFont(wx.SMALL_FONT)
        self.adduct_M2_NEG_H_check.SetValue(config.compoundsSearch['adducts'].count('[2M-H]-'))

        self.adduct_M2_Cl_check = wx.CheckBox(panel, -1, "[2M+Cl]-")
        self.adduct_M2_Cl_check.SetFont(wx.SMALL_FONT)
        self.adduct_M2_Cl_check.SetValue(config.compoundsSearch['adducts'].count('[2M+Cl]-'))

        self.adduct_M2_Na_2H_check = wx.CheckBox(panel, -1, "[2M+Na-2H]-")
        self.adduct_M2_Na_2H_check.SetFont(wx.SMALL_FONT)
        self.adduct_M2_Na_2H_check.SetValue(config.compoundsSearch['adducts'].count('[2M+Na-2H]-'))

        self.adduct_M2_K_2H_check = wx.CheckBox(panel, -1, "[2M+K-2H]-")
        self.adduct_M2_K_2H_check.SetFont(wx.SMALL_FONT)
        self.adduct_M2_K_2H_check.SetValue(config.compoundsSearch['adducts'].count('[2M+K-2H]-'))

        POS2M_label = wx.StaticText(panel, -1, "POS 2M:")
        POS2M_label.SetFont(wx.SMALL_FONT)

        self.adduct_M2_H_check = wx.CheckBox(panel, -1, "[2M+H]+")
        self.adduct_M2_H_check.SetFont(wx.SMALL_FONT)
        self.adduct_M2_H_check.SetValue(config.compoundsSearch['adducts'].count('[2M+H]+'))

        self.adduct_M2_Na_check = wx.CheckBox(panel, -1, "[2M+Na]+")
        self.adduct_M2_Na_check.SetFont(wx.SMALL_FONT)
        self.adduct_M2_Na_check.SetValue(config.compoundsSearch['adducts'].count('[2M+Na]+'))

        self.adduct_M2_K_check = wx.CheckBox(panel, -1, "[2M+K]+")
        self.adduct_M2_K_check.SetFont(wx.SMALL_FONT)
        self.adduct_M2_K_check.SetValue(config.compoundsSearch['adducts'].count('[2M+K]+'))

        self.adduct_M2_NH4_check = wx.CheckBox(panel, -1, "[2M+NH4]+")
        self.adduct_M2_NH4_check.SetFont(wx.SMALL_FONT)
        self.adduct_M2_NH4_check.SetValue(config.compoundsSearch['adducts'].count('[2M+NH4]+'))

        FMP10_label = wx.StaticText(panel, -1, "Derivatization FMP10:")
        FMP10_label.SetFont(wx.SMALL_FONT)

        self.adduct_FMP10_check = wx.CheckBox(panel, -1, "[M+FMP10]+")
        self.adduct_FMP10_check.SetFont(wx.SMALL_FONT)
        self.adduct_FMP10_check.SetValue(config.compoundsSearch['adducts'].count('[M+FMP10]+'))

        self.adduct_2FMP10_check = wx.CheckBox(panel, -1, "[M+2FMP10]+")
        self.adduct_2FMP10_check.SetFont(wx.SMALL_FONT)
        self.adduct_2FMP10_check.SetValue(config.compoundsSearch['adducts'].count('[M+2FMP10]+'))

        self.adduct_2FMP10_CH3_check = wx.CheckBox(panel, -1, "[M+2FMP10-CH3]+")
        self.adduct_2FMP10_CH3_check.SetFont(wx.SMALL_FONT)
        self.adduct_2FMP10_CH3_check.SetValue(config.compoundsSearch['adducts'].count('[M+2FMP10-CH3]+'))

        AMPP_label = wx.StaticText(panel, -1, "Derivatization AMPP:")
        AMPP_label.SetFont(wx.SMALL_FONT)

        self.adduct_AMPP_check = wx.CheckBox(panel, -1, "[M+AMPP]+")
        self.adduct_AMPP_check.SetFont(wx.SMALL_FONT)
        self.adduct_AMPP_check.SetValue(config.compoundsSearch['adducts'].count('[M+AMPP]+'))

        self.adduct_2AMPP_check = wx.CheckBox(panel, -1, "[M+2AMPP]+")
        self.adduct_2AMPP_check.SetFont(wx.SMALL_FONT)
        self.adduct_2AMPP_check.SetValue(config.compoundsSearch['adducts'].count('[M+2AMPP]+'))

        self.adduct_3AMPP_check = wx.CheckBox(panel, -1, "[M+3AMPP]+")
        self.adduct_3AMPP_check.SetFont(wx.SMALL_FONT)
        self.adduct_3AMPP_check.SetValue(config.compoundsSearch['adducts'].count('[M+3AMPP]+'))
        #fm edited en

        # pack elements
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.AddSpacer(mwx.CONTROLBAR_LSPACE)
        sizer.Add(massType_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer.Add(self.massTypeMo_radio, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer.Add(self.massTypeAv_radio, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer.AddSpacer(20)
        sizer.Add(maxCharge_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer.Add(self.maxCharge_value, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer.Add(self.radicals_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer.AddSpacer(20)
        sizer.Add(adducts_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer.Add(self.adductACN_check, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer.Add(self.adductMeOH_check, 0, wx.ALIGN_CENTER_VERTICAL)
        
        #fm edited
        sizer1 = wx.BoxSizer(wx.HORIZONTAL)
        sizer1.Add(Labeling_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer1.Add(self.adduct13C1_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct13C2_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct13C3_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)		
        sizer1.Add(self.adduct13C4_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct13C5_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct13C6_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct15N1_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct15N2_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct15N3_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct15N4_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct15N5_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct15N6_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct15N7_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct15N8_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer1.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer1.Add(self.adduct15N9_check, 0, wx.ALIGN_CENTER_VERTICAL)

        sizer2 = wx.BoxSizer(wx.HORIZONTAL)
        sizer2.Add(NEG1M_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer2.Add(self.adductM_Cl_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer2.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer2.Add(self.adductM_NA_2H_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer2.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer2.Add(self.adductM_K_2H_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer2.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer2.Add(self.adductM_H2O_H_minus_check, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer2.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer2.Add(PCPA_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer2.Add(self.adduct_M_CH3_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer2.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer2.Add(self.adduct_M_C3H10N_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer2.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer2.Add(self.adduct_M_C5H12N_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer2.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer3 = wx.BoxSizer(wx.HORIZONTAL)
        sizer3.Add(POS1M_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer3.Add(self.adduct_M_Na_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer3.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer3.Add(self.adduct_M_K_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer3.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer3.Add(self.adductLi_check, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer3.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer3.Add(self.adduct_M_NH4_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer3.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer3.Add(self.adductM_H2O_H_plus_check, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer3.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer4 = wx.BoxSizer(wx.HORIZONTAL)
        sizer4.Add(NEG2M_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer4.Add(self.adduct_M2_NEG_H_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer4.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer4.Add(self.adduct_M2_Cl_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer4.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer4.Add(self.adduct_M2_Na_2H_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer4.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer4.Add(self.adduct_M2_K_2H_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer4.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer5 = wx.BoxSizer(wx.HORIZONTAL)
        sizer5.Add(POS2M_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer5.Add(self.adduct_M2_H_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer5.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer5.Add(self.adduct_M2_Na_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer5.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer5.Add(self.adduct_M2_K_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer5.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer5.Add(self.adduct_M2_NH4_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer5.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer6 = wx.BoxSizer(wx.HORIZONTAL)
        sizer6.Add(FMP10_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer6.Add(self.adduct_FMP10_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer6.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer6.Add(self.adduct_2FMP10_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer6.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer6.Add(self.adduct_2FMP10_CH3_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer6.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer7 = wx.BoxSizer(wx.HORIZONTAL)
        sizer7.Add(AMPP_label, 0, wx.ALIGN_CENTER_VERTICAL|wx.RIGHT, 5)
        sizer7.Add(self.adduct_AMPP_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer7.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer7.Add(self.adduct_2AMPP_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer7.AddSpacer(mwx.CONTROLBAR_RSPACE)
        sizer7.Add(self.adduct_3AMPP_check, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer7.AddSpacer(mwx.CONTROLBAR_RSPACE)
	    #fm edited end

        mainSizer = wx.BoxSizer(wx.VERTICAL)
        mainSizer.Add(sizer, 1, wx.EXPAND)
        line1 = wx.StaticLine(panel, -1, size=(-1, 4), style=wx.LI_HORIZONTAL)
        mainSizer.Add(line1, 0, wx.EXPAND | wx.ALL, 5)
        mainSizer.Add(sizer1, 1, wx.EXPAND)
        line = wx.StaticLine(panel, -1, size=(-1, 4), style=wx.LI_HORIZONTAL)
        mainSizer.Add(line, 0, wx.EXPAND | wx.ALL, 5)
        mainSizer.Add(sizer2, 1, wx.EXPAND)
        line3 = wx.StaticLine(panel, -1, size=(-1, 4), style=wx.LI_HORIZONTAL)
        mainSizer.Add(line3, 0, wx.EXPAND | wx.ALL, 5)
        mainSizer.Add(sizer3, 1, wx.EXPAND)
        line4 = wx.StaticLine(panel, -1, size=(-1, 4), style=wx.LI_HORIZONTAL)
        mainSizer.Add(line4, 0, wx.EXPAND | wx.ALL, 5)
        mainSizer.Add(sizer4, 1, wx.EXPAND)
        line5 = wx.StaticLine(panel, -1, size=(-1, 4), style=wx.LI_HORIZONTAL)
        mainSizer.Add(line5, 0, wx.EXPAND | wx.ALL, 5)
        mainSizer.Add(sizer5, 1, wx.EXPAND)
        line6 = wx.StaticLine(panel, -1, size=(-1, 4), style=wx.LI_HORIZONTAL)
        mainSizer.Add(line6, 0, wx.EXPAND | wx.ALL, 5)
        mainSizer.Add(sizer6, 1, wx.EXPAND)
        line7 = wx.StaticLine(panel, -1, size=(-1, 4), style=wx.LI_HORIZONTAL)
        mainSizer.Add(line7, 0, wx.EXPAND | wx.ALL, 5)
        mainSizer.Add(sizer7, 1, wx.EXPAND)
        mainSizer.Fit(panel)
        mainSizer.SetSizeHints(panel)
        panel.SetSizer(mainSizer)
        
        return panel
    
    # ----
    
    
    def makeCompoundsList(self):
        """Make compounds list."""
        
        # init list
        self.compoundsList = mwx.sortListCtrl(self, -1, size=(721, 300), style=mwx.LISTCTRL_STYLE_SINGLE)
        self.compoundsList.SetFont(wx.SMALL_FONT)
        self.compoundsList.setSecondarySortColumn(1)
        self.compoundsList.setAltColour(mwx.LISTCTRL_ALTCOLOUR)
        
        # set events
        self.compoundsList.Bind(wx.EVT_LIST_ITEM_SELECTED, self.onItemSelected)
        self.compoundsList.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.onItemActivated)
        self.compoundsList.Bind(wx.EVT_KEY_DOWN, self.onListKey)
        if wx.Platform == '__WXMAC__':
            self.compoundsList.Bind(wx.EVT_RIGHT_UP, self.onListRMU)
        else:
            self.compoundsList.Bind(wx.EVT_LIST_ITEM_RIGHT_CLICK, self.onListRMU)
        
        # make columns
        self.compoundsList.InsertColumn(0, "Compound", wx.LIST_FORMAT_LEFT)
        self.compoundsList.InsertColumn(1, "Adduct", wx.LIST_FORMAT_CENTER)
        self.compoundsList.InsertColumn(2, "Isotope", wx.LIST_FORMAT_CENTER)
        self.compoundsList.InsertColumn(3, "Formula", wx.LIST_FORMAT_LEFT)
        self.compoundsList.InsertColumn(4, "m/z database", wx.LIST_FORMAT_RIGHT)
        self.compoundsList.InsertColumn(5, "m/z measured", wx.LIST_FORMAT_RIGHT)
        self.compoundsList.InsertColumn(6, "Error (ppm)", wx.LIST_FORMAT_RIGHT)
        self.compoundsList.InsertColumn(7, "z", wx.LIST_FORMAT_CENTER)

        # set column widths
        for col, width in enumerate((200,70,80,200,80,80, 67, 35)):
            self.compoundsList.SetColumnWidth(col, width)
    # ----
    
    
    def makeGaugePanel(self):
        """Make processing gauge."""
        
        panel = wx.Panel(self, -1)
        
        # make elements
        self.gauge = mwx.gauge(panel, -1)
        
        stop_butt = wx.BitmapButton(panel, -1, images.lib['stopper'], style=wx.BORDER_NONE)
        stop_butt.Bind(wx.EVT_BUTTON, self.onStop)
        
        # pack elements
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.gauge, 1, wx.ALIGN_CENTER_VERTICAL)
        sizer.AddSpacer(10)
        sizer.Add(stop_butt, 0, wx.ALIGN_CENTER_VERTICAL)
        
        # fit layout
        mainSizer = wx.BoxSizer(wx.VERTICAL)
        mainSizer.Add(sizer, 1, wx.EXPAND|wx.ALL, mwx.GAUGE_SPACE)
        panel.SetSizer(mainSizer)
        mainSizer.Fit(panel)
        
        return panel
    # ----
    
    
    def onClose(self, evt):
        """Hide this frame."""
        
        # check processing
        if self.processing is not None:
            wx.Bell()
            return
        
        # close match panel
        if self.matchPanel:
            self.matchPanel.Close()
        
        # close self
        self.Destroy()
    # ----
    
    
    def onProcessing(self, status=True):
        """Show processing gauge."""
        
        self.gauge.SetValue(0)
        
        if status:
            #self.MakeModal(True)
            self.mainSizer.Show(3)
        else:
            #self.MakeModal(False)
            self.mainSizer.Hide(3)
            self.processing = None
            mspy.mod_stopper.start()
        
        # fit layout
        self.Layout()
        self.mainSizer.Fit(self)
        try: wx.Yield()
        except: pass
    # ----
    
    
    def onStop(self, evt):
        """Cancel current processing."""
        
        if self.processing and self.processing.is_alive():
            mspy.mod_stopper.stop()
        else:
            wx.Bell()
    # ----
    
    
    def onToolSelected(self, evt=None, tool=None):
        """Selected tool."""
        
        # get the tool
        if evt is not None:
            tool = 'compounds'
            if evt.GetId() == ID_compoundsSearchCompounds:
                tool = 'compounds'
            elif evt.GetId() == ID_compoundsSearchFormula:
                tool = 'formula'

        # set current tool
        self.currentTool = tool
        
        # hide toolbars
        self.toolbar.Hide(5)
        self.toolbar.Hide(6)
        
        # set icons off
        self.compounds_butt.SetBitmapLabel(images.lib['compoundsSearchCompoundsOff'])
        self.formula_butt.SetBitmapLabel(images.lib['compoundsSearchFormulaOff'])
        
        # set panel
        if tool == 'compounds':
            self.SetTitle("Compounds Search")
            self.tool_label.SetLabel('Compounds:')
            self.compounds_butt.SetBitmapLabel(images.lib['compoundsSearchCompoundsOn'])
            self.toolbar.Show(5)
            
        elif tool == 'formula':
            self.SetTitle("Formula Search")
            self.tool_label.SetLabel('Formula:')
            self.formula_butt.SetBitmapLabel(images.lib['compoundsSearchFormulaOn'])
            self.toolbar.Show(6)
        
        # fit layout
        self.toolbar.Layout()
        mwx.layout(self, self.mainSizer)
    # ----
    
    
    def onItemSelected(self, evt):
        """Show selected mass in spectrum canvas."""
        
        currentCompound = self.currentCompounds[evt.GetData()]
        self.parent.updateMassPoints([currentCompound.mz])
    # ----
    
    
    def onItemActivated(self, evt):
        """Show isotopic pattern for selected compound."""
        self.onItemSendToMassCalculator(evt)
    # ----
    
    
    def onItemSendToMassCalculator(self, evt):
        """Show isotopic pattern for selected compound."""

        # get data
        selected = self.compoundsList.getSelected()
        if not selected:
            wx.Bell()
            return

        index = self.compoundsList.GetItemData(selected[0])
        currentCompound = self.currentCompounds[index]

        formula = currentCompound.formula
        charge = currentCompound.z
        radical = currentCompound.adduct

        # send data to Mass Calculator tool
        if radical == 'radical':
            self.parent.onToolsMassCalculator(formula=formula, charge=charge, agentFormula='e', agentCharge=-1)
        else:
            self.parent.onToolsMassCalculator(formula=formula, charge=charge, agentFormula='H', agentCharge=1)
    # ----
    
    
    def onItemCopyFormula(self, evt):
        """Copy selected compound formula into clipboard."""
        
        # get data
        selected = self.compoundsList.getSelected()
        if not selected:
            wx.Bell()
            return

        index = self.compoundsList.GetItemData(selected[0])
        # formula = self.currentCompounds[index][4]
        formula = self.currentCompounds[index].formula

        # make text object for data
        obj = wx.TextDataObject()
        obj.SetText(formula)
        
        # paste to clipboard
        if wx.TheClipboard.Open():
            wx.TheClipboard.SetData(obj)
            wx.TheClipboard.Close()
    # ----
    
    
    def onListKey(self, evt):
        """Export list if Ctrl+C."""
        
        # get key
        key = evt.GetKeyCode()
        
        # copy
        if key == 67 and evt.CmdDown():
            self.onListCopy()
            
        # other keys
        else:
            evt.Skip()
    # ----
    
    
    def onListRMU(self, evt):
        """Show filter pop-up menu on lists."""
        
        # popup menu
        menu = wx.Menu()
        menu.Append(ID_listViewAll, "Show All", "", wx.ITEM_RADIO)
        menu.Append(ID_listViewMatched, "Show Matched Only", "", wx.ITEM_RADIO)
        menu.Append(ID_listViewUnmatched, "Show Unmatched Only", "", wx.ITEM_RADIO)
        menu.AppendSeparator()
        menu.Append(ID_listSendToMassCalculator, "Show Isotopic Pattern", "")
        menu.AppendSeparator()
        menu.Append(ID_listCopyFormula, "Copy Formula")
        menu.Append(ID_listCopy, "Copy List")
        
        # check item
        if self._compoundsFilter == 1:
            menu.Check(ID_listViewMatched, True)
        elif self._compoundsFilter == -1:
            menu.Check(ID_listViewUnmatched, True)
        else:
            menu.Check(ID_listViewAll, True)
        
        # bind events
        self.Bind(wx.EVT_MENU, self.onListFilter, id=ID_listViewAll)
        self.Bind(wx.EVT_MENU, self.onListFilter, id=ID_listViewMatched)
        self.Bind(wx.EVT_MENU, self.onListFilter, id=ID_listViewUnmatched)
        self.Bind(wx.EVT_MENU, self.onItemSendToMassCalculator, id=ID_listSendToMassCalculator)
        self.Bind(wx.EVT_MENU, self.onItemCopyFormula, id=ID_listCopyFormula)
        self.Bind(wx.EVT_MENU, self.onListCopy, id=ID_listCopy)
        
        # show menu
        self.PopupMenu(menu)
        menu.Destroy()
        self.SetFocus()
    # ----
    
    
    def onListFilter(self, evt):
        """Apply selected view filter on current list."""
        
        # set filter
        if evt.GetId() == ID_listViewMatched:
            self._compoundsFilter = 1
        elif evt.GetId() == ID_listViewUnmatched:
            self._compoundsFilter = -1
        else:
            self._compoundsFilter = 0
        
        # update list
        self.updateCompoundsList()
    # ----
    
    
    def onListCopy(self, evt=None):
        """Copy items into clipboard."""
        self.compoundsList.copyToClipboard()
    # ----
    
    
    def onGenerate(self, evt=None):
        """Generate compounds ions."""
        
        # check processing
        if self.processing:
            return
        
        # clear recent
        self.currentCompounds = []
        compounds = {}
        
        # clear match panel
        if self.matchPanel:
            self.matchPanel.clear()
        
        # get params
        if not self.getParams():
            self.updateCompoundsList()
            return
        
        # get compounds from selected group or formula
        if self.currentTool == 'compounds':
            group = self.compounds_choice.GetStringSelection()
            if group and self.compounds_choice.GetSelection() > 0:
                wx.BeginBusyCursor()
                try:
                    compounds = compound_libraries.getCompounds(group)
                except compound_libraries.LibraryError:
                    wx.Bell()
                finally:
                    wx.EndBusyCursor()
        else:
            formula = self.formula_value.GetValue()
            if formula:
                try:
                    compounds[formula] = mspy.obj_compound.compound(formula)
                except:
                    wx.Bell()
        
        # check compounds
        if not compounds:
            self.updateCompoundsList()
            return
        
        # show processing gauge
        self.onProcessing(True)
        self.generate_butt.Enable(False)
        self.match_butt.Enable(False)
        self.annotate_butt.Enable(False)

        # Try loading from per-compound cache, filtering to match selected config
        print("Loading ions from cache with filtering based on GUI settings...")

        adducts = config.compoundsSearch['adducts']
        charges = get_signed_charges(config.compoundsSearch['maxCharge'])
        isotopes = config.compoundsSearch['isotopes']
        massType = config.compoundsSearch['massType']

        # get max charge and polarity
        polarity = -1 if config.compoundsSearch['maxCharge'] < 0 else 1
        #maxCharge = abs(config.compoundsSearch['maxCharge']) + 1
        defaultAdduct = '[M-H]-' if polarity < 0 else '[M+H]+'
        adducts = get_adducts_for_polarity(config.compoundsSearch['adducts'], polarity)
        if defaultAdduct not in adducts:
            adducts.append(defaultAdduct) # always combine with the main ion

        to_compute = {}

        for name in compounds:
            expression = compounds[name].expression
            ions = load_compound_ions(name, adducts, charges, isotopes, massType, expression)

            if ions is not None:
                if config.compoundsSearch['radicals']:
                    self.currentCompounds.extend(get_radical_ions(name, compounds[name], charges, massType))
                self.currentCompounds.extend(ions)
            else:
                to_compute[name] = compounds[name]

        # update list immediately if any cached results
        if self.currentCompounds:
            if not to_compute:
                print("Everything loaded from the cache...")
            else:
                print("Partially loaded from the cache...")
            self.updateCompoundsList()

        # if there's nothing left to compute, we're done
        if not to_compute:
            self.onProcessing(False)
            self.generate_butt.Enable(True)
            self.match_butt.Enable(True)
            self.annotate_butt.Enable(True)
            if self.matchPanel:
                self.setMatchPanelData()
            return

        # otherwise compute only the missing ones
        self.processing = threading.Thread(target=self.runGenerateIons, kwargs={'compounds': to_compute})
        self.processing.start()
        
        # pulse gauge while working
        while self.processing and self.processing.is_alive():
            self.gauge.pulse()
        
        # update compounds list
        self._compoundsFilter = 0
        self.updateCompoundsList()
        
        # hide processing gauge
        self.onProcessing(False)
        self.generate_butt.Enable(True)
        self.match_butt.Enable(True)
        self.annotate_butt.Enable(True)

        # send data to match panel
        if self.matchPanel:
            # $$ 22.04
            self.setMatchPanelData()
    # ----
    
    
    def onMatch(self, evt=None):
        """Match data to current peaklist."""
        
        # init match panel
        match = True
        if not self.matchPanel:
            match = False
            self.matchPanel = panelMatch(self, self.parent, 'compounds')
            self.matchPanel.Centre()
            self.matchPanel.Show(True)
        
        # set data
        # $$ 22.04
        self.setMatchPanelData()
        
        # raise panel
        if evt:
            self.matchPanel.Raise()
        
        # match data
        if match and evt:
            self.matchPanel.onMatch()
    # ----
    
    
    def onAnnotate(self, evt):
        """Annotate matched peaks."""
        
        # check document
        if self.currentDocument is None:
            wx.Bell()
            return
        
        # check compounds
        if len(self.currentCompounds) == 0:
            wx.Bell()
            return
        
        # get annotations
        annotations = []
        for item in self.currentCompounds:
            # $$ 22.04, just a fix for possible errors
            if item.matches is None:
                continue
            for annotation in item.matches:
                annotation.label = item.name
                if item.adduct == 'M*':
                    annotation.label += ' (radical)'
                    annotation.radical = 1
                elif item.adduct:
                    annotation.label += ' (%s)' % item.adduct
                annotation.charge = item.z
                annotation.formula = item.formula
                annotations.append(annotation)
        
        # store annotation
        self.currentDocument.backup(('annotations'))
        self.currentDocument.annotations += annotations
        self.currentDocument.sortAnnotations()
        self.parent.onDocumentChanged(items=('annotations'))
    # ----
    
    
    def setData(self, document):
        """Set current document."""
        
        # set new document
        self.currentDocument = document
        
        # clear previous matches
        self.clearMatches()
    # ----
    
    
    def getParams(self):
        """Get generate params."""
        
        # try to get values
        try:
            config.compoundsSearch['massType'] = 0
            if self.massTypeAv_radio.GetValue():
                config.compoundsSearch['massType'] = 1
            
            config.compoundsSearch['maxCharge'] = int(self.maxCharge_value.GetValue())
            if config.compoundsSearch['maxCharge'] == 0:
                raise ValueError('Maximum charge cannot be zero.')
            config.compoundsSearch['radicals'] = int(self.radicals_check.GetValue())
            
            config.compoundsSearch['adducts'] = []
            config.compoundsSearch['isotopes'] = []

            
            if self.adductM_H2O_H_minus_check.GetValue():
                config.compoundsSearch['adducts'].append('[M-H2O-H]-')
            if self.adductM_H2O_H_plus_check.GetValue():
                config.compoundsSearch['adducts'].append('[M-H2O+H]+')
            if self.adductACN_check.GetValue():
                config.compoundsSearch['adducts'].append('[+ACN+H]+')
            if self.adductMeOH_check.GetValue():
                config.compoundsSearch['adducts'].append('[+MeOH+H]+')

            #fm edited
            if self.adduct13C1_check.GetValue():
                config.compoundsSearch['isotopes'].append('(13)C1')
            if self.adduct13C2_check.GetValue():
                config.compoundsSearch['isotopes'].append('(13)C2')
            if self.adduct13C3_check.GetValue():
                config.compoundsSearch['isotopes'].append('(13)C3')
            if self.adduct13C4_check.GetValue():
                config.compoundsSearch['isotopes'].append('(13)C4')
            if self.adduct13C5_check.GetValue():
                config.compoundsSearch['isotopes'].append('(13)C5')
            if self.adduct13C6_check.GetValue():
                config.compoundsSearch['isotopes'].append('(13)C6')
            if self.adduct15N1_check.GetValue():
                config.compoundsSearch['isotopes'].append('(15)N1')
            if self.adduct15N2_check.GetValue():
                config.compoundsSearch['isotopes'].append('(15)N2')
            if self.adduct15N3_check.GetValue():
                config.compoundsSearch['isotopes'].append('(15)N3')
            if self.adduct15N4_check.GetValue():
                config.compoundsSearch['isotopes'].append('(15)N4')
            if self.adduct15N5_check.GetValue():
                config.compoundsSearch['isotopes'].append('(15)N5')
            if self.adduct15N6_check.GetValue():
                config.compoundsSearch['isotopes'].append('(15)N6')
            if self.adduct15N7_check.GetValue():
                config.compoundsSearch['isotopes'].append('(15)N7')
            if self.adduct15N8_check.GetValue():
                config.compoundsSearch['isotopes'].append('(15)N8')
            if self.adduct15N9_check.GetValue():
                config.compoundsSearch['isotopes'].append('(15)N9')
            if self.adductM_Cl_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+Cl]-')
            if self.adductM_NA_2H_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+Na-2H]-')
            if self.adductM_K_2H_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+K-2H]-')
            if self.adduct_M_CH3_check.GetValue():
                config.compoundsSearch['adducts'].append('[M-CH3]-')
            if self.adduct_M_C3H10N_check.GetValue():
                config.compoundsSearch['adducts'].append('[M-C3H10N]-')
            if self.adduct_M_C5H12N_check.GetValue():
                config.compoundsSearch['adducts'].append('[M-C5H12N]-')
            if self.adduct_M_Na_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+Na]+')
            if self.adduct_M_K_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+K]+')
            if self.adductLi_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+Li]+')
            if self.adduct_M_NH4_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+NH4]+')
            if self.adduct_M2_H_check.GetValue():
                config.compoundsSearch['adducts'].append('[2M+H]+')
            if self.adduct_M2_Na_check.GetValue():
                config.compoundsSearch['adducts'].append('[2M+Na]+')
            if self.adduct_M2_K_check.GetValue():
                config.compoundsSearch['adducts'].append('[2M+K]+')
            if self.adduct_M2_NH4_check.GetValue():
                config.compoundsSearch['adducts'].append('[2M+NH4]+')
            if self.adduct_M2_NEG_H_check.GetValue():
                config.compoundsSearch['adducts'].append('[2M-H]-')
            if self.adduct_M2_Cl_check.GetValue():
                config.compoundsSearch['adducts'].append('[2M+Cl]-')
            if self.adduct_M2_Na_2H_check.GetValue():
                config.compoundsSearch['adducts'].append('[2M+Na-2H]-')
            if self.adduct_M2_K_2H_check.GetValue():
                config.compoundsSearch['adducts'].append('[2M+K-2H]-')
            if self.adduct_FMP10_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+FMP10]+')
            if self.adduct_2FMP10_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+2FMP10]+')
            if self.adduct_2FMP10_CH3_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+2FMP10-CH3]+')
            if self.adduct_AMPP_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+AMPP]+')
            if self.adduct_2AMPP_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+2AMPP]+')
            if self.adduct_3AMPP_check.GetValue():
                config.compoundsSearch['adducts'].append('[M+3AMPP]+')
            #fm edited end
            return True
        except:
            wx.Bell()
            return False
    # ----
    
    
    def updateCompoundsList(self):
        """Update compounds mass list."""
        
        # clear previous data and set new
        self.compoundsList.DeleteAllItems()
        listStyleCompounds = []
        for c in self.currentCompounds:
            # $$ 21.04
            # must follow the same order as the table columns
            # "Compound", "Adduct", "Isotope", "Formula", "m/z database", "m/z measured", "Error (ppm)", "z"
            listStyleCompounds.append([c.name, c.adduct, c.isotope, c.formula, c.mz, c.measuredMz, c.error, c.z])
        self.compoundsList.setDataMap(listStyleCompounds)

        # check data
        if len(self.currentCompounds) == 0:
            return
        
        # add new data
        mzFormat = '%0.' + str(config.main['mzDigits']) + 'f'
        #$$ 2 des.m.
        errFormat = "%.2f"  
        if config.match['units'] == 'ppm':
            errFormat = "%.2f"
        fontMatched = wx.Font(mwx.SMALL_FONT_SIZE, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        
        row = -1
        for index, item in enumerate(self.currentCompounds):
            # filter data
            if self._compoundsFilter == 1 and item.error is None:
                continue
            elif self._compoundsFilter == -1 and item.error is not None:
                continue
            
            mz = ''
            z = ''
            adduct = ''
            formula = ''
            error = ''
            measured = ''
            isotope = ''
            if item.mz is not None:
                mz = mzFormat % (item.mz)
            if item.z is not None:
                z = str(item.z)
            if item.adduct is not None:
                adduct = item.adduct
            if item.isotope is not None:
                isotope = item.isotope
            if item.formula is not None:
                formula = item.formula
            if item.error is not None:
                error = errFormat % (item.error)
            if item.measuredMz is not None:
                measured = mzFormat % (item.measuredMz)
            
            
            # add data
            row += 1
            self.compoundsList.InsertItem(row, '')
            self.compoundsList.SetItem(row, 0, item.name)
            self.compoundsList.SetItem(row, 1, adduct)
            self.compoundsList.SetItem(row, 2, isotope)
            self.compoundsList.SetItem(row, 3, formula)
            self.compoundsList.SetItem(row, 4, mz)
            self.compoundsList.SetItem(row, 5, measured)
            self.compoundsList.SetItem(row, 6, error)
            self.compoundsList.SetItem(row, 7, z)
            self.compoundsList.SetItemData(row, index)

            # mark matched
            if item.error is not None:
                self.compoundsList.SetItemTextColour(row, (0,200,0))
                self.compoundsList.SetItemFont(row, fontMatched)
        
        # sort data
        self.compoundsList.sort()
        
        # scroll top
        if self.compoundsList.GetItemCount():
            self.compoundsList.EnsureVisible(0)
    # ----
    
    
    def updateMatches(self, resultList=None):
        """Update compounds list."""
        # $$ 21.04, 22.04
        # take data from panelMatch and update current compounds
        matchedCompounds = []
        for mc in self.matchPanel.currentData:
            # 0 name, 1 m/z, 2 z, 3 adduct, 4 formula, 5 error, 6 matches, 7 measured m/z, 8 isotope
            matchedCompounds.append(CurrentCompound(name=mc[0], mz=mc[1], z=mc[2], adduct=mc[3], formula=mc[4], error=mc[5], matches=mc[6], measuredMz=mc[7], isotope=mc[8]))
        self.currentCompounds = matchedCompounds

        # update compounds list
        self.updateCompoundsList()
    # ----
    
    
    def clearMatches(self):
        """Clear matched data."""
        
        # update compounds panel
        if len(self.currentCompounds) != 0:
            for item in self.currentCompounds:
                item.error = None
                item.matches = []
                item.measuredMz = None
            self.updateCompoundsList()
        
        # clear match panel
        if self.matchPanel:
            # $$ 22.04
            self.setMatchPanelData()
    # ----
    
    def runGenerateIons(self, compounds):
        """Calculate and cache compound ions."""

        try:
            polarity = -1 if config.compoundsSearch['maxCharge'] < 0 else 1
            maxCharge = abs(config.compoundsSearch['maxCharge']) + 1
            defaultAdduct = '[M-H]-' if polarity < 0 else '[M+H]+'
            adducts = get_adducts_for_polarity(config.compoundsSearch['adducts'], polarity)
            if defaultAdduct not in adducts:
                adducts.append(defaultAdduct)
            save_cache = config.compoundsSearch.get("saveCache", 1)

            for name, compound in sorted(compounds.items()):
                if not compound.isvalid():
                    continue

                for z in range(1, maxCharge):
                    mspy.mod_stopper.CHECK_FORCE_QUIT()

                    if config.compoundsSearch['radicals']:
                        self.currentCompounds.extend(
                            get_radical_ions(name, compound, [z * polarity], config.compoundsSearch['massType']))

                    for adduct in adducts:
                        mspy.mod_stopper.CHECK_FORCE_QUIT()
                        adductFormula = FORMULAS.get(adduct, '')

                        if adduct in ('[M+Li]+', '[M+Na-2H]-', '[M+K-2H]-', '[M+Na]+', '[M+K]+', '[M+NH4]+'):
                            formula = '%s(%s)(H-1)' % (compound.expression, adductFormula)
                        elif adduct in ('[M+Cl]-', '[M-CH3]-', '[M-C3H10N]-', '[M-C5H12N]-'):
                            formula = '%s(%s)(H)' % (compound.expression, adductFormula)
                        elif adduct in ('[2M+Na]+', '[2M+K]+', '[2M+NH4]+', '[2M+H]+', '[2M-H]-'):
                            formula = '%s(%s)(H-1)' % (2 * compound.expression, adductFormula)
                        elif adduct in ('[2M+Cl]-', '[2M+Na-2H]-', '[2M+K-2H]-'):
                            formula = '%s(%s)(H)' % (2 * compound.expression, adductFormula)
                        elif adduct in ('[M-H2O-H]-', '[M-H2O+H]+', '[+MeOH+H]+', '[+ACN+H]+', '[M+FMP10]+', '[M+2FMP10]+', '[M+2FMP10-CH3]+', '[M+AMPP]+', '[M+2AMPP]+', '[M+3AMPP]+'):
                            formula = '%s(%s)' % (compound.expression, adductFormula)
                        else:
                            formula = '%s' % (compound.expression)

                        adductCompound = mspy.obj_compound.compound(formula)
                        if not adductCompound.isvalid():
                            if save_cache:
                                mark_config_invalid(name, compound.expression, adduct, z * polarity, None, config.compoundsSearch['massType'])
                            continue

                        ions = []
                        mz = adductCompound.mz(z * polarity)[config.compoundsSearch['massType']]
                        base_ion = CurrentCompound(name=name, mz=mz, z=z * polarity, adduct=adduct, formula=adductCompound.expression)
                        ions.append(base_ion)

                        for iso in config.compoundsSearch['isotopes']:
                            if iso not in FORMULAS:
                                continue
                            iso_formula = '%s(%s)' % (formula, FORMULAS[iso])
                            iso_comp = mspy.obj_compound.compound(iso_formula)
                            if not iso_comp.isvalid():
                                if save_cache:
                                    mark_config_invalid(
                                        name,
                                        compound.expression,
                                        adduct,
                                        z * polarity,
                                        iso,
                                        config.compoundsSearch['massType'],
                                    )
                                continue
                            mz = iso_comp.mz(z * polarity)[config.compoundsSearch['massType']]
                            ion = CurrentCompound(name=name, mz=mz, z=z * polarity, adduct=adduct, isotope=iso, formula=iso_comp.expression)
                            ions.append(ion)

                        iso_pairs = [(i1, i2) for i1 in ('(13)C1', '(13)C2', '(13)C3', '(13)C4', '(13)C5', '(13)C6')
                                            for i2 in ('(15)N1', '(15)N2', '(15)N3', '(15)N4', '(15)N5', '(15)N6', '(15)N7', '(15)N8', '(15)N9')
                                            if i1 in config.compoundsSearch['isotopes'] and i2 in config.compoundsSearch['isotopes']]
                        for iso1, iso2 in iso_pairs:
                            combo_formula = '%s(%s)(%s)' % (formula, FORMULAS[iso1], FORMULAS[iso2])
                            combo_comp = mspy.obj_compound.compound(combo_formula)
                            if not combo_comp.isvalid():
                                if save_cache:
                                    mark_config_invalid(
                                        name,
                                        compound.expression,
                                        adduct,
                                        z * polarity,
                                        iso1 + iso2,
                                        config.compoundsSearch['massType'],
                                    )
                                continue
                            mz = combo_comp.mz(z * polarity)[config.compoundsSearch['massType']]
                            ion = CurrentCompound(name=name, mz=mz, z=z * polarity, adduct=adduct,
                                                isotope=iso1 + iso2, formula=combo_comp.expression)
                            ions.append(ion)

                        self.currentCompounds.extend(ions)

                        if save_cache:
                            for ion in ions:
                                save_ions_to_cache(
                                    name,
                                    compound.expression,
                                    adduct,
                                    z * polarity,
                                    ion.isotope,
                                    config.compoundsSearch['massType'],
                                    [ion],
                                )

        except mspy.mod_stopper.ForceQuit:
            return    
    
    def calibrateByMatches(self, references):
        """Use matches for calibration."""
        self.parent.onToolsCalibration(references=references)

    def setMatchPanelData(self):
        # $$ 22.04, separate function because this logic is used often
        matchStyleCompounds = []
        for c in self.currentCompounds:
            # 0 name, 1 m/z, 2 z, 3 adduct, 4 formula, 5 error, 6 matches, 7 measured m/z, 8 isotope
            matchStyleCompounds.append([c.name, c.mz, c.z, c.adduct, c.formula, c.error, c.matches, c.measuredMz, c.isotope])

        self.matchPanel.setData(matchStyleCompounds)
    # ----
    
    
