"""CPU-only FLUX.3 LoRA conversion. Reads Safetensors headers and small adapter payloads."""
from pathlib import Path
import hashlib
import json
import re
import struct
import math

# FLUX.3 original module naming, as documented in Diffusers single_file_utils.
PREFIX = {'mode_blocks.': 'content_mode_blocks.',
          'txt_mode_blocks.': 'txt_mode_blocks.',
          'single_transformer_blocks.': 'single_blocks.'}
LEAF = {'attn.to_q': 'q_proj', 'attn.to_k': 'k_proj', 'attn.to_v': 'v_proj',
        'attn.to_out.0': 'attn_out', 'ff.linear_in': 'mlp_in', 'ff.linear_out': 'mlp_out'}
DTYPES = {'F16': 2, 'BF16': 2, 'F32': 4}
PATTERN = re.compile(r'^transformer\.(.+)\.lora_([AB])\.weight$')
BLOCK = re.compile(r'^(mode_blocks\.(?:image|image_cond)\.\d+|txt_mode_blocks\.\d+|single_transformer_blocks\.\d+)\.(attn\.to_[qkv]|attn\.to_out\.0|ff\.linear_(?:in|out))$')

def require(condition, message):
    if not condition:
        raise ValueError(message)

def header(path):
    path = Path(path)
    with path.open('rb') as f:
        raw = f.read(8)
        require(len(raw)==8, f'Truncated file: {path}')
        n = struct.unpack('<Q', raw)[0]
        require(2<=n<=100_000_000,f'Invalid header: {path}')
        data = f.read(n)
        require(len(data)==n,f'Truncated header: {path}')
    h = json.loads(data)
    require(isinstance(h,dict),f'Invalid header: {path}')
    return h,8+n,hashlib.sha256(raw+data).hexdigest()

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):
            h.update(b)
    return h.hexdigest()

def load_adapter(path):
    h,start,_=header(path)
    meta=h.pop('__metadata__',{})
    require(Path(path).stat().st_size-start<=512*1024*1024,'Unexpected adapter size')
    result={}
    with Path(path).open('rb') as f:
        for k,s in h.items():
            shape=tuple(s['shape']); dtype=s['dtype']; a,b=s['data_offsets']
            require(dtype in DTYPES and len(shape)==2 and all(x>0 for x in shape),f'Unsupported tensor {k}')
            require(0<=a<b<=Path(path).stat().st_size-start and b-a==math.prod(shape)*DTYPES[dtype],f'Invalid tensor range {k}')
            f.seek(start+a)
            result[k]=(dtype,shape,f.read(b-a))
    return result,meta

def target_shapes(h):
    out={}
    for k,spec in h.items():
        if k.endswith('.weight'):
            stem=k[:-7]
            for prefix in ('model.diffusion_model.','diffusion_model.'):
                if stem.startswith(prefix):
                    stem=stem[len(prefix):]
                    break
            key='diffusion_model.'+stem
            require(key not in out,f'Duplicate normalized key: {key}')
            out[key]=tuple(spec['shape'])
    return out

def combine(qkv):
    """Stack down matrices; arrange up matrices as a block diagonal. Retains all ranks."""
    a_list,b_list=zip(*qkv)
    dtype=a_list[0][0]
    require(all(t[0]==dtype for t in (*a_list,*b_list)),'Mixed dtypes in fused attention')
    n=a_list[0][1][1]; r=a_list[0][1][0]; m=b_list[0][1][0]
    require(all(a[1]==(r,n) and b[1]==(m,r) for a,b in qkv),'Unequal Q/K/V projection shapes')
    width=r*DTYPES[dtype]
    down=(dtype,(3*r,n),b''.join(a[2] for a in a_list))
    rows=bytearray()
    for i,b in enumerate(b_list):
        for j in range(m):
            rows.extend(bytes(i*width))
            rows.extend(b[2][j*width:(j+1)*width])
            rows.extend(bytes((2-i)*width))
    return down,(dtype,(3*m,3*r),bytes(rows))

