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

Each library is a dataset on Hugging Face. What it is, its license and its
files with checksums come from its metadata.json or, without one, from its
README.md, validation_report.json and list of files. An installed library is
a folder in <config folder>/libraries; its compounds are read when they are
first used.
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
    'SCIENCE-OPEN/compound-library-hmdb-validated-for-mmassx',
    'SCIENCE-OPEN/compound-library-kegg-validated-for-mmassx',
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
]

# licenses of libraries whose README.md does not state one
LICENSES = {
    'hmdb': ('CC-BY-NC-4.0', 'https://creativecommons.org/licenses/by-nc/4.0/'),
    'kegg': ('KEGG terms', 'https://www.kegg.jp/kegg/legal.html'),
}

# group name used in files that do not name their groups
UNNAMED_GROUP = 'ProcessedGroup'

SERVER = os.environ.get('MMASSX_LIBRARIES_SERVER', 'https://huggingface.co')
TIMEOUT = 20
LATEST = 'main'
MAX_TEXT_SIZE = 5 * 1024 * 1024

_loaded = {}


class LibraryError(Exception):
    """A library cannot be listed, downloaded or read; the text is for the user."""


class NotPublished(LibraryError):
    """The library, or one of its files, is not on the server."""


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
            raise NotPublished('Not published yet.')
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
        try:
            metadata = json.loads(_fetch(_fileURL(repo, revision, 'metadata.json')).decode('utf-8'))
        except NotPublished:
            metadata = _describe(repo, revision)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise LibraryError('The description of this library cannot be read.')
    return checkMetadata(metadata)
# ----


def _describe(repo, revision):
    """Make the description of a library that has no metadata.json."""
    
    tree = json.loads(_fetch('%s/api/datasets/%s/tree/%s' % (SERVER, repo, urllib.parse.quote(revision, safe=''))).decode('utf-8'))
    report = json.loads(_fetch(_fileURL(repo, revision, 'validation_report.json')).decode('utf-8'))
    readme = _fetch(_fileURL(repo, revision, 'README.md')).decode('utf-8', 'replace').replace('\r\n', '\n')
    
    # large files have a SHA-256, small ones the checksum git gives them
    files = {}
    for item in tree:
        if item['path'].endswith('_processed.xml'):
            files[item['path']] = {'bytes': item['size']}
            if item.get('lfs'):
                files[item['path']]['sha256'] = item['lfs']['oid']
            else:
                files[item['path']]['git_sha1'] = item['oid']
    
    def find(pattern, default=''):
        match = re.search(pattern, readme, re.MULTILINE)
        return match.group(1).strip().strip('"\'') if match else default
    
    name = repo.split('/')[-1]
    libraryID = re.sub(r'^compound-library-|-validated-for-mmassx$', '', name)
    source = find(r'^\| Source \| (\S+) \|$', '%s/datasets/%s' % (SERVER, repo))
    header = re.match(r'---\n(.*?)\n---\n', readme, re.DOTALL)
    header = header.group(1) if header else ''
    stated = dict(re.findall(r'^(license|license_name|license_link): *["\']?(.+?)["\']? *$', header, re.MULTILINE))
    known = LICENSES.get(libraryID, ('Not stated', source))
    licenseName = stated.get('license', '')
    if licenseName == 'other':
        licenseName = stated.get('license_name', '')
    if licenseName in ('', 'other', 'unknown'):
        licenseName = known[0]
    licenseURL = stated.get('license_link', known[1])
    match = re.match(r'^cc-(by[a-z-]*)-(\d\.\d)$', licenseName)
    if match:
        licenseName = licenseName.upper()
        licenseURL = 'https://creativecommons.org/licenses/%s/%s/' % match.groups()
    
    return {
        'id': libraryID,
        'title': find(r'^pretty_name: (.+)$', libraryID.upper()).replace(' validated for mMassX', ''),
        'description': find(r'^# .+\n\n(.+)$'),
        'version': report['validation_date_utc'][:10],
        'license': licenseName,
        'license_url': licenseURL,
        'attribution': find(r'^## License and attribution\n\n(.+)$', source),
        'source': source,
        'compounds': report['totals']['accepted'],
        'groups': {getUnnamedGroup(libraryID, name): None for name in sorted(files)},
        'files': files,
    }
# ----


def getUnnamedGroup(libraryID, name):
    """Get group name for a file that does not name its group."""
    
    words = re.sub(r'_processed\.xml$', '', name).split('_')
    words = [word for word in words if word not in (libraryID, 'metabolites', 'compounds')]
    return ' '.join([libraryID.upper()] + words)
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
        if not getXMLNames(metadata):
            raise ValueError('files')
        for name in getXMLNames(metadata):
            details = metadata['files'][name]
            if not re.match(r'^[A-Za-z0-9][A-Za-z0-9._-]*$', name) or not isinstance(details['bytes'], int):
                raise ValueError('files')
            if not re.match(r'^[0-9a-f]{64}$', details.get('sha256', '')) and not re.match(r'^[0-9a-f]{40}$', details.get('git_sha1', '')):
                raise ValueError('files')
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        raise LibraryError('The description of this library is incomplete.')
    return metadata
