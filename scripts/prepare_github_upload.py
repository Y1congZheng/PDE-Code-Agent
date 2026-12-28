"""Curate browser-upload batches without publishing or copying local credentials."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'.cache'/'GitHub完整上传-v0.5'


def clean_files(folder):
    return [p for p in (ROOT/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix not in ('.pyc','.pyo')]


def main():
    groups=[[],[],[]]
    groups[0]=[ROOT/n for n in ('.gitignore','.gitattributes','.env.example','README.md','requirements.txt','pyproject.toml','start_gui.cmd','run_baseline.cmd','PROJECT_REPORT.md','CHECKPOINT.md')]
    for folder in ('pde_agent','tests','methods','datasets'): groups[0]+=clean_files(folder)
    for folder in ('docs','scripts','checkpoints'): groups[1]+=clean_files(folder)
    groups[2]+=clean_files('submission')
    # Copy precisely the original evidence files referenced by the case manifest.
    manifest=json.loads((ROOT/'submission/SX2608024-evidence/manifest.json').read_text(encoding='utf-8'))
    groups[2]+=[ROOT/item['source'] for item in manifest]
    # Include existing local output files linked by documentation, recursively including report figures.
    queue=[p for group in groups for p in group if p.suffix=='.md']; visited=set(); linked=set()
    while queue:
        path=queue.pop()
        if path in visited: continue
        visited.add(path)
        for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
            if target.startswith(('https:','http:','#')): continue
            resolved=(path.parent/target.split('#')[0]).resolve()
            if resolved.is_relative_to(ROOT/'outputs') and resolved.is_file():
                linked.add(resolved)
                if resolved.suffix=='.md': queue.append(resolved)
    groups[2]+=list(linked)
    seen=set(); batches=[]
    for group in groups:
        items=[]
        for path in sorted(group):
            if path in seen: continue
            seen.add(path);items.append(path)
        for start in range(0,len(items),90): batches.append(items[start:start+90])
    known_keys=[os.getenv(k,'') for k in ('DEEPSEEK_API_KEY','CODE_LLM_API_KEY')]
    for index in range(len(batches)-2,-1,-1):
        if len(batches[index])+len(batches[index+1])<=90:
            batches[index:index+2]=[batches[index]+batches[index+1]]
    counts=[]
    for index,batch in enumerate(batches,1):
        directory=OUT/f'第{index}批-打开后上传里面的内容'
        directory.mkdir(parents=True,exist_ok=True)
        for path in batch:
            relative=path.relative_to(ROOT)
            if path.name=='.env' or any(part in ('.git','.venv','.cache','tmp','archives','__pycache__') for part in relative.parts):
                raise ValueError('禁止发布的路径：'+str(relative))
            raw=path.read_bytes()
            if any(len(k)>12 and k.encode() in raw for k in known_keys):
                raise ValueError('文件含当前模型密钥，已停止：'+str(relative))
            if path.suffix in ('.py','.md','.json','.txt') and re.search(rb'\bsk-[A-Za-z0-9]{24,}\b',raw):
                raise ValueError('文件疑似含密钥，已停止：'+str(relative))
            target=directory/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
        counts.append({'batch':index,'files':len(batch),'bytes':sum(p.stat().st_size for p in batch)})
    (OUT/'上传说明.txt').write_text('仓库：https://github.com/Y1congZheng/PDE-Code-Agent\n\n'
        '按编号逐批上传。每次打开一个批次文件夹，全选里面的文件和文件夹，拖到GitHub仓库根目录的Add file > Upload files页面。\n'
        '不要把“第X批”文件夹本身拖进去。每批提交后返回仓库根目录，再上传下一批。\n'
        '所有批次完成后，根目录应直接出现README.md、pde_agent、tests、requirements.txt等。\n'
        '本目录不包含.env、.git、缓存或历史压缩包。checkpoints包含测试所需固定样例，须一并上传。\n'
        '仅包含文档引用和案例所需的精选outputs记录，完整本地实验输出树未全部发布。\n'
        'v0.5 报告保留历史模型成绩。离线修复和测试覆盖实验见 docs/ITERATION_V05.md。\n',encoding='utf-8')
    (OUT/'批次统计.json').write_text(json.dumps(counts,ensure_ascii=False,indent=2),encoding='utf-8')
    print(OUT)
    print(json.dumps(counts,ensure_ascii=False))


if __name__=='__main__': main()