def convert(tensors, metadata, shapes):
    meta=json.loads(metadata['lora_adapter_metadata'])
    require(meta['transformer.r']==4 and meta['transformer.lora_alpha']==4,
            'Expected rank 4, alpha 4 from Icon pilot')
    for flag in ('use_dora','use_rslora','use_qalora','fan_in_fan_out','use_bdlora','lora_bias'):
        require(not meta.get('transformer.'+flag),f'Unsupported adapter option {flag}')
    for flag in ('rank_pattern','alpha_pattern','modules_to_save','target_parameters','alora_invocation_tokens'):
        require(not meta.get('transformer.'+flag),f'Unsupported adapter option {flag}')
    pairs={}
    for key, tensor in tensors.items():
        match=PATTERN.fullmatch(key)
        require(match is not None,f'Unknown adapter tensor: {key}')
        stem,side=match.groups(); match=BLOCK.fullmatch(stem)
        require(match is not None,f'Unknown FLUX.3 module: {stem}')
        block,leaf=match.groups()
        for p,r in PREFIX.items():
            if block.startswith(p):
                name='diffusion_model.'+r+block[len(p):]
                break
        pair=pairs.setdefault(name,{}).setdefault(LEAF[leaf],{})
        require(side not in pair,f'Duplicate tensor {key}')
        pair[side]=tensor
    require(len(tensors)==516 and len(pairs)==43,'Expected all 516 Icon tensors in 43 blocks')
    result={}; mapped=0; fused=0
    def emit(name,a,b):
        require(name not in result,f'Duplicate destination {name}')
        rank,in_dim=a[1]; out_dim,b_rank=b[1]
        require(rank==b_rank and shapes.get(name)==(out_dim,in_dim),
                f'{name}: model {shapes.get(name)}, adapter {(out_dim,in_dim)}')
        result[name]=(a,b)
    for block,modules in sorted(pairs.items()):
        require(set(modules)==set(LEAF.values()),f'Incomplete projections in {block}')
        checked={}
        for name,pair in modules.items():
            require(set(pair)=={'A','B'},f'Incomplete A/B pair: {block}.{name}')
            a,b=pair['A'],pair['B']
            require(a[0]==b[0] and a[1][0]==b[1][1]==4,f'Wrong rank/dtype: {block}.{name}')
            checked[name]=(a,b)
            mapped+=1
        if block+'.qkv' in shapes:
            emit(block+'.qkv',*combine([checked[n] for n in ('q_proj','k_proj','v_proj')]))
            fused+=1
        else:
            for name in ('q_proj','k_proj','v_proj'):
                emit(block+'.'+name,*checked[name])
        for name in ('attn_out','mlp_in','mlp_out'):
            emit(block+'.'+name,*checked[name])
    require(mapped==258 and len(result)==mapped-2*fused,'Adapter accounting failed')
    return result,dict(source_tensors=len(tensors),source_pairs=mapped,fused_attention=fused,model_patches=len(result))

def save(path, pairs, metadata):
    entries={}; offset=0; payload=[]
    for stem,(down,up) in sorted(pairs.items()):
        # alpha = rank preserves scaling (alpha / rank = 1) after fusion.
        alpha=('F32',(),struct.pack('<f',down[1][0]))
        for suffix,item in (('.lora_down.weight',down),('.lora_up.weight',up),('.alpha',alpha)):
            dtype,shape,data=item
            entries[stem+suffix]=dict(dtype=dtype,shape=list(shape),data_offsets=[offset,offset+len(data)])
            offset+=len(data); payload.append(data)
    entries['__metadata__']=metadata
    raw=json.dumps(entries,separators=(',',':')).encode()
    raw+=b' '*((-len(raw))%8)
    with Path(path).open('wb') as f:
        f.write(struct.pack('<Q',len(raw))); f.write(raw)
        for b in payload: f.write(b)