# ----


def getXMLNames(metadata):
    """Get names of the files mMassX reads."""
    return [name for name in sorted(metadata['files']) if name.endswith('_processed.xml')]
# ----


def getSize(metadata):
    """Get size of the download in bytes."""
    return sum(metadata['files'][name]['bytes'] for name in getXMLNames(metadata))
# ----


def getLicense(repo, revision, metadata):
    """Get full text of the license, or where to read it."""
    
    try:
        return _fetch(_fileURL(repo, revision, 'LICENSE')).decode('utf-8', 'replace')
    except NotPublished:
        return 'The full text does not come with this library. Please read it here before you download:\n\n%s\n' % metadata['license_url']
# ----


def _download(url, path, details, progress):
    """Download one file and check it. The progress gets number of new bytes."""
    
    if 'sha256' in details:
        checksum, expected = hashlib.sha256(), details['sha256']
    else:
        checksum, expected = hashlib.sha1(b'blob %d\0' % details['bytes']), details['git_sha1']
    done = 0
    try:
        with _open(url) as response, open(path, 'wb') as output:
            while done <= details['bytes']:
                block = response.read(262144)
                if not block:
                    break
                done += len(block)
                output.write(block)
                checksum.update(block)
                progress(len(block))
    except OSError as e:
        raise LibraryError('The download failed (%s).' % getattr(e, 'reason', e))
    if done != details['bytes'] or checksum.hexdigest() != expected:
        raise LibraryError('The downloaded file is damaged or incomplete. Please try again.')
# ----


def install(repo, revision, metadata, licenseText, progress=None):
    """Download a library and put it in place of any older version.
        progress (callable) - gets bytes done and total, returns False to stop
    """
    
    checkMetadata(metadata)
    total = getSize(metadata)
    folder = getFolder()
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, metadata['id'])
    wasDisabled = os.path.exists(os.path.join(target, 'disabled'))
    
    # everything goes to a temporary folder first, so that a failed download
    # leaves the installed version as it was
    temp = tempfile.mkdtemp(prefix='.download-', dir=folder)
    try:
        done = 0
        def count(size):
            nonlocal done
            done += size
            if progress and progress(min(done, total), total) is False:
                raise Cancelled()
        
        # check the files can be read before the older version goes
        contents = {}
        for name in getXMLNames(metadata):
            path = os.path.join(temp, name)
            _download(_fileURL(repo, revision, name), path, metadata['files'][name], count)
            groups = readGroups(path, getUnnamedGroup(metadata['id'], name))
            contents[name] = {group: len(compounds) for group, compounds in groups.items()}
        
        record = dict(metadata, repository=repo, revision=revision, contents=contents)
        if None in metadata['groups'].values():
            record['groups'] = {group: size for groups in contents.values() for group, size in groups.items()}
        with open(os.path.join(temp, 'metadata.json'), 'w', encoding='utf-8') as output:
            json.dump(record, output, indent=2, ensure_ascii=False)
        with open(os.path.join(temp, 'LICENSE'), 'w', encoding='utf-8') as output:
            output.write(licenseText)
        if wasDisabled:
            open(os.path.join(temp, 'disabled'), 'w').close()
        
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
    
    _forget(metadata['id'])
# ----


# INSTALLED LIBRARIES
# -------------------

def _forget(libraryID):
    """Forget loaded compounds of a library."""
    for key in [key for key in _loaded if key[0] == libraryID]:
        del _loaded[key]
# ----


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
        if metadata['id'] == name and isinstance(metadata.get('contents'), dict):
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
    _forget(libraryID)
# ----


def readGroups(path, unnamed=UNNAMED_GROUP):
    """Read a compounds XML file, without keeping the whole document in memory.
        unnamed (str) - name for a group the file does not name
    """
    
    groups = {}
    current = None
    try:
        for event, element in xml.etree.ElementTree.iterparse(path, events=('start', 'end')):
            if event == 'start':
                if element.tag == 'group':
                    name = element.get('name', '')
                    current = groups.setdefault(unnamed if name in ('', UNNAMED_GROUP) else name, {})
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
            for name in metadata['contents']:
                for group in metadata['contents'][name]:
                    groups.setdefault(group, (libraryID, name))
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
    if found not in _loaded:
        _loaded[found] = readGroups(os.path.join(getFolder(), libraryID, name), getUnnamedGroup(libraryID, name))
    return _loaded[found].get(group, {})
# ----
