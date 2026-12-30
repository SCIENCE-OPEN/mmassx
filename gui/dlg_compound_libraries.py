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
import threading
import webbrowser
import wx

# load modules
from . import compound_libraries
from . import mwx


def formatSize(size):
    """Format number of bytes."""
    return '%.1f MB' % (size / 1048576.)
# ----


def openPage(url):
    """Open web page in the browser."""
    
    if url.startswith(('https://', 'http://')):
        try: webbrowser.open(url, autoraise=1)
        except: pass
# ----


def formatVersion(revision):
    """Format name of a version for the list of versions."""
    return 'Latest' if revision == compound_libraries.LATEST else revision
# ----


def formatName(repo):
    """Format name of a library whose description is not available."""
    name = repo.split('/')[-1]
    name = name[len('compound-library-'):] if name.startswith('compound-library-') else name
    return name.replace('-validated-for-mmassx', '').upper()
# ----


# DOWNLOAD OF COMPOUND LIBRARIES
# ------------------------------

class dlgCompoundLibraries(wx.Dialog):
    """Download, switch on and off, and remove compound libraries."""
    
    def __init__(self, parent):
        wx.Dialog.__init__(self, parent, -1, "Download Compound Libraries", style=wx.DEFAULT_DIALOG_STYLE|wx.RESIZE_BORDER)
        
        # one item per library: repo, id, online and installed description,
        # versions, selected revision and state
        self.items = []
        self.busy = False
        self.cancelled = False
        self.closed = False
        
        # make GUI
        sizer = self.makeGUI()
        self.Bind(wx.EVT_CLOSE, self.onClose)
        self.Bind(wx.EVT_BUTTON, self.onClose, id=wx.ID_CLOSE)
        self.SetEscapeId(wx.ID_CLOSE)
        
        # fit layout
        self.Layout()
        sizer.Fit(self)
        self.SetSizer(sizer)
        self.SetMinSize(self.GetSize())
        self.Centre()
        
        # show data
        self.initItems()
        self.updateList()
        self.librariesList.Select(0)
        self.run(self.runGetLibraries)
    # ----
    
    
    def makeGUI(self):
        """Make GUI elements."""
        
        # make list
        self.librariesList = wx.ListCtrl(self, -1, size=(790, 370), style=wx.LC_REPORT|wx.LC_SINGLE_SEL)
        self.librariesList.SetFont(wx.SMALL_FONT)
        self.librariesList.Bind(wx.EVT_LIST_ITEM_SELECTED, self.onItemSelected)
        columns = (("library", 280, wx.LIST_FORMAT_LEFT), ("compounds", 90, wx.LIST_FORMAT_RIGHT), ("size", 75, wx.LIST_FORMAT_RIGHT), ("license", 110, wx.LIST_FORMAT_LEFT), ("status", 215, wx.LIST_FORMAT_LEFT))
        for col, (label, width, align) in enumerate(columns):
            self.librariesList.InsertColumn(col, label, align)
            self.librariesList.SetColumnWidth(col, width)
        
        # make details
        self.details_value = wx.TextCtrl(self, -1, "", size=(-1, 170), style=wx.TE_MULTILINE|wx.TE_READONLY)
        self.details_value.SetFont(wx.SMALL_FONT)
        
        # make buttons
        version_label = wx.StaticText(self, -1, "Version:")
        self.version_choice = wx.Choice(self, -1, size=(190, mwx.CHOICE_HEIGHT))
        self.version_choice.Bind(wx.EVT_CHOICE, self.onVersionSelected)
        
        self.download_butt = wx.Button(self, -1, "Download...")
        self.download_butt.Bind(wx.EVT_BUTTON, self.onDownload)
        
        self.enable_butt = wx.Button(self, -1, "Switch Off")
        self.enable_butt.Bind(wx.EVT_BUTTON, self.onEnable)
        
        self.remove_butt = wx.Button(self, -1, "Remove")
        self.remove_butt.Bind(wx.EVT_BUTTON, self.onRemove)
        
        self.source_butt = wx.Button(self, -1, "Source Website")
        self.source_butt.Bind(wx.EVT_BUTTON, self.onSource)
        
        # make progress
        self.progress_label = wx.StaticText(self, -1, "")
        self.progress_label.SetFont(wx.SMALL_FONT)
        self.progress_gauge = wx.Gauge(self, -1, 1000, size=(200, mwx.GAUGE_HEIGHT))
        self.stop_butt = wx.Button(self, -1, "Stop")
        self.stop_butt.Bind(wx.EVT_BUTTON, self.onStop)
        close_butt = wx.Button(self, wx.ID_CLOSE, "Close")
        
        # pack elements
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(version_label, 0, wx.RIGHT|wx.ALIGN_CENTER_VERTICAL, 5)
        buttons.Add(self.version_choice, 0, wx.RIGHT|wx.ALIGN_CENTER_VERTICAL, 15)
        buttons.Add(self.download_butt, 0, wx.RIGHT, 15)
        buttons.Add(self.enable_butt, 0, wx.RIGHT, 15)
        buttons.Add(self.remove_butt, 0, wx.RIGHT, 15)
        buttons.AddStretchSpacer()
        buttons.Add(self.source_butt, 0)
        
        progress = wx.BoxSizer(wx.HORIZONTAL)
        progress.Add(self.progress_label, 1, wx.RIGHT|wx.ALIGN_CENTER_VERTICAL, 10)
        progress.Add(self.progress_gauge, 0, wx.RIGHT|wx.ALIGN_CENTER_VERTICAL, 10)
        progress.Add(self.stop_butt, 0, wx.RIGHT, 15)
        progress.Add(close_butt, 0)
        
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.librariesList, 1, wx.EXPAND|wx.ALL, mwx.PANEL_SPACE_MAIN)
        sizer.Add(self.details_value, 1, wx.EXPAND|wx.LEFT|wx.RIGHT|wx.BOTTOM, mwx.PANEL_SPACE_MAIN)
        sizer.Add(buttons, 0, wx.EXPAND|wx.LEFT|wx.RIGHT|wx.BOTTOM, mwx.PANEL_SPACE_MAIN)
        sizer.Add(progress, 0, wx.EXPAND|wx.LEFT|wx.RIGHT|wx.BOTTOM, mwx.PANEL_SPACE_MAIN)
        
        return sizer
    # ----
    
    
    def onClose(self, evt):
        """Close dialog, stopping any download."""
        
        self.closed = True
        self.cancelled = True
        self.EndModal(wx.ID_CLOSE)
    # ----
    
    
    def onStop(self, evt):
        """Stop download."""
        self.cancelled = True
    # ----
    
    
    def onItemSelected(self, evt=None):
        """Show details of selected library."""
        self.updateDetails()
    # ----
    
    
    def onVersionSelected(self, evt):
        """Get description of selected version."""
        
        item = self.getSelected()
        if not item or self.busy:
            return
        item['revision'] = item['versions'][self.version_choice.GetSelection()]
        item['online'] = None
        item['error'] = 'Loading...'
        self.updateList()
        self.run(self.runGetMetadata, item)
    # ----
    
    
    def onDownload(self, evt):
        """Show license of selected library and download it."""
        
        item = self.getSelected()
        if item and item['online'] and not self.busy:
            self.setProgress('Loading the license...')
            self.run(self.runGetLicense, item)
    # ----
    
    
    def onEnable(self, evt):
        """Switch selected library on or off."""
        
        item = self.getSelected()
        if item and item['installed']:
            self.change(compound_libraries.setEnabled, item['installed']['id'], not item['installed']['enabled'])
    # ----
    
    
    def onRemove(self, evt):
        """Remove selected library."""
        
        item = self.getSelected()
        if not item or not item['installed']:
            return
        title = 'Do you want to remove "%s"?' % item['installed']['title']
        message = "You can download it again later."
        buttons = [(wx.ID_CANCEL, "Cancel", 80, False, 15), (wx.ID_OK, "Remove", 80, True, 0)]
        dlg = mwx.dlgMessage(self, title, message, buttons)
        answer = dlg.ShowModal()
        dlg.Destroy()
        if answer == wx.ID_OK:
            self.change(compound_libraries.remove, item['installed']['id'])
    # ----
    
    
    def onSource(self, evt):
        """Open website of the original database."""
        
        item = self.getSelected()
        metadata = item and (item['online'] or item['installed'])
        if metadata:
            openPage(metadata['source'])
    # ----
    
    
    def change(self, function, *args):
        """Change an installed library and show the result."""
        
        try:
            function(*args)
        except compound_libraries.LibraryError as e:
            self.showError(e)
        self.updateInstalled()
    # ----
    
    
    def showError(self, error):
        """Show error message."""
        
        wx.Bell()
        dlg = mwx.dlgMessage(self, title="The library is not available.", message=str(error))
        dlg.ShowModal()
        dlg.Destroy()
    # ----
    
    
    # DATA
    
    def initItems(self):
        """Make items for offered and for installed libraries."""
        
        for repo in compound_libraries.LIBRARIES:
            self.items.append({'repo': repo, 'online': None, 'installed': None, 'versions': [compound_libraries.LATEST], 'revision': compound_libraries.LATEST, 'error': 'Loading...'})
        self.updateInstalled(refresh=False)
    # ----
    
    
    def updateInstalled(self, refresh=True):
        """Read installed libraries again."""
        
        installed = compound_libraries.getInstalled()
        for item in self.items:
            item['installed'] = None
        for metadata in installed.values():
            for item in self.items:
                if item['repo'] == metadata.get('repository'):
                    item['installed'] = metadata
                    break
            else:
                # no longer offered, but still here to use or remove
                self.items.append({'repo': metadata.get('repository'), 'online': None, 'installed': metadata, 'versions': [], 'revision': None, 'error': 'No longer offered.'})
        self.items = [item for item in self.items if item['installed'] or (item['versions'] and not item.get('unpublished'))]
        if refresh:
            self.updateList()
    # ----
    
    
    def getSelected(self):
        """Get selected item."""
        
        index = self.librariesList.GetFirstSelected()
        return self.items[index] if 0 <= index < len(self.items) else None
    # ----
    
    
    def getStatus(self, item):
        """Get status of a library as text."""
        
        installed, online = item['installed'], item['online']
        if installed:
            status = 'Installed' if installed['enabled'] else 'Installed, switched off'
            if online and item['revision'] == compound_libraries.LATEST and online['files'] != installed['files']:
                status += ', update available'
            return status
        return 'Available' if online else item['error']
    # ----
    
    
    def updateList(self):
        """Show all libraries."""
        
        selected = max(self.librariesList.GetFirstSelected(), 0)
        self.librariesList.DeleteAllItems()
        for row, item in enumerate(self.items):
            metadata = item['online'] or item['installed']
            values = [formatName(item['repo'] or ''), '', '', '', self.getStatus(item)]
            if metadata:
                size = compound_libraries.getSize(metadata)
                values[:4] = [metadata['title'], '{:,}'.format(metadata['compounds']), formatSize(size), metadata['license']]
            self.librariesList.InsertItem(row, values[0])
            for col in range(1, 5):
                self.librariesList.SetItem(row, col, values[col])
        if self.items:
            self.librariesList.Select(min(selected, len(self.items) - 1))
        self.updateDetails()
    # ----
    
    
    def updateDetails(self):
        """Show details of selected library and enable its buttons."""
        
        item = self.getSelected()
        metadata = item and (item['online'] or item['installed'])
        
        lines = []
        if metadata:
            lines.append(metadata.get('description', ''))
            lines.append('')
            lines.append('Version: %s' % metadata['version'])
            if item['installed'] and item['online'] and item['installed']['version'] != metadata['version']:
                lines.append('Installed version: %s' % item['installed']['version'])
            lines.append('License: %s (%s)' % (metadata['license'], metadata['license_url']))
            lines.append('Source: %s' % metadata['attribution'])
            lines.append('')
            lines.append('Groups:')
            for group, count in metadata['groups'].items():
                lines.append('  %s' % group if count is None else '  %s: %s' % (group, '{:,}'.format(count)))
            if metadata.get('changes'):
                lines.append('')
                lines.append('Changes to the source: %s' % metadata['changes'])
        elif item:
            lines.append(item['error'])
        self.details_value.ChangeValue('\n'.join(lines))
        
        versions = [formatVersion(revision) for revision in item['versions']] if item else []
        self.version_choice.Set(versions)
        if versions:
            self.version_choice.Select(item['versions'].index(item['revision']))
        
        idle = not self.busy
        installed = item and item['installed']
        self.version_choice.Enable(idle and len(versions) > 1)
        self.download_butt.Enable(bool(idle and item and item['online'] and (not installed or installed['files'] != item['online']['files'])))
        self.enable_butt.SetLabel('Switch Off' if not installed or installed['enabled'] else 'Switch On')
        self.enable_butt.Enable(bool(idle and installed))
        self.remove_butt.Enable(bool(idle and installed))
        self.source_butt.Enable(bool(metadata))
        self.stop_butt.Enable(self.busy)
    # ----
    
    
    def setProgress(self, label, value=0):
        """Show progress."""
        
        self.progress_label.SetLabel(label)
        self.progress_gauge.SetValue(value)
    # ----
    
    
    # WORK IN BACKGROUND
    # functions named run... are started in a thread and must not touch the GUI
    
    def run(self, function, *args):
        """Run function in background."""
        
        self.busy = True
        self.cancelled = False
        self.updateDetails()
        thread = threading.Thread(target=function, args=args)
        thread.daemon = True
        thread.start()
    # ----
    
    
    def callAfter(self, function, *args):
        """Call function in the GUI thread, unless the dialog has been closed."""
        
        def call():
            if self and not self.closed:
                function(*args)
        try: wx.CallAfter(call)
        except (AssertionError, RuntimeError): pass
    # ----
    
    
    def finish(self, label=''):
        """Return to normal after work in background."""
        
        self.busy = False
        self.setProgress(label)
        self.updateInstalled()
    # ----
    
    
    def runGetLibraries(self):
        """Get descriptions of all offered libraries."""
        
        for item in list(self.items):
            if self.cancelled:
                break
            if item['revision']:
                self.callAfter(self.setProgress, 'Looking for libraries...')
                try:
                    item['versions'] = compound_libraries.getVersions(item['repo'])
                except compound_libraries.NotPublished:
                    # left out of the list when all have been looked up
                    item['error'] = 'Not published yet.'
                    item['unpublished'] = True
                except compound_libraries.LibraryError as e:
                    item['error'] = str(e)
                else:
                    self.getMetadata(item)
                self.callAfter(self.updateList)
        for item in self.items:
            if not item['online'] and item['error'] == 'Loading...':
                item['error'] = 'Not checked.'
        self.callAfter(self.finish)
    # ----
    
    
    def runGetMetadata(self, item):
        """Get description of one library."""
        
        self.getMetadata(item)
        self.callAfter(self.finish)
    # ----
    
    
    def getMetadata(self, item):
        """Get description of selected version."""
        
        try:
            item['online'] = compound_libraries.getMetadata(item['repo'], item['revision'])
        except compound_libraries.LibraryError as e:
            item['online'] = None
            item['error'] = str(e)
    # ----
    
    
    def runGetLicense(self, item):
        """Get text of the license."""
        
        try:
            text = compound_libraries.getLicense(item['repo'], item['revision'], item['online'])
        except compound_libraries.LibraryError as e:
            self.callAfter(self.finish)
            self.callAfter(self.showError, 'The license cannot be shown, so nothing was downloaded. %s' % e)
        else:
            self.callAfter(self.confirmLicense, item, text)
    # ----
    
    
    def confirmLicense(self, item, text):
        """Show license and start download if the user agrees."""
        
        dlg = dlgLicense(self, item['online'], text)
        answer = dlg.ShowModal()
        dlg.Destroy()
        if answer != wx.ID_OK:
            self.finish()
            return
        self.setProgress('Downloading...')
        self.run(self.runInstall, item, text)
    # ----
    
    
    def runInstall(self, item, text):
        """Download library."""
        
        def progress(done, total):
            self.callAfter(self.setProgress, 'Downloading: %s of %s' % (formatSize(done), formatSize(total)), int(1000 * done / max(total, 1)))
            return not self.cancelled
        
        try:
            compound_libraries.install(item['repo'], item['revision'], item['online'], text, progress)
        except compound_libraries.Cancelled:
            self.callAfter(self.finish, 'Stopped.')
        except compound_libraries.LibraryError as e:
            self.callAfter(self.finish)
            self.callAfter(self.showError, e)
        except Exception as e:
            self.callAfter(self.finish)
            self.callAfter(self.showError, 'Unexpected error: %s' % e)
        else:
            self.callAfter(self.finish, 'Installed. It is now in the list in Compounds Search.')
    # ----
    


