#!/usr/bin/env python3
"""Export pinned manifest, replacing machine-local repository locations explicitly."""
import argparse, pathlib, subprocess, tempfile, xml.etree.ElementTree as ET
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--repository-base',required=True,help='Published location containing the Cloyuri bare repositories; no server default')
p.add_argument('--output',required=True,type=pathlib.Path)
a=p.parse_args()
root=pathlib.Path(__file__).resolve().parents[4]
with tempfile.TemporaryDirectory() as tmp:
 target=pathlib.Path(tmp)/'manifest.xml'
 subprocess.run(['python3',str(root/'.repo/repo/repo'),'manifest','-r','-o',str(target)],cwd=root,check=True)
 tree=ET.parse(target)
 for remote in tree.getroot().findall('remote'):
  fetch=remote.get('fetch','')
  if fetch.startswith(('/', 'file://')):
   remote.set('fetch',a.repository_base)
 ET.indent(tree)
 a.output.parent.mkdir(parents=True,exist_ok=True)
 tree.write(a.output,encoding='utf-8',xml_declaration=True)
print('Manifest exported. Repository publication and access must be verified separately.')
