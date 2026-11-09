"""Finalize this session's verified bundle with its existing native dependency.

Never changes an original checkpoint. Refuses foreign or modified bundles.
"""
import ast
import json
from pathlib import Path
import zipfile

from ai.bo1_aya.bo1_aya_package_v9 import BO1_ROOT, digest, add_native_dependency


def main():
    folder = BO1_ROOT / 'bo1_aya_triposr_v9_full_deploy'
    old_archive = BO1_ROOT / 'BO1_AYA_TRIPOSR_V9_FULL_DEPLOY.zip'
    archive = BO1_ROOT / 'bo1_aya_models/BO1_AYA_TRIPOSR_V9_FULL_DEPLOY.zip'
    if not folder.resolve().is_relative_to(BO1_ROOT.resolve()) or archive.exists():
        raise ValueError('Refusing to overwrite an existing destination')
    if digest(old_archive) != 'aafaa669040087afdd63b65beebf15e226356fc2ef427522749aad06887db375':
        raise ValueError('Not the archive created by this validation session')
    for item in json.loads((folder / 'bo1_aya_manifest.json').read_text()):
        if digest(folder / item['path']) != item['sha256']:
            raise ValueError('Bundle changed since validation')
    add_native_dependency(folder)
    # Copy the builder's exact entry and documentation constants, without
    # executing builder/main or copying/altering checkpoint files again.
    tree = ast.parse((BO1_ROOT / 'bo1_aya_package_v9.py').read_text(encoding='utf-8'))
    entry, readme = None, None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'entry' for t in node.targets):
            entry = ast.literal_eval(node.value)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'write_text':
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str) and node.args[0].value.startswith('# BO1 Aya — real V9 full deployment'):
                readme = node.args[0].value
    assert entry and readme
    (folder / 'inference.py').write_text(entry, encoding='utf-8')
    (folder / 'README.md').write_text(readme, encoding='utf-8')
    files = [p for p in sorted(folder.rglob('*')) if p.is_file() and p.name != 'bo1_aya_manifest.json']
    manifest = [{'path': p.relative_to(folder).as_posix(), 'bytes': p.stat().st_size, 'sha256': digest(p)} for p in files]
    (folder / 'bo1_aya_manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    # Same-filesystem rename of our own generated archive, checked above.
    # Then rebuild in place: disk cannot accommodate a second 1.8 GB archive.
    old_archive.rename(archive)
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as bundle:
        for path in sorted(folder.rglob('*')):
            if path.is_file():
                bundle.write(path, folder.name + '/' + path.relative_to(folder).as_posix())
    with zipfile.ZipFile(archive) as bundle:
        assert bundle.testzip() is None
        assert len(bundle.namelist()) == len(set(bundle.namelist()))
    print(json.dumps({'zip': str(archive), 'bytes': archive.stat().st_size, 'sha256': digest(archive),
                      'files': len(manifest)+1, 'crc_verified': True}), flush=True)


if __name__ == '__main__':
    main()
