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

"""Compound libraries that are downloaded, kept apart from the user's own.

Each library is a dataset on Hugging Face with a metadata.json (what it is,
its license, its files with checksums). An installed library is a folder in
<config folder>/libraries; its compounds are read when they are first used.
"""

# load libs
import hashlib
import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree

# load modules
from . import config
from . import libs
import mspy


# the libraries offered for download
LIBRARIES = [
    'SCIENCE-OPEN/compound-library-lipidmaps-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-swisslipids-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-chebi-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-lotus-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-pubchemlite-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-fungi-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-siderite-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-toxins-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-cyanometdb-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-pfas-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-plastics-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-meteorites-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-npatlas-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-hmdb-validated-for-mmassx',
]

SERVER = os.environ.get('MMASSX_LIBRARIES_SERVER', 'https://huggingface.co')
TIMEOUT = 20
LATEST = 'main'
MAX_TEXT_SIZE = 5 * 1024 * 1024

_loaded = {}


class LibraryError(Exception):
    """A library cannot be listed, downloaded or read; the text is for the user."""


class Cancelled(Exception):
    """The user stopped the download."""


# ONLINE LIBRARIES
# ----------------

def _open(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'mMassX/%s' % config.version})
    return urllib.request.urlopen(request, timeout=TIMEOUT)
# ----


def _fileURL(repo, revision, name):
    return '%s/datasets/%s/resolve/%s/%s' % (SERVER, repo, urllib.parse.quote(revision, safe=''), urllib.parse.quote(name))
# ----


def _fetch(url):
    """Get a small file."""
    
    try:
        with _open(url) as response:
            data = response.read(MAX_TEXT_SIZE + 1)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            raise LibraryError('Not published yet.')
        raise LibraryError('The server answered with error %d.' % e.code)
    except (OSError, ValueError) as e:
        raise LibraryError('No connection to the server (%s).' % getattr(e, 'reason', e))
    if len(data) > MAX_TEXT_SIZE:
        raise LibraryError('The server sent an unexpected answer.')
    return data
# ----


def getVersions(repo):
    """Get versions of a library, newest first. The current one is always there."""
    
    try:
        refs = json.loads(_fetch('%s/api/datasets/%s/refs' % (SERVER, repo)).decode('utf-8'))
        tags = [tag['name'] for tag in refs.get('tags', [])]
    except (ValueError, KeyError, TypeError, AttributeError):
        tags = []
    return [LATEST] + sorted(tags, reverse=True)
# ----


def getMetadata(repo, revision=LATEST):
    """Get and check the description of one version of a library."""
    
    try:
        metadata = json.loads(_fetch(_fileURL(repo, revision, 'metadata.json')).decode('utf-8'))
    except ValueError:
        raise LibraryError('The description of this library cannot be read.')
    return checkMetadata(metadata)
# ----


def checkMetadata(metadata):
    """Make sure a description has all that is needed, and only safe file names."""
    
    try:
        for key in ('id', 'title', 'version', 'license', 'license_url', 'attribution', 'source'):
            if not isinstance(metadata[key], str) or not metadata[key]:
                raise ValueError(key)
        if not re.match(r'^[a-z0-9][a-z0-9_-]*$', metadata['id']):
            raise ValueError('id')
        if not isinstance(metadata['compounds'], int) or not isinstance(metadata['groups'], dict):
            raise ValueError('groups')
        name = getXMLName(metadata)
        if not re.match(r'^[A-Za-z0-9][A-Za-z0-9._-]*$', name):
            raise ValueError('files')
        details = metadata['files'][name]
        if not isinstance(details['bytes'], int) or not re.match(r'^[0-9a-f]{64}$', details['sha256']):
            raise ValueError('files')
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        raise LibraryError('The description of this library is incomplete.')
    return metadata
# ----


def getXMLName(metadata):
    """Get name of the file mMassX reads."""
    return [name for name in sorted(metadata['files']) if name.endswith('_processed.xml')][0]
# ----


def getLicense(repo, revision=LATEST):
    """Get full text of the license."""
    return _fetch(_fileURL(repo, revision, 'LICENSE')).decode('utf-8', 'replace')
# ----


