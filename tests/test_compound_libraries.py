"""Libraries > Download Compound Libraries, against a local stand-in server."""

import hashlib
import http.server
import json
import os
import threading

import pytest

from gui import compound_libraries
from gui import config
from gui import libs

REPO = 'SCIENCE-OPEN/compound-library-test'
XML = b"""<?xml version='1.0' encoding='utf-8'?>
<mMassCompounds version="1.0">
 <group name="Test acids"><compound name="acetic &amp; acid" formula="C2H4O2">T1; an acid</compound>
  <compound name="broken" formula="Xx2">T2</compound></group>
 <group name="Test cations"><compound name="choline" formula="C5H14NO">T3</compound></group>
</mMassCompounds>"""


def describe(content=XML, **changes):
    metadata = {
        'id': 'test', 'title': 'Test library', 'version': '1', 'license': 'CC-BY-4.0',
        'license_url': 'https://example.org/license', 'attribution': 'Test', 'source': 'https://example.org/',
        'compounds': 2, 'groups': {'Test acids': 1, 'Test cations': 1},
        'files': {'test_processed.xml': {'bytes': len(content), 'sha256': hashlib.sha256(content).hexdigest()}},
    }
    metadata.update(changes)
    return metadata


@pytest.fixture
def server(monkeypatch, tmp_path):
    """Serve files the way Hugging Face does; the dict maps paths to content."""
    
    files = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            content = files.get(self.path)
            self.send_response(200 if content is not None else 404)
            self.end_headers()
            self.wfile.write(content or b'Entry not found')

        def log_message(self, *args):
            pass

    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(compound_libraries, 'SERVER', 'http://127.0.0.1:%d' % httpd.server_port)
    monkeypatch.setattr(config, 'confdir', str(tmp_path))
    monkeypatch.setattr(compound_libraries, '_loaded', {})

    def publish(metadata, content=XML, revision='main', tags=()):
        base = '/datasets/%s/resolve/%s/' % (REPO, revision)
        files[base + 'metadata.json'] = json.dumps(metadata).encode()
        files[base + 'LICENSE'] = b'The license.'
        files[base + 'test_processed.xml'] = content
        files['/api/datasets/%s/refs' % REPO] = json.dumps({'tags': [{'name': tag} for tag in tags]}).encode()

    publish.files = files
    yield publish
    httpd.shutdown()
    httpd.server_close()


def install(progress=None, revision='main'):
    metadata = compound_libraries.getMetadata(REPO, revision)
    compound_libraries.install(REPO, revision, metadata, compound_libraries.getLicense(REPO, revision, metadata), progress)


def leftovers():
    folder = compound_libraries.getFolder()
    return [name for name in os.listdir(folder) if name.startswith('.')]


def test_installed_library_is_searchable_and_kept_apart(server, tmp_path):
    server(describe())
    install()
    names = compound_libraries.getGroupNames()
    assert names[:len(libs.compounds)] == sorted(libs.compounds)
    assert names[-2:] == ['Test acids', 'Test cations']
    acids = compound_libraries.getCompounds('Test acids')
    assert list(acids) == ['acetic & acid']
    assert acids['acetic & acid'].description == 'T1; an acid'
    assert acids['acetic & acid'].mass(0) == pytest.approx(60.02113, abs=1e-4)
    # the user's own library, and the file it is saved to, stay as they were
    assert 'Test acids' not in libs.compounds
    path = tmp_path / 'compounds.xml'
    assert libs.saveCompounds(str(path))
    assert b'Test acids' not in path.read_bytes()
    assert (tmp_path / 'libraries' / 'test' / 'LICENSE').read_text() == 'The license.'
    assert leftovers() == []


def test_switching_off_hides_groups_and_survives_an_update(server):
    server(describe())
    install()
    compound_libraries.setEnabled('test', False)
    assert 'Test acids' not in compound_libraries.getGroupNames()
    assert compound_libraries.getCompounds('Test acids') == {}
    server(describe(version='2'))
    install()
    assert compound_libraries.getInstalled()['test']['version'] == '2'
    assert not compound_libraries.getInstalled()['test']['enabled']
    compound_libraries.setEnabled('test', True)
    assert 'Test acids' in compound_libraries.getGroupNames()


def test_update_replaces_loaded_compounds(server):
    server(describe())
    install()
    assert len(compound_libraries.getCompounds('Test acids')) == 1
    content = XML.replace(b'Xx2', b'CH2O2')
    server(describe(content), content)
    install()
    assert len(compound_libraries.getCompounds('Test acids')) == 2


def test_remove(server):
    server(describe())
    install()
    compound_libraries.remove('test')
    assert compound_libraries.getInstalled() == {}
    assert compound_libraries.getCompounds('Test acids') == {}


@pytest.mark.parametrize('content', [XML[:-20], XML + b'more', XML.replace(b'C2H4O2', b'C2H4O3')])
def test_damaged_download_leaves_installed_version(server, content):
    server(describe())
    install()
    server(describe(version='2'), content)
    with pytest.raises(compound_libraries.LibraryError, match='damaged'):
        install()
    assert compound_libraries.getInstalled()['test']['version'] == '1'
    assert leftovers() == []


def test_unreadable_library_is_not_installed(server):
    for content in (b'no xml', b'<mMassCompounds/>'):
        server(describe(content), content)
        with pytest.raises(compound_libraries.LibraryError):
            install()
        assert compound_libraries.getInstalled() == {}
        assert leftovers() == []


def test_stopped_download_leaves_nothing(server):
    server(describe())
    with pytest.raises(compound_libraries.Cancelled):
        install(progress=lambda done, total: False)
    assert compound_libraries.getInstalled() == {}
    assert leftovers() == []


