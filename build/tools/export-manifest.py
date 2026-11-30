#!/usr/bin/env python3
"""Export pinned manifest, replacing machine-local repository locations explicitly."""
import argparse, pathlib, subprocess, tempfile, xml.etree.ElementTree as ET
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--remote', action='append', default=[], metavar='NAME=URL', help='Explicit fetch URL for one named remote; repeat as needed')
p.add_argument('--output',required=True,type=pathlib.Path)
a=p.parse_args()
mapping={}
for item in a.remote:
 name, sep, url=item.partition('=')
 if not sep or not name or not url or name in mapping: p.error('Each remote must be a unique NAME=URL')
 mapping[name]=url
root=pathlib.Path(__file__).resolve().parents[4]
with tempfile.TemporaryDirectory() as tmp:
 target=pathlib.Path(tmp)/'manifest.xml'
 subprocess.run(['python3',str(root/'.repo/repo/repo'),'manifest','-r','-o',str(target)],cwd=root,check=True)
 tree=ET.parse(target)
 remotes=tree.getroot().findall('remote')
 unknown=set(mapping)-{r.get('name') for r in remotes}
 if unknown: p.error('Unknown remotes: '+', '.join(sorted(unknown)))
 for remote in remotes:
  fetch=remote.get('fetch','')
  name=remote.get('name')
  if name in mapping: remote.set('fetch',mapping[name])
  elif fetch.startswith(('/', 'file://')): p.error('Explicit mapping required for local remote '+name)
 ET.indent(tree)
 a.output.parent.mkdir(parents=True,exist_ok=True)
 tree.write(a.output,encoding='utf-8',xml_declaration=True)
print('Manifest exported. Repository publication and access must be verified separately.')