def install(repo, revision, metadata, licenseText, progress=None):
    """Download a library and put it in place of any older version.
        progress (callable) - gets bytes done and total, returns False to stop
    """
    
    checkMetadata(metadata)
    name = getXMLName(metadata)
    total = metadata['files'][name]['bytes']
    folder = getFolder()
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, metadata['id'])
    wasDisabled = os.path.exists(os.path.join(target, 'disabled'))
    
    # everything goes to a temporary folder first, so that a failed download
    # leaves the installed version as it was
    temp = tempfile.mkdtemp(prefix='.download-', dir=folder)
    try:
        checksum = hashlib.sha256()
        done = 0
        try:
            with _open(_fileURL(repo, revision, name)) as response, open(os.path.join(temp, name), 'wb') as output:
                while True:
                    block = response.read(262144)
                    if not block:
                        break
                    done += len(block)
                    if done > total:
                        break
                    output.write(block)
                    checksum.update(block)
                    if progress and progress(done, total) is False:
                        raise Cancelled()
        except OSError as e:
            raise LibraryError('The download failed (%s).' % getattr(e, 'reason', e))
        if done != total or checksum.hexdigest() != metadata['files'][name]['sha256']:
            raise LibraryError('The downloaded file is damaged or incomplete. Please try again.')
        
        record = dict(metadata, repository=repo, revision=revision)
        with open(os.path.join(temp, 'metadata.json'), 'w', encoding='utf-8') as output:
            json.dump(record, output, indent=2, ensure_ascii=False)
        with open(os.path.join(temp, 'LICENSE'), 'w', encoding='utf-8') as output:
            output.write(licenseText)
        if wasDisabled:
            open(os.path.join(temp, 'disabled'), 'w').close()
        
        # check it can be read before the older version goes
        readGroups(os.path.join(temp, name))
        
        try:
            old = None
            if os.path.exists(target):
                old = tempfile.mkdtemp(prefix='.old-', dir=folder)
                os.rename(target, os.path.join(old, 'library'))
            try:
                os.rename(temp, target)
            except OSError:
                if old:
                    os.rename(os.path.join(old, 'library'), target)
                raise
            if old:
                shutil.rmtree(old, ignore_errors=True)
        except OSError as e:
            raise LibraryError('The library cannot be saved (%s).' % e)
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    
    _loaded.pop(metadata['id'], None)
# ----


# INSTALLED LIBRARIES
# -------------------

def getFolder():
    """Get folder with installed libraries."""
    return os.path.join(config.confdir, 'libraries')
# ----


def getInstalled():
    """Get descriptions of installed libraries by their id."""
    
    installed = {}
    folder = getFolder()
    if not os.path.isdir(folder):
        return installed
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if name.startswith('.') or not os.path.isfile(os.path.join(path, 'metadata.json')):
            continue
        try:
            with open(os.path.join(path, 'metadata.json'), encoding='utf-8') as source:
                metadata = checkMetadata(json.load(source))
        except (OSError, ValueError, LibraryError):
            continue
        if metadata['id'] == name:
            metadata['enabled'] = not os.path.exists(os.path.join(path, 'disabled'))
            installed[name] = metadata
    return installed
# ----


def setEnabled(libraryID, enabled):
    """Show or hide an installed library in Compounds Search."""
    
    path = os.path.join(getFolder(), libraryID, 'disabled')
    try:
        if not enabled:
            open(path, 'w').close()
        elif os.path.exists(path):
            os.remove(path)
    except OSError as e:
        raise LibraryError('The library cannot be changed (%s).' % e)
# ----


def remove(libraryID):
    """Delete an installed library."""
    
    if libraryID not in getInstalled():
        return
    try:
        shutil.rmtree(os.path.join(getFolder(), libraryID))
    except OSError as e:
        raise LibraryError('The library cannot be removed (%s).' % e)
    _loaded.pop(libraryID, None)
# ----


def readGroups(path):
    """Read a compounds XML file, without keeping the whole document in memory."""
    
    groups = {}
    current = None
    try:
        for event, element in xml.etree.ElementTree.iterparse(path, events=('start', 'end')):
            if event == 'start':
                if element.tag == 'group':
                    current = groups.setdefault(element.get('name', ''), {})
                continue
            if element.tag == 'compound' and current is not None:
                name = element.get('name')
                try:
                    compound = mspy.obj_compound.compound(element.get('formula', ''))
                except ValueError:
                    compound = None
                if name and compound is not None and compound.expression:
                    compound.description = element.text or ''
                    current[name] = compound
                element.clear()
            elif element.tag == 'group':
                element.clear()
                current = None
    except (OSError, xml.etree.ElementTree.ParseError) as e:
        raise LibraryError('The library cannot be read (%s).' % e)
    if not any(groups.values()):
        raise LibraryError('The library contains no compounds.')
    return groups
# ----


# ALL COMPOUND GROUPS
# -------------------

def _getEnabledGroups():
    groups = {}
    for libraryID, metadata in getInstalled().items():
        if metadata['enabled']:
            for group in metadata['groups']:
                groups.setdefault(group, (libraryID, getXMLName(metadata)))
    return groups
# ----


def getGroupNames():
    """Get names of all groups to search in, from the user's own library first."""
    
    own = sorted(libs.compounds.keys())
    return own + sorted(group for group in _getEnabledGroups() if group not in libs.compounds)
# ----


def getCompounds(group):
    """Get compounds of a group, from the user's own or an installed library."""
    
    if group in libs.compounds:
        return libs.compounds[group]
    found = _getEnabledGroups().get(group)
    if not found:
        return {}
    libraryID, name = found
    if libraryID not in _loaded:
        _loaded[libraryID] = readGroups(os.path.join(getFolder(), libraryID, name))
    return _loaded[libraryID].get(group, {})
# ----
