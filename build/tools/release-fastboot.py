#!/usr/bin/env python3
"""Sign explicit target-files and produce a device-checked, non-wiping fastboot ZIP."""
import argparse, hashlib, json, os, pathlib, re, shutil, subprocess, tempfile, zipfile
p=argparse.ArgumentParser(description=__doc__)
for name in ['target-files','host-tools','java-home','signing-config','output-dir']:
 p.add_argument('--'+name,required=True,type=pathlib.Path)
p.add_argument('--device',required=True)
p.add_argument('--name',required=True,help='Output stem chosen by caller; no device/version defaults')
p.add_argument('--threads',type=int,required=True)
p.add_argument('--check-only',action='store_true')
a=p.parse_args()
if not re.fullmatch(r'[A-Za-z0-9_.-]+',a.name) or a.name in ['.','..']:p.error('Invalid output name')
if a.threads<1:p.error('Threads must be positive')
config=json.loads(a.signing_config.read_text());sign_args=config['signing_args'];avb_key=pathlib.Path(config['avb_verification_key']).resolve()
if not isinstance(sign_args,list) or not all(isinstance(v,str) for v in sign_args):p.error('signing_args must be an explicit argument list for sign_target_files_apks')
if not any(v in sign_args for v in ['-d','--default_key_mappings','-k','--key_mapping']):p.error('Explicit signing key mappings are required')
if not avb_key.is_file():p.error('AVB verification key missing')
host=a.host_tools.resolve()
for tool in ['sign_target_files_apks','img_from_target_files','avbtool']:
 if not (host/tool).is_file():p.error('Missing host tool '+tool)
if not (a.java_home/'bin/java').is_file():p.error('Java home is invalid')
def verify_device(z,path):
 info=z.read(path).decode();matches=re.findall(r'^\s*require\s+(?:board|product)\s*=\s*(\S+)',info,re.M)
 if not any(a.device in value.split('|') for value in matches):raise ValueError('Target device does not match android-info requirements')
with zipfile.ZipFile(a.target_files) as z:
 if z.testzip():raise ValueError('Corrupt input target-files')
 verify_device(z,'OTA/android-info.txt')
for suffix in ['-target_files.zip','.zip','.zip.sha256','-verification.json']:
 if (a.output_dir/(a.name+suffix)).exists():p.error('Refusing to overwrite existing release output')
if a.check_only:
 print('Input/device/tools checks passed; signing and AVB verification have NOT run.');raise SystemExit(0)
a.output_dir.mkdir(parents=True,exist_ok=True)
env=os.environ.copy();env['JAVA_HOME']=str(a.java_home.resolve());env['PATH']=str(host)+os.pathsep+str(a.java_home.resolve()/'bin')+os.pathsep+env.get('PATH','')
def run(args):subprocess.run([str(x) for x in args],env=env,check=True)
with tempfile.TemporaryDirectory(prefix='.release-',dir=a.output_dir) as temporary:
 tmp=pathlib.Path(temporary);signed=tmp/(a.name+'-target_files.zip');package=tmp/(a.name+'.zip')
 run([host/'sign_target_files_apks','--path',host.parent,'--threads',a.threads,'-o',*sign_args,a.target_files.resolve(),signed])
 images=tmp/'images';images.mkdir()
 with zipfile.ZipFile(signed) as z:
  if z.testzip():raise ValueError('Corrupt signed target-files')
  verify_device(z,'OTA/android-info.txt')
  for name in z.namelist():
   if re.fullmatch(r'IMAGES/[^/]+\.img',name):
    with z.open(name) as src,(images/pathlib.Path(name).name).open('wb') as dst:shutil.copyfileobj(src,dst)
 run([host/'avbtool','verify_image','--image',images/'vbmeta.img','--key',avb_key,'--follow_chain_partitions'])
 run([host/'img_from_target_files','--path',host.parent,'--exclude','IMAGES/userdata.img','--exclude','IMAGES/metadata.img',signed,package])
 with zipfile.ZipFile(package) as z:
  if z.testzip():raise ValueError('Corrupt fastboot package')
  verify_device(z,'android-info.txt')
  if any(pathlib.PurePosixPath(n).name in ['userdata.img','metadata.img'] for n in z.namelist()):raise ValueError('Unexpected data image')
  if 'fastboot-info.txt' in z.namelist() and re.search(r'^\s*(erase|format|wipe)\b',z.read('fastboot-info.txt').decode(),re.M):raise ValueError('Wiping command in fastboot instructions')
  for n in z.namelist():
   if n.endswith('.img'):
    reference=images/n
    if not reference.is_file():raise ValueError('Unverified image in output')
    with z.open(n) as f,reference.open('rb') as source:
     if hashlib.file_digest(f,'sha256').digest()!=hashlib.file_digest(source,'sha256').digest():raise ValueError('Output image mismatch')
 with package.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
 signed.rename(a.output_dir/signed.name);package.rename(a.output_dir/package.name)
 (a.output_dir/(a.name+'.zip.sha256')).write_text(digest+'  '+a.name+'.zip\n')
 (a.output_dir/(a.name+'-verification.json')).write_text(json.dumps(dict(device=a.device,sha256=digest,avb_verified=True,flash_tested=False),indent=2)+'\n')
print('Signed package created and verified. No device was flashed.')