class dlgLicense(wx.Dialog):
    """Show license of a library before it is downloaded."""
    
    def __init__(self, parent, metadata, text):
        wx.Dialog.__init__(self, parent, -1, "License", style=wx.DEFAULT_DIALOG_STYLE|wx.RESIZE_BORDER)
        
        title_label = wx.StaticText(self, -1, "%s\nLicense: %s" % (metadata['title'], metadata['license']))
        summary_value = wx.TextCtrl(self, -1, "Source: %s\n%s" % (metadata['attribution'], metadata['license_url']), size=(-1, 55), style=wx.TE_MULTILINE|wx.TE_READONLY)
        summary_value.SetFont(wx.SMALL_FONT)
        text_value = wx.TextCtrl(self, -1, text, size=(620, 320), style=wx.TE_MULTILINE|wx.TE_READONLY)
        text_value.SetFont(wx.SMALL_FONT)
        
        page_butt = wx.Button(self, -1, "License Website")
        page_butt.Bind(wx.EVT_BUTTON, lambda evt: openPage(metadata['license_url']))
        cancel_butt = wx.Button(self, wx.ID_CANCEL, "Cancel")
        download_butt = wx.Button(self, wx.ID_OK, "Accept and Download")
        
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(page_butt, 0)
        buttons.AddStretchSpacer()
        buttons.Add(cancel_butt, 0, wx.RIGHT, 15)
        buttons.Add(download_butt, 0)
        
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(title_label, 0, wx.EXPAND|wx.ALL, mwx.PANEL_SPACE_MAIN)
        sizer.Add(summary_value, 0, wx.EXPAND|wx.LEFT|wx.RIGHT|wx.BOTTOM, mwx.PANEL_SPACE_MAIN)
        sizer.Add(text_value, 1, wx.EXPAND|wx.LEFT|wx.RIGHT|wx.BOTTOM, mwx.PANEL_SPACE_MAIN)
        sizer.Add(buttons, 0, wx.EXPAND|wx.LEFT|wx.RIGHT|wx.BOTTOM, mwx.PANEL_SPACE_MAIN)
        
        sizer.Fit(self)
        self.SetSizer(sizer)
        self.SetMinSize(self.GetSize())
        self.Centre()
        
        # start reading at the top
        for value in (summary_value, text_value):
            value.SetInsertionPoint(0)
            wx.CallAfter(value.ShowPosition, 0)
        download_butt.SetFocus()
    # ----
