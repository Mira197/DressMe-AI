"""Verified Fashionpedia annotation targets and bounded HTTP ZIP extraction."""
import io
import struct
import zipfile
import zlib
import requests

SOURCE = 'https://s3.amazonaws.com/ifashionist-dataset/'
ALLOWED_LICENSES = {0,1,6,7,8}
# IDs from the official Fashionpedia ontology, not model-generated labels.
PANTS = {'baggy':{131,132},'straight':{128},'bootcut':{125},'flared':{118,124},'skinny':{135}}
TOPS = {'oversized':{138},'regular fit':{136},'fitted':{135},'cropped':{8,35}}
LENGTH = {'mini':{149},'midi':{153},'maxi':{154,155}}


def target_labels(annotation,categories):
    category = int(annotation['category_id'])
    if category > 26:
        return {}  # sleeves, buckles, collars etc. are PARTS, not products.
    attrs = set(annotation.get('attribute_ids',[]))
    labels = {'coarse_type':categories[category]}
    task,mapping = ('pants_style',PANTS) if category==6 else (('top_fit',TOPS) if category in {0,1,2,3,4,5,9} else (('dress_length',LENGTH) if category in {8,10} else (None,{})))
    found = [name for name,ids in mapping.items() if attrs & ids]
    if task and len(found)==1:
        labels[task] = found[0]
    return labels


class RangeFile(io.RawIOBase):
    def __init__(self,url):
        self.url=url;self.position=0
        response=requests.head(url,timeout=30);response.raise_for_status()
        self.length=int(response.headers['Content-Length'])
        self.etag=response.headers.get('ETag')
    def seekable(self):return True
    def readable(self):return True
    def tell(self):return self.position
    def seek(self,offset,whence=0):
        self.position=offset if whence==0 else self.position+offset if whence==1 else self.length+offset
        if self.position<0:raise ValueError('Invalid ZIP offset')
        return self.position
    def read(self,size=-1):
        size=self.length-self.position if size<0 else min(size,self.length-self.position)
        if size<=0:return b''
        if size>16*1024*1024:raise ValueError('Unbounded remote ZIP read refused')
        raw=range_bytes(self.url,self.position,size,self.etag)
        self.position+=len(raw)
        return raw


def range_bytes(url,start,length,etag=None):
    headers={'Range':f'bytes={start}-{start+length-1}','Accept-Encoding':'identity'}
    if etag:headers['If-Match']=etag
    for attempt in range(2):
        try:
            with requests.get(url,headers=headers,stream=True,timeout=(10,40)) as response:
                if response.status_code!=206:
                    raise ValueError(f'Expected partial ZIP response, received {response.status_code}')
                expected=f'bytes {start}-'
                if not response.headers.get('Content-Range','').startswith(expected):raise ValueError('Mismatched ZIP byte range')
                raw=response.raw.read(length+1,decode_content=False)
                if len(raw)!=length:raise ValueError('Incomplete ZIP member')
                return raw
        except (requests.RequestException,OSError):
            if attempt:raise
    raise RuntimeError('ZIP read failed')


class RemoteImages:
    def __init__(self,source_split):
        self.url=SOURCE+('images/train2020.zip' if source_split=='train' else 'images/val_test2020.zip')
        remote=RangeFile(self.url);self.etag=remote.etag
        with zipfile.ZipFile(remote) as archive:
            self.members={info.filename.rsplit('/',1)[-1]:info for info in archive.infolist() if info.filename.lower().endswith('.jpg') and '__MACOSX' not in info.filename}
    def read(self,name):
        info=self.members[name]
        if info.flag_bits & 1:raise ValueError('Encrypted member is not supported')
        if info.compress_size>12*1024*1024 or info.file_size>20*1024*1024:raise ValueError('Oversized image member')
        header=range_bytes(self.url,info.header_offset,30,self.etag)
        if header[:4]!=b'PK\x03\x04':raise ValueError('Invalid local ZIP header')
        name_length,extra_length=struct.unpack_from('<HH',header,26)
        raw=range_bytes(self.url,info.header_offset+30+name_length+extra_length,info.compress_size,self.etag)
        if info.compress_type==0:decoded=raw
        elif info.compress_type==8:decoded=zlib.decompress(raw,-15)
        else:raise ValueError('Unsupported ZIP compression')
        if len(decoded)!=info.file_size or zlib.crc32(decoded)&0xffffffff!=info.CRC:raise ValueError('ZIP CRC mismatch')
        return decoded