@pytest.mark.parametrize('changes', [
    {'id': '../test'}, {'id': ''}, {'license': ''}, {'files': {}}, {'groups': None},
    {'files': {'../../evil_processed.xml': {'bytes': 1, 'sha256': '0' * 64}}},
    {'files': {'a_processed.xml': {'bytes': 1, 'sha256': 'x'}}},
])
def test_unsafe_or_incomplete_description_is_refused(server, changes):
    server(describe(**changes))
    with pytest.raises(compound_libraries.LibraryError, match='incomplete'):
        compound_libraries.getMetadata(REPO)


def test_versions(server):
    server(describe(), tags=['2026-06-01', '2026-12-04'])
    assert compound_libraries.getVersions(REPO) == ['main', '2026-12-04', '2026-06-01']
    server(describe(version='old'), revision='2026-06-01')
    install(revision='2026-06-01')
    assert compound_libraries.getInstalled()['test']['revision'] == '2026-06-01'


def test_missing_library_and_no_connection(server, monkeypatch):
    with pytest.raises(compound_libraries.LibraryError, match='Not published yet'):
        compound_libraries.getMetadata('SCIENCE-OPEN/nothing')
    monkeypatch.setattr(compound_libraries, 'SERVER', 'http://127.0.0.1:9')
    with pytest.raises(compound_libraries.LibraryError, match='No connection'):
        compound_libraries.getMetadata(REPO)


README = """---
pretty_name: HMDB compounds validated for mMassX
tags:
  - metabolomics
---

# HMDB compounds validated for mMassX

Derived from the Human Metabolome Database.

| Property | Value |
|---|---|
| Source | https://hmdb.ca/ |

## License and attribution

The data originate from HMDB.
"""


def publishWithoutMetadata(files, repo, readme=README, damage=b''):
    """Publish as compound-libraries-builder does, one file small and one large."""
    
    tree = [{'path': 'README.md', 'size': 1, 'oid': '0' * 40}]
    for name, formula in (('hmdb_metabolites_detected', b'C2H4O2'), ('hmdb_metabolites_expected', b'CH2O2')):
        content = b'<mMassCompounds version="1.0"><group name="ProcessedGroup"><compound name="x" formula="%s" /></group></mMassCompounds>' % formula
        item = {'path': name + '_processed.xml', 'size': len(content), 'oid': hashlib.sha1(b'blob %d\0' % len(content) + content).hexdigest()}
        if name.endswith('expected'):
            item.update(oid='1' * 40, lfs={'oid': hashlib.sha256(content).hexdigest(), 'size': len(content)})
        tree.append(item)
        files['/datasets/%s/resolve/main/%s_processed.xml' % (repo, name)] = content + damage
    files['/api/datasets/%s/tree/main' % repo] = json.dumps(tree).encode()
    files['/datasets/%s/resolve/main/README.md' % repo] = readme.encode()
    files['/datasets/%s/resolve/main/validation_report.json' % repo] = json.dumps(
        {'validation_date_utc': '2026-12-30T07:40:07+00:00', 'totals': {'accepted': 2}}).encode()


HMDB = 'SCIENCE-OPEN/compound-library-hmdb-validated-for-mmassx'


def test_library_without_metadata(server):
    publishWithoutMetadata(server.files, HMDB)
    metadata = compound_libraries.getMetadata(HMDB)
    assert (metadata['id'], metadata['title'], metadata['version']) == ('hmdb', 'HMDB compounds', '2026-12-30')
    assert (metadata['license'], metadata['source']) == ('CC-BY-NC-4.0', 'https://hmdb.ca/')
    assert metadata['attribution'] == 'The data originate from HMDB.'
    text = compound_libraries.getLicense(HMDB, 'main', metadata)
    assert 'https://creativecommons.org/licenses/by-nc/4.0/' in text
    steps = []
    compound_libraries.install(HMDB, 'main', metadata, text, lambda done, total: steps.append((done, total)))
    assert steps[-1][0] == steps[-1][1] == compound_libraries.getSize(metadata)
    # every file has its own group, and only the one searched in is read
    assert compound_libraries.getGroupNames()[-2:] == ['HMDB detected', 'HMDB expected']
    assert compound_libraries.getCompounds('HMDB expected')['x'].expression == 'CH2O2'
    assert len(compound_libraries._loaded) == 1
    assert compound_libraries.getInstalled()['hmdb']['groups'] == {'HMDB detected': 1, 'HMDB expected': 1}


@pytest.mark.parametrize('lines, expected', [
    ('license: cc-by-4.0', ('CC-BY-4.0', 'https://creativecommons.org/licenses/by/4.0/')),
    ('license: other\nlicense_name: other\nlicense_link: https://example.org/terms', ('CC-BY-NC-4.0', 'https://example.org/terms')),
])
def test_license_stated_in_readme(server, lines, expected):
    publishWithoutMetadata(server.files, HMDB, README.replace('tags:', lines + '\ntags:'))
    metadata = compound_libraries.getMetadata(HMDB)
    assert (metadata['license'], metadata['license_url']) == expected


def test_damaged_file_without_metadata(server):
    publishWithoutMetadata(server.files, HMDB, damage=b' ')
    with pytest.raises(compound_libraries.LibraryError, match='damaged'):
        compound_libraries.install(HMDB, 'main', compound_libraries.getMetadata(HMDB), '')
    assert compound_libraries.getInstalled() == {}
    assert leftovers() == []


def test_group_names_of_unnamed_groups():
    assert compound_libraries.getUnnamedGroup('kegg', 'kegg_metabolites_processed.xml') == 'KEGG'
