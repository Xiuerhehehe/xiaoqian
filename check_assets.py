import hashlib,json
from pathlib import Path
def check():
    here=Path(__file__).resolve().parent
    assets=json.loads((here/'assets.json').read_text('utf8'))
    for key,sha in assets.items():
        p=here/key
        if not p.resolve().is_relative_to(here):raise ValueError(key)
        with p.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=sha:raise ValueError(key)
    print('Verified',len(assets),'assets')
if __name__=='__main__':check()
